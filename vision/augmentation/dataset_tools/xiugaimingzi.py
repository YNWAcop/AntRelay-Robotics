from pathlib import Path
import shutil
import re


# =========================
# 修改成你的 XML 文件夹
# =========================
XML_DIR = r"E:\object_file\yolo3_smartcar\Smartcar\Annotations"

# 是否备份原始 XML
MAKE_BACKUP = True

# 是否只预览，不真正修改
DRY_RUN = False


def is_utf8(data: bytes):
    """
    判断文件是否可以用 UTF-8 正常解码
    """
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError:
        return False


def decode_non_utf8(data: bytes):
    """
    尝试用常见中文编码读取
    """
    encodings = ["gbk", "gb2312", "ansi", "latin1"]

    for enc in encodings:
        try:
            text = data.decode(enc)
            return text, enc
        except UnicodeDecodeError:
            continue

    raise UnicodeDecodeError(
        "unknown",
        data,
        0,
        1,
        "无法识别 XML 编码"
    )


def fix_xml_declaration(text: str):
    """
    把 XML 头部 encoding 改成 UTF-8
    例如：
    <?xml version="1.0" encoding="GBK"?>
    改成：
    <?xml version="1.0" encoding="UTF-8"?>
    """
    pattern = r'(<\?xml[^>]*encoding=["\'])([^"\']+)(["\'])'

    if re.search(pattern, text, flags=re.IGNORECASE):
        text = re.sub(
            pattern,
            r'\1UTF-8\3',
            text,
            count=1,
            flags=re.IGNORECASE
        )

    return text


def main():
    xml_dir = Path(XML_DIR)

    if not xml_dir.exists():
        raise FileNotFoundError(f"XML 文件夹不存在：{xml_dir}")

    xml_files = list(xml_dir.glob("*.xml"))

    print(f"找到 XML 文件数量：{len(xml_files)}")

    if MAKE_BACKUP and not DRY_RUN:
        backup_dir = xml_dir.parent / "Annotations_encoding_backup"
        backup_dir.mkdir(exist_ok=True)

        for xml_file in xml_files:
            shutil.copy2(xml_file, backup_dir / xml_file.name)

        print(f"已备份到：{backup_dir}")

    utf8_count = 0
    converted_count = 0
    failed_count = 0

    for xml_file in xml_files:
        data = xml_file.read_bytes()

        # 已经是 UTF-8，直接跳过，不修改
        if is_utf8(data):
            utf8_count += 1
            print(f"跳过，已经是 UTF-8：{xml_file.name}")
            continue

        try:
            text, old_encoding = decode_non_utf8(data)
            text = fix_xml_declaration(text)

            print(f"转换：{xml_file.name}，{old_encoding} -> UTF-8")

            if not DRY_RUN:
                xml_file.write_text(text, encoding="utf-8")

            converted_count += 1

        except Exception as e:
            failed_count += 1
            print(f"失败：{xml_file.name}")
            print(e)

    print("\n处理完成")
    print(f"已经是 UTF-8，未修改：{utf8_count}")
    print(f"成功转换为 UTF-8：{converted_count}")
    print(f"转换失败：{failed_count}")


if __name__ == "__main__":
    main()