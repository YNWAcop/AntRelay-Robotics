import tensorflow as tf
from tensorflow.keras import backend as K
import numpy as np
import os

from utils import get_random_data, yolo_cfg
from calc_mAP import get_map


def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def compute_overlap(a, b):
    """
    计算两组框之间的 IoU
    a: [N, 4]
    b: [K, 4]
    """
    area = np.expand_dims((b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1]), axis=0)

    iw = np.minimum(np.expand_dims(a[:, 2], axis=1), b[:, 2]) - np.maximum(
        np.expand_dims(a[:, 0], axis=1), b[:, 0]
    )
    ih = np.minimum(np.expand_dims(a[:, 3], axis=1), b[:, 3]) - np.maximum(
        np.expand_dims(a[:, 1], axis=1), b[:, 1]
    )

    iw = np.maximum(iw, 0)
    ih = np.maximum(ih, 0)

    ua = np.expand_dims((a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1]), axis=1) + area - iw * ih
    ua = np.maximum(ua, np.finfo(float).eps)

    intersection = iw * ih
    return intersection / ua


def compute_ap(recall, precision):
    """
    计算 AP
    """
    mrec = np.concatenate(([0.0], recall, [1.0]))
    mpre = np.concatenate(([0.0], precision, [0.0]))

    for i in range(mpre.size - 1, 0, -1):
        mpre[i - 1] = np.maximum(mpre[i - 1], mpre[i])

    i = np.where(mrec[1:] != mrec[:-1])[0]
    ap = np.sum((mrec[i + 1] - mrec[i]) * mpre[i + 1])
    return ap


def decode_output(netout, input_shape, image_shape, anchors, conf_thres):
    """
    将单个输出头的原始输出解码成候选框
    返回每个框格式：
        [x1, y1, x2, y2, objectness, cls0, cls1, cls2, ...]
    """
    grid_h, grid_w = netout.shape[:2]
    nb_box = 3
    netout = netout.reshape((grid_h, grid_w, nb_box, -1))
    nb_class = netout.shape[-1] - 5

    net_w, net_h = input_shape
    image_w, image_h = image_shape
    boxes = []

    # 激活
    netout[..., :2] = _sigmoid(netout[..., :2])   # x, y
    netout[..., 4] = _sigmoid(netout[..., 4])     # objectness
    netout[..., 5:] = _sigmoid(netout[..., 5:])   # class probabilities

    # 还原 letterbox 过程
    if (float(net_w) / image_w) < (float(net_h) / image_h):
        new_w = net_w
        new_h = (image_h * net_w) / image_w
    else:
        new_h = net_h
        new_w = (image_w * net_h) / image_h

    x_offset = (net_w - new_w) / 2.0 / net_w
    x_scale = float(net_w) / new_w
    y_offset = (net_h - new_h) / 2.0 / net_h
    y_scale = float(net_h) / new_h

    for i in range(grid_h * grid_w):
        row = i // grid_w
        col = i % grid_w

        for b in range(nb_box):
            objectness = float(netout[row, col, b, 4])
            if objectness <= conf_thres:
                continue

            x, y, w, h = netout[row, col, b, :4]
            class_probs = netout[row, col, b, 5:]

            # 网格坐标还原
            x = (col + x) / grid_w
            y = (row + y) / grid_h
            w = anchors[2 * b + 0] * np.exp(w) / net_w
            h = anchors[2 * b + 1] * np.exp(h) / net_h

            # 映射回原图
            x = (x - x_offset) * x_scale
            y = (y - y_offset) * y_scale
            w *= x_scale
            h *= y_scale

            x1 = (x - w / 2.0) * image_w
            y1 = (y - h / 2.0) * image_h
            x2 = (x + w / 2.0) * image_w
            y2 = (y + h / 2.0) * image_h

            # 裁剪到图像范围
            x1 = max(0.0, min(float(x1), float(image_w - 1)))
            y1 = max(0.0, min(float(y1), float(image_h - 1)))
            x2 = max(0.0, min(float(x2), float(image_w - 1)))
            y2 = max(0.0, min(float(y2), float(image_h - 1)))

            if x2 <= x1 or y2 <= y1:
                continue

            box = [x1, y1, x2, y2, objectness]
            box.extend(class_probs.tolist())
            boxes.append(box)

    return boxes


def do_nmx_tf(boxes, iou_thres, num_classes, max_boxes=100, score_thres=0.001):
    """
    多类别 NMS
    输入 boxes 格式：
        [N, 5 + num_classes]
        前4列是框，5列是objectness，后面是各类别概率
    输出：
        final_boxes, final_scores, final_classes
    """
    if boxes is None or len(boxes) == 0:
        return np.array([]), np.array([]), np.array([])

    boxes = np.asarray(boxes, dtype=np.float32)
    box_xyxy = boxes[:, 0:4]
    objectness = boxes[:, 4]
    class_probs = boxes[:, 5:]

    all_boxes = []
    all_scores = []
    all_classes = []

    for c in range(num_classes):
        class_scores = objectness * class_probs[:, c]
        valid_mask = class_scores > score_thres

        if not np.any(valid_mask):
            continue

        class_boxes = box_xyxy[valid_mask]
        class_scores_valid = class_scores[valid_mask]

        selected_indices = tf.image.non_max_suppression(
            boxes=tf.convert_to_tensor(class_boxes, dtype=tf.float32),
            scores=tf.convert_to_tensor(class_scores_valid, dtype=tf.float32),
            max_output_size=max_boxes,
            iou_threshold=iou_thres,
            score_threshold=score_thres
        ).numpy()

        if len(selected_indices) == 0:
            continue

        selected_boxes = class_boxes[selected_indices]
        selected_scores = class_scores_valid[selected_indices]
        selected_classes = np.full((len(selected_indices),), c, dtype=np.int32)

        all_boxes.append(selected_boxes)
        all_scores.append(selected_scores)
        all_classes.append(selected_classes)

    if len(all_boxes) == 0:
        return np.array([]), np.array([]), np.array([])

    final_boxes = np.concatenate(all_boxes, axis=0)
    final_scores = np.concatenate(all_scores, axis=0)
    final_classes = np.concatenate(all_classes, axis=0)

    # 按分数从高到低排序
    order = np.argsort(-final_scores)
    final_boxes = final_boxes[order]
    final_scores = final_scores[order]
    final_classes = final_classes[order]

    return final_boxes, final_scores, final_classes


def get_yolo_boxes(model, anchors, img_data, img_shape, conf_thres, iou_thres, num_classes):
    """
    TFLite 推理 + 解码 + 多类别 NMS
    """
    interpreter = tf.lite.Interpreter(model_path=str(model))
    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()[0]
    output_details = interpreter.get_output_details()
    input_type = input_details["dtype"]
    input_shape = input_details["shape"]

    if input_type == np.uint8:
        test_data = (img_data * 255).astype(np.uint8)
    elif input_type == np.int8:
        # 保留你原工程的输入风格
        test_data = (img_data * 255 - 128).astype(np.int8)
    elif input_type == np.float32:
        test_data = img_data.astype(np.float32)
    else:
        raise TypeError(f"Unsupported input dtype: {input_type}")

    test_data = test_data.reshape(input_shape)
    interpreter.set_tensor(input_details["index"], test_data)
    interpreter.invoke()

    pred_boxes = []
    net_shape = input_shape[1:3]

    for i in range(len(output_details)):
        output = interpreter.get_tensor(output_details[i]["index"])[0]

        # 如果输出是 int8，则反量化
        if output_details[i]["dtype"] == np.int8:
            zero_point = output_details[i]["quantization_parameters"]["zero_points"]
            scale = output_details[i]["quantization_parameters"]["scales"]
            output = ((output - zero_point) * scale).astype(np.float32)

        # anchors[i] 对应当前输出头的一组 anchor
        box = decode_output(output, net_shape, img_shape, anchors[i], conf_thres)
        pred_boxes += box

    if len(pred_boxes) == 0:
        return np.array([]), np.array([]), np.array([])

    pred_boxes, scores, classes = do_nmx_tf(
        np.array(pred_boxes),
        iou_thres=iou_thres,
        num_classes=num_classes,
        max_boxes=100,
        score_thres=conf_thres
    )

    return np.array(pred_boxes), np.array(scores), np.array(classes)


def del_file(filepath):
    if not os.path.exists(filepath):
        return
    for f in os.listdir(filepath):
        file_path = os.path.join(filepath, f)
        if os.path.isfile(file_path):
            os.remove(file_path)


def evaluate(model, input_shape, annotation_lines, anchors, num_classes, iou_threshold, class_names, map_out_path):
    """
    批量生成：
        ground-truth/*.txt
        detection-results/*.txt
    """
    n = len(annotation_lines)

    if not os.path.exists(map_out_path):
        os.mkdir(map_out_path)

    gt_dir = os.path.join(map_out_path, "ground-truth")
    dr_dir = os.path.join(map_out_path, "detection-results")

    if not os.path.exists(gt_dir):
        os.mkdir(gt_dir)
    if not os.path.exists(dr_dir):
        os.mkdir(dr_dir)

    del_file(gt_dir)
    del_file(dr_dir)

    for idx in range(n):
        image, box = get_random_data(annotation_lines[idx], input_shape, random=False)
        true_box = [b for b in box if b[2] > b[0] and b[3] > b[1]]

        image_file = os.path.basename(annotation_lines[idx].split('$')[0])
        image_id = image_file[:image_file.rfind('.')] + '.txt'

        # 写 ground-truth
        with open(os.path.join(gt_dir, image_id), 'w', encoding='utf-8') as f:
            for b in true_box:
                class_id = int(b[4])
                if 0 <= class_id < len(class_names):
                    f.write(
                        f"{class_names[class_id]} {float(b[0])} {float(b[1])} {float(b[2])} {float(b[3])}\n"
                    )

        # 推理
        pred_boxes, pred_scores, pred_classes = get_yolo_boxes(
            model=model,
            anchors=anchors,
            img_data=image,
            img_shape=input_shape,
            conf_thres=0.3,
            iou_thres=iou_threshold,
            num_classes=num_classes
        )

        # 写 detection-results
        with open(os.path.join(dr_dir, image_id), 'w', encoding='utf-8') as f:
            if len(pred_boxes) > 0:
                for j in range(len(pred_boxes)):
                    class_id = int(pred_classes[j])
                    if 0 <= class_id < len(class_names):
                        f.write(
                            f"{class_names[class_id]} "
                            f"{float(pred_scores[j])} "
                            f"{float(pred_boxes[j][0])} {float(pred_boxes[j][1])} "
                            f"{float(pred_boxes[j][2])} {float(pred_boxes[j][3])}\n"
                        )
            # 没检测到目标时，保持空文件即可


def get_anchors(anchors_path):
    """
    从 anchor 文件读取，并按每个输出头一组的格式组织
    单头时通常是 shape=(1, 6)
    """
    with open(anchors_path) as f:
        anchors = f.readline()
    anchors = [float(x) for x in anchors.split(',')]
    return np.array(anchors).reshape(-1, 6)


if __name__ == '__main__':
    cfg = yolo_cfg()

    # 你要评估的 tflite 模型
    tflites = ['yolo3_iou_smartcar_final.tflite']

    # 读取 anchors
    anchors = [get_anchors(cfg.cluster_anchor)]

    print('evaluate begin')

    with open(cfg.eva_data, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    if not os.path.exists('./map_out'):
        os.mkdir('./map_out')

    for i in range(len(tflites)):
        model = tflites[i]

        interpreter = tf.lite.Interpreter(model_path=str(model))
        interpreter.allocate_tensors()
        input_details = interpreter.get_input_details()[0]
        input_shape = input_details['shape'][1:3]

        num_classes = cfg.num_classes
        anchor = anchors[i]
        map_out_path = './map_out/' + model[:model.rfind('.')] + '_out_map'

        evaluate(
            model=model,
            input_shape=input_shape,
            annotation_lines=lines,
            anchors=anchor,
            num_classes=num_classes,
            iou_threshold=0.45,
            class_names=cfg.class_names,
            map_out_path=map_out_path
        )

        m_ap = get_map(
            MINOVERLAP=0.5,
            draw_plot=True,
            score_threhold=0.3,
            path=map_out_path
        )
        print(f"{model} mAP: {m_ap:.6f}")

    print('done')

