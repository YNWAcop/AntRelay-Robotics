# Smartcar_ants-move-house

智能车“蚂蚁搬家”组别的双车项目归档：**主车任务控制＋从车协同跟随＋目标检测训练＋数据增强**。本次选取最终代码压缩包中的“有imu”版本。

主车基于目标视觉、编码器和IMU完成搜索、对齐、推动及回车；从车融合主车轮速前馈、红外视觉PD纠偏和自转补偿。训练工程为TensorFlow/Keras版轻量YOLO3，包含INT8 TFLite导出，数据增强包含Mosaic、MixUp和针对场地色温变化的光照增强。

## 先看技术总结

**[双车系统技术总结（完整MD文档）](docs/双车系统技术总结.md)**：实际入口、任务流程、三轮运动学、IMU/里程计、黄线航向校正、无线与摄像头协议、训练增强流程，以及本次检查结果和遗留事项。

## 目录

| 目录 | 内容 | 状态 |
|---|---|---|
| [car1](car1/README.md) | 主车主控，15个原始Python文件 | 已归档，入口main.py |
| [car2](car2/README.md) | 从车主控，16个原始Python文件 | 已归档，入口main.py |
| [vision/training](vision/training/README.md) | 视觉训练、评估、anchor、TFLite、原生后处理库 | 已归档，未重新训练 |
| [vision/augmentation](vision/augmentation/README.md) | 随机增强、Mosaic、MixUp、冷白光照和标签工具 | 已归档，保留原MIT许可证 |
| [vision/car1](vision/car1/README.md) | 主车摄像头端程序 | 预留，待找回补充 |
| [vision/car2](vision/car2/README.md) | 从车摄像头端程序 | 预留，待找回补充 |
| [data](data/README.md) | 数据集目录约定与排除说明 | 不上传图片与标注数据集 |
| docs | 技术总结、来源哈希、静态及离线检查记录 | 已整理 |

主控内的vision.py/ir_vision.py是串口解析代码，不能替代两个预留目录中的摄像头端实现。

## 版本与运行说明

两车控制源码保持压缩包中的原始内容；仅训练配置和冷白光脚本的默认数据路径改为仓库相对路径。来源及逐文件SHA256见 [source_manifest.json](docs/source_manifest.json)。

两车依赖配套 `machine`、`smartcar`、`seekfree` 固件API、IMU660RX和电机/编码器硬件，不能在电脑上直接执行main.py。应分别部署各车目录文件，避免同名config/system/vision等模块混用。

电脑端训练使用原TensorFlow2.11.0/NumPy1.23.4环境约束，详细步骤在training目录README。摄像头端缺失，当前仓库还不能完整恢复双车比赛运行。

## 数据和模型

未上传原始及增强数据集、VOC图片/XML、Smartcar.zip、H5检查点、日志和含大量本机路径的训练索引。两个约104KiB的现有TFLite模型和后处理DLL/SO已保留，总归档文件约13MB；模型精度与原生库未在本次重新运行验证。

## 本次验证

- Python源码AST语法解析通过；未执行车辆程序或训练流程。
- car1发送 → car2接收的13字节无线帧，正负轮速和int16边界离线往返通过，错误校验和被拒绝，无新数据不会产生新帧。
- 原车控31个Python文件逐文件哈希匹配；检查说明和结果见docs中的JSON文件。

这些检查不等于实车验收，未新增比赛成绩、识别mAP或跟随精度结论。部分旧TaskRunner、旧接收器与当前入口不同步，已在总结中明确记录，未改动原控制行为。

## 后续补齐

1. 补充两车摄像头源代码、设备型号、固件和标定参数。
2. 核对摄像头与主控串口协议，以及现有TFLite模型的类别与预处理。
3. 复核无线失联停车、阻塞流程退出及遗留模块接口，再做低速实车验证。
4. 在独立测试集和真实赛道上记录检测、跟随与任务结果。

增强代码的MIT许可证保留在其子目录；其他文件保留来源，不对整个仓库额外声明统一许可证或将上游算法描述为个人原创。
