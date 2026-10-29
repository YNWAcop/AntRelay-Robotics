# config.py
# 集中存放旧版已经跑通的参数。后续调试优先改这里，不要到处改逻辑代码。

class PinConfig:
    LED = 'C4'
    SWITCH2 = 'D9'

    # 旧版 motor_ctrl.py 已验证的编码器引脚
    ENCODER_A = ('C2', 'C3')
    ENCODER_B = ('D15', 'D16')
    ENCODER_C = ('D13', 'D14')


class MotorConfig:
    # 旧版已验证的电机 PWM 频率与 duty 限幅
    PWM_FREQ = 13000
    MAX_DUTY = 4000

    # 旧版编码器速度标定系数
    RATE_A = 9.63
    RATE_B = 9.20
    RATE_C = 9.496

    # 三轮运动学旋转权重，来自旧版 move() 的 L = 1 / 3
    ROTATE_L = 1.0 / 3.0


class PIDConfig:
    # 旧版 A/B/C 三路增量式 PID 参数
    A_KP = 0.27
    A_KI = 0.30
    A_KD = 0.00

    B_KP = 0.50
    B_KI = 0.15
    B_KD = 0.10

    C_KP = 0.50
    C_KI = 0.15
    C_KD = 0.15


class VisionConfig:
    UART_ID = 7
    UART_BAUD = 115200
    TARGET_TIMEOUT_MS = 500
    CENTER_OFFSET_X = 0.015

    CLASS_NAMES = {
        0: 'sandbag',
        1: 'tennis',
        2: 'teddy',
        3: 'teddy.white',
        4: 'teddy.brown',
        5: 'green_light',
    }


class IMUConfig:
    ACC_LSB_TO_G = 1.0 / 4096.0
    GYRO_LSB_TO_DEG = 1.0 / 16.4
    SCALE_FACTOR_Z = 1.0260
    CALIBRATE_SAMPLES = 200
    CALIBRATE_DELAY_MS = 5
    TWO_KP = 1.0
    TWO_KI = 0.0


class WirelessConfig:
    BAUD = 115200
    SEND_FRAME_LEN = 13
    RX_PAYLOAD_LEN = 9

    # AA55 速度帧（send_velocity 发出）去掉帧头 0xAA 0x55 后剩余字节数：
    # class_id(1) + ctrl(1) + weight_mode(1) + A(2) + B(2) + C(2) + checksum(1) + tail(1)
    VELOCITY_RX_PAYLOAD_LEN = 11


class TickerConfig:
    WIRELESS_ID = 0
    CONTROL_ID = 1
    VISION_ID = 2
    IMU_ID = 3

    WIRELESS_PERIOD_MS = 15
    CONTROL_PERIOD_MS = 10
    VISION_PERIOD_MS = 20
    IMU_PERIOD_MS = 5


class MotionConfig:
    # 旧版 main.py 中实际使用的速度量级
    SPEED_START_FORWARD = -2500
    SPEED_START_LATERAL = 2000
    SPEED_SEARCH_SLOW = 800
    SPEED_SEARCH_FAST = 1200
    SPEED_H_CORRECT = 800
    SPEED_APPROACH = -1200
    SPEED_APPROACH_SLOW = -800
    SPEED_PUSH = -1300
    SPEED_BACK = 2500

    TURN_VY = 1500
    TURN_W = 800
    TURN_AROUND_VX = 300
    TURN_AROUND_VY = 500
    TURN_AROUND_W = -5000


class TaskConfig:
    # 旧版任务顺序：ID=[1,0,0,3,4]
    TASK_SEQUENCE = [1, 0, 0, 3, 4]

    # 旧版 dist_min=[0.68,0.68,0.68,0.62,0.62]
    # 注意原代码按 id 索引，因此这里保留同样写法。
    DIST_MIN_BY_ID = {
        0: 0.68,
        1: 0.68,
        2: 0.68,
        3: 0.62,
        4: 0.62,
    }

    # 旧版 make_time=[15000,15000,8000,8000,3000]，按任务序号 count 索引。
    MAKE_TIME_BY_INDEX = [15000, 15000, 8000, 8000, 3000]

    # 旧版 ccnt=1：完成第 1 个任务后进入绿灯/停车流程。
    # 如果你要跑完整 5 个目标，把它改成 None。
    STOP_AFTER_COUNT = 1

    # 旧版横向纠偏参数表。原代码只给了 0/1/2；3/4 这里默认沿用 0 的保守参数，避免后续跑完整序列时报 KeyError。
    H_CORRECT_CFG = {
        0: {'SEARCH_TH': 0.030, 'PREDICT_K': 0.60, 'ERR_OVER': 0.04},
        1: {'SEARCH_TH': 0.030, 'PREDICT_K': 0.56, 'ERR_OVER': 0.06},
        2: {'SEARCH_TH': 0.010, 'PREDICT_K': 0.50, 'ERR_OVER': 0.03},
        3: {'SEARCH_TH': 0.030, 'PREDICT_K': 0.60, 'ERR_OVER': 0.04},
        4: {'SEARCH_TH': 0.030, 'PREDICT_K': 0.60, 'ERR_OVER': 0.04},
    }


class OdometryConfig:
    # 编码器测速单位 -> 实际线速度 mm/s 的换算系数。
    SPEED_TO_MMPS = 0.215  # TODO: 必须实测标定，否则位置估计的比例是错的

    # 里程计积分的 dt 保护，避免 ticker 卡顿时单次积分距离过大。
    DT_MAX = 0.05


class GuideConfig:
    # 位置环比例增益：车体坐标误差(mm) -> 速度指令，与 set_velocity 的 vx/vy 同量级，需要实测调参。
    POS_KP = 3.7

    # 航向保持环比例增益：角度误差(deg) -> w 指令。
    YAW_KP = 40.0

    MAX_SPEED = 1800
    MAX_YAW_RATE = 1000

    # 到点判定容差，单位 mm。precise=True（默认，精确模式）时用这个。
    POS_TOLERANCE_MM = 30.0

    # precise=False（快速模式）时的默认到点容差，单位 mm。
    # 不要求精确停位、只想尽快跑过去的任务用这档；
    # 也可以在调用 goto_position 时用 tolerance_mm 参数按任务单独指定，
    # 不必局限于这两档默认值。
    FAST_POS_TOLERANCE_MM = 100.0

    # 距离小于该半径时按比例减速，避免冲过目标点。仅精确模式使用。
    SLOWDOWN_RADIUS_MM = 300.0
    MIN_SPEED_SCALE = 0.25

    # 减速半径相对到点容差的倍数下限：不管调用者传入多大的 tolerance_mm，
    # 减速区半径至少是它的这么多倍，避免车辆还没进入减速阶段、
    # 仍按全速跑时就因为容差设得大直接被判定"到点"而急停冲出去。
    SLOWDOWN_RADIUS_RATIO = 3.0

    # 死区补偿：vx/vy 指令非零时的最小幅值，单位与 set_velocity 的 vx/vy 同量级。
    #怀疑是机械阻力问题（轮子/轴承卡顿、
    # 三轮承重不均等），而不是纯粹的死区。
    # 暂定先按 200 用（大致对应 140~220 这个区间的下沿），不直接顶到 800：
    # 顶到 800 会让死区补偿的指令幅值太接近减速区正常指令，等于让车在减速阶段
    # 一直被架在较高速度上，直到误差刚好落进 tolerance_mm 才急停，反而制造新的
    # 过冲问题。等排查/解决机械卡顿后，再重新跑 debug_09_deadzone.py 复测一次。
    MIN_CREEP_SPEED = 200.0

    DEFAULT_TIMEOUT_MS = 8000


class FollowConfig:
    # =====================================================
    # 主车传来的阶段权重
    # =====================================================
    WEIGHT_PRESETS = {
        # 正常运动
        0: {
            'feedforward': 1.0,
            'vision': 1.0,
        },

        # 搜索阶段：
        # 主车正在横移寻找目标，红外误差会随运动不断变化，
        # 此时从车主要复制主车运动，视觉只做很弱的修正。
        1: {
            'feedforward': 1.0,
            'vision': 0.20,
        },

        # 仅前馈
        2: {
            'feedforward': 1.0,
            'vision': 0.0,
        },

        # 慢速靠近、横向校准阶段：
        # 保留完整前馈，但大幅降低视觉纠偏。
        3: {
            'feedforward': 1.0,
            'vision': 1,
        },

        # 推物完成后，主车只发送 w 原地自转回场。
        # 权重仍与普通模式相同，只切换自转切向补偿参数。
        4: {
            'feedforward': 1.0,
            'vision': 1.0,
        },
    }

    # =====================================================
    # X：前后位置纠偏
    # =====================================================
    KP_X = 25.0
    KD_X = 1
    DEADZONE_X = 5.0

    # =====================================================
    # GAP：两车间距纠偏
    # =====================================================
    KP_GAP = 30.0
    KD_GAP = 0.08
    DEADZONE_GAP = 5.0

    # =====================================================
    # ANGLE：平行角度纠偏
    # =====================================================
    KP_ANGLE = 35.0
    KD_ANGLE = 0.15
    DEADZONE_ANGLE = 1.5

    # =====================================================
    # 最大视觉纠偏量
    # =====================================================
    MAX_TRIM_VX = 600.0
    MAX_TRIM_VY = 800.0
    MAX_TRIM_W = 400.0

    # =====================================================
    # gap 超出死区（距离不安全）时，x/angle 弱修正的缩放系数
    # =====================================================
    GAP_ACTIVE_X_SCALE = 0.2
    GAP_ACTIVE_ANGLE_SCALE = 0.2

    # =====================================================
    # 靠近与远离使用不同力度
    # =====================================================
    # err_gap > 0 时，从车向主车靠近。
    # 这是可能发生碰撞的方向，因此力度要小。
    GAP_TOWARD_SCALE = 0.80

    # err_gap < 0 时，从车远离主车。
    # 为保证安全，保留完整力度。
    GAP_AWAY_SCALE = 1.0

    # =====================================================
    # 太近保护，带迟滞
    # =====================================================
    # err_gap <= -6：进入强制远离
    TOO_CLOSE_ENTER_ERR = 6.0

    # 远离到 err_gap >= -3 后解除保护
    TOO_CLOSE_RELEASE_ERR = 3.0

    # 太近时强制使用的 vy。
    # 当前坐标下 vy<0 表示远离左侧主车。
    TOO_CLOSE_BACKOFF_VY = 120.0

    # =====================================================
    # 纠偏变化率限制，每次 20ms 更新最多变化多少
    # =====================================================
    MAX_DELTA_TRIM_VX = 20.0
    MAX_DELTA_TRIM_VY = 15.0
    MAX_DELTA_TRIM_W = 20.0

    # D 项低通滤波，越小越平滑
    D_FILTER_ALPHA = 0.20

    FALLBACK_DT = 0.02
    MAX_DT = 0.2

    # =====================================================
    # 两套主车自转切向补偿
    # =====================================================
    # 普通自转：识别到物体后，主车转到指定角度。
    # 该阶段仍使用原来已经调好的参数。
    SPIN_COMP_GAIN_VX = -2
    SPIN_COMP_GAIN_VY = -0.7

    # 回场纯自转模式的无线标识。
    # 主车 yaw_c_self() 会在仅发送 w 时广播 weight_mode=4。
    SPIN_COMP_RETURN_WEIGHT_MODE = 4

    # 第二套参数：推物完成并后退后，主车仅发送 w 原地自转回到场地。
    SPIN_COMP_RETURN_GAIN_VX = -1.7
    SPIN_COMP_RETURN_GAIN_VY = -0.6


