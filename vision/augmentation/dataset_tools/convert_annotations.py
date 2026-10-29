import os
import xml.etree.ElementTree as ET

# 1. 定义类别的映射关系（旧类别: 新类别）
CLASS_MAPPING = {
    "sandbag.red": "sandbag",
    "sandbag.blue": "sandbag",
    "teddy.white": "teddy",
    "teddy.brown": "teddy"
    # "tennis" 保持不变，不需要写在映射表里
}

# 2. 填写你的 Annotations 文件夹绝对路径
# 根据你之前的截图，路径大概如下（请根据实际情况微调）：
ANNOTATIONS_DIR = r"E:\object_test\new_image_pu_3classes\labels"


def batch_convert_xml(xml_dir):
    if not os.path.exists(xml_dir):
        print(f"错误：找不到路径 {xml_dir}，请检查路径是否正确！")
        return

    file_list = os.listdir(xml_dir)
    xml_files = [f for f in file_list if f.endswith('.xml')]

    print(f"开始处理，检测到共 {len(xml_files)} 个 XML 文件...")

    modify_count = 0
    object_count = 0

    for filename in xml_files:
        xml_path = os.path.join(xml_dir, filename)

        # 解析 XML 文件
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception as e:
            print(f"解析文件失败: {filename}, 错误: {e}")
            continue

        file_modified = False

        # 遍历 XML 中所有的 object 节点
        for obj in root.findall('object'):
            name_node = obj.find('name')
            if name_node is not None:
                current_name = name_node.text.strip()

                # 如果当前物体的类别在映射表里，就进行替换
                if current_name in CLASS_MAPPING:
                    new_name = CLASS_MAPPING[current_name]
                    name_node.text = new_name
                    file_modified = True
                    object_count += 1

        # 如果该 XML 文件中有标签被修改了，则保存覆盖原文件
        if file_modified:
            # short_empty_elements=False 可以保持原有的 XML 闭合标签格式
            tree.write(xml_path, encoding='utf-8', xml_declaration=False)
            modify_count += 1

    print("\n" + "=" * 30)
    print(f"处理完成！")
    print(f"共扫描了 {len(xml_files)} 个 XML 文件")
    print(f"实际修改了 {modify_count} 个包含目标类别的 XML 文件")
    print(f"共计更新了 {object_count} 个目标的类别名称")
    print("=" * 30)


if __name__ == "__main__":
    batch_convert_xml(ANNOTATIONS_DIR)