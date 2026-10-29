# parallel_pid.py
# 并排双车平行跟随 PID 控制模块
# 输入：err_x, err_gap, angle
# 输出：vx, vy, w
#
# err_x   ：目标中心相对图像中心的横向偏差，用于前后对齐
# err_gap ：两车间距误差，用于左右侧移距离控制
# angle   ：两个红外灯连线角度，用于自转保持平行


# =========================
# 方向参数
# =========================
# 你实测：
# vx > 0：后退
# vx < 0：前进
# 所以 err_x > 0 时如果需要前进修正，则 FRONT_DIR = -1。
FRONT_DIR = -1

# err_gap > 0 表示两车距离偏远，需要侧移靠近主车。
# 你实测：
# vy > 0：向左
# vy < 0：向右
# 如果主车在从车左侧，SIDE_DIR = 1。
# 如果主车在从车右侧，SIDE_DIR = -1。
SIDE_DIR = 1

# 你实测：
# w > 0：顺时针
# w < 0：逆时针
#
# 你的需求：
# angle < 0：需要逆时针，也就是 w < 0
# angle > 0：需要顺时针，也就是 w > 0
#
# 所以这里应该用 YAW_DIR = -1。
# 如果你实车方向反了，再改成 1。
YAW_DIR = 1


# =========================
# 输出限幅
# =========================
MAX_VX = 1200
MAX_VY = 1200
MAX_W  = 2500


# =========================
# 自转最小输出和平滑参数
# =========================
# MIN_W：
# 当 angle 已经超过死区，但是 PID 算出来的 w 太小，
# 电机可能克服不了静摩擦，车就会一顿一顿。
# 加最小输出后，只要需要转，就至少给一个能转起来的 w。
#
# 建议调试范围：
# 80 ~ 200
# 如果还是低速不动，增大；
# 如果一启动就太猛，减小。
MIN_W = 150

# W_SMOOTH_ALPHA：
# w 输出平滑系数。
# 越小越平滑，但响应越慢。
# 越大响应越快，但更容易突变。
#
# 建议范围：
# 0.25 ~ 0.50
W_SMOOTH_ALPHA = 0.35

# 保存上一次平滑后的 w
last_w = 0.0


# =========================
# 角度优先保护
# =========================
# 角度偏差较大时，先少平移，多修正角度
ANGLE_SLOW_DOWN = 12
ANGLE_STOP_TRANSLATE = 25

# =========================
# 单灯模式参数
# =========================
# 只看到一个灯时，只做前后修正，不做距离和角度修正。
ENABLE_SINGLE_LAMP_MODE = True

# 单灯模式下限制前后速度，防止只看到一个灯时动作过猛。
SINGLE_LAMP_MAX_VX = 2500


# =========================
# PID 类
# =========================
class PositionPID:
    def __init__(self, kp=0.0, ki=0.0, kd=0.0,
                 out_limit=1000,
                 i_limit=300,
                 dead=0.0):
        self.kp = kp
        self.ki = ki
        self.kd = kd

        self.out_limit = out_limit
        self.i_limit = i_limit
        self.dead = dead

        self.integral = 0.0
        self.last_error = 0.0
        self.first = True

    def reset(self):
        self.integral = 0.0
        self.last_error = 0.0
        self.first = True

    def update(self, error):
        # 死区
        if abs(error) < self.dead:
            error = 0.0

        # 第一次运行时不使用微分，避免突跳
        if self.first:
            derivative = 0.0
            self.first = False
        else:
            derivative = error - self.last_error

        self.last_error = error

        # 积分
        self.integral += error

        if self.integral > self.i_limit:
            self.integral = self.i_limit
        elif self.integral < -self.i_limit:
            self.integral = -self.i_limit

        out = (
            self.kp * error
            + self.ki * self.integral
            + self.kd * derivative
        )

        # 输出限幅
        if out > self.out_limit:
            out = self.out_limit
        elif out < -self.out_limit:
            out = -self.out_limit

        return out


# =========================
# 三个 PID 环
# =========================
# 前后对齐环：err_x -> vx
pid_long = PositionPID(
    kp=15.0,
    ki=0.0,
    kd=4.0,
    out_limit=MAX_VX,
    i_limit=100,
    dead=5
)

# 左右距离环：err_gap -> vy
pid_side = PositionPID(
    kp=45.0,
    ki=0.0,
    kd=4.0,
    out_limit=MAX_VY,
    i_limit=100,
    dead=1.5
)

# 平行角度环：angle -> w
pid_yaw = PositionPID(
    kp=60.0,
    ki=0.0,
    kd=4.0,
    out_limit=MAX_W,
    i_limit=100,
    dead=3
)


# =========================
# 工具函数
# =========================
def limit(value, max_abs):
    if value > max_abs:
        return max_abs
    elif value < -max_abs:
        return -max_abs
    return value


def apply_min_w(w, angle):
    """
    对自转输出 w 加最小启动速度。

    注意：
    只有当 angle 超过 pid_yaw.dead，并且 w 不为 0 时才加。
    这样 angle 接近 0 时不会强行转动。
    """

    if abs(angle) <= pid_yaw.dead:
        return 0

    if w == 0:
        return 0

    if w > 0 and w < MIN_W:
        return MIN_W

    if w < 0 and w > -MIN_W:
        return -MIN_W

    return w


def smooth_w(w):
    """
    对 w 做一阶低通滤波，让自转更顺。
    """
    global last_w

    w_smooth = last_w * (1.0 - W_SMOOTH_ALPHA) + w * W_SMOOTH_ALPHA
    last_w = w_smooth

    return w_smooth


def reset():
    global last_w

    pid_long.reset()
    pid_side.reset()
    pid_yaw.reset()

    # 目标丢失或重新开始时，平滑缓存也清零
    last_w = 0.0


# =========================
# 核心更新函数
# =========================
def update(err_x, err_gap, angle, valid=True, status=2):
    """
    输入：
        err_x:
            OpenMV 输出的横向偏差。
            err_x = target_x - 图像中心x。

        err_gap:
            OpenMV 输出的距离误差。
            err_gap = DESIRED_GAP - gap。

        angle:
            两个红外灯连线角度。
            只有双灯 status == 2 时可靠。

        valid:
            是否识别到目标。

        status:
            0：无灯
            1：单灯
            2：双灯

    输出：
        vx, vy, w
            直接传给 motor.set_velocity(vx, vy, w)
    """

    if not valid or status == 0:
        reset()
        return 0, 0, 0

    # =====================================================
    # 0. 单灯模式
    # =====================================================
    # 只看到一个灯时：
    # - 不使用 err_gap，因为没有两灯间距
    # - 不使用 angle，因为没有两灯连线角度
    # - 只根据 err_x 做前后修正
    #
    # 你的需求：
    # 灯在左侧：err_x < 0，从车后退，vx > 0
    # 灯在右侧：err_x > 0，从车前进，vx < 0
    #
    # 由于 FRONT_DIR = -1：
    # err_x < 0 -> pid_long 输出负 -> vx 为正 -> 后退
    # err_x > 0 -> pid_long 输出正 -> vx 为负 -> 前进
    # =====================================================
    if status == 1 and ENABLE_SINGLE_LAMP_MODE:
        vx = FRONT_DIR * pid_long.update(err_x)

        # 单灯时不要侧移和自转
        vy = 0
        w = 0

        # 单灯速度单独限幅，避免只看到一个灯时动作太猛
        vx = int(limit(vx, SINGLE_LAMP_MAX_VX))

        return vx, vy, w

    # =====================================================
    # 1. 双灯模式：前后对齐控制
    # =====================================================
    vx = FRONT_DIR * pid_long.update(err_x)

    # =====================================================
    # 2. 双灯模式：左右距离控制
    # =====================================================
    if status == 2:
        vy = SIDE_DIR * pid_side.update(err_gap)
    else:
        vy = 0

    # =====================================================
    # 3. 双灯模式：平行角度控制
    # =====================================================
    yaw_error = -angle

    if status == 2:
        w = YAW_DIR * pid_yaw.update(yaw_error)
    else:
        w = 0

    # =====================================================
    # 3.1 自转最小输出
    # 如果你前面已经加了 apply_min_w，就保留。
    # =====================================================
    w = apply_min_w(w, angle)

    # =====================================================
    # 3.2 自转输出平滑
    # 如果你前面已经加了 smooth_w，就保留。
    # =====================================================
    w = smooth_w(w)

    # =====================================================
    # 4. 角度优先保护
    # =====================================================
    abs_angle = abs(angle)

    if abs_angle > ANGLE_STOP_TRANSLATE:
        vx = 0
        vy = 0

    elif abs_angle > ANGLE_SLOW_DOWN:
        vx = int(vx * 0.4)
        vy = int(vy * 0.4)

    # =====================================================
    # 5. 最终限幅
    # =====================================================
    vx = int(limit(vx, MAX_VX))
    vy = int(limit(vy, MAX_VY))
    w  = int(limit(w,  MAX_W))

    return vx, vy, w