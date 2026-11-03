# 车1摄像头：物品识别与黄线测量

2026-11-03 从用户提供的 `摄像头视觉.zip/car1/` 原样补齐。正式通信入口为 `main.py`，独立图像调试入口为 `competition_debug.py`；后者不初始化 UART，不需要主板命令。

## 模块

| 文件 | 职责 |
|---|---|
| main.py | 接收主板命令，调度目标、黄线 STOP 与黄线航向模式 |
| camera_init.py / camera_profile.py | RGB565、QVGA 初始化及固定曝光/增益/白平衡 |
| config.py | 五类标签、阈值、ROI、时域滤波和通信参数 |
| model_detector.py | tf.detect 推理，按对应颜色色块修正目标框 |
| target_filter.py | 连续确认、目标切换确认、短暂丢失保持和坐标平滑 |
| yellow_line.py | 边界 STOP 判定与黄线回归、航向稳定性检查 |
| protocol.py | UART 命令解析与 T/N/STOP/Y/YN 输出 |
| vision_utils.py | 坐标转换和目标数据构造 |
| competition_debug.py | 无主板的模型原框、色块与最终框显示 |
| README_原版纠正说明.txt | 随包原说明，保留供追溯；部分命令说明已过时 |

模型先给出候选框，代码将初始 x 左移 0.1 个归一化宽度，再在相同高度的整行搜索对应颜色，使用最大色块的 x/w，保留模型的 y/h。整行同色干扰仍可能影响结果；不是局部 ROI 精修。

## 部署

需要支持 `sensor`、`machine.UART`、`tf.load/tf.detect` 等 API 的配套 OpenART/OpenMV 风格固件，不能在电脑 CPython 上直接运行。具体相机型号、固件版本与线序仍需实机确认。

1. 将本目录全部 `.py` 文件放入车1摄像头的同一程序目录，不要混入仓库根部 `car1/` 的主控同名模块。
2. 将**本目录随包模型**放到 SD 卡 `/sd/yolo3_iou_smartcar_final_with_post_processing.tflite`，与 `config.MODEL_PATH` 一致。同名训练导出模型的 SHA256 不同，暂不互换。
3. 先单独运行 `competition_debug.py` 检查图像、类别与色块；此调试入口默认阈值为 0.20，正式检测为 config 中的 0.40。
4. 联接主板后运行 `main.py`。摄像头 UART2、115200，与主控 UART7 对接；不同端口编号指各自硬件，不代表接线已验证。

固定相机配置：320×240、曝光 500µs、增益 1.5dB、RGB 增益 `(0,0,0)`，稳定等待 700ms。场地和固件变化后需重新确认。

## 与主控的接口

- 输入：`C,-1/0~4`、`R,0/1`、`V,0/1`、`RED,0/1`、`IMU,0/1`，以换行结束，不返回 ACK；也可输入单独的类别数字。
- 输出：`T,label,score,cx,cy,w,h,bottom_y`，除 label 外均乘 1000 后取整数；无目标为 `N`，黄线边界为 `STOP`。
- 航向输出：`Y,angle_x100,quality,cy_x1000`，不稳定时为 `YN`。角度单位为度，quality 是整数，不乘 1000。
- `IMU,1` 模式优先于 `V,0`，只输出 Y/YN；普通模式中先检查 V 开关，再检查黄线 STOP，最后执行目标检测。

**以现有代码为准：**原 TXT 提到的 `M,0/M,1` 没有在 `protocol.py` 实现，`START_MODE` 也未被当前 `main.py` 读取。要关闭普通识别应发送 `V,0`，单改 START_MODE 不会使此版本等待主板启动。

来源哈希见 [camera_source_manifest.json](../../docs/camera_source_manifest.json)，整体集成说明见 [摄像头代码集成说明](../../docs/摄像头代码集成说明.md)。本次仅归档和离线检查，未连接相机验证推理。
