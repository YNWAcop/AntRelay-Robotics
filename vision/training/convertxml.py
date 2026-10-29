import os
import cv2
import xml.etree.ElementTree as ET
from xml.dom import minidom

# =========================
# 1. 路径配置
# =========================
label_dir = r"E:\shujuji\labels\train"      # 你的 YOLO txt 标签文件夹
image_dir = r"E:\shujuji\image"      # 对应图片文件夹
save_dir  = r"E:\shujuji\xmls\train"        # 转换后 xml 保存文件夹

# =========================
# 2. 类别名称配置
# 按照你的类别编号顺序填写！
# 例如：
# 0 -> sandbag
# 1 -> tennis
# 2 -> teddy
# =========================
classes = ["sandbag", "tennis", "teddy"]

# 创建输出目录
os.makedirs(save_dir, exist_ok=True)

# 支持的图片后缀
IMAGE_EXTENSIONS = [".jpg", ".jpeg", ".png", ".bmp", ".webp"]


def find_image_file(image_dir, base_name):
    """
    根据不带后缀的文件名，寻找对应图片文件
    例如 base_name='1 (2)'，就去找:
    1 (2).jpg / 1 (2).png / ...
    """
    for ext in IMAGE_EXTENSIONS:
        image_path = os.path.join(image_dir, base_name + ext)
        if os.path.exists(image_path):
            return image_path
    return None


def yolo_to_voc(img_w, img_h, x_center, y_center, box_w, box_h):
    """
    YOLO归一化坐标 -> VOC绝对像素坐标
    YOLO: x_center, y_center, box_w, box_h 都是相对值(0~1)
    VOC: xmin, ymin, xmax, ymax 是像素坐标
    """
    xmin = int((x_center - box_w / 2) * img_w)
    ymin = int((y_center - box_h / 2) * img_h)
    xmax = int((x_center + box_w / 2) * img_w)
    ymax = int((y_center + box_h / 2) * img_h)

    # 边界修正，防止越界
    xmin = max(0, xmin)
    ymin = max(0, ymin)
    xmax = min(img_w - 1, xmax)
    ymax = min(img_h - 1, ymax)

    return xmin, ymin, xmax, ymax


def create_xml(image_path, txt_path, xml_path, classes):
    # 读取图片
    img = cv2.imread(image_path)
    if img is None:
        print(f"[错误] 无法读取图片: {image_path}")
        return

    img_h, img_w, img_c = img.shape
    file_name = os.path.basename(image_path)
    folder_name = os.path.basename(os.path.dirname(image_path))

    # 创建 XML 根节点
    annotation = ET.Element("annotation")

    folder = ET.SubElement(annotation, "folder")
    folder.text = folder_name

    filename = ET.SubElement(annotation, "filename")
    filename.text = file_name

    path = ET.SubElement(annotation, "path")
    path.text = image_path

    source = ET.SubElement(annotation, "source")
    database = ET.SubElement(source, "database")
    database.text = "Unknown"

    size = ET.SubElement(annotation, "size")
    width = ET.SubElement(size, "width")
    width.text = str(img_w)

    height = ET.SubElement(size, "height")
    height.text = str(img_h)

    depth = ET.SubElement(size, "depth")
    depth.text = str(img_c)

    segmented = ET.SubElement(annotation, "segmented")
    segmented.text = "0"

    # 读取 txt 标注
    if not os.path.exists(txt_path):
        print(f"[警告] 找不到标签文件: {txt_path}")
    else:
        with open(txt_path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        for line_num, line in enumerate(lines, start=1):
            line = line.strip()
            if not line:
                continue

            parts = line.split()
            if len(parts) != 5:
                print(f"[警告] 文件 {txt_path} 第 {line_num} 行格式错误，已跳过: {line}")
                continue

            try:
                class_id = int(parts[0])
                x_center = float(parts[1])
                y_center = float(parts[2])
                box_w = float(parts[3])
                box_h = float(parts[4])
            except ValueError:
                print(f"[警告] 文件 {txt_path} 第 {line_num} 行无法解析，已跳过: {line}")
                continue

            if class_id < 0 or class_id >= len(classes):
                print(f"[警告] 文件 {txt_path} 第 {line_num} 行类别编号越界: {class_id}")
                continue

            xmin, ymin, xmax, ymax = yolo_to_voc(
                img_w, img_h, x_center, y_center, box_w, box_h
            )

            # 写入 object
            obj = ET.SubElement(annotation, "object")

            name = ET.SubElement(obj, "name")
            name.text = classes[class_id]

            pose = ET.SubElement(obj, "pose")
            pose.text = "Unspecified"

            truncated = ET.SubElement(obj, "truncated")
            truncated.text = "0"

            difficult = ET.SubElement(obj, "difficult")
            difficult.text = "0"

            bndbox = ET.SubElement(obj, "bndbox")

            xmin_tag = ET.SubElement(bndbox, "xmin")
            xmin_tag.text = str(xmin)

            ymin_tag = ET.SubElement(bndbox, "ymin")
            ymin_tag.text = str(ymin)

            xmax_tag = ET.SubElement(bndbox, "xmax")
            xmax_tag.text = str(xmax)

            ymax_tag = ET.SubElement(bndbox, "ymax")
            ymax_tag.text = str(ymax)

    # 美化 XML 输出
    rough_string = ET.tostring(annotation, encoding="utf-8")
    reparsed = minidom.parseString(rough_string)
    pretty_xml = reparsed.toprettyxml(indent="    ")

    with open(xml_path, "w", encoding="utf-8") as f:
        f.write(pretty_xml)

    print(f"[完成] {xml_path}")


def main():
    if not os.path.exists(label_dir):
        print(f"[错误] 标签目录不存在: {label_dir}")
        return

    if not os.path.exists(image_dir):
        print(f"[错误] 图片目录不存在: {image_dir}")
        return

    txt_files = [f for f in os.listdir(label_dir) if f.lower().endswith(".txt")]

    if not txt_files:
        print(f"[错误] 在 {label_dir} 中没有找到 txt 文件")
        return

    print(f"共找到 {len(txt_files)} 个 txt 文件，开始转换...\n")

    success_count = 0
    fail_count = 0

    for txt_file in txt_files:
        base_name = os.path.splitext(txt_file)[0]

        txt_path = os.path.join(label_dir, txt_file)
        image_path = find_image_file(image_dir, base_name)
        xml_path = os.path.join(save_dir, base_name + ".xml")

        if image_path is None:
            print(f"[失败] 找不到对应图片: {base_name}.*")
            fail_count += 1
            continue

        try:
            create_xml(image_path, txt_path, xml_path, classes)
            success_count += 1
        except Exception as e:
            print(f"[失败] 转换 {txt_file} 时出错: {e}")
            fail_count += 1

    print("\n==========================")
    print("转换完成")
    print(f"成功: {success_count}")
    print(f"失败: {fail_count}")
    print(f"XML输出目录: {save_dir}")
    print("==========================")


if __name__ == "__main__":
    main()