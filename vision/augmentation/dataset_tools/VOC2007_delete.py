import os

def clean_extra_images(images_dir, annotations_dir, img_ext='.jpg', xml_ext='.xml'):
    """
    比较图片和标签文件夹，删除没有对应标签的图片。
    """
    # 确保文件夹路径存在
    if not os.path.exists(images_dir) or not os.path.exists(annotations_dir):
        print("错误：找不到指定的文件夹，请检查路径是否正确。")
        return

    # 1. 获取所有的图片和标签文件名
    image_files = os.listdir(images_dir)
    annotation_files = os.listdir(annotations_dir)

    # 2. 提取文件的前缀名（不含后缀），存入集合 (Set) 中
    # 例如：'image08047.jpg' -> 'image08047'
    image_basenames = set([os.path.splitext(f)[0] for f in image_files if f.endswith(img_ext)])
    annotation_basenames = set([os.path.splitext(f)[0] for f in annotation_files if f.endswith(xml_ext)])

    # 3. 计算差集，找出多余的图片名称
    # image_basenames 中有，但 annotation_basenames 中没有的
    extra_images = image_basenames - annotation_basenames

    if not extra_images:
        print("检查完毕：没有发现多余的图片。")
        return

    print(f"发现 {len(extra_images)} 张多余的图片，开始清理...")

    # 4. 遍历多余的图片并删除
    deleted_count = 0
    for name in extra_images:
        # 拼接出完整的文件路径
        img_path = os.path.join(images_dir, name + img_ext)
        try:
            os.remove(img_path)
            print(f"已删除: {name}{img_ext}")
            deleted_count += 1
        except Exception as e:
            print(f"删除失败: {img_path}, 错误信息: {e}")

    print(f"\n清理完成！共成功删除了 {deleted_count} 张多余图片。")


if __name__ == '__main__':
    # 根据你的截图，填入实际的文件夹绝对路径
    # 路径前面的 'r' 表示原始字符串，防止转义字符（如 \n, \t）报错
    images_folder = r"E:\object_file\yolo3_smartcar\Smartcar1\JPEGImages"
    annotations_folder = r"E:\object_file\yolo3_smartcar\Smartcar1\Annotations"

    clean_extra_images(images_folder, annotations_folder)