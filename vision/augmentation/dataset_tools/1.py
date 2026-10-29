from pathlib import Path
import shutil
import xml.etree.ElementTree as ET


# =========================
# 1. 配置路径
# =========================
ANNOTATIONS_DIR = Path(r"E:\dataset_aug\normal\Annotations")

# 是否在修改前备份原始 XML
# True：在 normal 目录下创建 Annotations_backup 文件夹
# False：不备份
ENABLE_BACKUP = True


# =========================
# 2. 类别名称映射
# =========================
CLASS_NAME_MAP = {
    "light_blue_sandbag": "sandbag.blue",
    "green_tennis_ball": "tennis",
    "brown_teddy_bear": "teddy.brown",
    "red_sandbag": "sandbag.red",
}


def backup_annotations(source_dir: Path) -> None:
    """备份整个 Annotations 文件夹。"""
    backup_dir = source_dir.parent / f"{source_dir.name}_backup"

    if backup_dir.exists():
        print(f"备份文件夹已存在，跳过备份：{backup_dir}")
        return

    shutil.copytree(source_dir, backup_dir)
    print(f"原始 XML 已备份到：{backup_dir}")


def replace_xml_labels(xml_path: Path) -> tuple[bool, dict[str, int]]:
    """
    修改单个 XML 文件中的类别名称。

    返回：
        changed：文件是否发生修改
        replace_count：每种类别的替换次数
    """
    replace_count = {old_name: 0 for old_name in CLASS_NAME_MAP}

    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except ET.ParseError as exc:
        print(f"[XML 格式错误] {xml_path.name}：{exc}")
        return False, replace_count
    except Exception as exc:
        print(f"[读取失败] {xml_path.name}：{exc}")
        return False, replace_count

    changed = False

    # 只查找 object 节点内部的 name 标签，避免误改其他内容
    for object_node in root.findall(".//object"):
        name_node = object_node.find("name")

        if name_node is None or name_node.text is None:
            continue

        old_name = name_node.text.strip()

        if old_name in CLASS_NAME_MAP:
            new_name = CLASS_NAME_MAP[old_name]
            name_node.text = new_name

            replace_count[old_name] += 1
            changed = True

    if changed:
        try:
            tree.write(
                xml_path,
                encoding="utf-8",
                xml_declaration=True
            )
        except Exception as exc:
            print(f"[保存失败] {xml_path.name}：{exc}")
            return False, replace_count

    return changed, replace_count


def main() -> None:
    if not ANNOTATIONS_DIR.exists():
        print(f"错误：找不到文件夹：{ANNOTATIONS_DIR}")
        return

    if not ANNOTATIONS_DIR.is_dir():
        print(f"错误：该路径不是文件夹：{ANNOTATIONS_DIR}")
        return

    xml_files = sorted(ANNOTATIONS_DIR.rglob("*.xml"))

    if not xml_files:
        print(f"错误：文件夹中没有找到 XML 文件：{ANNOTATIONS_DIR}")
        return

    print(f"找到 XML 文件数量：{len(xml_files)}")

    if ENABLE_BACKUP:
        backup_annotations(ANNOTATIONS_DIR)

    modified_file_count = 0
    total_replace_count = {
        old_name: 0 for old_name in CLASS_NAME_MAP
    }

    for index, xml_path in enumerate(xml_files, start=1):
        changed, file_replace_count = replace_xml_labels(xml_path)

        if changed:
            modified_file_count += 1
            print(f"[{index}/{len(xml_files)}] 已修改：{xml_path.name}")

        for old_name, count in file_replace_count.items():
            total_replace_count[old_name] += count

    print("\n========== 处理完成 ==========")
    print(f"XML 文件总数：{len(xml_files)}")
    print(f"实际修改文件数：{modified_file_count}")
    print(f"未修改文件数：{len(xml_files) - modified_file_count}")

    print("\n各类别替换数量：")
    for old_name, new_name in CLASS_NAME_MAP.items():
        count = total_replace_count[old_name]
        print(f"{old_name} -> {new_name}：{count} 个标签")


if __name__ == "__main__":
    main()