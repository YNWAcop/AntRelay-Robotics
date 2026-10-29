# car1：主车主控（有IMU版）

来源为最终代码压缩包“有imu”根目录，Python源码原样保留。入口main.py直接编排目标搜索、接近、航向对齐、推动与回车；task_runner.py是未接入当前入口的旧任务层。

主要模块：system.py装配及ticker，motor.py/encoder.py/pid.py控制三轮，imu.py/odometry.py/guide.py完成航向和位置估计，vision.py解析相机消息，wireless.py广播三轮目标，actions.py实现动作。摄像头端程序在vision/car1预留。

这些文件用于配套MicroPython/逐飞硬件固件，请将本目录Python文件作为一套部署到对应主控；不要把两车同名模块混到一台主控。当前目录不是可在PC执行的仿真工程。

完整流程、协议、有效配置与遗留问题见 [双车技术总结](../docs/双车系统技术总结.md)。本次没有修改控制逻辑或上车验证。
