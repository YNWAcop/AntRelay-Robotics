# follow_correct_v2.py
# 车2跟随纠偏：小增益 PD，只产生叠加在车1前馈速度上的修正量(da,db,dc)，不单独驱动车。
# 映射关系（摄像头装在车2侧面斜朝车1灯板，已按实测方向标定）：
#   err_x  -> vx   (err_x>0 时 vx 修正为负，err_x<0 时为正)
#   err_gap-> vy   (err_gap>0 时 vy 修正为正，err_gap<0 时为负)
#   angle  -> w    (航向修正，符号需上车实测确认，先按抑制 angle 的方向给出)
#
# v2 改动：优先级串行策略
#   status==2 时：gap 优先 → 距离不安全时 gap 全力修正，x/angle 按小幅系数弱修正；
#                  gap 进入死区后 gap 置零，x + angle 全力修正。
#   目的：防止两车碰撞，同时避免距离不安全阶段完全放弃 x/angle 纠偏。

import math
import time
from config import FollowConfig, MotorConfig


class FollowCorrector:
    def __init__(self):
        self.last_err_x = 0.0
        self.last_err_gap = 0.0
        self.last_angle = 0.0
        self.last_ts_us = time.ticks_us()

    def reset(self):
        self.last_err_x = 0.0
        self.last_err_gap = 0.0
        self.last_angle = 0.0
        self.last_ts_us = time.ticks_us()

    @staticmethod
    def _deadzone(value, threshold):
        if abs(value) < threshold:
            return 0.0
        return value

    @staticmethod
    def _clamp(value, limit):
        if value > limit:
            return limit
        if value < -limit:
            return -limit
        return value

    def update(self, err_x, err_gap, angle, status, valid):
        """返回叠加到车1前馈速度上的三轮修正量 (da, db, dc)。

        优先级：gap > x + angle
        - status==2 且 gap 超出死区 → gap 全力修正，x/angle 按小幅系数弱修正
        - status==2 且 gap 在死区内 → x + angle 全力修正，gap 置零
        - status==1 → 只能修 x（无 gap/angle 信息，不变）
        """
        now_us = time.ticks_us()
        dt = time.ticks_diff(now_us, self.last_ts_us) / 1000000.0
        self.last_ts_us = now_us
        if dt <= 0.0 or dt > FollowConfig.MAX_DT:
            dt = FollowConfig.FALLBACK_DT

        if not valid or status == 0:
            self.reset()
            return 0, 0, 0

        if status == 1:
            # 只看到一个灯，没有 gap/angle 信息，只做 x 修正（不变）
            d_err_x = (err_x - self.last_err_x) / dt
            self.last_err_x = err_x
            ex = self._deadzone(err_x, FollowConfig.DEADZONE_X)
            trim_vx = -(FollowConfig.KP_X * ex + FollowConfig.KD_X * d_err_x)
            trim_vx = self._clamp(trim_vx, FollowConfig.MAX_TRIM_VX)

            self.last_err_gap = 0.0
            self.last_angle = 0.0
            trim_vy = 0.0
            trim_w = 0.0

        else:
            # status == 2：两个灯都可见，有完整信息
            # --- 优先级 1：gap（前后间距）---
            d_err_gap = (err_gap - self.last_err_gap) / dt
            self.last_err_gap = err_gap
            eg_abs = abs(err_gap)

            if eg_abs > FollowConfig.DEADZONE_GAP:
                # gap 超出死区 → gap 全力修正，x 和 angle 按小幅系数弱修正（不完全抑制）
                trim_vy = FollowConfig.KP_GAP * err_gap + FollowConfig.KD_GAP * d_err_gap
                trim_vy = self._clamp(trim_vy, FollowConfig.MAX_TRIM_VY)

                d_err_x = (err_x - self.last_err_x) / dt
                self.last_err_x = err_x
                ex = self._deadzone(err_x, FollowConfig.DEADZONE_X)
                trim_vx = -(FollowConfig.KP_X * ex + FollowConfig.KD_X * d_err_x)
                trim_vx *= FollowConfig.GAP_ACTIVE_X_SCALE
                trim_vx = self._clamp(trim_vx, FollowConfig.MAX_TRIM_VX)

                d_angle = (angle - self.last_angle) / dt
                self.last_angle = angle
                ea = self._deadzone(angle, FollowConfig.DEADZONE_ANGLE)
                trim_w = -(FollowConfig.KP_ANGLE * ea + FollowConfig.KD_ANGLE * d_angle)
                trim_w *= FollowConfig.GAP_ACTIVE_ANGLE_SCALE
                trim_w = self._clamp(trim_w, FollowConfig.MAX_TRIM_W)

            else:
                # gap 在死区内 → gap 修正置零，全力修 x + angle
                trim_vy = 0.0

                # --- 优先级 2：x（横向对齐）---
                d_err_x = (err_x - self.last_err_x) / dt
                self.last_err_x = err_x
                ex = self._deadzone(err_x, FollowConfig.DEADZONE_X)
                trim_vx = -(FollowConfig.KP_X * ex + FollowConfig.KD_X * d_err_x)
                trim_vx = self._clamp(trim_vx, FollowConfig.MAX_TRIM_VX)

                # --- 优先级 2：angle（航向角度）---
                d_angle = (angle - self.last_angle) / dt
                self.last_angle = angle
                ea = self._deadzone(angle, FollowConfig.DEADZONE_ANGLE)
                trim_w = -(FollowConfig.KP_ANGLE * ea + FollowConfig.KD_ANGLE * d_angle)
                trim_w = self._clamp(trim_w, FollowConfig.MAX_TRIM_W)

        return self._to_wheel_deltas(trim_vx, trim_vy, trim_w)

    @staticmethod
    def spin_compensation(w1, weight_mode=0):
        """
        主车自转前馈补偿。

        参数：
            w1：主车目标角速度，ROTATE_L=1/3 时等于 a+b+c。
            weight_mode：主车无线帧中的阶段模式。

        模式选择：
            普通模式：使用 -1.2 / -0.3，供识别物体后转到指定角度。
            mode=4：使用 -1.5 / -0.4，供推物后主车仅发送 w 回场。
        """
        if weight_mode == FollowConfig.SPIN_COMP_RETURN_WEIGHT_MODE:
            gain_vx = FollowConfig.SPIN_COMP_RETURN_GAIN_VX
            gain_vy = FollowConfig.SPIN_COMP_RETURN_GAIN_VY
        else:
            gain_vx = FollowConfig.SPIN_COMP_GAIN_VX
            gain_vy = FollowConfig.SPIN_COMP_GAIN_VY

        comp_vx = gain_vx * w1
        comp_vy = gain_vy * w1

        return FollowCorrector._to_wheel_deltas(
            comp_vx,
            comp_vy,
            0
        )

    @staticmethod
    def _to_wheel_deltas(vx, vy, w):
        # 与 motor.py 的 set_velocity 相同的三轮运动学公式，独立算一遍避免改动 motor.py 接口。
        L = MotorConfig.ROTATE_L
        da = 0 * vx - (2.0 / 3.0) * vy + L * w
        db = -math.sqrt(3) / 3.0 * vx + (1.0 / 3.0) * vy + L * w
        dc = math.sqrt(3) / 3.0 * vx + (1.0 / 3.0) * vy + L * w
        return da, db, dc

