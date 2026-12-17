# -*- coding: utf-8 -*-
"""
系统配置：加载/保存 config.json，含弹幕触发规则、串口、画幅等
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from typing import List

CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                           "config.json")


@dataclass
class Config:
    # ---- 抖音直播间 ----
    live_url: str = ""                  # 直播间地址或 id（留空则不自动连）
    douyin_cookie: str = ""            # 抖音登录 Cookie（用于接收礼物消息，匿名 ttwid 收不到礼物）
    # ---- 触发规则（功能一：刷礼物触发） ----
    trigger_gifts: List[str] = field(default_factory=lambda: ["小心心", "玫瑰", "棒棒糖"])
    gift_enabled: bool = True           # 是否启用"礼物激活"机制
    direct_draw_enabled: bool = False   # 未刷礼物时，弹幕是否也能直接触发（调试用，默认关）
    command_window_seconds: int = 60    # 礼物激活后等待指令的时长（秒）
    gift_rules: list = field(default_factory=list)  # 礼物→素材直画规则 [{"gift":"小心心","material_key":"cat","material_name":"猫"}]
    # ---- 画幅 ----
    default_paper: str = "A4"           # A4 或 A3（弹幕里带 A3 字样则自动用 A3）
    # ---- 绘图对齐（机器 (0,0) 在电机挂点中点正下方 250mm，纸张没贴正就用偏移补偿）----
    draw_offset_x: float = 0.0          # 水平偏移 mm，正=绘图整体右移
    draw_offset_y: float = 0.0          # 垂直偏移 mm，正=绘图整体上移（朝电机方向）
    scale_x: float = 1.0                # X 方向比例补偿（圆变椭圆时调，>1 拉宽，<1 压窄）
    scale_y: float = 1.0                # Y 方向比例补偿（>1 拉高，<1 压矮）
    draw_scale: float = 0.5             # 绘图内容占纸面比例（0.5=半幅，防止图案过大画不下）
    nc_scale: float = 0.7               # NC 素材绘制缩放比例（0.7=缩到70%，以坐标中心为基准，画面居中）
    # ---- 归位（画完抬笔回到的坐标，默认机器原点 0,0）----
    home_x_mm: float = 0.0              # 归位点 X mm
    home_y_mm: float = 0.0              # 归位点 Y mm
    # ---- 串口 ----
    port: str = ""                      # 如 COM3（留空自动探测）
    baud: int = 115200
    # ---- 素材 ----
    allow_ai_image: bool = True         # 是否允许"AI生图"素材（预留开关）
    # ---- 输出目录 ----
    out_dir: str = "out"                # 相对项目根目录

    @classmethod
    def load(cls, path: str = CONFIG_PATH) -> "Config":
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                cfg = cls()
                for k, v in data.items():
                    if hasattr(cfg, k):
                        setattr(cfg, k, v)
                return cfg
            except Exception:
                pass
        return cls()

    def save(self, path: str = None):
        path = path or CONFIG_PATH
        with open(path, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, ensure_ascii=False, indent=2)

    def as_dict(self):
        return asdict(self)


if __name__ == "__main__":
    cfg = Config.load()
    print(json.dumps(cfg.as_dict(), ensure_ascii=False, indent=2))
