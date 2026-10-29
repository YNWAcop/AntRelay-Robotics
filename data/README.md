# 数据集与大文件

本次不上传原始/增强图片、VOC XML标签、数据集压缩包、训练日志和H5训练权重，也不上传包含大量本机绝对路径的train_data.txt/eva_data.txt。请自行放置拥有使用权限的数据，再重新生成训练索引。

训练配置默认 `voc_folder=../../data/training/Smartcar`；在 `vision/training` 工作目录运行时，应对应：

```text
data/training/Smartcar/
├── JPEGImages/
└── Annotations/
```

冷白光脚本的默认输入/输出为 `data/augmentation/input/` 和 `data/augmentation/output/`，各自直接包含JPEGImages/Annotations。

Mosaic/MixUp/随机增强脚本沿用另一种嵌套结构：`vision/augmentation/VOCdevkit_Origin/VOC2007/{JPEGImages,Annotations}`，输出到同级VOCdevkit。两套脚本目录约定不同，使用前核对各自路径变量。

训练文件夹内保留了两个约104KiB的现有TFLite导出模型，以及原生后处理依赖DLL/SO；它们不是数据集。本次仅复制与校验哈希，未执行原生库或验证模型效果。来源及大小见 `docs/source_manifest.json`。
