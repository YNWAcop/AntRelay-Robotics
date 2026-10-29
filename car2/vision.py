# vision.py
# 红外双灯串口接收模块
# 用于替代旧版 T,... 目标检测协议 vision.py
#
# 摄像头发送格式：
# $IR,status,target_x,target_y,err_x,gap,err_gap,angle
#
# 例：
# $IR,2,178,162,18,57,22,-17

from machine import UART
import time
from config import VisionConfig


class VisionManager:
    def __init__(self):
        self.uart = UART(VisionConfig.UART_ID, VisionConfig.UART_BAUD)

        self.target = {
            "valid": False,
            "status": 0,        # 0: 无灯, 1: 单灯, 2: 双灯
            "target_x": 0,
            "target_y": 0,
            "err_x": 0.0,
            "gap": 0,
            "err_gap": 0.0,
            "angle": 0.0,
        }

        self.stop_signal = 0
        self.last_rx_ms = time.ticks_ms()

        # 调试时可以改成 True；正式跑车建议 False
        self.debug = False

    def reset_target(self):
        self.target["valid"] = False
        self.target["status"] = 0
        self.target["target_x"] = 0
        self.target["target_y"] = 0
        self.target["err_x"] = 0.0
        self.target["gap"] = 0
        self.target["err_gap"] = 0.0
        self.target["angle"] = 0.0

    def parse_uart_line(self, line):
        """
        解析红外摄像头数据：
        $IR,status,target_x,target_y,err_x,gap,err_gap,angle
        """

        self.stop_signal = 0

        line = line.strip()
        if not line:
            return

        if self.debug:
            print("VISION LINE:", line)

        if not line.startswith("$IR,"):
            if self.debug:
                print("NOT IR DATA:", line)
            return

        parts = line.split(",")

        if len(parts) != 8:
            if self.debug:
                print("IR FORMAT ERROR:", line, "len:", len(parts))
            return

        try:
            status = int(parts[1])
            target_x = int(parts[2])
            target_y = int(parts[3])
            err_x = float(parts[4])
            gap = int(parts[5])
            err_gap = float(parts[6])
            angle = float(parts[7])

            if status > 0:
                self.target["valid"] = True
                self.target["status"] = status
                self.target["target_x"] = target_x
                self.target["target_y"] = target_y
                self.target["err_x"] = err_x
                self.target["gap"] = gap
                self.target["err_gap"] = err_gap
                self.target["angle"] = angle
                self.last_rx_ms = time.ticks_ms()
            else:
                self.reset_target()

            if self.debug:
                print(
                    "IR PARSED:",
                    "valid:", self.target["valid"],
                    "status:", self.target["status"],
                    "x:", self.target["target_x"],
                    "y:", self.target["target_y"],
                    "err_x:", self.target["err_x"],
                    "gap:", self.target["gap"],
                    "err_gap:", self.target["err_gap"],
                    "angle:", self.target["angle"]
                )

        except Exception as e:
            if self.debug:
                print("IR PARSE ERROR:", e, line)

    def poll_uart(self):
        """
        周期调用。
        system.py 里面的 _vision_loop 会调用这个函数。
        """
        while self.uart.any():
            try:
                line = self.uart.readline()

                if line:
                    if isinstance(line, bytes):
                        line = line.decode().strip()
                    else:
                        line = line.strip()

                    self.parse_uart_line(line)

                else:
                    break

            except Exception as e:
                if self.debug:
                    print("VISION UART ERROR:", e)
                break

    def target_timeout(self):
        if not self.target["valid"]:
            return True

        dt = time.ticks_diff(time.ticks_ms(), self.last_rx_ms)

        if dt > VisionConfig.TARGET_TIMEOUT_MS:
            self.reset_target()
            return True

        return False

    # =========================
    # 红外并排跟随专用接口
    # =========================

    def get_err_x(self):
        if not self.target["valid"]:
            return 0.0
        return self.target["err_x"]

    def get_err_gap(self):
        if self.target["valid"] and self.target["status"] == 2:
            return self.target["err_gap"]
        return 0.0

    def get_angle(self):
        if self.target["valid"] and self.target["status"] == 2:
            return self.target["angle"]
        return 0.0

    def get_status(self):
        return self.target["status"]

    def get_target_x(self):
        return self.target["target_x"]

    def get_target_y(self):
        return self.target["target_y"]

    def get_gap(self):
        return self.target["gap"]

    def is_valid(self):
        return self.target["valid"]

    # =========================
    # 兼容旧 system.py / wireless.py 的接口
    # =========================

    def get_error_x(self):
        return self.get_err_x()

    def get_distance_hint(self):
        if not self.target["valid"]:
            return 0.0
        return self.target["gap"]

    def get_class_id(self):
        # 红外跟随没有类别，这里固定返回 5，避免旧 wireless 代码报错
        return 5

    def send_switch_command(self, class_id):
        # 保留旧接口，避免旧 main / wireless 调用时报错
        msg = "C,{}\n".format(class_id)
        self.uart.write(msg)