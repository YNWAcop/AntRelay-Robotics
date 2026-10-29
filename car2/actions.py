# actions.py
# 动作层：把旧版 main.py 中散落的 wait/go_straight/go_h/yaw_correct/h_correct 等逻辑封装成可复用函数。

import time
from config import MotionConfig, TaskConfig, CoopConfig

class ActionController:
    def __init__(self, system):
        self.sys = system

        self.motor = system.motor
        self.vision = system.vision
        self.imu = system.imu
        self.wireless = system.wireless

    def set_state(self, state):
        self.sys.state_line = state

    def wait(self, duration_ms):
        self.set_state("wait")
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < duration_ms:
            self.motor.set_velocity(0, 0, 0)
            time.sleep_ms(1)

    def timed_move(self, duration_ms, vx, vy, w):
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < duration_ms:
            self.motor.set_velocity(vx, vy, w)
            time.sleep_ms(1)

    def go_straight(self, duration_ms, speed=MotionConfig.SPEED_START_FORWARD):
        self.set_state("go_straight")
        self.timed_move(duration_ms, speed, 0, 0)

    def go_lateral(self, duration_ms, direction):
        self.set_state("go_lateral")
        if direction == -1:
            self.timed_move(duration_ms, 0, -MotionConfig.SPEED_START_LATERAL, 0)
        elif direction == 1:
            self.timed_move(duration_ms, 0, MotionConfig.SPEED_START_LATERAL, 0)
        else:
            self.wait(duration_ms)
    
    def get_wr(self):
        return int(self.vision.get_distance_hint()*1170.64-265.45)

    def yaw_correct(self, mode, timeout_ms=12000):
        w=self.get_wr()
        self.set_state("yaw_correct")
        """
        旧版 yaw_correct(dre) 的结构化版本。
        mode=0: 转到 +90° 附近
        mode=1: 转到 180° 附近
        mode=2: 转到 -90° 附近
        mode=3: 转回 0° 附近
        """
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            yaw = self.imu.get_yaw()

            if mode == 3 or mode == 4:
                if yaw > 90 or yaw < -90:
                    self.motor.set_velocity(0, -1200, w)
                else:
                    self.motor.set_velocity(0, 1200, -w)
                if yaw > 85 and yaw < 95:
                    break

            elif mode == 2:
                self.motor.set_velocity(0, -1200, w)
                if abs(yaw) > 175:
                    break

            elif mode == 0 or mode == 1:
                if yaw > 90 or yaw < -90:
                    self.motor.set_velocity(0, 1200, -w)
                else:
                    self.motor.set_velocity(0, -1200, w)
                if yaw < -85 and yaw > -95:
                    break

            elif mode == 5:
                if yaw > 0:
                    self.motor.set_velocity(0, -1200, w)
                else:
                    self.motor.set_velocity(0, 1200, -w)
                if abs(yaw) < 7:
                    break

            time.sleep_ms(1)
        self.motor.stop()
    
    def yaw_c_self(self, timeout_ms=12000):
        """
        推物完成、后退之后，主车仅发送 w 原地自转回到场地航向。

        该阶段临时广播 weight_mode=4，使车2使用第二套自转切向补偿：
            SPIN_COMP_RETURN_GAIN_VX = -1.5
            SPIN_COMP_RETURN_GAIN_VY = -0.4

        其他转向函数（例如识别到物体后的 yaw_correct）仍使用普通模式，
        因而继续采用原来的 -1.2 / -0.3。
        """
        self.set_state("yaw_c_self_return_spin")

        old_mode = self.sys.velocity_weight_mode
        self.sys.velocity_weight_mode = CoopConfig.RETURN_SPIN_WEIGHT_MODE

        # 等待约 3 个无线周期，让车2先收到 mode=4。
        time.sleep_ms(CoopConfig.WEIGHT_MODE_SETTLE_MS)

        start = time.ticks_ms()
        try:
            while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
                yaw = self.imu.get_yaw()

                # 这一过程只有 w，正是第二套补偿参数的使用阶段。
                self.motor.set_velocity(0, 0, 1200)

                if abs(yaw+90) < 7:
                    break

                time.sleep_ms(1)
        finally:
            self.motor.stop()

            # 先保持 mode=4 发送若干帧零速度，避免车2在最后一帧仍保留转动。
            time.sleep_ms(CoopConfig.WEIGHT_MODE_SETTLE_MS)

            # 恢复进入函数前的模式，通常为 0。
            self.sys.velocity_weight_mode = old_mode



    def search_until_visible(self, direction_speed, threshold=0.001, timeout_ms=None):
        self.set_state("search_until_visible")
        start = time.ticks_ms()
        while abs(self.vision.get_error_x()) < threshold or (not self.vision.is_valid()):
            self.motor.set_velocity(0, direction_speed, 0)
            if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                return False
            time.sleep_ms(1)
        return True

    def align_fixed_direction(self, direction_speed, threshold, timeout_ms=None):
        start = time.ticks_ms()
        while abs(self.vision.get_error_x()) > threshold:
            self.motor.set_velocity(0, direction_speed, 0)
            if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                return False
            time.sleep_ms(1)
        self.motor.stop()
        return True

    def horizontal_correct(self, class_id):
        self.state_line="horizontal_correct"
        """
        旧版 h_correct(idd) 的封装版本。
        包含：搜索目标、根据误差变化估计剩余移动时间、最后反向刹车 100ms。
        """
        cfg = TaskConfig.H_CORRECT_CFG.get(class_id, TaskConfig.H_CORRECT_CFG[0])
        search_th = cfg['SEARCH_TH']
        predict_k = cfg['PREDICT_K']
        err_over = cfg['ERR_OVER']

        move_speed = MotionConfig.SPEED_H_CORRECT
        flag_rl = 1

        # 第一阶段：没看到目标时左右来回搜索
        search_ts = time.ticks_ms()
        while abs(self.vision.get_error_x()) < 0.001:
            elapsed = time.ticks_diff(time.ticks_ms(), search_ts)
            if elapsed < 1500:
                self.motor.set_velocity(0, 1200, 0)
            elif elapsed < 3000:
                self.motor.set_velocity(0, -1200, 0)
            else:
                search_ts = time.ticks_ms()
            time.sleep_ms(1)

        all_err_x = self.vision.get_error_x()
        max_time = int(abs(all_err_x) * 150000)
        if max_time < 1500:
            max_time = 1500

        global_ts = time.ticks_ms()
        last_err_x = self.vision.get_error_x()
        now_err_x = self.vision.get_error_x()
        count_delta_t = 1
        k_now = 0
        t_move = 4000

        while abs(self.vision.get_error_x()) > search_th:
            if time.ticks_diff(time.ticks_ms(), global_ts) > max_time:
                break
            if not self.vision.is_valid():
                break

            last_err_x = now_err_x
            now_err_x = self.vision.get_error_x()
            delta_err_x = now_err_x - last_err_x

            if abs(delta_err_x) < 0.001:
                count_delta_t += 1
            else:
                k = delta_err_x / count_delta_t
                count_delta_t = 1
                if abs(k_now) > 0.0001:
                    k_now = (k_now + k) / 2.0
                else:
                    k_now = k

                if abs(k_now) > 0.0001:
                    t_move = abs((now_err_x / k_now) * predict_k)
                    if t_move > max_time:
                        t_move = max_time

            dead_zone = 0.02
            if abs(now_err_x) < dead_zone:
                self.motor.set_velocity(0, 0, 0)
                break

            if now_err_x > 0:
                self.motor.set_velocity(0, -move_speed, 0)
                flag_rl = 1
            else:
                self.motor.set_velocity(0, move_speed, 0)
                flag_rl = -1

            if time.ticks_diff(time.ticks_ms(), global_ts) > t_move:
                if abs(self.vision.get_error_x()) > err_over:
                    continue
                break
            time.sleep_ms(1)

        # 旧版最后 100ms 反向刹车
        stop_ts = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), stop_ts) < 100:
            self.motor.set_velocity(0, -flag_rl * move_speed, 0)
            time.sleep_ms(1)
        self.motor.stop()

    def approach_until_distance(self, target_dist, speed=MotionConfig.SPEED_APPROACH, timeout_ms=None):
        start = time.ticks_ms()
        while self.vision.get_distance_hint() < target_dist:
            self.motor.set_velocity(speed, 0, 0)
            if timeout_ms is not None and time.ticks_diff(time.ticks_ms(), start) > timeout_ms:
                return False
            time.sleep_ms(1)
        self.motor.stop()
        return True

    def turn_delivery_by_id(self, class_id, timeout_ms=12000):
        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            yaw = self.imu.get_yaw()
            if class_id == 0 or class_id == 1:
                if yaw > 90 or yaw < -90:
                    self.motor.set_velocity(0, 1500, -800)
                else:
                    self.motor.set_velocity(0, -1500, 800)
                if yaw < -85 and yaw > -95:
                    break
            elif class_id == 2:
                if yaw > 0:
                    self.motor.set_velocity(0, -1500, 800)
                else:
                    self.motor.set_velocity(0, 1500, -800)
                if abs(yaw) < 5:
                    break
            elif class_id == 3 or class_id == 4:
                if yaw > 90 or yaw < -90:
                    self.motor.set_velocity(0, -1500, 800)
                else:
                    self.motor.set_velocity(0, 1500, -800)
                if yaw > 85 and yaw < 95:
                    break
            time.sleep_ms(1)
        self.motor.stop()

    def yaw_recover_after_delivery(self, class_id):
        if class_id == 0 or class_id == 1:
            self.yaw_correct(2)
        elif class_id == 2:
            self.yaw_correct(3)
        elif class_id == 3 or class_id == 4:
            self.yaw_correct(0)

    def push_until_stop_signal(self, task_index,flag=0):
        self.state_line="push"
        #self.sys.velocity_weight_mode = 0
        cm = 1
        make_time = TaskConfig.MAKE_TIME_BY_INDEX[task_index]
        start = time.ticks_ms()

        self.vision.stop_signal = 0
        while self.vision.stop_signal == 0:
            if time.ticks_diff(time.ticks_ms(), start) < make_time:
                self.motor.set_velocity(MotionConfig.SPEED_PUSH, 0, 0)
            else:
                if time.ticks_diff(time.ticks_ms(), start) > 8000:
                    cm = 0
                    self.sys.velocity_weight_mode = 0
                    break
                else:
                    self.vision.stop_signal = 0
            time.sleep_ms(1)

        if cm == 1:
            self.timed_move(1100, MotionConfig.SPEED_PUSH, 0, 0)
        else:
            self.timed_move(600, MotionConfig.SPEED_BACK, 0, 0)
        self.motor.stop()
        #self.sys.velocity_weight_mode = 0
        return cm
    
    def lateral_to_center(self):
        RATE_ERRtoT=75
        cnt_0=0
        err_t0=0
        while self.sys.realerr_c==0:
            time.sleep_ms(2)
            cnt_0+=1
            if cnt_0==2:
                break
        err_t0=abs(2-self.sys.realerr_c)*RATE_ERRtoT
        if (5-self.sys.realerr_c)>=0:
            sig=1
        else:
            sig=-1
        self.go_lateral(err_t0,sig)
        
    def lateral_to_ready(self,index):
        RATE_ERRtoT=75
        IDR=[8,8,7,7.5,7.5]
        cnt_0=0
        err_t0=0
        while self.sys.realerr_c==0:
            time.sleep_ms(2)
            cnt_0+=1
            if cnt_0==15:
                break
        err_t0=abs(IDR[index]-self.sys.realerr_c)*RATE_ERRtoT
        if (IDR[index]-self.sys.realerr_c)>=0:
            sig=1
        else:
            sig=-1
        self.go_lateral(err_t0,sig)

        

