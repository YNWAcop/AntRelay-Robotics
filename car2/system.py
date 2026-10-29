# system.py
# 系统装配与 ticker 管理：统一管理 encoder、motor、vision、imu、wireless。
#
# 从车最终三轮目标：
#   主车广播速度前馈
#   + 主车自转切向补偿
#   + 红外视觉纠偏
#
# 本版本增加：
#   1. 记录当前 weight_mode、权重和实际生效 trim；
#   2. 太近时暂停自转补偿，并让安全远离不受低 vision 权重削弱；
#   3. 每约 200 ms 通过无线串口发送：
#      status、err_gap、err_x、trim_vy、trim_vx、weight_mode。

from machine import Pin
from smartcar import ticker
from config import PinConfig, TickerConfig, FollowConfig
from encoder import EncoderManager
from motor import MotorManager
from ir_vision import IRVisionManager
from imu import IMUManager
from wireless import WirelessManager
from odometry import Odometry
from follow_correct import FollowCorrector


class CarSystem:
    def __init__(self):
        self.led = Pin(PinConfig.LED, Pin.OUT, value=True)
        self.switch2 = Pin(
            PinConfig.SWITCH2,
            Pin.IN,
            pull=Pin.PULL_UP_47K
        )
        self.switch2_initial = self.switch2.value()

        self.encoder = EncoderManager()
        self.motor = MotorManager()
        self.vision = IRVisionManager()
        self.imu = IMUManager()
        self.wireless = WirelessManager()
        self.odo = Odometry(self.motor, self.imu)
        self.follow_corrector = FollowCorrector()

        self.ctrl = 1
        self.wireless_cnt = 0

        # True：车2继续发送自己的 AA55 二进制速度帧。
        # 若电脑无线串口里出现二进制乱码，可调试时临时改为 False。
        self.enable_velocity_broadcast = True

        # True：从车接收车1速度帧并执行跟随。
        self.follow_mode = True

        # 红外视觉纠偏入口。
        self.follow_correction_fn = self._follow_correction_fn

        # True：使用车1速度前馈；False：只保留视觉纠偏。
        self.enable_velocity_feedforward = True

        # 无线文本调试开关。
        self.enable_follow_debug = True

        # 无线循环为 20 ms 时，10 次约等于 200 ms，即约 5 Hz。
        self.follow_debug_interval_count = 10

        # 最近一次跟随状态，供无线调试输出。
        self.last_weight_mode = 0
        self.last_ff_gain = 1.0
        self.last_vision_gain = 1.0
        self.last_correction_gain = 1.0
        self.last_too_close = False

        # 已经乘过阶段 correction_gain、真正施加的车体视觉纠偏量。
        self.last_trim_vx_applied = 0.0
        self.last_trim_vy_applied = 0.0
        self.last_trim_w_applied = 0.0

        self.pit_wireless = None
        self.pit_control = None
        self.pit_vision = None
        self.pit_imu = None

    def calibrate(self):
        print('IMU calibrating, keep car still...')
        self.imu.calibrate()
        print('IMU calibrate done')

    def reset_odometry(self, x0=0.0, y0=0.0, yaw0=0.0):
        """在发车前调用，使里程计原点和 IMU 航向零点对齐。"""
        self.odo.reset(x0, y0, yaw0)

    def start_tickers(self):
        self.pit_wireless = ticker(TickerConfig.WIRELESS_ID)
        self.pit_wireless.callback(self._wireless_loop)
        self.pit_wireless.start(TickerConfig.WIRELESS_PERIOD_MS)

        self.pit_control = ticker(TickerConfig.CONTROL_ID)
        self.pit_control.callback(self._control_loop)
        enc_a, enc_b, enc_c = self.encoder.get_encoder_objects()
        self.pit_control.capture_list(enc_a, enc_b, enc_c)
        self.pit_control.start(TickerConfig.CONTROL_PERIOD_MS)

        self.pit_vision = ticker(TickerConfig.VISION_ID)
        self.pit_vision.callback(self._vision_loop)
        self.pit_vision.start(TickerConfig.VISION_PERIOD_MS)

        self.pit_imu = ticker(TickerConfig.IMU_ID)
        self.pit_imu.callback(self._imu_loop)
        self.pit_imu.capture_list(self.imu.get_imu_object())
        self.pit_imu.start(TickerConfig.IMU_PERIOD_MS)

    def _control_loop(self, ticker_instance):
        raw_a, raw_b, raw_c = self.encoder.get_raw_speeds()
        self.motor.update_from_encoder_raw(raw_a, raw_b, raw_c)
        self.motor.control_loop()
        self.odo.update()

    def _vision_loop(self, ticker_instance):
        self.vision.poll_uart()

    def _imu_loop(self, ticker_instance):
        self.imu.update()

    def _follow_correction_fn(self):
        return self.follow_corrector.update(
            self.vision.get_err_x(),
            self.vision.get_err_gap(),
            self.vision.get_angle(),
            self.vision.get_status(),
            self.vision.is_valid()
        )

    @staticmethod
    def _get_follow_weights(weight_mode):
        default_weights = {
            'feedforward': 1.0,
            'vision': 1.0,
        }

        presets = getattr(FollowConfig, 'WEIGHT_PRESETS', {})
        weights = presets.get(
            weight_mode,
            presets.get(0, default_weights)
        )

        ff_gain = weights.get('feedforward', 1.0)
        vision_gain = weights.get('vision', 1.0)

        # 防止错误配置导致方向反转。
        if ff_gain < 0.0:
            ff_gain = 0.0
        if vision_gain < 0.0:
            vision_gain = 0.0

        return ff_gain, vision_gain

    def _is_too_close(self):
        if hasattr(self.follow_corrector, 'is_too_close'):
            return self.follow_corrector.is_too_close()

        if not self.vision.is_valid() or self.vision.get_status() != 2:
            return False

        enter_err = getattr(FollowConfig, 'TOO_CLOSE_ENTER_ERR', None)
        if enter_err is None:
            return False

        return self.vision.get_err_gap() <= -enter_err

    def _send_follow_debug(self):
        """通过无线串口发送用户当前需要观察的 6 个量。"""
        if not self.enable_follow_debug:
            return

        # 单行格式便于串口助手记录和复制：
        # FOLLOW status:2 err_gap:12.0 err_x:-3.0
        #        trim_vy:96.0 trim_vx:18.0 weight_mode:3
        msg = (
            'FOLLOW '
            'status:{} '
            'err_gap:{:.1f} '
            'err_x:{:.1f} '
            'trim_vy:{:.1f} '
            'trim_vx:{:.1f} '
            'weight_mode:{}\r\n'
        ).format(
            self.vision.get_status(),
            self.vision.get_err_gap(),
            self.vision.get_err_x(),
            self.last_trim_vy_applied,
            self.last_trim_vx_applied,
            self.last_weight_mode
        )

        self.wireless.send_debug_str(msg)

    def _wireless_loop(self, ticker_instance):
        # =============================================================
        # 1. 车2自身速度广播
        # =============================================================
        if self.enable_velocity_broadcast:
            self.wireless.send_velocity(
                self.motor.target_a,
                self.motor.target_b,
                self.motor.target_c,
                self.ctrl,
                0
            )

        # =============================================================
        # 2. 接收车1速度并执行跟随
        # =============================================================
        if self.follow_mode:
            got = self.wireless.receive_velocity_many(
                TickerConfig.WIRELESS_PERIOD_MS
            )

            if got is not None:
                (
                    _,
                    _,
                    weight_mode,
                    leader_a,
                    leader_b,
                    leader_c
                ) = got

                ff_gain, vision_gain = self._get_follow_weights(
                    weight_mode
                )

                self.last_weight_mode = weight_mode
                self.last_ff_gain = ff_gain
                self.last_vision_gain = vision_gain

                # 先计算视觉纠偏，使 FollowCorrector 更新 too_close 和 trim。
                da = 0.0
                db = 0.0
                dc = 0.0
                if self.follow_correction_fn is not None:
                    da, db, dc = self.follow_correction_fn()

                too_close = self._is_too_close()
                self.last_too_close = too_close

                # 车1速度前馈。
                if self.enable_velocity_feedforward:
                    a = leader_a * ff_gain
                    b = leader_b * ff_gain
                    c = leader_c * ff_gain
                else:
                    a = 0.0
                    b = 0.0
                    c = 0.0

                # 主车自转切向补偿。太近时暂停，避免车体扫向主车。
                if self.enable_velocity_feedforward and not too_close:
                    sa, sb, sc = self.follow_corrector.spin_compensation(
                        a + b + c,
                        weight_mode
                    )
                    a += sa
                    b += sb
                    c += sc

                # 普通阶段使用 vision_gain；太近安全远离使用完整 1.0。
                if too_close:
                    correction_gain = 1.0
                else:
                    correction_gain = vision_gain

                self.last_correction_gain = correction_gain

                a += da * correction_gain
                b += db * correction_gain
                c += dc * correction_gain

                # 保存真正施加的车体 trim，供无线发送。
                '''self.last_trim_vx_applied = (
                    self.follow_corrector.trim_vx
                    * correction_gain
                )
                self.last_trim_vy_applied = (
                    self.follow_corrector.trim_vy
                    * correction_gain
                )
                self.last_trim_w_applied = (
                    self.follow_corrector.trim_w
                    * correction_gain
                )'''

                self.motor.set_wheel_targets(a, b, c)
        else:
            self.wireless.receive_many(20)

        # =============================================================
        # 3. 无线文本调试，约 5 Hz
        # =============================================================
        self.wireless_cnt += 1
        if self.wireless_cnt >= self.follow_debug_interval_count:
            self.wireless_cnt = 0
#             self._send_follow_debug()

    def send_position_debug(self):
        """立即通过无线串口发送一次里程计位置和位移。"""
        x, y = self.odo.get_position()
        msg = (
            'odo_x:{:.1f}\r\n'
            'odo_y:{:.1f}\r\n'
            'odo_d:{:.1f}\r\n'
        ).format(
            x,
            y,
            self.odo.get_distance_from_origin()
        )
        self.wireless.send_debug_str(msg)

    def stop(self):
        self.motor.stop()
        self.follow_corrector.reset()

        self.last_trim_vx_applied = 0.0
        self.last_trim_vy_applied = 0.0
        self.last_trim_w_applied = 0.0

    def should_stop_by_switch(self):
        return self.switch2.value() != self.switch2_initial

    def heartbeat(self):
        self.led.value(not self.led.value())

