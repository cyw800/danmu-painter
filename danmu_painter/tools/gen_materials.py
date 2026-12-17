# -*- coding: utf-8 -*-
"""
预置简笔画素材库生成器
运行本脚本会生成 static/materials/ 下的 SVG 素材文件与 index.json
每个素材为纯线条（stroke-only）简笔画，供弹幕关键词匹配后转 GCode。
"""
from __future__ import annotations

import json
import os

OUT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "static", "materials")

# viewBox 尺寸
VB = 200


def _svg(body: str) -> str:
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {VB} {VB}" width="{VB}" height="{VB}">
<g fill="none" stroke="#000" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
{body}
</g>
</svg>'''


# ---------------------------------------------------------------------------
# 动物类
# ---------------------------------------------------------------------------
def cat():
    return _svg('''
<path d="M 68 52 C 66 36 74 26 84 30 C 80 38 84 44 92 46"/>
<path d="M 132 52 C 134 36 126 26 116 30 C 120 38 116 44 108 46"/>
<circle cx="100" cy="78" r="34"/>
<path d="M 74 76 L 80 70 L 86 76"/>
<path d="M 114 76 L 120 70 L 126 76"/>
<path d="M 88 88 Q 100 96 112 88"/>
<path d="M 84 110 L 78 124"/>
<path d="M 116 110 L 122 124"/>
<path d="M 64 96 L 40 88 M 64 102 L 44 104"/>
<path d="M 136 96 L 160 88 M 136 102 L 156 104"/>
<path d="M 100 112 L 100 132"/>
<path d="M 100 132 Q 92 140 84 138 M 100 132 Q 108 140 116 138"/>
''')


def dog():
    return _svg('''
<circle cx="100" cy="66" r="30"/>
<path d="M 78 40 C 72 20 82 14 88 30"/>
<path d="M 122 40 C 128 20 118 14 112 30"/>
<circle cx="90" cy="62" r="3"/><circle cx="110" cy="62" r="3"/>
<ellipse cx="100" cy="76" rx="6" ry="4"/>
<path d="M 100 82 L 100 90"/>
<path d="M 100 90 Q 94 96 88 94"/>
<path d="M 74 92 C 56 104 52 128 60 150 C 70 158 90 156 100 148 C 110 156 130 158 140 150 C 148 128 144 104 126 92"/>
<path d="M 82 150 L 80 166 M 92 152 L 90 166 M 108 152 L 110 166 M 118 150 L 120 166"/>
<path d="M 70 110 Q 60 118 58 130 M 130 110 Q 140 118 142 130"/>
''')


def rabbit():
    return _svg('''
<path d="M 78 60 C 74 36 66 30 64 42 C 66 52 74 56 80 58"/>
<path d="M 122 60 C 126 36 134 30 136 42 C 134 52 126 56 120 58"/>
<circle cx="100" cy="84" r="26"/>
<circle cx="91" cy="82" r="3"/><circle cx="109" cy="82" r="3"/>
<path d="M 96 92 Q 100 96 104 92"/>
<path d="M 90 92 Q 94 98 100 98 Q 106 98 110 92"/>
<path d="M 100 110 L 100 130"/>
<path d="M 100 130 Q 90 142 80 140 M 100 130 Q 110 142 120 140"/>
<path d="M 72 128 Q 60 136 58 148 M 128 128 Q 140 136 142 148"/>
''')


def bird():
    return _svg('''
<ellipse cx="104" cy="78" rx="32" ry="26"/>
<circle cx="124" cy="68" r="3"/>
<path d="M 138 82 L 152 78 L 140 88 Z"/>
<path d="M 104 104 L 104 130"/>
<path d="M 104 116 L 88 126 M 104 116 L 120 126"/>
<path d="M 92 68 C 74 56 64 60 62 70 C 68 76 80 76 92 72"/>
<path d="M 60 74 Q 48 88 58 96 M 84 102 Q 100 110 116 104"/>
<path d="M 72 90 Q 70 102 74 112 M 132 90 Q 136 102 132 112"/>
''')


def butterfly():
    return _svg('''
<path d="M 100 60 L 100 130"/>
<circle cx="100" cy="54" r="3"/>
<path d="M 100 66 C 78 52 54 60 56 78 C 58 96 80 104 100 92"/>
<path d="M 100 66 C 122 52 146 60 144 78 C 142 96 120 104 100 92"/>
<path d="M 100 92 C 82 108 62 118 60 132 C 62 146 84 146 100 128"/>
<path d="M 100 92 C 118 108 138 118 140 132 C 138 146 116 146 100 128"/>
<path d="M 84 60 Q 80 48 88 44 M 116 60 Q 120 48 112 44"/>
''')


def fish():
    return _svg('''
<ellipse cx="92" cy="100" rx="44" ry="26"/>
<path d="M 132 100 L 160 82 L 160 118 Z"/>
<circle cx="76" cy="94" r="3"/>
<path d="M 88 94 L 84 106 M 100 94 L 96 106 M 112 94 L 108 106"/>
<path d="M 58 86 Q 48 92 50 100 Q 48 108 58 114"/>
''')


def bee():
    return _svg('''
<ellipse cx="102" cy="92" rx="30" ry="22"/>
<path d="M 78 86 L 66 78 M 78 96 L 66 96 M 78 106 L 66 112"/>
<path d="M 88 74 C 76 60 62 62 62 72 C 66 78 78 80 90 76"/>
<path d="M 116 74 C 128 60 142 62 142 72 C 138 78 126 80 114 76"/>
<circle cx="100" cy="92" r="3"/>
<path d="M 102 114 L 108 134 M 108 134 L 118 138"/>
<path d="M 132 84 L 146 84 M 132 100 L 146 100"/>
''')


def frog():
    return _svg('''
<ellipse cx="100" cy="108" rx="36" ry="30"/>
<circle cx="76" cy="66" r="16"/>
<circle cx="124" cy="66" r="16"/>
<circle cx="76" cy="66" r="5"/><circle cx="124" cy="66" r="5"/>
<path d="M 100 100 L 100 138 M 100 120 Q 92 128 84 126 M 100 120 Q 108 128 116 126"/>
<path d="M 72 116 Q 56 120 50 112 M 128 116 Q 144 120 150 112"/>
<path d="M 88 138 Q 100 146 112 138"/>
''')


def penguin():
    return _svg('''
<ellipse cx="100" cy="102" rx="34" ry="48"/>
<ellipse cx="100" cy="112" rx="22" ry="30"/>
<circle cx="88" cy="76" r="3.5"/><circle cx="112" cy="76" r="3.5"/>
<path d="M 96 86 Q 100 90 104 86"/>
<path d="M 66 96 L 54 88 L 64 112"/>
<path d="M 134 96 L 146 88 L 136 112"/>
<path d="M 84 148 L 80 164 M 116 148 L 120 164"/>
''')


def panda():
    return _svg('''
<circle cx="100" cy="76" r="30"/>
<circle cx="70" cy="62" r="14"/><circle cx="130" cy="62" r="14"/>
<ellipse cx="90" cy="74" rx="8" ry="11"/><ellipse cx="110" cy="74" rx="8" ry="11"/>
<circle cx="90" cy="74" r="3.5"/><circle cx="110" cy="74" r="3.5"/>
<path d="M 100 86 L 100 96"/>
<ellipse cx="100" cy="100" rx="7" ry="5"/>
<path d="M 100 105 L 100 132"/>
<path d="M 100 132 Q 92 140 84 140 M 100 132 Q 108 140 116 140"/>
<path d="M 72 100 Q 62 108 60 118 M 128 100 Q 138 108 140 118"/>
''')


def elephant():
    return _svg('''
<ellipse cx="100" cy="86" rx="42" ry="34"/>
<circle cx="72" cy="52" r="20"/><circle cx="128" cy="52" r="20"/>
<circle cx="84" cy="82" r="3"/><circle cx="116" cy="82" r="3"/>
<path d="M 100 90 L 100 128 C 100 138 108 142 114 138"/>
<path d="M 76 106 Q 62 112 56 124 M 124 106 Q 138 112 144 124"/>
<path d="M 70 62 Q 58 58 54 66"/>
<path d="M 92 120 L 92 136 M 108 120 L 108 136"/>
''')


def giraffe():
    return _svg('''
<circle cx="100" cy="52" r="20"/>
<path d="M 94 44 L 86 36 M 106 44 L 114 36"/>
<circle cx="94" cy="50" r="2.5"/><circle cx="106" cy="50" r="2.5"/>
<path d="M 100 58 L 100 96"/>
<path d="M 86 96 L 114 96 L 118 150 L 82 150 Z"/>
<path d="M 96 96 L 96 128 M 104 96 L 104 128"/>
<path d="M 90 120 L 84 136 M 110 120 L 116 136"/>
<path d="M 88 106 L 92 104 M 112 106 L 108 104 M 96 60 L 100 58 M 108 60 L 104 58"/>
<path d="M 94 150 L 92 162 M 106 150 L 108 162"/>
''')


def tiger():
    return _svg('''
<circle cx="100" cy="74" r="34"/>
<path d="M 72 48 L 64 28 L 82 42"/>
<path d="M 128 48 L 136 28 L 118 42"/>
<circle cx="88" cy="70" r="3.5"/><circle cx="112" cy="70" r="3.5"/>
<path d="M 96 80 Q 100 85 104 80"/>
<path d="M 92 84 Q 96 90 100 90 Q 104 90 108 84"/>
<path d="M 72 90 L 60 88 M 66 100 L 56 104 M 128 90 L 140 88 M 134 100 L 144 104"/>
<path d="M 78 58 L 84 54 M 116 58 L 122 54 M 100 42 L 100 36"/>
<path d="M 96 106 L 96 132 M 104 106 L 104 132"/>
<path d="M 96 132 Q 90 140 84 138 M 104 132 Q 110 140 116 138"/>
''')


def monkey():
    return _svg('''
<ellipse cx="100" cy="86" rx="34" ry="32"/>
<circle cx="68" cy="72" r="12"/><circle cx="132" cy="72" r="12"/>
<circle cx="90" cy="84" r="4"/><circle cx="110" cy="84" r="4"/>
<path d="M 100 90 Q 94 100 100 104 Q 106 100 100 90"/>
<path d="M 100 104 Q 100 112 94 116 Q 100 120 106 116"/>
<path d="M 70 102 Q 58 110 58 124 M 130 102 Q 142 110 142 124"/>
''')


def dinosaur():
    return _svg('''
<path d="M 62 132 L 62 96 C 62 72 84 62 106 66 C 128 70 140 84 142 104 L 142 132 Z"/>
<path d="M 78 96 L 78 78 M 92 92 L 92 74 M 106 90 L 106 72 M 120 92 L 120 76"/>
<circle cx="130" cy="84" r="3"/>
<path d="M 124 84 L 132 84 L 128 88 Z"/>
<path d="M 62 108 L 50 104 M 62 118 L 52 118 M 62 128 L 50 130"/>
<path d="M 76 132 L 72 146 M 92 132 L 90 146 M 108 132 L 110 146 M 124 132 L 128 146"/>
''')


def snail():
    return _svg('''
<circle cx="116" cy="86" r="30"/>
<path d="M 116 56 C 88 56 86 86 100 92 C 110 96 128 90 126 78 C 124 68 110 66 106 74"/>
<path d="M 60 128 C 60 110 78 108 92 114 C 102 118 104 130 94 132 C 84 134 76 126 82 120"/>
<path d="M 60 128 L 54 140"/>
<path d="M 66 116 L 56 112 M 72 112 L 64 104"/>
<path d="M 50 132 L 40 132"/>
''')


def crab():
    return _svg('''
<ellipse cx="100" cy="104" rx="34" ry="26"/>
<path d="M 68 92 C 56 80 44 84 46 94 C 48 102 60 104 68 98"/>
<path d="M 132 92 C 144 80 156 84 154 94 C 152 102 140 104 132 98"/>
<path d="M 68 98 L 48 104 M 132 98 L 152 104"/>
<path d="M 60 104 L 50 114 M 140 104 L 150 114"/>
<circle cx="88" cy="98" r="3"/><circle cx="112" cy="98" r="3"/>
<path d="M 96 112 L 96 126 M 104 112 L 104 126"/>
<path d="M 96 126 Q 100 130 104 126"/>
<path d="M 82 88 Q 100 82 118 88"/>
''')


def turtle():
    return _svg('''
<path d="M 100 74 C 58 74 52 100 56 116 C 60 128 84 132 100 132 C 116 132 140 128 144 116 C 148 100 142 74 100 74 Z"/>
<path d="M 100 76 L 100 130 M 78 78 Q 76 104 74 128 M 122 78 Q 124 104 126 128"/>
<path d="M 62 98 Q 80 94 100 94 Q 120 94 138 98"/>
<path d="M 62 112 Q 80 108 100 108 Q 120 108 138 112"/>
<path d="M 44 120 C 36 120 32 112 36 106"/>
<circle cx="38" cy="102" r="2.5"/>
<path d="M 44 120 C 52 134 64 138 72 134"/>
<path d="M 56 126 L 52 136 M 64 130 L 62 140"/>
''')


# ---------------------------------------------------------------------------
# 自然类
# ---------------------------------------------------------------------------
def flower():
    return _svg('''
<circle cx="100" cy="70" r="8"/>
<ellipse cx="100" cy="46" rx="8" ry="14"/>
<ellipse cx="100" cy="94" rx="8" ry="14"/>
<ellipse cx="76" cy="70" rx="14" ry="8"/>
<ellipse cx="124" cy="70" rx="14" ry="8"/>
<path d="M 100 78 L 100 140"/>
<ellipse cx="118" cy="132" rx="14" ry="8" transform="rotate(-30 118 132)"/>
<path d="M 100 102 Q 94 96 88 100"/>
''')


def tree():
    return _svg('''
<path d="M 100 90 L 100 160"/>
<path d="M 100 110 Q 84 96 84 80 M 100 110 Q 116 96 116 80"/>
<path d="M 88 116 Q 76 108 76 94 M 112 116 Q 124 108 124 94"/>
<path d="M 100 78 C 74 78 66 58 78 46 C 86 36 96 38 100 46 C 104 38 114 36 122 46 C 134 58 126 78 100 78 Z"/>
<path d="M 92 160 L 92 148 M 108 160 L 108 148"/>
''')


def sun():
    return _svg('''
<circle cx="100" cy="100" r="30"/>
<path d="M 100 56 L 100 44 M 100 144 L 100 156 M 56 100 L 44 100 M 144 100 L 156 100"/>
<path d="M 68 68 L 60 60 M 132 132 L 140 140 M 132 68 L 140 60 M 68 132 L 60 140"/>
''')


def moon():
    return _svg('''
<path d="M 122 62 C 94 58 70 78 70 106 C 70 134 94 152 122 146 C 110 138 102 124 102 106 C 102 88 110 72 122 62 Z"/>
<circle cx="58" cy="52" r="2.5"/><circle cx="46" cy="84" r="2.5"/><circle cx="64" cy="120" r="2"/>
<path d="M 138 32 L 142 42 L 152 46 L 142 50 L 138 60 L 134 50 L 124 46 L 134 42 Z"/>
''')


def star():
    return _svg('''
<path d="M 100 30 L 122 78 L 174 82 L 134 118 L 146 170 L 100 142 L 54 170 L 66 118 L 26 82 L 78 78 Z"/>
<circle cx="100" cy="100" r="3"/>
''')


def cloud():
    return _svg('''
<path d="M 64 132 C 42 132 34 116 46 104 C 40 88 54 74 70 78 C 78 60 104 58 114 74 C 130 68 146 80 142 96 C 156 106 148 132 130 132 Z"/>
''')


def rainbow():
    return _svg('''
<path d="M 40 140 A 60 60 0 0 1 160 140"/>
<path d="M 52 140 A 48 48 0 0 1 148 140"/>
<path d="M 64 140 A 36 36 0 0 1 136 140"/>
<path d="M 76 140 A 24 24 0 0 1 124 140"/>
<path d="M 88 140 A 12 12 0 0 1 112 140"/>
''')


def mushroom():
    return _svg('''
<path d="M 60 92 C 60 60 140 60 140 92 Z"/>
<path d="M 60 92 L 140 92 L 140 98 L 60 98 Z"/>
<path d="M 100 98 L 100 140"/>
<ellipse cx="84" cy="76" rx="5" ry="6"/>
<circle cx="110" cy="70" r="5"/>
<circle cx="124" cy="84" r="4"/>
<path d="M 100 140 Q 92 146 86 144 M 100 140 Q 108 146 114 144"/>
''')


def snowman():
    return _svg('''
<circle cx="100" cy="66" r="22"/>
<circle cx="100" cy="112" r="30"/>
<circle cx="93" cy="62" r="2.5"/><circle cx="107" cy="62" r="2.5"/>
<path d="M 94 72 Q 100 76 106 72"/>
<path d="M 100 88 L 100 100"/>
<circle cx="100" cy="108" r="3"/>
<path d="M 100 118 L 100 130"/>
<path d="M 78 112 L 62 106 M 122 112 L 138 106"/>
<path d="M 100 44 L 100 32"/>
<path d="M 84 30 Q 100 20 116 30"/>
<path d="M 74 32 L 52 28 M 126 32 L 148 28"/>
''')


# ---------------------------------------------------------------------------
# 食物类
# ---------------------------------------------------------------------------
def apple():
    return _svg('''
<path d="M 100 62 C 64 62 60 104 72 128 C 80 142 120 142 128 128 C 140 104 136 62 100 62 Z"/>
<path d="M 100 62 C 100 50 108 44 116 42"/>
<ellipse cx="122" cy="46" rx="10" ry="6" transform="rotate(30 122 46)"/>
<path d="M 84 82 Q 80 96 82 108 M 118 82 Q 122 96 120 108"/>
''')


def banana():
    return _svg('''
<path d="M 56 52 C 36 96 52 148 104 158 C 140 164 160 142 148 118 C 138 98 110 96 104 112"/>
<path d="M 56 52 C 62 40 70 40 76 48"/>
<path d="M 92 150 Q 88 138 92 128 M 110 154 Q 106 142 110 132"/>
''')


def watermelon():
    return _svg('''
<path d="M 48 96 A 52 52 0 0 0 152 96 Z"/>
<path d="M 48 96 A 52 52 0 0 0 152 96 L 152 108 L 48 108 Z"/>
<circle cx="78" cy="118" r="2.5"/><circle cx="98" cy="124" r="2.5"/><circle cx="118" cy="118" r="2.5"/><circle cx="138" cy="112" r="2.5"/>
<path d="M 96 96 L 102 88 M 104 96 L 110 88"/>
''')


def strawberry():
    return _svg('''
<path d="M 100 52 C 70 58 62 88 68 112 C 74 136 86 150 100 156 C 114 150 126 136 132 112 C 138 88 130 58 100 52 Z"/>
<path d="M 100 52 L 100 42"/>
<path d="M 100 42 Q 94 36 90 40 M 100 42 Q 106 36 110 40"/>
<circle cx="84" cy="86" r="2"/><circle cx="104" cy="98" r="2"/><circle cx="92" cy="116" r="2"/><circle cx="112" cy="80" r="2"/>
<circle cx="116" cy="106" r="2"/><circle cx="84" cy="130" r="2"/><circle cx="106" cy="134" r="2"/>
''')


def hamburger():
    return _svg('''
<path d="M 48 78 C 48 62 152 62 152 78 Z"/>
<path d="M 52 84 L 148 84 L 148 92 L 52 92 Z"/>
<path d="M 52 96 L 148 96 L 148 104 L 52 104 Z"/>
<path d="M 56 108 L 144 108 L 144 116 L 56 116 Z"/>
<path d="M 52 84 L 148 84 L 152 108 L 48 108 Z" stroke-dasharray="6 4"/>
<path d="M 48 122 C 48 138 152 138 152 122 Z"/>
''')


def icecream():
    return _svg('''
<path d="M 100 66 C 64 66 62 108 80 118 C 90 124 110 124 120 118 C 138 108 136 66 100 66 Z"/>
<path d="M 82 118 L 100 160 L 118 118"/>
<path d="M 88 104 L 94 98 M 106 106 L 112 100"/>
''')


def cake():
    return _svg('''
<path d="M 56 120 L 144 120 L 138 88 L 62 88 Z"/>
<path d="M 62 88 L 70 70 L 130 70 L 138 88"/>
<path d="M 56 128 L 144 128 L 144 136 L 56 136 Z"/>
<path d="M 66 104 L 78 104 M 88 104 L 100 104 M 110 104 L 122 104 M 130 104 L 136 104"/>
<path d="M 90 70 L 90 44 M 110 70 L 110 44"/>
<path d="M 90 48 Q 84 42 90 36 M 110 48 Q 116 42 110 36"/>
''')


def lollipop():
    return _svg('''
<circle cx="100" cy="84" r="40"/>
<path d="M 100 124 L 100 166"/>
<path d="M 66 84 A 34 34 0 0 1 100 50 A 34 34 0 0 1 134 84 A 34 34 0 0 1 100 118 A 34 34 0 0 1 66 84 Z" stroke-dasharray="10 8"/>
''')


# ---------------------------------------------------------------------------
# 物品类
# ---------------------------------------------------------------------------
def car():
    return _svg('''
<path d="M 44 118 L 44 96 C 44 88 52 82 60 82 L 78 82 L 92 62 C 96 56 104 54 110 54 L 136 54 C 146 54 154 62 156 72 L 158 82 L 162 84 C 168 88 168 96 164 100 L 160 102 C 162 108 160 116 154 118"/>
<path d="M 60 82 L 76 82 L 88 64 L 108 64 L 132 64 C 140 64 146 70 148 78 L 150 82"/>
<path d="M 96 82 L 100 64"/>
<circle cx="76" cy="118" r="12"/><circle cx="134" cy="118" r="12"/>
<circle cx="76" cy="118" r="4"/><circle cx="134" cy="118" r="4"/>
<path d="M 96 104 L 108 104"/>
''')


def airplane():
    return _svg('''
<path d="M 100 44 C 108 44 118 62 122 84 L 158 84 L 158 94 L 124 96 L 122 110 L 150 118 L 150 126 L 120 118 L 114 130 L 134 134 L 134 142 L 100 136 L 66 142 L 66 134 L 86 130 L 80 118 L 50 126 L 50 118 L 78 110 L 76 96 L 42 94 L 42 84 L 78 84 C 82 62 92 44 100 44 Z"/>
''')


def rocket():
    return _svg('''
<path d="M 100 36 C 116 52 124 72 124 92 L 124 130 L 76 130 L 76 92 C 76 72 84 52 100 36 Z"/>
<circle cx="100" cy="88" r="12"/>
<path d="M 76 130 L 76 136 L 124 136 L 124 130"/>
<path d="M 82 136 L 76 154 M 100 136 L 100 156 M 118 136 L 124 154"/>
<path d="M 76 96 L 60 86 M 124 96 L 140 86"/>
<path d="M 76 108 L 62 112 M 124 108 L 138 112"/>
''')


def house():
    return _svg('''
<path d="M 40 100 L 100 48 L 160 100"/>
<path d="M 52 94 L 52 158 L 148 158 L 148 94"/>
<path d="M 76 158 L 76 118 L 124 118 L 124 158"/>
<circle cx="100" cy="72" r="5"/>
<path d="M 40 158 L 160 158"/>
''')


def umbrella():
    return _svg('''
<path d="M 40 76 C 44 44 156 44 160 76 Z"/>
<path d="M 100 76 L 100 136"/>
<path d="M 100 136 Q 88 146 78 144"/>
<path d="M 60 76 L 60 66 M 100 76 L 100 66 M 140 76 L 140 66"/>
''')


def gift():
    return _svg('''
<path d="M 52 84 L 148 84 L 148 152 L 52 152 Z"/>
<path d="M 52 108 L 148 108"/>
<path d="M 100 84 L 100 152"/>
<path d="M 100 84 C 88 70 64 74 64 88 C 64 96 80 100 100 88"/>
<path d="M 100 84 C 112 70 136 74 136 88 C 136 96 120 100 100 88"/>
''')


def balloon():
    return _svg('''
<ellipse cx="100" cy="84" rx="34" ry="42"/>
<path d="M 100 126 L 100 170"/>
<path d="M 88 126 Q 84 132 88 138 M 112 126 Q 116 132 112 138"/>
<path d="M 66 84 A 34 34 0 0 1 100 50 A 34 34 0 0 1 134 84"/>
''')


def crown():
    return _svg('''
<path d="M 50 132 L 50 88 L 78 104 L 100 70 L 122 104 L 150 88 L 150 132 Z"/>
<path d="M 50 132 L 50 140 L 150 140 L 150 132"/>
<circle cx="100" cy="70" r="5"/>
''')


# ---------------------------------------------------------------------------
# 图形类
# ---------------------------------------------------------------------------
def heart():
    return _svg('''
<path d="M 100 156 C 36 108 44 52 76 46 C 92 42 100 56 100 64 C 100 56 108 42 124 46 C 156 52 164 108 100 156 Z"/>
''')


def smile():
    return _svg('''
<circle cx="100" cy="100" r="48"/>
<circle cx="80" cy="90" r="4"/><circle cx="120" cy="90" r="4"/>
<path d="M 76 114 Q 100 136 124 114"/>
''')


def music():
    return _svg('''
<path d="M 68 140 L 68 60 L 132 44 L 132 116"/>
<circle cx="56" cy="140" r="14"/><circle cx="120" cy="116" r="14"/>
<path d="M 82 60 L 118 50"/>
''')


def christmas_tree():
    return _svg('''
<path d="M 100 30 L 128 70 L 112 70 L 138 108 L 122 108 L 148 146 L 52 146 L 78 108 L 62 108 L 88 70 L 72 70 Z"/>
<path d="M 100 30 L 100 22"/>
<path d="M 92 24 L 108 24 M 96 18 L 104 18"/>
<path d="M 100 146 L 100 160"/>
<circle cx="82" cy="90" r="4"/><circle cx="116" cy="80" r="4"/><circle cx="100" cy="120" r="4"/>
''')


def robot():
    return _svg('''
<rect x="58" y="44" width="84" height="70" rx="10"/>
<path d="M 78 44 L 78 30 M 122 44 L 122 30"/>
<circle cx="78" cy="30" r="4"/><circle cx="122" cy="30" r="4"/>
<circle cx="84" cy="76" r="7"/><circle cx="116" cy="76" r="7"/>
<path d="M 90 98 L 110 98"/>
<path d="M 58 114 L 50 140 M 142 114 L 150 140"/>
<rect x="62" y="114" width="76" height="18" rx="6"/>
''')


def diamond():
    return _svg('''
<path d="M 100 24 L 160 80 L 100 176 L 40 80 Z"/>
<path d="M 40 80 L 160 80"/>
<path d="M 100 24 L 100 176"/>
<path d="M 100 24 L 78 80 L 100 176"/>
<path d="M 100 24 L 122 80 L 100 176"/>
''')


def bike():
    return _svg('''
<circle cx="64" cy="128" r="24"/><circle cx="140" cy="128" r="24"/>
<path d="M 64 128 L 64 96 L 104 76 L 140 128"/>
<path d="M 64 96 L 84 128 L 104 76"/>
<path d="M 64 128 L 84 128"/>
<circle cx="84" cy="128" r="4"/>
<path d="M 76 60 L 92 76 L 88 88"/>
''')


# ---------------------------------------------------------------------------
# 注册表：key -> (生成函数, 名称, 关键词, 类别)
# ---------------------------------------------------------------------------
MATERIALS = [
    ("cat", cat, "猫", ["猫", "猫咪", "小猫", "cat"], "动物"),
    ("dog", dog, "狗", ["狗", "小狗", "旺财", "dog"], "动物"),
    ("rabbit", rabbit, "兔子", ["兔子", "兔", "rabbit"], "动物"),
    ("bird", bird, "小鸟", ["鸟", "小鸟", "bird"], "动物"),
    ("butterfly", butterfly, "蝴蝶", ["蝴蝶", "butterfly"], "动物"),
    ("fish", fish, "鱼", ["鱼", "小鱼", "fish"], "动物"),
    ("bee", bee, "蜜蜂", ["蜜蜂", "小蜜蜂", "bee"], "动物"),
    ("frog", frog, "青蛙", ["青蛙", "frog"], "动物"),
    ("penguin", penguin, "企鹅", ["企鹅", "penguin"], "动物"),
    ("panda", panda, "熊猫", ["熊猫", "panda"], "动物"),
    ("elephant", elephant, "大象", ["大象", "elephant"], "动物"),
    ("giraffe", giraffe, "长颈鹿", ["长颈鹿", "giraffe"], "动物"),
    ("tiger", tiger, "老虎", ["老虎", "tiger"], "动物"),
    ("monkey", monkey, "猴子", ["猴子", "monkey"], "动物"),
    ("dinosaur", dinosaur, "恐龙", ["恐龙", "dinosaur"], "动物"),
    ("snail", snail, "蜗牛", ["蜗牛", "snail"], "动物"),
    ("crab", crab, "螃蟹", ["螃蟹", "crab"], "动物"),
    ("turtle", turtle, "乌龟", ["乌龟", "turtle"], "动物"),
    ("flower", flower, "花", ["花", "花朵", "flower"], "自然"),
    ("tree", tree, "树", ["树", "大树", "tree"], "自然"),
    ("sun", sun, "太阳", ["太阳", "sun"], "自然"),
    ("moon", moon, "月亮", ["月亮", "月", "moon"], "自然"),
    ("star", star, "星星", ["星星", "星", "star"], "自然"),
    ("cloud", cloud, "云朵", ["云", "云朵", "cloud"], "自然"),
    ("rainbow", rainbow, "彩虹", ["彩虹", "rainbow"], "自然"),
    ("mushroom", mushroom, "蘑菇", ["蘑菇", "mushroom"], "自然"),
    ("snowman", snowman, "雪人", ["雪人", "snowman"], "自然"),
    ("apple", apple, "苹果", ["苹果", "apple"], "食物"),
    ("banana", banana, "香蕉", ["香蕉", "banana"], "食物"),
    ("watermelon", watermelon, "西瓜", ["西瓜", "watermelon"], "食物"),
    ("strawberry", strawberry, "草莓", ["草莓", "strawberry"], "食物"),
    ("hamburger", hamburger, "汉堡", ["汉堡", "汉堡包", "hamburger"], "食物"),
    ("icecream", icecream, "冰淇淋", ["冰淇淋", "冰激凌", "icecream"], "食物"),
    ("cake", cake, "蛋糕", ["蛋糕", "cake"], "食物"),
    ("lollipop", lollipop, "棒棒糖", ["棒棒糖", "lollipop"], "食物"),
    ("car", car, "汽车", ["汽车", "车", "car"], "物品"),
    ("airplane", airplane, "飞机", ["飞机", "airplane", "airliner"], "物品"),
    ("rocket", rocket, "火箭", ["火箭", "rocket"], "物品"),
    ("house", house, "房子", ["房子", "小房子", "house"], "物品"),
    ("umbrella", umbrella, "雨伞", ["雨伞", "伞", "umbrella"], "物品"),
    ("gift", gift, "礼物", ["礼物", "礼盒", "gift"], "物品"),
    ("balloon", balloon, "气球", ["气球", "balloon"], "物品"),
    ("crown", crown, "皇冠", ["皇冠", "crown"], "物品"),
    ("heart", heart, "爱心", ["爱心", "心", "heart", "爱你"], "图形"),
    ("smile", smile, "笑脸", ["笑脸", "微笑", "smile", "开心"], "图形"),
    ("music", music, "音符", ["音符", "音乐", "music"], "图形"),
    ("christmas_tree", christmas_tree, "圣诞树", ["圣诞树", "christmas"], "图形"),
    ("robot", robot, "机器人", ["机器人", "robot"], "图形"),
    ("diamond", diamond, "钻石", ["钻石", "diamond"], "图形"),
    ("bike", bike, "自行车", ["自行车", "单车", "bike"], "图形"),
]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    index = {}
    for key, fn, name, keywords, category in MATERIALS:
        subdir = os.path.join(OUT_DIR, category)
        os.makedirs(subdir, exist_ok=True)
        rel = os.path.join(category, f"{key}.svg")
        path = os.path.join(OUT_DIR, rel)
        with open(path, "w", encoding="utf-8") as f:
            f.write(fn())
        index[key] = {"name": name, "keywords": keywords,
                      "category": category, "file": rel.replace(os.sep, "/")}
    with open(os.path.join(OUT_DIR, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
    print(f"已生成 {len(MATERIALS)} 个素材 -> {OUT_DIR}")


if __name__ == "__main__":
    main()
