# -*- coding: utf-8 -*-
"""
GCode 生成器 —— 对齐墙画机固件 (Walldraw.ino) 的 nc() 解析规则：
  G01 X.. Y..         抬笔移动到点（不落笔）
  G00 Z0.00 (pen down) 落笔
  G01 X.. Y..        画线
  G00 Z1.00 (pen up)  抬笔

坐标系统：画板中心为 (0,0)，X 右为正，Y 上为正（固件 LIMYMIN=-250, LIMYMAX=250）。
"""
from __future__ import annotations

import os
from typing import List, Tuple

# 墙画机可绘制范围（来自固件 X_SEPARATION=300 的默认参数，单位 mm）
MACHINE_X_LIMIT = 150.0   # ±150
MACHINE_Y_LIMIT = 250.0   # ±250

# V7.1 软限位安全盒（与固件 Walldraw_Serial.ino 的 SAFE_* 常量保持一致）：
# 固件几何极限：X ±150，Y[-250, 161]（161=顶部悬挂点，-250=底部画板边界）
# 再收 20mm 安全边距——超出这个盒子的坐标固件会回 "ER OUT_OF_RANGE" 拒绝执行。
# 服务器生成 GCode 后必须通过此校验，防止 A3 画幅 / 超大 NC 素材把笔架
# 拉出行程拉断拉线（2026-08-15 事故根因）。
SAFE_X_MIN = -(MACHINE_X_LIMIT - 20.0)   # -130
SAFE_X_MAX =  (MACHINE_X_LIMIT - 20.0)   # +130
SAFE_Y_MIN = -230.0                      # 底部极限 -250 收 20mm
SAFE_Y_MAX =  141.0                      # 顶部悬挂点 161 收 20mm

# 允许的画幅
ALLOWED_PAPERS = ("A4", "A3")

# 纸张画幅预设（宽×高，mm），竖版
PAPER_SIZES = {
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
}

# 电机到原点(纸中心)的垂直距离（mm），A4/A3 运行时由固件 M112 切换
MOTOR_Y_A4 = 161.0
MOTOR_Y_A3 = 260.0

# 素材绘制四周留白（mm）——用户要求 A4 绘画时上下左右各留 4cm 空白
FIT_MARGIN_MM = 40.0


class PaperSize:
    """画幅对象：宽×高（mm），自动检查机器范围并等比修正"""

    def __init__(self, width_mm: float, height_mm: float, label: str = "custom"):
        self.label = label
        self.width = float(width_mm)
        self.height = float(height_mm)
        self.auto_fit()

    @classmethod
    def from_name(cls, name: str, margin_mm: float = 0.0):
        name = (name or "A4").strip().upper()
        if name in PAPER_SIZES:
            w, h = PAPER_SIZES[name]
        else:
            w, h = PAPER_SIZES["A4"]
        p = cls(w - margin_mm * 2, h - margin_mm * 2, label=name)
        return p

    def auto_fit(self):
        """若超出机器范围，等比缩放到安全范围"""
        if self.width <= MACHINE_X_LIMIT * 2 and self.height <= MACHINE_Y_LIMIT * 2:
            return
        scale = min(MACHINE_X_LIMIT * 2 / self.width,
                    MACHINE_Y_LIMIT * 2 / self.height)
        self.width *= scale
        self.height *= scale

    def as_dict(self):
        return {"label": self.label, "width_mm": round(self.width, 1),
                "height_mm": round(self.height, 1)}


def _clamp_offset(avail_w: float, avail_h: float,
                  offset_x_mm: float, offset_y_mm: float) -> Tuple[float, float]:
    """钳制偏移，保证绘图区（宽 avail_w × 高 avail_h）不超出机器行程。
    A4 可偏余量大；A3 几乎顶满行程，余量只有 X±11.5 / Y±50。"""
    max_ox = max(MACHINE_X_LIMIT - avail_w / 2.0, 0.0)
    max_oy = max(MACHINE_Y_LIMIT - avail_h / 2.0, 0.0)
    cx = max(-max_ox, min(max_ox, float(offset_x_mm)))
    cy = max(-max_oy, min(max_oy, float(offset_y_mm)))
    return round(cx, 3), round(cy, 3)


def polylines_to_gcode(polylines: List[List[Tuple[float, float]]],
                       target_width_mm: float, target_height_mm: float,
                       margin_mm: float = 0.0,
                       offset_x_mm: float = 0.0,
                       offset_y_mm: float = 0.0,
                       scale_x: float = 1.0,
                       scale_y: float = 1.0,
                       draw_scale: float = 1.0) -> str:
    """
    折线集合 → GCode 文本
    :param polylines: 每个元素是 [(x,y), ...] 的点列表（原始坐标，任意单位）
    :param target_width_mm: 目标画幅宽度 mm（内容将等比缩放到完全填充此尺寸内）
    :param target_height_mm: 目标画幅高度 mm
    :param margin_mm: 额外留白边距 mm（内容再缩小）
    :param offset_x_mm: 绘图区整体水平偏移 mm（正=向右），用于对齐纸张实际位置
    :param offset_y_mm: 绘图区整体垂直偏移 mm（正=向上，朝电机方向），用于对齐纸张实际位置
    :param scale_x: X 方向比例补偿（绳驱机器几何畸变校正，>1 拉宽，<1 压窄）
    :param scale_y: Y 方向比例补偿（>1 拉高，<1 压矮）
    :param draw_scale: 整体缩放比例（0.5=画纸面一半大小，防止图案过大）

    坐标系：机器 (0,0) 在两电机挂点连线中点正下方 250mm 处（固件 LIMYMIN=250 顶部 /
    LIMYMAX=-250 底部，Y 正方向朝上）。纸张若未贴在该位置，用偏移补偿。
    绳驱机器的 X/Y 若因挂点间距/垂直距离与固件参数不符而比例失真（圆变椭圆），
    用 scale_x / scale_y 抵消。
    """
    if not polylines:
        return ""

    # 1. 计算原始内容包围盒
    xs, ys = [], []
    for poly in polylines:
        for (x, y) in poly:
            xs.append(x)
            ys.append(y)
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    content_w = max(max_x - min_x, 1e-6)
    content_h = max(max_y - min_y, 1e-6)

    # 2. 等比缩放到目标画幅（扣除边距），再乘 draw_scale 控制整体大小
    avail_w = target_width_mm - margin_mm * 2
    avail_h = target_height_mm - margin_mm * 2
    scale = min(avail_w / content_w, avail_h / content_h) * draw_scale
    offset_x_mm, offset_y_mm = _clamp_offset(
        min(avail_w, content_w * scale * abs(scale_x)),
        min(avail_h, content_h * scale * abs(scale_y)),
        offset_x_mm, offset_y_mm)

    def to_mm(px: float, py: float) -> Tuple[float, float]:
        # SVG 坐标系 Y 向下递增（头部 Y 小、脚部 Y 大），
        # 固件坐标系 Y 正方向朝上（朝电机方向），
        # 必须翻转 Y 否则图案上下颠倒
        x = (px - (min_x + max_x) / 2.0) * scale * scale_x + offset_x_mm
        y = -(py - (min_y + max_y) / 2.0) * scale * scale_y + offset_y_mm
        return round(x, 3), round(y, 3)

    # 3. 生成 GCode（不包含 G0X0Y0 初始移动——笔已在归位位置，
    #    额外的到 (0,0) 绕行在 Arduino 复位 teleport(0,0) 后会变成空操作，
    #    导致后续坐标偏移全部错位）
    lines = ["G0Z20.000", ""]
    for poly in polylines:
        if len(poly) < 2:
            continue
        pts = [to_mm(*p) for p in poly]
        x0, y0 = pts[0]
        lines.append(f"(segment {len(pts)} points)")
        lines.append(f"G01 X{x0:.3f} Y{y0:.3f}")
        lines.append("G00 Z0.00 (pen down)")
        for (x, y) in pts[1:]:
            lines.append(f"G01 X{x:.3f} Y{y:.3f}")
        lines.append("G00 Z1.00 (pen up)")
        lines.append("")

    return "\n".join(lines) + "\n"


def paper_border_gcode(paper_width_mm: float, paper_height_mm: float,
                       margin_mm: float = 10.0,
                       offset_x_mm: float = 0.0,
                       offset_y_mm: float = 0.0,
                       scale_x: float = 1.0,
                       scale_y: float = 1.0) -> str:
    """
    生成"校准边框"GCode：在纸张绘图区（扣边距）画一个矩形 + 中心十字。
    用于实机校准：画出来的框应与纸的边缘平行对齐、且在纸内均匀留白。
    """
    w = (paper_width_mm - margin_mm * 2) / 2.0     # 半宽
    h = (paper_height_mm - margin_mm * 2) / 2.0    # 半高
    ox, oy = _clamp_offset(w * 2 * abs(scale_x), h * 2 * abs(scale_y),
                           offset_x_mm, offset_y_mm)
    x0, x1 = round(-w * scale_x + ox, 3), round(w * scale_x + ox, 3)
    y0, y1 = round(-h * scale_y + oy, 3), round(h * scale_y + oy, 3)
    cx, cy = round(ox, 3), round(oy, 3)
    cross = 15.0  # 中心十字半臂长 mm

    rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    hline = [(cx - cross * scale_x, cy), (cx + cross * scale_x, cy)]
    vline = [(cx, cy - cross * scale_y), (cx, cy + cross * scale_y)]

    lines = ["G0Z20.000", "",
             f"(calibration border {paper_width_mm:.0f}x{paper_height_mm:.0f} margin {margin_mm:.0f})"]
    for name, poly in (("border", rect), ("cross-h", hline), ("cross-v", vline)):
        x0_, y0_ = poly[0]
        lines.append(f"G01 X{x0_:.3f} Y{y0_:.3f}")
        lines.append("G00 Z0.00 (pen down)")
        for (x, y) in poly[1:]:
            lines.append(f"G01 X{x:.3f} Y{y:.3f}")
        lines.append("G00 Z1.00 (pen up)")
        lines.append(f"({name} done)")
        lines.append("")
    return "\n".join(lines) + "\n"


def center_mark_gcode(diameter_mm: float = 10.0,
                      cross_half_mm: float = 20.0,
                      offset_x_mm: float = 0.0,
                      offset_y_mm: float = 0.0,
                      scale_x: float = 1.0,
                      scale_y: float = 1.0) -> str:
    """
    生成"中心定位点"GCode：在当前绘图中心 (offset_x, offset_y) 画
    一个小圆（默认直径 10mm）+ 一条穿过圆心的十字线。
    用途：实机标定——画完后拿尺子量圆心到纸张中心的距离，
    即可直接得出 draw_offset_x / draw_offset_y 该填多少。
    另外用 scale_x/scale_y 校正几何畸变后，这个圆在纸上应接近正圆。
    """
    import math
    cx, cy = round(offset_x_mm, 3), round(offset_y_mm, 3)
    r = diameter_mm / 2.0

    # 圆用 36 段折线逼近（每 10°），起终点闭合；应用 XY 比例补偿
    circle = []
    for i in range(37):
        a = math.radians(i * 10.0)
        circle.append((round(cx + r * math.cos(a) * scale_x, 3),
                       round(cy + r * math.sin(a) * scale_y, 3)))
    hline = [(cx - cross_half_mm * scale_x, cy),
             (cx + cross_half_mm * scale_x, cy)]
    vline = [(cx, cy - cross_half_mm * scale_y),
             (cx, cy + cross_half_mm * scale_y)]

    lines = ["G0Z20.000", "",
             f"(center mark at ({cx},{cy}) dia {diameter_mm:.0f}mm)"]
    for name, poly in (("circle", circle), ("cross-h", hline), ("cross-v", vline)):
        x0, y0 = poly[0]
        lines.append(f"G01 X{x0:.3f} Y{y0:.3f}")
        lines.append("G00 Z0.00 (pen down)")
        for (x, y) in poly[1:]:
            lines.append(f"G01 X{x:.3f} Y{y:.3f}")
        lines.append("G00 Z1.00 (pen up)")
        lines.append(f"({name} done)")
        lines.append("")
    return "\n".join(lines) + "\n"


def save_gcode(gcode_text: str, path: str):
    """写入 GCode 文件（UTF-8 with BOM，避免 SD 卡/记事本乱码）"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(gcode_text)
    return path


def validate_gcode_bounds(gcode_text: str, motor_y_mm: float = MOTOR_Y_A4,
                          swap_xy: bool = False) -> Optional[str]:
    """校验 GCode 所有 X/Y 坐标都在软限位安全盒内。
    返回 None=通过；返回字符串=第一个超范围点的描述（调用方应拒绝执行）。

    motor_y_mm：电机到原点(纸中心)的垂直距离（A4=161, A3=260）。
    Y 安全上限 = motor_y_mm - 20（顶部悬挂点收 20mm 余量）。

    swap_xy：True 表示 gcode 已在软件层交换 X/Y（补偿机器 X/Y 轴交换的物理映射），
    此时 gcode 的 X 值实际对应物理 Y 方向、gcode 的 Y 值对应物理 X 方向，
    校验范围需同步交换（X 用 Y 行程、Y 用 X 行程）。

    这是防拉断拉线的第二道闸（第一道是入口禁超大素材，第三道是
    固件 moveto 的 ER OUT_OF_RANGE 兜底）。NC 素材坐标由文件决定，
    上传与绘制前都必须过这道校验。"""
    import re as _re
    y_max = motor_y_mm - 20.0
    if swap_xy:
        x_min, x_max = SAFE_Y_MIN, y_max
        y_min, y_max = SAFE_X_MIN, SAFE_X_MAX
    else:
        x_min, x_max = SAFE_X_MIN, SAFE_X_MAX
        y_min, y_max = SAFE_Y_MIN, y_max
    out = []
    for i, ln in enumerate(gcode_text.splitlines(), 1):
        s = ln.strip()
        if not s or s.startswith(("(", ";", "/", "%")):
            continue
        m = _re.search(r"[XY](-?[0-9]*\.?[0-9]+)", s)
        if not m:
            continue  # 无 X/Y 的行（如 G0Z20 抬笔）不校验
        xs = _re.findall(r"X(-?[0-9]*\.?[0-9]+)", s)
        ys = _re.findall(r"Y(-?[0-9]*\.?[0-9]+)", s)
        for v in xs:
            x = float(v)
            if x < x_min or x > x_max:
                out.append(f"第{i}行 X={x} 超出安全范围 [{x_min}, {x_max}]mm: {s}")
        for v in ys:
            y = float(v)
            if y < y_min or y > y_max:
                out.append(f"第{i}行 Y={y} 超出安全范围 [{y_min}, {y_max}]mm: {s}")
    return ("\n".join(out[:5])) if out else None


if __name__ == "__main__":
    # 自测：一个三角形
    tri = [[(0, 0), (100, 0), (50, 80), (0, 0)]]
    g = polylines_to_gcode(tri, 210, 297, 0)
    print(g)
    assert "G00 Z0.00 (pen down)" in g
    print("gcode 自测通过")
