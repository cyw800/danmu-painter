# -*- coding: utf-8 -*-
"""
图片 → 折线 → GCode
纯 Pillow + numpy 实现（不依赖 OpenCV）：
  模式 sketch  : 二值化 → Zhang-Suen 骨架化 → 像素路径跟踪 → 折线（适合手绘线条/简笔画）
  模式 outline : 二值化 → 连通域轮廓爬取 → 闭合折线（适合实心图形）
"""
from __future__ import annotations

import math
from typing import List, Tuple

import numpy as np
from PIL import Image

Point = Tuple[float, float]


# ---------------------------------------------------------------------------
# 预处理
# ---------------------------------------------------------------------------
def _to_binary(img: Image.Image, threshold: int = 128, invert: bool = True) -> np.ndarray:
    """灰度 + 二值化。invert=True 时白色背景变 0（背景），黑色线条变 1（前景）"""
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    if invert:
        gray = 255.0 - gray
    return (gray > threshold).astype(np.uint8)


def _otsu_threshold(gray: np.ndarray) -> int:
    """Otsu 自动阈值"""
    hist, _ = np.histogram(gray, bins=256, range=(0, 256))
    total = gray.size
    if total == 0:
        return 128
    sum_all = np.dot(np.arange(256), hist)
    sum_b, w_b = 0.0, 0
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
        if var >= best_var:  # >= 使双峰图（只有两个灰度值）取到稳定的高阈值
            best_var = var
            best_t = t
    return best_t


# ---------------------------------------------------------------------------
# Zhang-Suen 骨架化
# ---------------------------------------------------------------------------
def _zhang_suen(img: np.ndarray) -> np.ndarray:
    """Zhang-Suen 快速细化算法，返回单像素宽骨架（0/1）"""
    skeleton = img.copy()
    changed = True
    while changed:
        changed = False
        # 子迭代 1
        p = skeleton.copy()
        rows, cols = p.shape
        for i in range(1, rows - 1):
            for j in range(1, cols - 1):
                if p[i, j] != 1:
                    continue
                p2, p3, p4 = p[i - 1, j], p[i - 1, j + 1], p[i, j + 1]
                p5, p6, p7 = p[i + 1, j + 1], p[i + 1, j], p[i + 1, j - 1]
                p8, p9 = p[i, j - 1], p[i - 1, j - 1]
                n = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
                t = sum(([p2, p3, p4, p5, p6, p7, p8, p9][k] == 0 and
                         [p2, p3, p4, p5, p6, p7, p8, p9][(k + 1) % 8] == 1)
                        for k in range(8))
                if 2 <= n <= 6 and t == 1 and p2 * p4 * p6 == 0 and p4 * p6 * p8 == 0:
                    skeleton[i, j] = 0
                    changed = True
        # 子迭代 2
        p = skeleton.copy()
        for i in range(1, rows - 1):
            for j in range(1, cols - 1):
                if p[i, j] != 1:
                    continue
                p2, p3, p4 = p[i - 1, j], p[i - 1, j + 1], p[i, j + 1]
                p5, p6, p7 = p[i + 1, j + 1], p[i + 1, j], p[i + 1, j - 1]
                p8, p9 = p[i, j - 1], p[i - 1, j - 1]
                n = p2 + p3 + p4 + p5 + p6 + p7 + p8 + p9
                t = sum(([p2, p3, p4, p5, p6, p7, p8, p9][k] == 0 and
                         [p2, p3, p4, p5, p6, p7, p8, p9][(k + 1) % 8] == 1)
                        for k in range(8))
                if 2 <= n <= 6 and t == 1 and p2 * p4 * p8 == 0 and p2 * p6 * p8 == 0:
                    skeleton[i, j] = 0
                    changed = True
    return skeleton


# ---------------------------------------------------------------------------
# 骨架 → 折线（像素路径跟踪）
# ---------------------------------------------------------------------------
_NEIGHBORS8 = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def _neighbors(arr: np.ndarray, i: int, j: int) -> List[Tuple[int, int]]:
    r, c = arr.shape
    out = []
    for di, dj in _NEIGHBORS8:
        ni, nj = i + di, j + dj
        if 0 <= ni < r and 0 <= nj < c and arr[ni, nj] == 1:
            out.append((ni, nj))
    return out


def skeleton_to_polylines(skel: np.ndarray, min_len: int = 8) -> List[List[Point]]:
    """
    骨架图 → 折线列表。
    开放路径从端点出发追踪；闭合环（无端点）单独环追踪，避免被误判为交叉点。
    在交叉点处断开，过滤短分支。
    """
    work = skel.copy()
    rows, cols = work.shape
    polylines: List[List[Point]] = []
    visited = np.zeros_like(work, dtype=bool)

    def degree(i, j):
        return len(_neighbors(work, i, j))

    def trace(si, sj, ring: bool = False):
        """
        从 (si,sj) 出发沿骨架走：排除回退点；交叉点断开；返回路径点列表。
        ring=True 时允许起点有两个候选邻居（闭合环），其余行为一致。
        """
        visited[si, sj] = True
        path = [(sj, si)]
        i, j = si, sj
        prev_i, prev_j = None, None
        while True:
            nbrs = [n for n in _neighbors(work, i, j)
                    if (n[0], n[1]) != (prev_i, prev_j)]
            nbrs = [n for n in nbrs if not visited[n[0], n[1]]]
            if not nbrs:
                break
            if len(nbrs) > 1 and not (ring and len(path) == 1):
                break  # 走到交叉点，停止（环起点特例：选一个继续）
            nxt = nbrs[0]
            visited[nxt[0], nxt[1]] = True
            path.append((nxt[1], nxt[0]))
            prev_i, prev_j = i, j
            i, j = nxt
        return path

    # 1) 开放路径：从端点（度为 1）出发
    endpoints = [(i, j) for i in range(rows) for j in range(cols)
                 if work[i, j] == 1 and degree(i, j) == 1]
    for (si, sj) in endpoints:
        if visited[si, sj]:
            continue
        path = trace(si, sj)
        if len(path) >= min_len:
            polylines.append(path)

    # 2) 闭合环：剩余未访问的前景像素，环追踪（首尾相邻即闭合）
    for i in range(rows):
        for j in range(cols):
            if work[i, j] == 1 and not visited[i, j]:
                path = trace(i, j, ring=True)
                if len(path) >= min_len:
                    polylines.append(path)
    return polylines


# ---------------------------------------------------------------------------
# 轮廓模式
# ---------------------------------------------------------------------------
def _trace_outlines(bin_img: np.ndarray) -> List[List[Point]]:
    """对二值前景做 8 连通轮廓爬取（Moore 边界跟踪），返回闭合折线"""
    img = bin_img.copy()
    rows, cols = img.shape
    outlines: List[List[Point]] = []

    # 前景像素队列（避免每次全图扫描找起点）
    from collections import deque
    frontier = deque(
        (int(i), int(j)) for i, j in zip(*np.where(img == 1))
    )

    while frontier:
        # 弹出下一个尚未被吃掉的前景像素
        start = None
        while frontier:
            cand = frontier[0]
            if img[cand[0], cand[1]] == 1:
                start = cand
                break
            frontier.popleft()
        if start is None:
            break
        frontier.popleft()
        # 爬取一个轮廓
        contour = []
        i, j = start
        dir_idx = 0  # 起始搜索方向
        while True:
            contour.append((j, i))
            img[i, j] = 2  # 标记已访问
            # 在 8 邻域按顺时针搜索
            found = False
            for k in range(8):
                d = (dir_idx + k) % 8
                di, dj = _NEIGHBORS8[d]
                ni, nj = i + di, j + dj
                if 0 <= ni < rows and 0 <= nj < cols and img[ni, nj] == 1:
                    i, j = ni, nj
                    dir_idx = (d + 5) % 8  # 反向偏右继续
                    found = True
                    break
            if not found or (i, j) == start:
                break
            if len(contour) > rows * cols:
                break  # 安全退出
        if len(contour) >= 4:
            outlines.append(contour)
    return outlines


# ---------------------------------------------------------------------------
# 折线简化（Douglas-Peucker）
# ---------------------------------------------------------------------------
def douglas_peucker(points: List[Point], eps: float = 1.0) -> List[Point]:
    if len(points) < 3:
        return points
    dmax, idx = 0.0, 0
    p0, p1 = points[0], points[-1]
    for i in range(1, len(points) - 1):
        d = _point_line_dist(points[i], p0, p1)
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        left = douglas_peucker(points[:idx + 1], eps)
        right = douglas_peucker(points[idx:], eps)
        return left[:-1] + right
    return [p0, p1]


def _point_line_dist(p: Point, a: Point, b: Point) -> float:
    x, y = p
    x1, y1 = a
    x2, y2 = b
    if x1 == x2 and y1 == y2:
        return math.hypot(x - x1, y - y1)
    return abs((x2 - x1) * (y1 - y) - (x1 - x) * (y2 - y1)) / math.hypot(x2 - x1, y2 - y1)


def _simplify(polylines: List[List[Point]], eps: float = 1.5) -> List[List[Point]]:
    return [douglas_peucker(p, eps) for p in polylines if len(douglas_peucker(p, eps)) >= 2]


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def image_to_polylines(img: Image.Image,
                       mode: str = "sketch",
                       threshold: int = -1,
                       max_px: int = 1200,
                       min_len: int = 8,
                       simplify_eps: float = 1.5) -> List[List[Point]]:
    """
    图片 → 折线（原始像素坐标）
    :param mode: sketch(线条骨架) / outline(轮廓)
    :param threshold: 二值化阈值（-1 自动 Otsu）
    """
    # 限制最大尺寸，加速处理
    if mode not in ("sketch", "outline"):
        raise ValueError(f"未知模式: {mode!r}（可选 sketch/outline）")
    w, h = img.size
    if max(w, h) > max_px:
        r = max_px / max(w, h)
        img = img.resize((max(1, int(w * r)), max(1, int(h * r))), Image.LANCZOS)

    gray = np.asarray(img.convert("L"), dtype=np.float32)
    if threshold is None or threshold < 0:
        threshold = _otsu_threshold(gray)
    invert = True  # 白色背景 → 背景
    binary = _to_binary(img, threshold=threshold, invert=invert)

    if mode == "sketch":
        skel = _zhang_suen(binary)
        polys = skeleton_to_polylines(skel, min_len=min_len)
    else:
        polys = _trace_outlines(binary)
    return _simplify(polys, eps=simplify_eps)


if __name__ == "__main__":
    # 自测：画一个简单图形
    import numpy as np
    arr = np.zeros((200, 200), dtype=np.uint8)
    arr[20:180, 20] = 255
    arr[20:180, 180] = 255
    arr[20, 20:181] = 255
    arr[180, 20:181] = 255
    img = Image.fromarray(arr, "L")
    polys = image_to_polylines(img, mode="outline")
    assert len(polys) >= 1, polys
    print(f"image_to_polylines 自测通过，得到 {len(polys)} 条折线")
