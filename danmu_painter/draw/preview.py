# -*- coding: utf-8 -*-
"""
折线 → SVG 预览图（用于网页/GCode 预览）
"""
from __future__ import annotations

import math
from typing import List, Tuple

Point = Tuple[float, float]


def polylines_to_svg(polylines: List[List[Point]], width: int = 300,
                     height: int = 400, stroke: str = "#333",
                     bg: str = "#ffffff") -> str:
    """
    折线集合 → 白色底的 SVG 字符串（内容居中、等比缩放到画布内）。
    """
    xs, ys = [], []
    for poly in polylines:
        for (x, y) in poly:
            xs.append(x)
            ys.append(y)
    if not xs:
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}"><rect width="100%" height="100%" fill="{bg}"/>'
                f"</svg>")
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cw = max(max_x - min_x, 1e-6)
    ch = max(max_y - min_y, 1e-6)
    scale = min(width / cw, height / ch) * 0.9
    ox = (width - cw * scale) / 2
    oy = (height - ch * scale) / 2

    def tx(x: float) -> float:
        return round((x - min_x) * scale + ox, 2)

    def ty(y: float) -> float:
        return round(height - ((y - min_y) * scale + oy), 2)  # SVG y 轴向下

    paths = []
    for poly in polylines:
        if len(poly) < 2:
            continue
        d = f"M{tx(poly[0][0])},{ty(poly[0][1])}"
        for (x, y) in poly[1:]:
            d += f"L{tx(x)},{ty(y)}"
        paths.append(
            f'<path d="{d}" fill="none" stroke="{stroke}" '
            f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        )
    body = "\n  ".join(paths)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
            f'<rect width="100%" height="100%" fill="{bg}"/>'
            f'<g transform="translate(0,0)">{body}</g></svg>')


if __name__ == "__main__":
    svg = polylines_to_svg([[(0, 0), (100, 0), (50, 80), (0, 0)]])
    assert "<path" in svg
    print("preview 自测通过")
