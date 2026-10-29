# main.py
# 主车运动程序
# 功能：
# 1. 主车不使用摄像头
# 2. 主车只负责低速运动
# 3. 红外灯板保持常亮，让从车通过摄像头跟随
#
# 坐标方向基于你之前测试结果：
# vx > 0：后退
# vx < 0：前进
# vy > 0：向左
# vy < 0：向右
# w  > 0：顺时针
# w  < 0：逆时针

import time
from machine import Pin
from smartcar import ticker
from system import CarSystem
from guide import GuideController
from actions import ActionController
from config import TaskConfig, YellowYawConfig
sys = CarSystem()
sys.calibrate()
sys.start_tickers()
IR_EN_PIN = 'D0'
# 打开红外补光灯/红外灯 EN
ir_en = Pin(IR_EN_PIN, Pin.OUT, value=False)
ir_en.high()
guide = GuideController(sys, sys.odo)
act = ActionController(sys)


time.sleep_ms(500)

act.go_straight(700,-1500)
sys.odo.reset()
#while True:
#sys.motor.set_velocity(0,0,-1000)
count=0
#ID=[1,2,4]
Y=[-900,-700,-850,-1175,-1000]

while True:
    sys.vision.send_switch_command(2)
    if count==1:
        x1=sys.odo.x
        ok = guide.goto_position(x1, -200, hold_yaw=0.0,precise=False,min_creep_speed=1500)#改过
        ok = guide.goto_position(Y[count], -700, hold_yaw=0.0,precise=False,min_creep_speed=1500)
    elif count!=0:
        if count==2:
            ok = guide.goto_position(Y[count], -1100, hold_yaw=0.0,precise=False,min_creep_speed=1500)
        else:
            ok = guide.goto_position(Y[count], -700, hold_yaw=0.0,precise=False,min_creep_speed=1500)
#         ok = guide.goto_position(Y[count], -1100, hold_yaw=0.0,precise=False,min_creep_speed=1000,
#                               ff_only_ms=1000)
    # 搜索阶段使用全画面。
    if count==3 or count==1:
        sys.vision.send_lower_roi_command(True)
    else:
        sys.vision.send_lower_roi_command(False)
    if count!=0:
        sys.vision.send_switch_command(-1)
        if count>=3:
            sys.vision.send_red_sandbag_enabled(False)

        if not act.search_until_visible(count,-1000):
            #act.go_straight(600,-1000)
            if not act.search_until_visible(count,1000):
                count += 1
                sys.vision.send_switch_command(-1)
                continue
    else:
        ok = guide.goto_position(Y[count], -1500, hold_yaw=0.0,precise=False,min_creep_speed=1500)
        act.wait(500)
        act.search_until_visible(count,1000)
    # search_until_visible 只有在目标连续稳定后才返回。
    if count==0:
        ID=2
    else:
        ID = sys.vision.get_class_id()
    sys.vision.send_switch_command(ID)

    # 锁定前排目标后，只允许摄像头选择画面下部目标。
    # 前排目标临时丢失时，后排同类物体通常位于画面上部，不会抢占。
    
    '''if count==1 or count==3:
        sat=1000
    else:
        sat=4500'''
    
    '''if count==0:
        act.lateral_to_ready(ID)'''
    
    straight_t = 0#低：3800 中：
    if sys.vision.get_distance_hint() < 0.72:
        if count==1:
            straight_t = (
                0.72 - sys.vision.get_distance_hint()
            ) * 2800
        elif count==0:
            if sys.vision.get_distance_hint() < 0.65 and sys.vision.get_distance_hint()!=0:
                straight_t = (
                    0.65 - sys.vision.get_distance_hint()
                ) * 5000
            else:
                straight_t = 0
            
        else:
            straight_t = (
                0.72 - sys.vision.get_distance_hint()
            ) * 4500

    if straight_t!=0:
        act.go_straight(straight_t, -1600)

    #======================这一段预赛注释掉即可====================
    if ID != 2:
        
        act.lateral_to_ready(ID)
        # 原来的可选分支保持注释：
        # if ID == 0 or ID == 1:
        #     while sys.odo.x > -1700:
        #         sys.motor.set_velocity(-1500, 0, 0)
        #     act.go_straight(1500, 800)
        act.wait(300)
        act.yaw_correct(ID)
    

    # 转到指定位置后恢复全画面。
    # 网球 ID=2 不执行 yaw_correct，因此在靠近动作结束后直接恢复。
    act.wait(1000)
    if ID==2:
        act.yaw_c_self()
        #act.go_straight(600,-1500)
    act.lateral_to_ready(ID)
    act.wait(1500)
    push_ok = act.push_until_stop_signal(ID)

    # =====================================================
    # 恢复原有流程：每个物体推出黄线后，先后退一截。
    #
    # vx > 0 表示后退。第三个物体也必须先执行这段，
    # 让已经越过画面下沿的黄线重新回到摄像头视野，
    # 然后再进入黄线航向模式校正 IMU。
    # =====================================================
    if ID != 2:
        act.go_straight(600, 1500)
    else:
        act.go_straight(400, -1000)

    act.wait(1000)

    # =====================================================
    # 只在“第三个物体已经推出并完成后退”后校正一次 IMU。
    #
    # 当前循环中的 count 从 0 开始：
    #     count=0 -> 第1个物体
    #     count=1 -> 第2个物体
    #     count=2 -> 第3个物体
    #
    # completed_count=count+1，因此第三个物体对应 3。
    # =====================================================
    completed_count = count + 1

    if (
        TaskConfig.ENABLE_YELLOW_IMU_CORRECTION
        and completed_count
        == TaskConfig.IMU_CORRECT_AFTER_COMPLETED_COUNT
    ):
        if push_ok:
            expected_yaw = (
                YellowYawConfig
                .EXPECTED_YAW_BY_CLASS
                .get(ID, None)
            )

            if expected_yaw is None:
                print(
                    "COUNT3 IMU CORRECTION SKIP:",
                    "NO EXPECTED YAW FOR ID",
                    ID
                )
            else:
                correction_ok = (
                    act.correct_imu_by_yellow_line(
                        expected_yaw
                    )
                )

                print(
                    "COUNT3 IMU CORRECTION RESULT:",
                    correction_ok,
                    "ID:",
                    ID,
                    "EXPECTED:",
                    expected_yaw,
                    "YAW NOW:",
                    round(
                        sys.imu.get_yaw(),
                        2
                    )
                )
        else:
            print(
                "COUNT3 IMU CORRECTION SKIP:",
                "PUSH DID NOT SEE STOP"
            )

    # 后退和第三个物体的 IMU 校正结束后，
    # 再执行原来的回正动作。
    act.wait(1000)
    if ID != 2:
        act.yaw_c_self()
    count+=1
    sys.vision.send_switch_command(-1) 
    if count==4:
        act.go_lateral(1200,1)
        act.go_straight(1000,2000) #改动
        #guide.goto_position(-1100, -2700, hold_yaw=0.0,precise=False,min_creep_speed=1500)
        if not act.search_until_visible(count,1000):
            act.wait(500)
            act.return_to_dock(guide)
            while True:
                sys.motor.set_velocity(0, 0, 0)
        ID = sys.vision.get_class_id()
        sys.vision.send_switch_command(ID)
        
        straight_t = 0#低：3800 中：
            
        if sys.vision.get_distance_hint() < 0.72:
            straight_t = (
                0.72 - sys.vision.get_distance_hint()
            ) * 4500

        act.go_straight(straight_t, -1600)

            
        act.lateral_to_ready(ID)
        act.wait(300)
        act.yaw_correct(ID)
        

        # 转到指定位置后恢复全画面。
        # 网球 ID=2 不执行 yaw_correct，因此在靠近动作结束后直接恢复。

        act.wait(1000)
        act.lateral_to_ready(ID)
        act.wait(300)
        act.push_until_stop_signal(ID)
        
        act.wait(500)
        act.return_to_dock(guide)
        '''act.yaw_c_self()        
        ok = guide.goto_position(-200, -200, hold_yaw=0.0,precise=False,min_creep_speed=1500)
        act.go_straight(700,1500)'''
        while True:
            sys.motor.set_velocity(0, 0, 0)
            