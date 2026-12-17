# -*- coding: utf-8 -*-
"""
SVG 解析器（自研，无第三方依赖）
支持元素：path, line, polyline, polygon, rect, circle, ellipse
path 支持命令：M/m L/l H/h V/v C/c S/s Q/q T/t A/a Z/z
曲线统一采样为折线点。
"""
from __future__ import annotations

import math
import re
from typing import List, Tuple

Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# path d 属性解析
# ---------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"([MmLlHhVvCcSsQqTtAaZz])|(-?\d*\.?\d+(?:[eE][-+]?\d+)?)")


def _parse_d(d: str) -> List[Tuple[str, List[float]]]:
    """把 path 的 d 属性解析为 [(命令, 参数列表), ...]"""
    tokens = []
    for m in _TOKEN_RE.finditer(d):
        if m.group(1):
            tokens.append((m.group(1), None))
        else:
            tokens.append((None, float(m.group(2))))
    # 隐式命令：数字跟在命令后视为同一命令的连续参数
    cmds = []
    i = 0
    cur_cmd = None
    while i < len(tokens):
        if tokens[i][1] is None:  # 是命令
            cur_cmd = tokens[i][0]
            cmds.append([cur_cmd, []])
            i += 1
        else:
            if cur_cmd is None:
                raise ValueError("path 以数字开头，缺少命令")
            cmds[-1][1].append(tokens[i][1])
            i += 1
    # 按命令参数个数切分（M=2, L=2, H=1, V=1, C=6, S=4, Q=4, T=2, A=7）
    arg_count = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}
    parsed = []
    for cmd, args in cmds:
        base = cmd.upper()
        n = arg_count[base]
        if n == 0:
            parsed.append((cmd, []))
            continue
        for k in range(0, len(args) - n + 1, n):
            parsed.append((cmd, args[k:k + n]))
    return parsed


def _bezier3(p0: Point, p1: Point, p2: Point, p3: Point, steps: int = 12) -> List[Point]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
        y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
        pts.append((x, y))
    return pts


def _bezier2(p0: Point, p1: Point, p2: Point, steps: int = 10) -> List[Point]:
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1 - t
        x = mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0]
        y = mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def _arc_to_points(p0: Point, rx: float, ry: float, x_rot: float,
                   large_arc: int, sweep: int, p1: Point, steps: int = 24) -> List[Point]:
    """SVG 椭圆弧转折线（端点参数化 → 中心参数化）"""
    x1, y1 = p0
    x2, y2 = p1
    if x1 == x2 and y1 == y2:
        return []
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [(x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps) for i in range(steps + 1)]
    phi = math.radians(x_rot)
    cos_p, sin_p = math.cos(phi), math.sin(phi)

    dx = (x1 - x2) / 2.0
    dy = (y1 - y2) / 2.0
    x1p = cos_p * dx + sin_p * dy
    y1p = -sin_p * dx + cos_p * dy

    # 修正半径
    lam = (x1p * x1p) / (rx * rx) + (y1p * y1p) / (ry * ry)
    if lam > 1:
        s = math.sqrt(lam)
        rx *= s
        ry *= s

    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    coef = math.sqrt(max(num / den, 0.0))
    if large_arc == sweep:
        coef = -coef
    cxp = coef * (rx * y1p / ry)
    cyp = coef * (-ry * x1p / rx)

    cx = cos_p * cxp - sin_p * cyp + (x1 + x2) / 2.0
    cy = sin_p * cxp + cos_p * cyp + (y1 + y2) / 2.0

    def angle(ux, uy, vx, vy):
        dot = ux * vx + uy * vy
        len1 = math.hypot(ux, uy)
        len2 = math.hypot(vx, vy)
        a = math.acos(max(-1.0, min(1.0, dot / (len1 * len2))))
        if ux * vy - uy * vx < 0:
            a = -a
        return a

    ux = (x1p - cxp) / rx
    uy = (y1p - cyp) / ry
    vx = (-x1p - cxp) / rx
    vy = (-y1p - cyp) / ry
    theta1 = angle(1.0, 0.0, ux, uy)
    dtheta = angle(ux, uy, vx, vy)
    if not sweep and dtheta > 0:
        dtheta -= 2 * math.pi
    elif sweep and dtheta < 0:
        dtheta += 2 * math.pi

    pts = []
    n = max(2, int(abs(dtheta) / (math.pi / 180.0) * 0.35))  # 约每 0.35° 一个点，控制点数
    for i in range(n + 1):
        t = theta1 + dtheta * i / n
        x = cx + rx * math.cos(t) * cos_p - ry * math.sin(t) * sin_p
        y = cy + rx * math.cos(t) * sin_p + ry * math.sin(t) * cos_p
        pts.append((x, y))
    return pts


def path_to_polylines(d: str) -> List[List[Point]]:
    """解析 path 的 d 属性 → 折线列表（每条子路径一条折线）"""
    cmds = _parse_d(d)
    polylines: List[List[Point]] = []
    cur: List[Point] = []
    pos: Point = (0.0, 0.0)
    start: Point = (0.0, 0.0)
    last_cmd = ""
    ctrl: Point = None  # 上次的 C/S 控制点（S 命令反射用）

    def new_polyline():
        nonlocal cur
        if cur and len(cur) >= 2:
            polylines.append(cur)
        cur = []

    def rel(p: Point, rel_flag: bool) -> Point:
        if rel_flag:
            return (p[0] + pos[0], p[1] + pos[1])
        return p

    for cmd, args in cmds:
        upper = cmd.upper()
        is_rel = cmd.islower()
        if upper == "M":
            x, y = args[0], args[1]
            new_polyline()
            pos = rel((x, y), is_rel)
            start = pos
            cur = [pos]
            last_cmd = upper
        elif upper == "L":
            x, y = args[0], args[1]
            pos = rel((x, y), is_rel)
            cur.append(pos)
            last_cmd = upper
        elif upper == "H":
            pos = (pos[0] + args[0] if is_rel else args[0], pos[1])
            cur.append(pos)
            last_cmd = upper
        elif upper == "V":
            pos = (pos[0], pos[1] + args[0] if is_rel else args[0])
            cur.append(pos)
            last_cmd = upper
        elif upper == "C":
            (x1, y1, x2, y2, x, y) = args
            p0, p1 = pos, rel((x1, y1), is_rel)
            p2, p3 = rel((x2, y2), is_rel), rel((x, y), is_rel)
            seg = _bezier3(p0, p1, p2, p3)
            cur.extend(seg[1:])
            pos = p3
            ctrl = p2
            last_cmd = upper
        elif upper == "S":
            if last_cmd in ("C", "S") and ctrl:
                p1 = (2 * pos[0] - ctrl[0], 2 * pos[1] - ctrl[1])
            else:
                p1 = pos
            (x2, y2, x, y) = args
            p2, p3 = rel((x2, y2), is_rel), rel((x, y), is_rel)
            seg = _bezier3(pos, p1, p2, p3)
            cur.extend(seg[1:])
            pos = p3
            ctrl = p2
            last_cmd = upper
        elif upper == "Q":
            (x1, y1, x, y) = args
            p1, p2 = rel((x1, y1), is_rel), rel((x, y), is_rel)
            seg = _bezier2(pos, p1, p2)
            cur.extend(seg[1:])
            pos = p2
            ctrl = p1
            last_cmd = upper
        elif upper == "T":
            if last_cmd in ("Q", "T") and ctrl:
                p1 = (2 * pos[0] - ctrl[0], 2 * pos[1] - ctrl[1])
            else:
                p1 = pos
            p2 = rel((args[0], args[1]), is_rel)
            seg = _bezier2(pos, p1, p2)
            cur.extend(seg[1:])
            pos = p2
            ctrl = p1
            last_cmd = upper
        elif upper == "A":
            (rx, ry, x_rot, large, sweep, x, y) = args
            p1 = rel((x, y), is_rel)
            seg = _arc_to_points(pos, rx, ry, x_rot, int(large), int(sweep), p1)
            if seg:
                cur.extend(seg[1:])
                pos = p1
            last_cmd = upper
        elif upper == "Z":
            if cur and cur[-1] != start:
                cur.append(start)
            new_polyline()
            pos = start
            last_cmd = upper
    new_polyline()
    return polylines


# ---------------------------------------------------------------------------
# SVG 文档解析（元素级）
# ---------------------------------------------------------------------------
def _num(s: str, default: float = 0.0) -> float:
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def _transform_point(pt: Point, transform: str) -> Point:
    """
    应用 SVG transform（支持 matrix/translate/scale/rotate，可组合）。
    SVG 语义：多个操作从左到右书写，从右到左作用于点（右侧操作先执行）。
    """
    x, y = pt
    if not transform:
        return (x, y)
    ops = re.findall(r"(matrix|translate|scale|rotate)\(\s*([^)]*?)\s*\)", transform)
    for op, args in reversed(ops):
        vals = [float(v) for v in re.findall(r"[-\d.e]+", args)]
        if op == "matrix" and len(vals) >= 6:
            a, b, c, d, e, f = vals[:6]
            x, y = a * x + c * y + e, b * x + d * y + f
        elif op == "translate" and vals:
            tx = vals[0]
            ty = vals[1] if len(vals) > 1 else 0.0
            x, y = x + tx, y + ty
        elif op == "scale" and vals:
            sx = vals[0]
            sy = vals[1] if len(vals) > 1 else sx
            x, y = x * sx, y * sy
        elif op == "rotate" and vals:
            ang = math.radians(vals[0])
            cx = vals[1] if len(vals) > 1 else 0.0
            cy = vals[2] if len(vals) > 2 else 0.0
            dx, dy = x - cx, y - cy
            x = dx * math.cos(ang) - dy * math.sin(ang) + cx
            y = dx * math.sin(ang) + dy * math.cos(ang) + cy
    return (x, y)


def _apply_transform(polys: List[List[Point]], transform: str) -> List[List[Point]]:
    if not transform:
        return polys
    return [[_transform_point(p, transform) for p in poly] for poly in polys]


def svg_to_polylines(svg_text: str) -> List[List[Point]]:
    """SVG 文本 → 折线列表（未缩放，原始 SVG 坐标）"""
    polylines: List[List[Point]] = []

    # 1. path 元素
    for pm in re.finditer(r"<path\b([^>]*)>", svg_text, re.S):
        attrs = pm.group(1)
        dm = re.search(r'\bd\s*=\s*["\']([^"\']*)["\']', attrs)
        tm = re.search(r'\btransform\s*=\s*["\']([^"\']*)["\']', attrs)
        if dm:
            polys = path_to_polylines(dm.group(1).strip())
            polylines.extend(_apply_transform(polys, tm.group(1) if tm else ""))

    # 2. line / polyline / polygon
    for tag, close in (("line", False), ("polyline", False), ("polygon", True)):
        for em in re.finditer(rf"<{tag}\b([^>]*?)/?>", svg_text, re.S):
            attrs = em.group(1)
            tm = re.search(r'\btransform\s*=\s*["\']([^"\']*)["\']', attrs)
            pts: List[Point] = []
            if tag == "line":
                x1, y1, x2, y2 = (_num(re.search(rf"\b{ax}\s*=\s*[\"']([-\d.eE]+)[\"']", attrs).group(1)) if re.search(rf"\b{ax}\s*=\s*[\"']([-\d.eE]+)[\"']", attrs) else 0 for ax in ("x1", "y1", "x2", "y2"))
                pts = [(x1, y1), (x2, y2)]
            else:
                pm2 = re.search(r"\bpoints\s*=\s*[\"']([^\"']*)[\"']", attrs)
                if pm2:
                    nums = [float(v) for v in re.findall(r"[-\d.eE]+", pm2.group(1))]
                    pts = [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]
                    if close and pts and pts[0] != pts[-1]:
                        pts.append(pts[0])
            if len(pts) >= 2:
                polylines.extend(_apply_transform([pts], tm.group(1) if tm else ""))

    # 3. rect
    for em in re.finditer(r"<rect\b([^>]*?)/?>", svg_text, re.S):
        attrs = em.group(1)
        g = lambda ax: _num(re.search(rf"\b{ax}\s*=\s*[\"']([-\d.eE]+)[\"']", attrs).group(1)) if re.search(rf"\b{ax}\s*=\s*[\"']([-\d.eE]+)[\"']", attrs) else 0
        x, y, w, h = g("x"), g("y"), g("width"), g("height")
        tm = re.search(r'\btransform\s*=\s*["\']([^"\']*)["\']', attrs)
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
        polylines.extend(_apply_transform([pts], tm.group(1) if tm else ""))

    # 4. circle / ellipse
    for tag in ("circle", "ellipse"):
        for em in re.finditer(rf"<{tag}\b([^>]*?)/?>", svg_text, re.S):
            attrs = em.group(1)
            g = lambda ax: _num(re.search(rf"\b{ax}\s*=\s*[\"']([-\d.eE]+)[\"']", attrs).group(1)) if re.search(rf"\b{ax}\s*=\s*[\"']([-\d.eE]+)[\"']", attrs) else 0
            if tag == "circle":
                cx, cy, r = g("cx"), g("cy"), g("r")
                rx = ry = r
            else:
                cx, cy, rx, ry = g("cx"), g("cy"), g("rx"), g("ry")
            tm = re.search(r'\btransform\s*=\s*["\']([^"\']*)["\']', attrs)
            pts = []
            for i in range(49):
                a = 2 * math.pi * i / 48
                pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
            pts.append(pts[0])
            polylines.extend(_apply_transform([pts], tm.group(1) if tm else ""))

    return polylines


if __name__ == "__main__":
    # 自测
    d = "M 10 10 L 90 10 L 50 80 Z M 20 20 h 30 v 30 h -30 z"
    polys = path_to_polylines(d)
    assert len(polys) == 2, polys
    assert abs(polys[0][0][0] - 10) < 1e-9
    svg = '<svg><path d="M 0 0 C 0 50 50 50 50 0 Z"/><circle cx="10" cy="10" r="5"/></svg>'
    all_p = svg_to_polylines(svg)
    assert len(all_p) == 2
    print(f"svg_path 自测通过，解析出 {len(all_p)} 条折线")
