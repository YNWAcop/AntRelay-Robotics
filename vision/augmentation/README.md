# 数据增强

保留原工程脚本、utils和MIT许可证，原说明见 [UPSTREAM_README.md](UPSTREAM_README.md)。这里只归档代码，不包含VOC图片和标注。

| 入口 | 功能 |
|---|---|
| generate_get_random_data.py | 几何与颜色等随机增强，并生成图像/标签 |
| generate_mosaic.py | 4图Mosaic拼接并处理框 |
| generate_mixup.py | MixUp混合图像及框 |
| generate_cool_white_lighting.py | RGB增益、降饱和、曝光、对比度、Gamma、不均匀照明和局部高光 |
| test_*.py | 原工程的可视化演示，需要真实VOC数据，不是自动化单元测试 |
| utils/random_data.py | 增强实现，另有针对暖黄光到白光/冷白光的随机光照函数 |
| dataset_tools/ | 从原数据目录提取的重命名/转换/清理辅助脚本；可能移动或删除文件，阅读后仅对数据副本手动使用 |

基础依赖为numpy、Pillow、opencv-python；冷白光脚本使用Python3.10类型注解。可单独安装本目录requirements.txt，不需要TensorFlow。

在本目录内先核对路径和参数，然后任选运行：

```bash
python generate_cool_white_lighting.py
python generate_mosaic.py
python generate_mixup.py
python generate_get_random_data.py
```

数据目录约定见 [data/README.md](../../data/README.md)。冷白光默认每图增强1张、seed=2026、不复制原图、JPEG quality=95。它只改变光照，不改变物体几何位置，更新XML的文件名/路径等信息并保留框；Mosaic和随机几何变换则需要调整框。

本次只将冷白光输入输出的本机绝对路径改成仓库相对路径，其他增强算法未修改。光照增强意在覆盖实验室暖黄光和场地白光差异；实际是否提升检测效果，需要独立测试集验证，不能仅凭增强图片推断。
