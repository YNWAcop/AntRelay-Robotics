# main.py (car2)
# 车2跟随主车：follow_mode 下用车1广播的速度做前馈，叠加红外摄像头纠偏 trim。
#
# 车轮建议先悬空测试，确认跟随效果符合预期后再落地。
# 打印走USB会阻塞主循环，限频到每 PRINT_EVERY_MS 打印一次，不逐帧打印。
# 当 D9 拨码开关电平变化时停止测试（停止前会调用 sys.stop() 让电机归零）。

import time
from system import CarSystem

sys = CarSystem()
sys.calibrate()
sys.start_tickers()

sys.follow_mode = True
sys.enable_velocity_broadcast = False

PRINT_EVERY_MS = 200

print('CAR2 IR FOLLOW START, follow_mode=on')

while True:
    d = sys.motor.get_debug()
    a, b, c = d['target']
    print('target=({}, {}, {}) status={} err_x={:.1f} err_gap={:.1f} angle={:.1f}'.format(
        a, b, c,
        sys.vision.get_status(),
        sys.vision.get_err_x(),
        sys.vision.get_err_gap(),
        sys.vision.get_angle()
    ))

    if sys.should_stop_by_switch():
        print('Switch changed, stop program.')
        break

    time.sleep_ms(PRINT_EVERY_MS)

sys.follow_mode = False
sys.stop()
print('CAR2 IR FOLLOW DONE')
