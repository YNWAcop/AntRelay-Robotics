import tensorflow as tf
from tensorflow.keras.models import load_model
from tensorflow.keras.layers import Input
import numpy as np
import os
from utils import yolo_cfg
from model_resnet import yolo_eval
import cv2
import argparse
from PIL import Image, ImageDraw, ImageFont
from evaluate import get_yolo_boxes


def get_anchors(anchors_path):
    """loads the anchors from a file"""
    with open(anchors_path) as f:
        anchors = f.readline()
    anchors = [float(x) for x in anchors.split(',')]
    return np.array(anchors).reshape(-1, 6)


def is_overlap(box1, box2):
    """判断两个矩形是否重叠"""
    ax1, ay1, ax2, ay2 = box1
    bx1, by1, bx2, by2 = box2
    return not (ax2 < bx1 or ax1 > bx2 or ay2 < by1 or ay1 > by2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('-model', help='trained tflite', default=r'./yolo3_iou_smartcar_final.tflite', type=str)
    parser.add_argument('-image', help='test image', default=r'./test.jpg', type=str)
    args, unknown = parser.parse_known_args()

    labels = ['sandbag', 'tennis', 'teddy']

    # 类名缩写，避免文字太长挡住目标
    short_name = {
        "sandbag": "S",
        "tennis": "T",
        "teddy": "D",
        "unknown": "U"
    }

    cfg = yolo_cfg()
    anchors_path = cfg.cluster_anchor
    anchors = get_anchors(anchors_path)
    anchors_num = len(anchors) / 3

    image = Image.open(args.image).convert("RGB")
    origin_image = image.copy()
    image_w = image.size[0]
    image_h = image.size[1]

    # ===== 预处理：等比例缩放 + 灰边填充 =====
    scale = min(cfg.width / image_w, cfg.height / image_h)
    nw = int(image_w * scale)
    nh = int(image_h * scale)
    dx = (cfg.width - nw) // 2
    dy = (cfg.height - nh) // 2

    image = image.resize((nw, nh), Image.BICUBIC)
    new_image = Image.new('RGB', (cfg.width, cfg.height), (128, 128, 128))
    new_image.paste(image, (dx, dy))
    new_image.save('new_image.jpg')

    image_data = np.array(new_image) / 255.
    image_data = image_data.reshape(1, cfg.width, cfg.height, 3)

    # ===== 推理 =====
    pred_boxes, scores, classes = get_yolo_boxes(
        args.model,
        anchors,
        image_data,
        (image_w, image_h),
        0.25,   # conf threshold
        0.45,   # nms threshold
        3
    )

    im = origin_image.copy()
    draw = ImageDraw.Draw(im)

    # ===== 字体设置：改小 =====
    try:
        font = ImageFont.truetype("arial.ttf", 20)
    except:
        font = ImageFont.load_default()

    # 三个类别固定颜色
    class_colors = {
        0: (255, 0, 0),   # sandbag - 红色
        1: (0, 255, 0),   # tennis  - 绿色
        2: (0, 0, 255)    # teddy   - 蓝色
    }

    # 已经使用过的标签区域，用来做避让
    used_label_boxes = []

    for i in range(len(pred_boxes)):
        box = pred_boxes[i]
        score = scores[i]
        cls_id = int(classes[i])

        # 防止类别越界
        if cls_id < 0 or cls_id >= len(labels):
            cls_name = "unknown"
            color = (255, 255, 0)
        else:
            cls_name = labels[cls_id]
            color = class_colors.get(cls_id, (255, 255, 0))

        x1, y1, x2, y2 = map(int, box)

        # 防止框坐标越界
        x1 = max(0, min(x1, image_w - 1))
        y1 = max(0, min(y1, image_h - 1))
        x2 = max(0, min(x2, image_w - 1))
        y2 = max(0, min(y2, image_h - 1))

        # 画检测框
        draw.rectangle([x1, y1, x2, y2], outline=color, width=1)

        # 文字内容：缩写 + 分数
        text = f"{short_name.get(cls_name, cls_name)} {score:.2f}"

        # 计算文字大小
        try:
            bbox = draw.textbbox((0, 0), text, font=font)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
        except:
            text_w, text_h = draw.textsize(text, font=font)

        pad = 2
        label_w = text_w + pad * 2
        label_h = text_h + pad * 2

        # 默认放框上方
        text_x = x1
        text_y = y1 - label_h - 2

        # 如果上方越界，就放框下方
        if text_y < 0:
            text_y = y2 + 2

        # 限制不要超出右边界
        if text_x + label_w > image_w:
            text_x = max(0, image_w - label_w)

        candidate = [text_x, text_y, text_x + label_w, text_y + label_h]

        # ===== 标签避让：若和已有标签重叠，就往下挪 =====
        for _ in range(20):
            hit = False
            for used in used_label_boxes:
                if is_overlap(candidate, used):
                    text_y = used[3] + 2
                    # 防止越界到底部
                    if text_y + label_h > image_h:
                        text_y = max(0, y1 - label_h - 2)
                    candidate = [text_x, text_y, text_x + label_w, text_y + label_h]
                    hit = True
                    break
            if not hit:
                break

        # 如果最终还是越界，则压回图像内
        if candidate[3] > image_h:
            text_y = max(0, image_h - label_h)
            candidate = [text_x, text_y, text_x + label_w, text_y + label_h]

        # 画标签背景框
        draw.rectangle(candidate, fill=color)

        # 画标签文字
        draw.text((text_x + pad, text_y + pad), text, fill=(255, 255, 255), font=font)

        # 记录当前标签区域
        used_label_boxes.append(candidate)

    # 保存结果
    im.save('tflite_detected_img.jpg')
    im.show()
    print('output tflite_detected_img.jpg')