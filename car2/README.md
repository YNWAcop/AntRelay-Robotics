# car2：从车主控（有IMU版）

来源为最终代码压缩包“有imu/car2”，Python源码原样保留。入口main.py开启follow_mode，使用主车轮速前馈、自转切向补偿和红外视觉PD纠偏，D9开关变化时退出并停车。

当前关键链路：system.py → wireless.py接收AA55帧、ir_vision.py接收IR文本、follow_correct.py计算纠偏 → motor.py执行三轮PID。其他actions/guide/parallel_pid/mpu/vision等文件保留归档，不代表被当前入口调用。

将本目录Python文件作为一套部署到相应主控，避免与car1的同名模块混用。摄像头侧程序在vision/car2预留，现有ir_vision.py只是主控解析器。

完整协议与未完成的失联/实车验证事项见 [双车技术总结](../docs/双车系统技术总结.md)。
