# -*- coding: utf-8 -*-
"""
素材库管理：扫描 static/materials 下的 SVG 素材 + index.json 元数据
弹幕关键词 → 素材匹配（支持同义词，最长关键词优先）
"""
from __future__ import annotations

import json
import os
import re
from typing import Dict, List, Optional

from draw.svg_path import svg_to_polylines

MATERIALS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "static", "materials")
INDEX_FILE = os.path.join(MATERIALS_DIR, "index.json")


def _load_index() -> Dict:
    if os.path.exists(INDEX_FILE):
        try:
            with open(INDEX_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


class Material:
    def __init__(self, key: str, meta: Dict, base_dir: str):
        self.key = key
        self.name = meta.get("name", key)
        self.keywords = meta.get("keywords", [self.name])
        self.category = meta.get("category", "未分类")
        self.file = meta.get("file", f"{key}.svg")
        # 素材格式：svg=矢量线稿（转折线） | nc=原始 GCode 文件（直接发送）
        self.format = meta.get("format", "nc" if self.file.lower().endswith(".nc") else "svg")
        self.path = os.path.join(base_dir, self.file)

    @property
    def exists(self) -> bool:
        return os.path.exists(self.path)

    def load_polylines(self) -> List:
        """仅 SVG 素材可用；nc 素材抛错（应走 gcode_text()）"""
        if self.format == "nc":
            raise ValueError(f"素材「{self.name}」是 NC 格式，不支持折线转换")
        with open(self.path, "r", encoding="utf-8") as f:
            return svg_to_polylines(f.read())

    def gcode_text(self) -> str:
        """返回原始 GCode 文本（nc 素材原样返回）。SVG 素材请走 load_polylines + polylines_to_gcode。"""
        with open(self.path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    def as_dict(self) -> Dict:
        return {"key": self.key, "name": self.name, "keywords": self.keywords,
                "category": self.category, "file": self.file, "format": self.format}


def load_materials() -> List[Material]:
    index = _load_index()
    mats = []
    for key, meta in index.items():
        m = Material(key, meta, MATERIALS_DIR)
        if m.exists:
            mats.append(m)
    return mats


def match_material(text: str, materials: Optional[List[Material]] = None) -> Optional[Material]:
    """弹幕文本 → 匹配素材。返回 None 表示没匹配上。"""
    if materials is None:
        materials = load_materials()
    if not materials or not text:
        return None
    text_clean = re.sub(r"[\s\W_]+", "", text).lower()
    if not text_clean:
        return None
    best = None
    best_len = 0
    for m in materials:
        for kw in m.keywords:
            kw_clean = re.sub(r"[\s\W_]+", "", str(kw)).lower()
            if kw_clean and kw_clean in text_clean and len(kw_clean) > best_len:
                best = m
                best_len = len(kw_clean)
    return best


if __name__ == "__main__":
    mats = load_materials()
    print(f"素材库共 {len(mats)} 个素材")
    for kw in ["画一只猫", "来朵花", "爱心", "画个火箭", "随便画"]:
        m = match_material(kw, mats)
        print(f"  '{kw}' -> {m.name if m else '未匹配'}")
