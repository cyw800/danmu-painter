# -*- coding: utf-8 -*-
"""
图片 -> potrace -> SVG

用 potrace 专业描图引擎将位图转为平滑矢量SVG。
两种模式：
  line  : 线稿/黑白线条画 -> 直接二值化 -> potrace描边
  photo : 照片/彩色图    -> Sobel边缘检测 -> 二值化 -> potrace描边

potrace.exe 位于 tools/potrace/potrace.exe（随程序打包，无需客户安装）
"""
from __future__ import annotations

import logging
import os
import subprocess
import tempfile

import numpy as np
from PIL import Image

log = logging.getLogger(__name__)

# potrace.exe 路径（相对于项目根目录）
_POTRACE_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "tools", "potrace",
)
POTRACE_EXE = os.path.join(_POTRACE_DIR, "potrace.exe")


def is_available() -> bool:
    """potrace.exe 是否存在且可执行"""
    return os.path.isfile(POTRACE_EXE)


# ---------------------------------------------------------------------------
# 预处理
# ---------------------------------------------------------------------------
def _otsu_threshold(gray: np.ndarray) -> int:
    """Otsu 自动阈值"""
    hist, _ = np.histogram(gray, bins=256, range=(0, 256))
    total = gray.size
    if total == 0:
        return 128
    sum_all = float(np.dot(np.arange(256), hist))
    sum_b, w_b = 0.0, 0.0
    best_t, best_var = 0, -1.0
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        var = w_b * w_f * (m_b - m_f) ** 2
        if var >= best_var:
            best_var = var
            best_t = t
    return best_t


def _sobel_edges(gray: np.ndarray) -> np.ndarray:
    """Sobel 边缘检测，返回 0-255 灰度图"""
    # padding
    p = np.pad(gray, 1, mode="edge")
    # Sobel kernels
    kx = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]], dtype=np.float32)
    ky = np.array([[-1, -2, -1], [0, 0, 0], [1, 2, 1]], dtype=np.float32)
    h, w = gray.shape
    gx = np.zeros_like(gray, dtype=np.float32)
    gy = np.zeros_like(gray, dtype=np.float32)
    for i in range(3):
        for j in range(3):
            gx += p[i:i + h, j:j + w] * kx[i, j]
            gy += p[i:i + h, j:j + w] * ky[i, j]
    mag = np.sqrt(gx * gx + gy * gy)
    mag = np.clip(mag, 0, 255).astype(np.uint8)
    return mag


def _preprocess(img: Image.Image, mode: str, max_px: int = 1200) -> Image.Image:
    """
    预处理图片为 potrace 输入格式（黑白BMP）。
    potrace 描黑色区域（值=0），所以需要反色：线条/边缘=黑色(0)，背景=白色(255)。
    """
    # 缩放
    w, h = img.size
    if max(w, h) > max_px:
        r = max_px / max(w, h)
        img = img.resize((max(1, int(w * r)), max(1, int(h * r))), Image.LANCZOS)

    gray = np.asarray(img.convert("L"), dtype=np.float32)

    if mode == "photo":
        # 照片模式：边缘检测 → 提取轮廓线
        edges = _sobel_edges(gray.astype(np.uint8))
        threshold = max(30, int(_otsu_threshold(edges.astype(np.float32))))
        binary = (edges > threshold).astype(np.uint8) * 255  # 边缘=255(白)
        binary = 255 - binary  # 反色：边缘=0(黑)，背景=255(白)
    else:
        # 线稿模式：直接二值化 → 黑色线条=0
        threshold = _otsu_threshold(gray)
        binary = (gray > threshold).astype(np.uint8) * 255  # 背景=255(白)
        # 线条已经是黑色(0)，不需要反色

    return Image.fromarray(binary, "L")


# ---------------------------------------------------------------------------
# potrace 调用
# ---------------------------------------------------------------------------
def image_to_svg_potrace(img: Image.Image,
                         mode: str = "line",
                         turdsize: int = 2,
                         opttolerance: float = 0.5) -> str:
    """
    图片 -> potrace -> SVG 字符串

    :param img: PIL Image
    :param mode: "line"(线稿) / "photo"(照片)
    :param turdsize: 去除小于此面积的斑点（像素）
    :param opttolerance: 贝塞尔曲线优化容差（越大越平滑）
    :return: SVG 字符串
    :raises RuntimeError: potrace 不可用或执行失败
    """
    if not is_available():
        raise RuntimeError(f"potrace.exe 不存在: {POTRACE_EXE}")

    if mode not in ("line", "photo"):
        mode = "line"

    # 预处理
    bmp_img = _preprocess(img, mode)

    # 写临时 BMP
    tmp_dir = tempfile.mkdtemp(prefix="potrace_")
    bmp_path = os.path.join(tmp_dir, "input.bmp")
    svg_path = os.path.join(tmp_dir, "output.svg")
    bmp_img.save(bmp_path, "BMP")

    # 调用 potrace
    try:
        result = subprocess.run(
            [
                POTRACE_EXE,
                bmp_path,
                "-s",                          # 输出 SVG
                "-o", svg_path,                 # 输出路径
                "--unit", "1",                  # 1像素 = 1 SVG单位
                "--turdsize", str(turdsize),    # 去小斑点
                "--opttolerance", str(opttolerance),
                "--longcurve",                  # 长曲线优化
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode != 0:
            raise RuntimeError(f"potrace 执行失败(退出码{result.returncode}): {result.stderr.strip()}")

        if not os.path.exists(svg_path):
            raise RuntimeError("potrace 未生成 SVG 文件")

        with open(svg_path, "r", encoding="utf-8") as f:
            svg_text = f.read()

        if not svg_text.strip():
            raise RuntimeError("potrace 生成的 SVG 为空（图片可能没有可识别的线条）")

        # 清理临时文件
        try:
            os.remove(bmp_path)
            os.remove(svg_path)
            os.rmdir(tmp_dir)
        except OSError:
            pass

        return svg_text

    except subprocess.TimeoutExpired:
        raise RuntimeError("potrace 执行超时（30秒）")
    except FileNotFoundError:
        raise RuntimeError(f"potrace.exe 不存在: {POTRACE_EXE}")


if __name__ == "__main__":
    # 自测
    if not is_available():
        print("potrace.exe 不存在，请确认 tools/potrace/potrace.exe 已就位")
        raise SystemExit(1)

    # 画测试图
    img = Image.new("L", (400, 400), 255)
    from PIL import ImageDraw
    draw = ImageDraw.Draw(img)
    draw.ellipse([80, 80, 320, 320], fill=0)
    draw.rectangle([150, 150, 250, 250], fill=255)

    svg = image_to_svg_potrace(img, mode="line")
    import re
    paths = re.findall(r'd="([^"]*)"', svg)
    print(f"potrace 自测通过: SVG {len(svg)} bytes, {len(paths)} 条路径")
