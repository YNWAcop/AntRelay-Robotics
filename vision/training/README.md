# 视觉训练与导出

来源为提供的yolo3_smartcar工程；原说明保存在 [UPSTREAM_README.md](UPSTREAM_README.md)。这是TensorFlow/Keras工程，不是PyTorch/Ultralytics训练入口。

当前配置：112×112输入，MobileNetV2风格轻量骨干，单检测头、3个anchor、stride/divider=8；5类依次为red sandbag、blue sandbag、tennis、white teddy、brown teddy。batch=32，epochs上限150，NMS IoU=0.45，score阈值0.12，最多10个检测。具体以config.cfg与实现为准。

原requirements固定TensorFlow2.11.0、NumPy1.23.4，并使用旧版Keras API。建议另建Python3.10环境按原依赖安装，暂不要直接升级到Keras3。本次未安装训练环境、未重训，也没有新测量mAP或推理速度。

在本目录执行：

```bash
python -m pip install -r requirements.txt
# 先准备data/README.md约定的数据结构，并核对config.cfg
python voc_convertor.py
python kmeans.py
python train.py -body mbv2
python evaluate.py
python detect.py -model yolo3_iou_smartcar_final.tflite -image /path/to/your_image.jpg
```

`voc_convertor.py` 生成以 `$` 分隔框字段的训练/评估索引；`kmeans.py` 生成anchor；`train.py` 训练后导出int8输入/输出TFLite，并调用原生后处理库。动态库文件必须留在本目录并匹配操作系统与位数。含后处理的TFLite用于原工程所述OpenART部署，不保证普通TFLite运行时支持其中的后处理算子。

请注意：转换脚本按约90/10拆分图片，train.py再对训练索引做15%验证拆分；转换中的 `eva_list=img_list[num_train:-1]` 会漏掉最后一张，原样归档未修复。同一原图的增强变体应放在同一划分内，防止验证集泄漏。

`convertxml.py` 是额外的YOLO标签转换工具，其原始classes仅3类，与正式5类配置不一致；使用前统一类别映射及路径。`detect1.py`、`calc_mAP.py`等为原工程辅助脚本，不要将PC推理代码当作摄像头串口程序。
