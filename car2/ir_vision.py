# ir_vision.py
# 车2专用：解析红外跟随摄像头的 $IR,status,x,y,err_x,gap,err_gap,angle 协议。
# 由 Camera_uart.py 移植而来，car2 这路 UART7 只做红外跟随，不再兼容 T 协议。

from machine import UART
import time
from config import VisionConfig


class IRVisionManager:
    def __init__(self):
        # timeout_char=2：一帧数据没收全时最多等待2个字符时间就返回，
        # 避免 readline() 在 ticker 回调里卡死整个控制循环。
        self.uart = UART(VisionConfig.UART_ID, VisionConfig.UART_BAUD, timeout_char=2)

        self.target = {
            'valid': False,
            'status': 0,
            'target_x': 0,
            'target_y': 0,
            'err_x': 0.0,
            'gap': 0,
            'err_gap': 0.0,
            'angle': 0.0,
        }
        self.last_rx_ms = time.ticks_ms()

    def _reset_target(self):
        self.target['valid'] = False
        self.target['status'] = 0
        self.target['err_x'] = 0.0
        self.target['gap'] = 0
        self.target['err_gap'] = 0.0
        self.target['angle'] = 0.0

    def _parse_line(self, line):
        line = line.strip()
        if not line or not line.startswith('$IR,'):
            return

        parts = line.split(',')
        if len(parts) != 8:
            return

        try:
            status = int(parts[1])
            target_x = int(parts[2])
            target_y = int(parts[3])
            err_x = float(parts[4])
            gap = int(parts[5])
            err_gap = float(parts[6])
            angle = float(parts[7])
        except Exception:
            return

        if status > 0:
            self.target['valid'] = True
            self.target['status'] = status
            self.target['target_x'] = target_x
            self.target['target_y'] = target_y
            self.target['err_x'] = err_x
            self.target['gap'] = gap
            self.target['err_gap'] = err_gap
            self.target['angle'] = angle
            self.last_rx_ms = time.ticks_ms()
        else:
            self._reset_target()

    def poll_uart(self):
        if self.uart.any():
            try:
                line = self.uart.readline()
                if line:
                    if isinstance(line, bytes):
                        line = line.decode().strip()
                    self._parse_line(line)
            except Exception as e:
                print('IR VISION UART ERROR:', e)

        # 超时保护：主车摄像头丢失目标太久时自动清空，不让 is_valid() 用陈旧数据。
        if self.target['valid']:
            dt = time.ticks_diff(time.ticks_ms(), self.last_rx_ms)
            if dt > VisionConfig.TARGET_TIMEOUT_MS:
                self._reset_target()

    def is_valid(self):
        return self.target['valid']

    def get_status(self):
        return self.target['status']

    def get_err_x(self):
        return self.target['err_x'] if self.target['valid'] else 0.0

    def get_err_gap(self):
        if self.target['valid'] and self.target['status'] == 2:
            return self.target['err_gap']
        return 0.0

    def get_angle(self):
        if self.target['valid'] and self.target['status'] == 2:
            return self.target['angle']
        return 0.0
