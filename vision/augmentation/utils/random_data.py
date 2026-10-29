import cv2
import numpy as np
from PIL import Image, ImageDraw


def rand(a=0, b=1):
    return np.random.rand()*(b-a) + a


# ================================
# 针对“实验室暖黄光 -> 比赛场地白光/冷白光”的灯光增强
# 注意：输入/输出都是 RGB 格式的 uint8 图像，bbox 不需要改变
# ================================
def _clip_uint8(img):
    return np.clip(img, 0, 255).astype(np.uint8)


def random_camera_lighting_aug_rgb(image_data, p=0.95):
    """
    针对“暖黄光训练集 -> 冷白光/白光比赛场地”的增强。

    输入 image_data 是 RGB 格式：
        image_data[:, :, 0] = R
        image_data[:, :, 1] = G
        image_data[:, :, 2] = B

    目标：
        1. 降低暖黄感：降低 R，适当降低/保持 G，提高 B
        2. 模拟白光、冷白光、LED灯、偏绿荧光灯
        3. 同时加入曝光、对比度、gamma、噪声、模糊
    """

    if rand() > p:
        return image_data

    img = image_data.astype(np.float32)

    # =========================================================
    # 1. 色温 / 白平衡增强模式
    # =========================================================
    # 因为你的原始数据已经是暖黄光，所以这里要多生成冷白光和中性白光
    mode = np.random.choice(
        [
            "cool_white_strong",   # 强冷白光，重点增强
            "cool_white_soft",     # 轻微冷白光
            "neutral_white",       # 中性白光
            "fluorescent_green",   # 偏绿荧光灯
            "warm_keep"            # 少量保留原来的暖黄光
        ],
        p=[
            0.80,   # 强冷白光
            0.05,   # 轻微冷白光
            0.05,   # 中性白光
            0.05,   # 偏绿白光
            0.05    # 原暖光保留
        ]
    )

    # 注意：这里是 RGB 顺序，不是 BGR
    if mode == "cool_white_strong":
        gains = np.array([
            rand(0.78, 0.98),  # R 不要压太低
            rand(0.92, 1.08),  # G 基本保持
            rand(1.08, 1.30)  # B 适度增强，不要太蓝
        ], dtype=np.float32)

    elif mode == "cool_white_soft":
        # 轻微冷白光：
        # 比较接近真实比赛场地，不会过度发蓝
        gains = np.array([
            rand(0.75, 0.95),   # R 略降
            rand(0.92, 1.08),   # G 小幅浮动
            rand(1.08, 1.35)    # B 增强
        ], dtype=np.float32)

    elif mode == "neutral_white":
        # 中性白光：
        # 从黄光拉回正常白光
        gains = np.array([
            rand(0.82, 1.00),   # R 略降
            rand(0.95, 1.10),   # G 基本保持
            rand(1.05, 1.25)    # B 略升
        ], dtype=np.float32)

    elif mode == "fluorescent_green":
        # 荧光灯/场地灯可能偏绿或偏青
        gains = np.array([
            rand(0.70, 0.92),   # R 降低
            rand(1.05, 1.25),   # G 增强
            rand(1.05, 1.35)    # B 略增强
        ], dtype=np.float32)

    else:
        # 少量保留原始暖黄光，防止模型忘掉原始数据分布
        gains = np.array([
            rand(1.00, 1.15),   # R 保持或略升
            rand(0.95, 1.10),   # G 保持
            rand(0.80, 1.00)    # B 略低
        ], dtype=np.float32)

    img = img * gains.reshape(1, 1, 3)

    # =========================================================
    # 2. 曝光增强
    # =========================================================
    # 比赛场地可能有灯管直射，也可能有阴影
    exposure = rand(0.72, 1.32)
    img = img * exposure

    # =========================================================
    # 3. 对比度增强
    # =========================================================
    contrast = rand(0.78, 1.28)
    img = (img - 127.5) * contrast + 127.5

    # =========================================================
    # 4. Gamma 增强
    # =========================================================
    # gamma < 1 变亮，gamma > 1 变暗
    gamma = rand(0.75, 1.40)
    img = 255.0 * np.power(np.clip(img, 0, 255) / 255.0, gamma)

    # =========================================================
    # 5. 局部阴影 / 不均匀光照
    # =========================================================
    if rand() < 0.35:
        h, w = img.shape[:2]

        # 横向/纵向渐变光照
        x1 = rand(0.70, 1.05)
        x2 = rand(0.70, 1.05)
        y1 = rand(0.75, 1.05)
        y2 = rand(0.75, 1.05)

        x_mask = np.linspace(x1, x2, w)
        y_mask = np.linspace(y1, y2, h)
        mask = np.outer(y_mask, x_mask).astype(np.float32)

        img = img * mask[:, :, None]

    # =========================================================
    # 6. 高光区域，模拟灯管反光/白桌面反光
    # =========================================================
    if rand() < 0.20:
        h, w = img.shape[:2]
        cx = np.random.randint(0, w)
        cy = np.random.randint(0, h)
        radius = np.random.randint(max(10, min(h, w) // 10), max(20, min(h, w) // 3))

        yy, xx = np.ogrid[:h, :w]
        dist = (xx - cx) ** 2 + (yy - cy) ** 2
        highlight = np.exp(-dist / (2 * radius * radius)).astype(np.float32)

        strength = rand(10, 35)
        img = img + highlight[:, :, None] * strength

    # =========================================================
    # 7. 轻微噪声
    # =========================================================
    if rand() < 0.45:
        sigma = rand(2.0, 9.0)
        noise = np.random.normal(0, sigma, img.shape).astype(np.float32)
        img = img + noise

    img = _clip_uint8(img)

    # =========================================================
    # 8. 轻微模糊
    # =========================================================
    if rand() < 0.15:
        img = cv2.GaussianBlur(img, (3, 3), 0)

    return img


def get_random_data(annotation_line, input_shape, jitter=.3, hue=.1, sat=0.7, val=0.4, random=True):
    line    = annotation_line.split()
    #------------------------------#
    #   读取图像并转换成RGB图像
    #------------------------------#
    image   = Image.open(line[0])
    image   = image.convert('RGB')

    #------------------------------#
    #   获得图像的高宽与目标高宽
    #------------------------------#
    iw, ih  = image.size
    h, w    = input_shape
    #------------------------------#
    #   获得预测框
    #------------------------------#
    box     = np.array([np.array(list(map(int,box.split(',')))) for box in line[1:]])

    if not random:
        scale = min(w/iw, h/ih)
        nw = int(iw*scale)
        nh = int(ih*scale)
        dx = (w-nw)//2
        dy = (h-nh)//2

        #---------------------------------#
        #   将图像多余的部分加上灰条
        #---------------------------------#
        image       = image.resize((nw,nh), Image.BICUBIC)
        new_image   = Image.new('RGB', (w,h), (128,128,128))
        new_image.paste(image, (dx, dy))
        image_data  = np.array(new_image, np.float32)

        #---------------------------------#
        #   对真实框进行调整
        #---------------------------------#
        if len(box)>0:
            np.random.shuffle(box)
            box[:, [0,2]] = box[:, [0,2]]*nw/iw + dx
            box[:, [1,3]] = box[:, [1,3]]*nh/ih + dy
            box[:, 0:2][box[:, 0:2]<0] = 0
            box[:, 2][box[:, 2]>w] = w
            box[:, 3][box[:, 3]>h] = h
            box_w = box[:, 2] - box[:, 0]
            box_h = box[:, 3] - box[:, 1]
            box = box[np.logical_and(box_w>1, box_h>1)] # discard invalid box

        return image_data, box
            
    #------------------------------------------#
    #   对图像进行缩放并且进行长和宽的扭曲
    #------------------------------------------#
    new_ar = iw/ih * rand(1-jitter,1+jitter) / rand(1-jitter,1+jitter)
    scale = rand(.25, 2)
    if new_ar < 1:
        nh = int(scale*h)
        nw = int(nh*new_ar)
    else:
        nw = int(scale*w)
        nh = int(nw/new_ar)
    image = image.resize((nw,nh), Image.BICUBIC)

    #------------------------------------------#
    #   将图像多余的部分加上灰条
    #------------------------------------------#
    dx = int(rand(0, w-nw))
    dy = int(rand(0, h-nh))
    new_image = Image.new('RGB', (w,h), (128,128,128))
    new_image.paste(image, (dx, dy))
    image = new_image

    #------------------------------------------#
    #   翻转图像
    #------------------------------------------#
    flip = rand()<.5
    if flip: image = image.transpose(Image.FLIP_LEFT_RIGHT)

    image_data      = np.array(image, np.uint8)
    #---------------------------------#
    #   对图像进行色域变换
    #   计算色域变换的参数
    #---------------------------------#
    r               = np.random.uniform(-1, 1, 3) * [hue, sat, val] + 1
    #---------------------------------#
    #   将图像转到HSV上
    #---------------------------------#
    hue, sat, val   = cv2.split(cv2.cvtColor(image_data, cv2.COLOR_RGB2HSV))
    dtype           = image_data.dtype
    #---------------------------------#
    #   应用变换
    #---------------------------------#
    x       = np.arange(0, 256, dtype=r.dtype)
    lut_hue = ((x * r[0]) % 180).astype(dtype)
    lut_sat = np.clip(x * r[1], 0, 255).astype(dtype)
    lut_val = np.clip(x * r[2], 0, 255).astype(dtype)

    image_data = cv2.merge((cv2.LUT(hue, lut_hue), cv2.LUT(sat, lut_sat), cv2.LUT(val, lut_val)))
    image_data = cv2.cvtColor(image_data, cv2.COLOR_HSV2RGB)

    #---------------------------------#
    #   新增：灯光/白平衡/曝光/噪声增强，bbox不需要改变
    #---------------------------------#
    image_data = random_camera_lighting_aug_rgb(image_data, p=0.90)

    #---------------------------------#
    #   对真实框进行调整
    #---------------------------------#
    if len(box)>0:
        np.random.shuffle(box)
        box[:, [0,2]] = box[:, [0,2]]*nw/iw + dx
        box[:, [1,3]] = box[:, [1,3]]*nh/ih + dy
        if flip: box[:, [0,2]] = w - box[:, [2,0]]
        box[:, 0:2][box[:, 0:2]<0] = 0
        box[:, 2][box[:, 2]>w] = w
        box[:, 3][box[:, 3]>h] = h
        box_w = box[:, 2] - box[:, 0]
        box_h = box[:, 3] - box[:, 1]
        box = box[np.logical_and(box_w>1, box_h>1)] 
    
    return image_data, box

def merge_bboxes(bboxes, cutx, cuty):
    merge_bbox = []
    for i in range(len(bboxes)):
        for box in bboxes[i]:
            tmp_box = []
            x1, y1, x2, y2 = box[0], box[1], box[2], box[3]

            if i == 0:
                if y1 > cuty or x1 > cutx:
                    continue
                if y2 >= cuty and y1 <= cuty:
                    y2 = cuty
                if x2 >= cutx and x1 <= cutx:
                    x2 = cutx

            if i == 1:
                if y2 < cuty or x1 > cutx:
                    continue
                if y2 >= cuty and y1 <= cuty:
                    y1 = cuty
                if x2 >= cutx and x1 <= cutx:
                    x2 = cutx

            if i == 2:
                if y2 < cuty or x2 < cutx:
                    continue
                if y2 >= cuty and y1 <= cuty:
                    y1 = cuty
                if x2 >= cutx and x1 <= cutx:
                    x1 = cutx

            if i == 3:
                if y1 > cuty or x2 < cutx:
                    continue
                if y2 >= cuty and y1 <= cuty:
                    y2 = cuty
                if x2 >= cutx and x1 <= cutx:
                    x1 = cutx
            tmp_box.append(x1)
            tmp_box.append(y1)
            tmp_box.append(x2)
            tmp_box.append(y2)
            tmp_box.append(box[-1])
            merge_bbox.append(tmp_box)
    return merge_bbox

def get_random_data_with_Mosaic(annotation_line, input_shape, jitter=0.3, hue=.1, sat=0.7, val=0.4):
    h, w = input_shape
    min_offset_x = rand(0.3, 0.7)
    min_offset_y = rand(0.3, 0.7)

    image_datas = [] 
    box_datas   = []
    index       = 0
    for line in annotation_line:
        #---------------------------------#
        #   每一行进行分割
        #---------------------------------#
        line_content = line.split()
        #---------------------------------#
        #   打开图片
        #---------------------------------#
        image = Image.open(line_content[0])
        image = image.convert('RGB')
        
        #---------------------------------#
        #   图片的大小
        #---------------------------------#
        iw, ih = image.size
        #---------------------------------#
        #   保存框的位置
        #---------------------------------#
        box = np.array([np.array(list(map(int,box.split(',')))) for box in line_content[1:]])
        
        #---------------------------------#
        #   是否翻转图片
        #---------------------------------#
        flip = rand()<.5
        if flip and len(box)>0:
            image = image.transpose(Image.FLIP_LEFT_RIGHT)
            box[:, [0,2]] = iw - box[:, [2,0]]

        #------------------------------------------#
        #   对图像进行缩放并且进行长和宽的扭曲
        #------------------------------------------#
        new_ar = iw/ih * rand(1-jitter,1+jitter) / rand(1-jitter,1+jitter)
        scale = rand(.4, 1)
        if new_ar < 1:
            nh = int(scale*h)
            nw = int(nh*new_ar)
        else:
            nw = int(scale*w)
            nh = int(nw/new_ar)
        image = image.resize((nw, nh), Image.BICUBIC)

        #-----------------------------------------------#
        #   将图片进行放置，分别对应四张分割图片的位置
        #-----------------------------------------------#
        if index == 0:
            dx = int(w*min_offset_x) - nw
            dy = int(h*min_offset_y) - nh
        elif index == 1:
            dx = int(w*min_offset_x) - nw
            dy = int(h*min_offset_y)
        elif index == 2:
            dx = int(w*min_offset_x)
            dy = int(h*min_offset_y)
        elif index == 3:
            dx = int(w*min_offset_x)
            dy = int(h*min_offset_y) - nh
        
        new_image = Image.new('RGB', (w,h), (128,128,128))
        new_image.paste(image, (dx, dy))
        image_data = np.array(new_image)

        index = index + 1
        box_data = []
        #---------------------------------#
        #   对box进行重新处理
        #---------------------------------#
        if len(box)>0:
            np.random.shuffle(box)
            box[:, [0,2]] = box[:, [0,2]]*nw/iw + dx
            box[:, [1,3]] = box[:, [1,3]]*nh/ih + dy
            box[:, 0:2][box[:, 0:2]<0] = 0
            box[:, 2][box[:, 2]>w] = w
            box[:, 3][box[:, 3]>h] = h
            box_w = box[:, 2] - box[:, 0]
            box_h = box[:, 3] - box[:, 1]
            box = box[np.logical_and(box_w>1, box_h>1)]
            box_data = np.zeros((len(box),5))
            box_data[:len(box)] = box
        
        image_datas.append(image_data)
        box_datas.append(box_data)

    #---------------------------------#
    #   将图片分割，放在一起
    #---------------------------------#
    cutx = int(w * min_offset_x)
    cuty = int(h * min_offset_y)

    new_image = np.zeros([h, w, 3])
    new_image[:cuty, :cutx, :] = image_datas[0][:cuty, :cutx, :]
    new_image[cuty:, :cutx, :] = image_datas[1][cuty:, :cutx, :]
    new_image[cuty:, cutx:, :] = image_datas[2][cuty:, cutx:, :]
    new_image[:cuty, cutx:, :] = image_datas[3][:cuty, cutx:, :]

    new_image       = np.array(new_image, np.uint8)
    #---------------------------------#
    #   对图像进行色域变换
    #   计算色域变换的参数
    #---------------------------------#
    r               = np.random.uniform(-1, 1, 3) * [hue, sat, val] + 1
    #---------------------------------#
    #   将图像转到HSV上
    #---------------------------------#
    hue, sat, val   = cv2.split(cv2.cvtColor(new_image, cv2.COLOR_RGB2HSV))
    dtype           = new_image.dtype
    #---------------------------------#
    #   应用变换
    #---------------------------------#
    x       = np.arange(0, 256, dtype=r.dtype)
    lut_hue = ((x * r[0]) % 180).astype(dtype)
    lut_sat = np.clip(x * r[1], 0, 255).astype(dtype)
    lut_val = np.clip(x * r[2], 0, 255).astype(dtype)

    new_image = cv2.merge((cv2.LUT(hue, lut_hue), cv2.LUT(sat, lut_sat), cv2.LUT(val, lut_val)))
    new_image = cv2.cvtColor(new_image, cv2.COLOR_HSV2RGB)

    #---------------------------------#
    #   新增：Mosaic之后也做灯光/白平衡/曝光/噪声增强
    #---------------------------------#
    new_image = random_camera_lighting_aug_rgb(new_image, p=0.90)

    #---------------------------------#
    #   对框进行进一步的处理
    #---------------------------------#
    new_boxes = merge_bboxes(box_datas, cutx, cuty)

    return new_image, new_boxes

def get_random_data_with_MixUp(image_1, box_1, image_2, box_2):
    new_image = np.array(image_1, np.float32) * 0.5 + np.array(image_2, np.float32) * 0.5
    if len(box_1) == 0:
        new_boxes = box_2
    elif len(box_2) == 0:
        new_boxes = box_1
    else:
        new_boxes = np.concatenate([box_1, box_2], axis=0)
    return new_image, new_boxes
