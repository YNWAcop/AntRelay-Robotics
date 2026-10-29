"""
只改变光照条件的 VOC 数据集增强脚本。

功能：
1. 不缩放、不裁剪、不翻转、不旋转图像；
2. 不改变目标框坐标；
3. 只进行冷白光增强：白平衡、轻微降饱和、曝光、对比度、Gamma、
   平滑光照渐变和可选柔和高光；
4. 复制对应的 Pascal VOC XML，并更新 filename/path；
5. 支持 Windows 中文路径。

依赖：
    pip install numpy opencv-python
"""

from __future__ import annotations

import random
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np


# ============================================================
# 1. 路径与生成数量
# ============================================================
# 输入目录中应直接包含 JPEGImages 和 Annotations 两个文件夹。
INPUT_VOC_DIR = Path("../../data/augmentation/input")
OUTPUT_VOC_DIR = Path("../../data/augmentation/output")

# 每张原图生成多少张冷白光增强图。
NUM_AUG_PER_IMAGE =1

# 是否把原图和原 XML 也复制到输出目录。
COPY_ORIGINALS = False

# 固定随机种子，保证每次运行结果可复现；设为 None 则每次都不同。
RANDOM_SEED: int | None = 2026

# JPEG 保存质量，建议 92~100。
JPEG_QUALITY = 95

# 支持的图像扩展名。
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}


# ============================================================
# 2. 冷白光参数
# ============================================================
@dataclass(frozen=True)
class CoolWhiteLightingConfig:
    """所有范围均为 [最小值, 最大值]，每张图会在范围内随机采样。"""

    # RGB 白平衡增益：R 稍降、G 略升、B 明显升高，产生冷白偏蓝效果。
    red_gain: tuple[float, float] = (0.94, 1.00)
    green_gain: tuple[float, float] = (1.00, 1.06)
    blue_gain: tuple[float, float] = (1.05, 1.12)

    # 向灰度图混合的比例。数值越大，黄色越少、画面越“白”。
    desaturate: tuple[float, float] = (0.14, 0.23)

    # 整体曝光。大于 1 变亮。
    exposure: tuple[float, float] = (1.08, 1.16)

    # 对比度。1 为不变；低于 1 更柔和，高于 1 更硬朗。
    contrast: tuple[float, float] = (0.96, 1.08)

    # Gamma：小于 1 提亮中间调，大于 1 压暗中间调。
    gamma: tuple[float, float] = (0.84, 0.95)

    # 额外亮度偏移，单位相当于 8-bit 像素值。
    brightness_offset: tuple[float, float] = (4.0, 13.0)

    # 平滑不均匀照明出现概率及强度。
    gradient_probability: float = 0.60
    gradient_strength: tuple[float, float] = (0.03, 0.10)

    # 柔和局部高光出现概率及强度，模拟白灯反光。
    highlight_probability: float = 0.25
    highlight_strength: tuple[float, float] = (0.02, 0.08)
    highlight_radius_ratio: tuple[float, float] = (0.18, 0.45)


LIGHTING = CoolWhiteLightingConfig()


def _sample(rng: random.Random, value_range: tuple[float, float]) -> float:
    """从闭区间范围中采样浮点数。"""
    low, high = value_range
    if low > high:
        raise ValueError(f"参数范围错误：{value_range}")
    return rng.uniform(low, high)


def read_image_unicode(path: Path) -> np.ndarray:
    """使用 imdecode 读取图像，可兼容 Windows 中文路径；返回 BGR uint8。"""
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"无法读取图像：{path}")
    return image


def write_image_unicode(path: Path, image: np.ndarray, jpeg_quality: int = 95) -> None:
    """使用 imencode 保存图像，可兼容 Windows 中文路径。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix.lower()

    if suffix in {".jpg", ".jpeg"}:
        params = [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)]
        encode_suffix = ".jpg"
    elif suffix == ".png":
        params = [cv2.IMWRITE_PNG_COMPRESSION, 3]
        encode_suffix = ".png"
    elif suffix == ".bmp":
        params = []
        encode_suffix = ".bmp"
    else:
        raise ValueError(f"不支持的输出格式：{path.suffix}")

    success, encoded = cv2.imencode(encode_suffix, image, params)
    if not success:
        raise ValueError(f"图像编码失败：{path}")
    encoded.tofile(str(path))


def make_smooth_gradient(
    height: int,
    width: int,
    rng: random.Random,
    strength: float,
) -> np.ndarray:
    """生成 1-strength 到 1+strength 的平滑线性光照渐变。"""
    angle = rng.uniform(0.0, 2.0 * np.pi)
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)

    # 归一化到约 [-1, 1]，并随机旋转光照方向。
    x = (xx - (width - 1) / 2.0) / max(width / 2.0, 1.0)
    y = (yy - (height - 1) / 2.0) / max(height / 2.0, 1.0)
    direction = x * np.cos(angle) + y * np.sin(angle)
    direction /= max(float(np.max(np.abs(direction))), 1e-6)

    return 1.0 + direction * strength


def make_soft_highlight(
    height: int,
    width: int,
    rng: random.Random,
    strength: float,
    radius_ratio: float,
) -> np.ndarray:
    """生成柔和的二维高斯高光，返回加法亮度掩膜。"""
    center_x = rng.uniform(0.0, max(width - 1, 0))
    center_y = rng.uniform(0.0, max(height - 1, 0))
    radius = max(min(height, width) * radius_ratio, 1.0)

    yy, xx = np.mgrid[0:height, 0:width].astype(np.float32)
    distance_sq = (xx - center_x) ** 2 + (yy - center_y) ** 2
    gaussian = np.exp(-distance_sq / (2.0 * radius * radius))

    return gaussian * strength


def apply_cool_white_lighting(
    image_bgr: np.ndarray,
    rng: random.Random,
    config: CoolWhiteLightingConfig = LIGHTING,
) -> np.ndarray:
    """
    只改变光照和颜色，不改变图像几何结构。

    参数：
        image_bgr: OpenCV BGR uint8 图像。
        rng: Python 随机数生成器。
        config: 冷白光参数。

    返回：
        与输入尺寸完全相同的 BGR uint8 图像。
    """
    if image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("输入必须是三通道 BGR 图像")

    # 转成 RGB、float32、0~1，便于按人类直觉设置 RGB 白平衡。
    rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0

    # 1) 白平衡：削弱红色、适度提高绿色、提高蓝色。
    gains = np.array(
        [
            _sample(rng, config.red_gain),
            _sample(rng, config.green_gain),
            _sample(rng, config.blue_gain),
        ],
        dtype=np.float32,
    )
    rgb *= gains.reshape(1, 1, 3)

    # 2) 轻微降低饱和度，让黄光更接近白光。
    gray = (
        0.2126 * rgb[:, :, 0]
        + 0.7152 * rgb[:, :, 1]
        + 0.0722 * rgb[:, :, 2]
    )
    desaturate = _sample(rng, config.desaturate)
    rgb = rgb * (1.0 - desaturate) + gray[:, :, None] * desaturate

    # 3) 曝光。
    exposure = _sample(rng, config.exposure)
    rgb *= exposure

    # 4) 平滑方向性灯光，不制造硬阴影，也不会影响 bbox。
    if rng.random() < config.gradient_probability:
        height, width = rgb.shape[:2]
        strength = _sample(rng, config.gradient_strength)
        gradient = make_smooth_gradient(height, width, rng, strength)
        rgb *= gradient[:, :, None]

    # 5) 柔和局部高光，模拟冷白灯或白色表面反光。
    if rng.random() < config.highlight_probability:
        height, width = rgb.shape[:2]
        strength = _sample(rng, config.highlight_strength)
        radius_ratio = _sample(rng, config.highlight_radius_ratio)
        highlight = make_soft_highlight(
            height, width, rng, strength, radius_ratio
        )
        # 高光略偏冷：蓝通道增量最大。
        cool_highlight_rgb = np.array([0.88, 0.96, 1.08], dtype=np.float32)
        rgb += highlight[:, :, None] * cool_highlight_rgb.reshape(1, 1, 3)

    # 6) 对比度，以中灰 0.5 为中心。
    contrast = _sample(rng, config.contrast)
    rgb = (rgb - 0.5) * contrast + 0.5

    # 7) Gamma。先裁剪，避免幂运算遇到负数。
    gamma = _sample(rng, config.gamma)
    rgb = np.power(np.clip(rgb, 0.0, 1.0), gamma)

    # 8) 额外亮度偏移。
    brightness_offset = _sample(rng, config.brightness_offset) / 255.0
    rgb += brightness_offset

    rgb = np.clip(rgb * 255.0, 0.0, 255.0).astype(np.uint8)
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)


def update_voc_xml(
    source_xml: Path,
    target_xml: Path,
    target_image_name: str,
    target_image_path: Path,
) -> None:
    """复制 VOC XML，仅更新 filename/path；object 和 bbox 保持不变。"""
    tree = ET.parse(source_xml)
    root = tree.getroot()

    filename_node = root.find("filename")
    if filename_node is None:
        filename_node = ET.SubElement(root, "filename")
    filename_node.text = target_image_name

    path_node = root.find("path")
    if path_node is not None:
        path_node.text = str(target_image_path)

    target_xml.parent.mkdir(parents=True, exist_ok=True)
    tree.write(target_xml, encoding="utf-8", xml_declaration=True)


def iter_images(directory: Path) -> Iterable[Path]:
    """按文件名排序枚举图像。"""
    return sorted(
        path
        for path in directory.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def validate_paths(input_dir: Path, output_dir: Path) -> tuple[Path, Path, Path, Path]:
    input_images = input_dir / "JPEGImages"
    input_annotations = input_dir / "Annotations"
    output_images = output_dir / "JPEGImages"
    output_annotations = output_dir / "Annotations"

    if not input_images.is_dir():
        raise FileNotFoundError(f"找不到输入图像目录：{input_images}")
    if not input_annotations.is_dir():
        raise FileNotFoundError(f"找不到输入标注目录：{input_annotations}")
    if input_dir.resolve() == output_dir.resolve():
        raise ValueError("输入目录和输出目录不能相同，避免覆盖原始数据")

    output_images.mkdir(parents=True, exist_ok=True)
    output_annotations.mkdir(parents=True, exist_ok=True)
    return input_images, input_annotations, output_images, output_annotations


def main() -> None:
    if NUM_AUG_PER_IMAGE < 1:
        raise ValueError("NUM_AUG_PER_IMAGE 必须大于等于 1")

    rng = random.Random(RANDOM_SEED)

    (
        input_images_dir,
        input_annotations_dir,
        output_images_dir,
        output_annotations_dir,
    ) = validate_paths(INPUT_VOC_DIR, OUTPUT_VOC_DIR)

    image_paths = list(iter_images(input_images_dir))
    if not image_paths:
        raise FileNotFoundError(f"没有找到图像：{input_images_dir}")

    generated_count = 0
    skipped_count = 0

    print(f"输入图像数量：{len(image_paths)}")
    print(f"每张生成数量：{NUM_AUG_PER_IMAGE}")
    print(f"输出目录：{OUTPUT_VOC_DIR}")

    for image_index, source_image in enumerate(image_paths, start=1):
        source_xml = input_annotations_dir / f"{source_image.stem}.xml"
        if not source_xml.is_file():
            print(f"[跳过] 缺少 XML：{source_xml.name}")
            skipped_count += 1
            continue

        image = read_image_unicode(source_image)

        if COPY_ORIGINALS:
            original_image_target = output_images_dir / source_image.name
            original_xml_target = output_annotations_dir / source_xml.name
            shutil.copy2(source_image, original_image_target)
            update_voc_xml(
                source_xml,
                original_xml_target,
                original_image_target.name,
                original_image_target,
            )

        for aug_index in range(1, NUM_AUG_PER_IMAGE + 1):
            augmented = apply_cool_white_lighting(image, rng, LIGHTING)

            # 输出统一保存为 jpg，名称与 XML 一一对应。
            output_stem = f"{source_image.stem}_cool22 _{aug_index:02d}"
            output_image = output_images_dir / f"{output_stem}.jpg"
            output_xml = output_annotations_dir / f"{output_stem}.xml"

            write_image_unicode(output_image, augmented, JPEG_QUALITY)
            update_voc_xml(
                source_xml,
                output_xml,
                output_image.name,
                output_image,
            )
            generated_count += 1

        print(
            f"[{image_index}/{len(image_paths)}] 完成：{source_image.name} "
            f"-> {NUM_AUG_PER_IMAGE} 张"
        )

    print("\n========== 增强完成 ==========")
    print(f"成功生成：{generated_count} 张")
    print(f"因缺少 XML 跳过：{skipped_count} 张")
    if COPY_ORIGINALS:
        print(f"同时复制原图：{len(image_paths) - skipped_count} 张")


if __name__ == "__main__":
    main()
