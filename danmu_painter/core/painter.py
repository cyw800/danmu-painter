# -*- coding: utf-8 -*-
"""
弹幕绘画机器人 —— 核心流水线

触发规则（礼物→素材直画）：
  1. 观众在直播间刷出指定礼物
  2. 系统查 gift_rules 规则表，命中→直接画对应素材（无需等弹幕）
  3. 生成任务 -> 排队 -> 串口实时发给墙画机绘制

另外支持"直连模式"（direct_draw_enabled）：没刷礼物时弹幕也能直接触发，便于调试。
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass, field, asdict
from typing import Callable, List, Optional

from core.config import Config
from draw.gcode import (PaperSize, polylines_to_gcode, paper_border_gcode,
                        center_mark_gcode, save_gcode,
                        ALLOWED_PAPERS, SAFE_X_MIN, SAFE_X_MAX,
                        SAFE_Y_MIN, SAFE_Y_MAX, validate_gcode_bounds,
                        FIT_MARGIN_MM, MOTOR_Y_A4, MOTOR_Y_A3)
from draw.material import Material, load_materials, match_material
from draw.preview import polylines_to_svg
from serial_io.plotter import PlotterSerial, find_ports

log = logging.getLogger("painter")

# 任务状态
ST_QUEUED = "queued"       # 排队中
ST_DRAWING = "drawing"     # 正在画
ST_DONE = "done"           # 完成
ST_FAILED = "failed"       # 失败
ST_ABORTED = "aborted"     # 中止
ST_REJECTED = "rejected"   # 队列已满被拒

QUEUE_LIMIT = 10


@dataclass
class Job:
    id: str
    user: str = ""
    gift: str = ""
    command: str = ""
    material_key: str = ""
    material_name: str = ""
    paper: str = "A4"
    status: str = ST_QUEUED
    gcode_path: str = ""
    preview_svg: str = ""
    line_count: int = 0
    progress: int = 0           # 已画行数
    total_lines: int = 0
    error: str = ""
    created_at: float = 0.0
    started_at: float = 0.0
    finished_at: float = 0.0

    def as_dict(self):
        d = asdict(self)
        d["created_at"] = time.strftime("%H:%M:%S", time.localtime(self.created_at))
        d["started_at"] = time.strftime("%H:%M:%S", time.localtime(self.started_at)) if self.started_at else ""
        d["finished_at"] = time.strftime("%H:%M:%S", time.localtime(self.finished_at)) if self.finished_at else ""
        return d


class Painter:
    """弹幕绘画机器人核心。持有串口、任务队列、状态机。"""

    def __init__(self, config: Config, materials: Optional[List[Material]] = None):
        self.config = config
        self.materials = materials if materials is not None else load_materials()
        self.plotter = PlotterSerial(config.port, config.baud) if config.port else None
        self.on_event: Optional[Callable[[dict], None]] = None

        self.state = "idle"          # idle | armed | drawing
        self.state_msg = ""
        self._armed_until = 0.0
        self._armed_by = ""

        self._queue: deque[Job] = deque()
        self._history: List[Job] = []
        self._current: Optional[Job] = None
        self._lock = threading.RLock()
        self._serial_lock = threading.Lock()   # 串行化串口操作（home/微调），防止并发崩溃
        self._new_job = threading.Event()
        self._running = False
        self._worker: Optional[threading.Thread] = None
        self._abort_flag = threading.Event()

        self.out_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            config.out_dir,
        )
        os.makedirs(self.out_dir, exist_ok=True)

    # ------------------------------------------------------------------ 启动

    def start(self):
        if self._running:
            return
        self._running = True
        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="painter-worker")
        self._worker.start()
        log.info("Painter 启动，素材 %d 个", len(self.materials))
        self._emit("info", {"text": f"系统就绪，素材库 {len(self.materials)} 个"})

    def stop(self):
        self._running = False
        self._new_job.set()
        if self._worker:
            self._worker.join(timeout=5)
        if self.plotter:
            try:
                self.plotter.close()
            except Exception:
                pass

    # ------------------------------------------------------------------ 弹幕入口

    def on_gift(self, user: dict, gift_name: str, combo_count: int):
        """礼物事件：查 gift_rules 规则表，命中→直接画对应素材（规则直画）"""
        rules = getattr(self.config, 'gift_rules', [])
        if not rules:
            return
        rule = None
        for r in rules:
            if r.get('gift') == gift_name:
                rule = r
                break
        if not rule:
            return
        mat_key = rule.get('material_key', '')
        mat_name = rule.get('material_name', '')
        mat = None
        for m in self.materials:
            if m.key == mat_key:
                mat = m
                break
        if not mat:
            log.warning("礼物规则命中但素材不存在: %s → %s (key=%s)", gift_name, mat_name, mat_key)
            self._emit("info", {"text": f"礼物 {gift_name} 命中规则，但素材「{mat_name}」已不存在"})
            return
        nick = (user or {}).get("nick_name", "")
        paper = self.config.default_paper
        self._emit("gift_rule", {
            "user": nick, "gift": gift_name, "combo": combo_count,
            "material": mat_name,
            "msg": f"{nick or '观众'} 送出 {gift_name}，直接绘制「{mat_name}」",
        })
        log.info("礼物规则直画: %s 送出 %s → %s", nick, gift_name, mat_name)
        self.submit_job(mat, paper, user=nick, gift=gift_name,
                        command=f"礼物:{gift_name}→{mat_name}")

    def on_chat(self, user: dict, content: str):
        """弹幕事件：直连模式下匹配素材 -> 建任务"""
        content = (content or "").strip()
        if not content:
            return
        nick = (user or {}).get("nick_name", "")

        matched = match_material(content, self.materials)
        paper = self._detect_paper(content)

        with self._lock:
            can_trigger = self.config.direct_draw_enabled

        if not matched:
            self._emit("chat", {"user": nick, "content": content, "matched": False})
            return

        if not can_trigger:
            self._emit("chat", {"user": nick, "content": content, "matched": True,
                                "blocked": True,
                                "msg": "直连模式未开启，弹幕点画已忽略"})
            return

        job = self.submit_job(
            matched, paper, user=nick,
            gift="",
            command=content,
        )

    def _detect_paper(self, text: str) -> str:
        """弹幕里带 A3/a3 -> A3，否则默认画幅"""
        if re.search(r"(^|[^a-zA-Z])a3([^a-zA-Z]|$)", text.lower()):
            return "A3"
        if re.search(r"(^|[^a-zA-Z])a4([^a-zA-Z]|$)", text.lower()):
            return "A4"
        return self.config.default_paper

    # ------------------------------------------------------------------ 任务

    def submit_job(self, material: Material, paper: str = "A4",
                   user: str = "", gift: str = "", command: str = "") -> Optional[Job]:
        """生成 GCode 并入队。队列满返回 None。"""
        # V7.1 行程保护：机器只有 A4 行程，A3 及更大画幅会超出安全范围
        # 拉断拉线（2026-08-15 事故根因），任何入口都不允许
        paper = (paper or "A4").strip().upper()
        if paper not in ALLOWED_PAPERS:
            self._emit("rejected", {"msg": f"画幅 {paper} 超出机器行程（本机仅支持 "
                                          f"{'/'.join(ALLOWED_PAPERS)}），已拒绝"})
            log.warning("拒绝超行程画幅: %s", paper)
            return None
        with self._lock:
            if len(self._queue) >= QUEUE_LIMIT and self._current is not None:
                self._emit("rejected", {"msg": "队列已满，请稍后再试"})
                return None

            # 生成文件
            try:
                gcode, preview, line_count = self._build_files(material, paper)
            except Exception as e:
                log.exception("生成 GCode 失败")
                self._emit("error", {"text": f"生成 GCode 失败: {e}"})
                return None

            job = Job(
                id=uuid.uuid4().hex[:8],
                user=user, gift=gift, command=command,
                material_key=material.key, material_name=material.name,
                paper=paper, gcode_path=gcode, preview_svg=preview,
                line_count=line_count, total_lines=line_count,
                created_at=time.time(),
            )
            self._queue.append(job)
            # 若当前无任务，立刻唤醒工人
            if self._current is None:
                self._new_job.set()
            # 消耗激活状态（一次礼物对应一次点画）
            self.state = "idle"
            self._armed_until = 0
            self.state_msg = f"任务 {material.name}（{paper}）已入队"

        self._emit("job", {"type": "queued", "job": job.as_dict(),
                           "queue": self._queue_len()})
        log.info("任务入队: %s (%s) by %s", material.name, paper, user or "?")
        return job

    def _build_files(self, material: Material, paper: str):
        """素材 -> GCode + 预览 SVG，保存到 out/
        svg 素材：折线 -> 标定缩放生成 GCode
        nc  素材：原样复制 GCode（不缩放不偏移，坐标由 nc 文件本身决定）"""
        ps = PaperSize.from_name(paper)
        if material.format == "nc":
            gcode_text = material.gcode_text()
            # 清理 nc 文件中固件不认识的装饰行：% 分界符、; 注释、() 注释、空行
            clean_lines = []
            for ln in gcode_text.splitlines():
                s = ln.strip()
                if not s or s.startswith(("%", ";", "/", "(")):
                    continue
                clean_lines.append(s)
            # 自动适配：等比缩放到纸张内（四周留 FIT_MARGIN_MM 空白）并居中
            clean_lines = self._fit_nc_to_paper(
                clean_lines, ps.width, ps.height, FIT_MARGIN_MM)
            # NC 缩放微调：按 nc_scale 比例再缩放（默认 1.0 不缩放）
            nc_scale = float(getattr(self.config, "nc_scale", 1.0) or 1.0)
            if nc_scale != 1.0:
                clean_lines = self._scale_nc_lines(clean_lines, nc_scale)
            gcode_text = "\n".join(clean_lines)
            # 占位预览：nc 素材无法从折线生成 SVG，用文字说明
            preview = (
                '<svg xmlns="http://www.w3.org/2000/svg" width="300" height="400" '
                'viewBox="0 0 300 400"><rect width="300" height="400" fill="#fafbfd"/>'
                '<text x="150" y="170" text-anchor="middle" font-size="16" fill="#666">'
                'NC 素材（GCode）</text>'
                f'<text x="150" y="200" text-anchor="middle" font-size="14" fill="#999">{material.name}</text>'
                '<text x="150" y="230" text-anchor="middle" font-size="11" fill="#bbb">'
                f'绘制时按 {nc_scale * 100:.0f}% 缩放居中</text></svg>'
            )
        else:
            polylines = material.load_polylines()
            gcode_text = polylines_to_gcode(
                polylines, ps.width, ps.height, margin_mm=FIT_MARGIN_MM,
                offset_x_mm=self.config.home_x_mm,
                offset_y_mm=self.config.home_y_mm,
                scale_x=self.config.scale_x,
                scale_y=self.config.scale_y,
                draw_scale=self.config.draw_scale,
            )
            preview = polylines_to_svg(polylines)
        # 机器物理是水平镜像映射（X 轴左右反），软件层统一翻转 X 补偿
        gcode_text = self._mirror_gcode_x(gcode_text)
        safe = re.sub(r"[^\w\u4e00-\u9fff]+", "_", material.name)[:20]
        fname = f"{safe}_{paper}_{uuid.uuid4().hex[:4]}"
        # V7.1 行程保护：生成后必须校验所有坐标在软限位安全盒内
        # （防超大 NC 素材/比例配置错误把笔架拉出行程拉断拉线）
        # A3 拉线更长，电机到纸中心距离 260mm，Y 安全上限相应放宽
        motor_y = MOTOR_Y_A3 if paper == "A3" else MOTOR_Y_A4
        bad = validate_gcode_bounds(gcode_text, motor_y_mm=motor_y)
        if bad:
            raise ValueError(f"素材坐标超出机器安全行程，已拒绝：\n{bad}")
        gcode_path = save_gcode(gcode_text, os.path.join(self.out_dir, "gcode", fname + ".gcode"))
        preview_path = os.path.join(self.out_dir, "preview", fname + ".svg")
        os.makedirs(os.path.dirname(preview_path), exist_ok=True)
        with open(preview_path, "w", encoding="utf-8") as f:
            f.write(preview)
        line_count = len([ln for ln in gcode_text.splitlines() if ln.strip() and not ln.strip().startswith("(")])
        return gcode_path, preview, line_count

    @staticmethod
    def _mirror_gcode_x(gcode_text: str) -> str:
        """对 GCode 每行坐标做水平镜像：X -> -X，Y 不变。
        机器物理上是水平镜像映射（X 轴左右反，18:20 狗旋转180°头朝下 + 21:40 关羽交换横躺头朝左 两锚点反推），
        软件层统一翻转 X 补偿。只翻转含 X 坐标的 G0/G1 行，纯 Z 抬笔行、注释等原样保留。"""
        def _fmt(v):
            s = f"{(-v):.3f}".rstrip("0").rstrip(".")
            return "0" if s in ("-0", "") else s
        out = []
        for ln in gcode_text.splitlines():
            xm = re.search(r"X(-?[0-9]*\.?[0-9]+)", ln)
            if xm:
                x = float(xm.group(1))
                ln = re.sub(r"X-?[0-9]*\.?[0-9]+", "X" + _fmt(x), ln, count=1)
            out.append(ln)
        return "\n".join(out) + "\n"

    @staticmethod
    def _scale_nc_lines(lines, scale: float):
        """把 NC 文本行中的所有 X/Y 坐标以坐标中心为基准缩放。
        保持画面居中：先算所有坐标的包围盒中心，再 (v - center) * scale。
        只改坐标数字，指令、Z 抬笔等其余内容原样保留。"""
        if scale <= 0 or scale == 1.0:
            return lines
        import re as _re
        xs, ys = [], []
        for ln in lines:
            for m in _re.finditer(r"[XY]-?[0-9]*\.?[0-9]+", ln):
                tok = m.group(0)
                val = float(tok[1:])
                if tok[0] == "X":
                    xs.append(val)
                else:
                    ys.append(val)
        if not xs or not ys:
            return lines  # 没有坐标的 NC（纯 M 指令），不缩放
        cx = (min(xs) + max(xs)) / 2.0
        cy = (min(ys) + max(ys)) / 2.0

        def _rep(m):
            tok = m.group(0)
            val = float(tok[1:])
            center = cx if tok[0] == "X" else cy
            new_val = (val - center) * scale
            # 保留 3 位小数，负零归一
            s = f"{new_val:.3f}".rstrip("0").rstrip(".")
            if s in ("-0", ""):
                s = "0"
            return tok[0] + s

        return [_re.sub(r"[XY]-?[0-9]*\.?[0-9]+", _rep, ln) for ln in lines]

    @staticmethod
    def _fit_nc_to_paper(lines, paper_w: float, paper_h: float,
                         margin_mm: float = FIT_MARGIN_MM):
        """把 NC 坐标等比缩放到纸张内（四周留 margin 空白）并居中。
        只缩放 + 平移 X/Y 坐标，Z 抬落笔、G/M 指令等其余内容原样保留。
        若图本身比可用区小，则保持原尺寸不放大（仅居中）。"""
        xs, ys = [], []
        for ln in lines:
            for m in re.finditer(r"[XY](-?[0-9]*\.?[0-9]+)", ln):
                if m.group(0)[0] == "X":
                    xs.append(float(m.group(1)))
                else:
                    ys.append(float(m.group(1)))
        if not xs or not ys:
            return lines  # 没有坐标，不处理
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        content_w = max_x - min_x
        content_h = max_y - min_y
        avail_w = paper_w - margin_mm * 2
        avail_h = paper_h - margin_mm * 2
        # 等比缩放；图比可用区小时不放大（保持原尺寸）
        scale = 1.0
        if content_w > 0 and content_h > 0:
            scale = min(avail_w / content_w, avail_h / content_h, 1.0)
        # 包围盒中心
        cx = (min_x + max_x) / 2.0
        cy = (min_y + max_y) / 2.0

        def _rep(m):
            tok = m.group(0)
            v = float(tok[1:])
            center = cx if tok[0] == "X" else cy
            new_v = (v - center) * scale   # 平移居中后缩放 → 中心对齐 (0,0)
            s = f"{new_v:.3f}".rstrip("0").rstrip(".")
            if s in ("-0", ""):
                s = "0"
            return tok[0] + s

        return [re.sub(r"[XY]-?[0-9]*\.?[0-9]+", _rep, ln) for ln in lines]

    @staticmethod
    def _rotate_nc_ccw(lines):
        """NC 坐标逆时针（向左）旋转 90°：(x, y) -> (-y, x)。
        用于修正关二爷等原厂 gcode 与固件 X/Y 方向差 90°（画出来横躺）的问题。"""
        def _fmt(v):
            s = f"{v:.3f}".rstrip("0").rstrip(".")
            return "0" if s in ("-0", "") else s
        out = []
        for ln in lines:
            xm = re.search(r"X(-?[0-9]*\.?[0-9]+)", ln)
            ym = re.search(r"Y(-?[0-9]*\.?[0-9]+)", ln)
            if xm and ym:
                x = float(xm.group(1))
                y = float(ym.group(1))
                nx = -y
                ny = x
                ln = re.sub(r"X-?[0-9]*\.?[0-9]+", "X" + _fmt(nx), ln, count=1)
                ln = re.sub(r"Y-?[0-9]*\.?[0-9]+", "Y" + _fmt(ny), ln, count=1)
            out.append(ln)
        return out

    def submit_calibration(self, paper: str = "", mode: str = "border",
                           x_mm: float = None, y_mm: float = None):
        """提交校准任务。
        mode="border"：画当前画幅的边界矩形 + 中心十字（核对绘图区与纸张对齐）。
        mode="center"：只在当前绘图中心画一个 1cm 圆 + 十字定位点
        （标定用：量圆心到纸中心的距离 = 应填的 draw_offset_x/y）。
        x_mm/y_mm：定位点位置覆盖（None=用 config 的 draw_offset），可同纸多点位测试。"""
        paper = (paper or self.config.default_paper).strip().upper()
        # V7.1 行程保护：校准任务同样禁止超行程画幅
        if paper not in ALLOWED_PAPERS:
            log.warning("拒绝超行程画幅: %s", paper)
            return None
        ps = PaperSize.from_name(paper)
        if mode == "center":
            ox = self.config.home_x_mm if x_mm is None else x_mm
            oy = self.config.home_y_mm if y_mm is None else y_mm
            gcode_text = center_mark_gcode(
                diameter_mm=10, cross_half_mm=20,
                offset_x_mm=ox,
                offset_y_mm=oy,
                scale_x=self.config.scale_x,
                scale_y=self.config.scale_y,
            )
            label, name = f"中心定位点 {paper}", f"{paper} 中心定位点"
        else:
            gcode_text = paper_border_gcode(
                ps.width, ps.height, margin_mm=10,
                offset_x_mm=self.config.home_x_mm,
                offset_y_mm=self.config.home_y_mm,
                scale_x=self.config.scale_x,
                scale_y=self.config.scale_y,
            )
            label, name = f"校准边框 {paper}", f"{paper} 校准边框"
        fname = f"calibration_{mode}_{paper}_{uuid.uuid4().hex[:4]}"
        # 机器物理是水平镜像映射，校准 gcode 也统一翻转 X 补偿（与素材绘制一致）
        gcode_text = self._mirror_gcode_x(gcode_text)
        # V7.1 行程保护：校准 GCode 也过安全盒校验
        motor_y = MOTOR_Y_A3 if paper == "A3" else MOTOR_Y_A4
        bad = validate_gcode_bounds(gcode_text, motor_y_mm=motor_y)
        if bad:
            log.warning("校准 GCode 超出行程，已拒绝:\n%s", bad)
            return None
        gcode_path = save_gcode(gcode_text, os.path.join(self.out_dir, "gcode", fname + ".gcode"))
        line_count = len([ln for ln in gcode_text.splitlines()
                          if ln.strip() and not ln.strip().startswith("(")])
        job = Job(
            id=uuid.uuid4().hex[:8],
            user="校准", gift="手动", command=label,
            material_key="__calibration__", material_name=name,
            paper=paper, gcode_path=gcode_path, preview_svg="",
            line_count=line_count, total_lines=line_count,
            created_at=time.time(),
        )
        with self._lock:
            self._queue.append(job)
            if self._current is None:
                self._new_job.set()
        self._emit("job", {"type": "queued", "job": job.as_dict(),
                           "queue": self._queue_len()})
        log.info("校准任务入队: %s (home %.1f, %.1f)",
                 paper, self.config.home_x_mm, self.config.home_y_mm)
        return job

    def abort_current(self, go_home: bool = True):
        """请求中止当前任务（当前行画完后停止）。
        go_home=True: 停止后抬笔归位；False: 停止后笔留在当前位置（仅抬笔）
        顺序：先置 _abort 标志，画图线程的 _send_cmd 等待循环感知到后
        **由画图线程自己**发 M109 急停打断固件长线段，然后抛 InterruptedError
        进入 finally 归位。绝不在本线程直接写串口——pyserial 在 Windows 上
        多线程并发读写会 ctypes 崩溃（byref() argument must be a ctypes instance），
        这是之前快速连点方向按钮触发 Segfault 的根因。"""
        self._abort_flag.set()
        if self.plotter:
            try:
                self.plotter.abort(no_home=not go_home)
            except Exception:
                pass

    def calibrate(self, x_mm: float, y_mm: float) -> bool:
        """校准坐标系：告知固件"笔架当前物理位置 = (x_mm, y_mm)"（M111，只记录不移动）。
        用于手动归位/换纸后重建坐标系，之后所有移动都基于该点计算。
        同时更新 config 的归位点坐标。"""
        # 注意：先发命令、成功后更新 config；失败不落盘，避免配置与实际不一致。
        # 失败时绝不自动重连重试：重连会触发 Arduino 复位导致位置丢失（机器无位置
        # 传感器），固件以为笔架在原点、实际在别处，从错误位置盲动会拉断拉线。
        with self._serial_lock:
            ok = self._try_calibrate(x_mm, y_mm)
            if not ok:
                log.warning("校准失败：不自动重连重试。请检查 COM 串口是否被其他程序"
                            "（如另一个服务器实例、串口调试工具）占用，排除后重新点校准。")
                return False
        self.config.home_x_mm = round(x_mm, 1)
        self.config.home_y_mm = round(y_mm, 1)
        self.config.save()
        return True

    def _try_calibrate(self, x_mm: float, y_mm: float) -> bool:
        """单次校准尝试：确保串口已连接，发送 M111。"""
        if not self.plotter or not self.plotter.connected:
            candidates = [self.config.port] if self.config.port else []
            for port in find_ports():
                if port not in candidates:
                    candidates.append(port)
            chosen = None
            for port in candidates:
                if PlotterSerial.probe(port, self.config.baud):
                    chosen = port
                    break
            if not chosen:
                return False
            self.plotter = PlotterSerial(chosen, self.config.baud)
            if not self.plotter.open():
                return False
        try:
            ack = self.plotter.calibrate(x_mm, y_mm)
            log.info("校准完成: 笔架位置设为 (%s, %s) → %s", x_mm, y_mm, ack)
            return True
        except Exception as e:
            log.warning("校准失败: %s", e)
            return False

    def home(self, beep: bool = True) -> bool:
        """抬笔归位（独立调用，不依赖任务）。可在任何时候调用。
        beep=False 时不发蜂鸣（用于微调时避免每次都响）。
        失败时绝不自动重连重试：重连会触发 Arduino 复位导致位置丢失（机器无位置
        传感器），从错误位置盲动会拉断拉线。失败请排查串口占用后手动重试。"""
        with self._serial_lock:
            return self._try_home(beep)

    def _try_home(self, beep: bool) -> bool:
        """单次归位尝试：确保串口已连接，发送归位指令。"""
        if not self.plotter or not self.plotter.connected:
            candidates = [self.config.port] if self.config.port else []
            for port in find_ports():
                if port not in candidates:
                    candidates.append(port)
            chosen = None
            for port in candidates:
                if PlotterSerial.probe(port, self.config.baud):
                    chosen = port
                    break
            if not chosen:
                return False
            self.plotter = PlotterSerial(chosen, self.config.baud)
            if not self.plotter.open():
                return False
        try:
            self.plotter.home(self.config.home_x_mm, self.config.home_y_mm)
            if beep:
                try:
                    self.plotter._send_cmd("M120")
                except Exception:
                    pass
            log.info("手动归位完成")
            return True
        except Exception as e:
            log.warning("归位指令失败: %s", e)
            return False

    # ------------------------------------------------------------------ 工人线程

    def _worker_loop(self):
        while self._running:
            self._new_job.wait(timeout=1.0)
            self._new_job.clear()

            with self._lock:
                if self._current is None and self._queue:
                    self._current = self._queue.popleft()

            if self._current is None:
                continue

            job = self._current
            job.status = ST_DRAWING
            job.started_at = time.time()
            self.state = "drawing"
            self.state_msg = f"正在绘制：{job.material_name}（{job.paper}）"
            self._emit("job", {"type": "start", "job": job.as_dict()})
            log.info("开始绘制 %s (%s)", job.material_name, job.paper)

            ok = False
            try:
                ok = self._draw_job(job)
            except Exception as e:
                log.exception("绘制异常")
                job.error = str(e)

            job.finished_at = time.time()
            with self._lock:
                job.status = ST_DONE if ok else (ST_ABORTED if self._abort_flag.is_set() else ST_FAILED)
                self._history.append(job)
                if len(self._history) > 100:
                    self._history = self._history[-100:]
                self._current = None
                self._abort_flag.clear()
                self.state = "idle"
                self.state_msg = f"完成：{job.material_name}"

            self._emit("job", {"type": "end", "job": job.as_dict()})
            self._persist_history()

    def _draw_job(self, job: Job) -> bool:
        """通过串口逐行发送 GCode。自动探测/连接串口。"""
        if self.plotter is None or not self.plotter.connected:
            # 优先用配置的端口；否则逐个快速探测，谁握手成功用谁
            candidates = [self.config.port] if self.config.port else []
            for port in find_ports():
                if port not in candidates:
                    candidates.append(port)
            chosen = None
            for port in candidates:
                if PlotterSerial.probe(port, self.config.baud):
                    chosen = port
                    break
            if not chosen:
                job.error = "未找到墙画机固件串口（请检查 USB 连接与固件版本）"
                log.error("串口探测失败，候选: %s", candidates)
                return False
            self.plotter = PlotterSerial(chosen, self.config.baud)
            if not self.plotter.open():
                job.error = f"串口 {chosen} 打开/握手失败"
                return False
            self.config.port = chosen
            try:
                self.config.save()
            except Exception as e:
                # 保存端口号失败不影响画图（如沙箱限制写 config.json），仅记录
                log.warning("保存端口配置失败（不影响画图）: %s", e)
            log.info("已连接串口 %s", chosen)

        with open(job.gcode_path, "r", encoding="utf-8-sig") as f:
            gcode = f.read()

        # 进度节流：百分比变化才广播（长任务可能几万行，逐行广播会拖垮前后端）
        last_pct = -1

        def prog(done: int, total: int):
            nonlocal last_pct
            job.progress = done
            job.total_lines = total
            pct = int(done * 100 / total) if total else 100
            if pct == last_pct:
                return
            last_pct = pct
            d = job.as_dict()
            d["preview_svg"] = ""   # progress 事件不带预览图，减小消息体积
            self._emit("job", {"type": "progress", "job": d})

        # 画图全程持有 _serial_lock：串口操作串行化，
        # 期间 /api/home、/api/home_adjust 会在锁上排队等画完再执行（不会并发崩溃）
        with self._serial_lock:
            # 绘制前按画幅设置电机到笔距离（A4=161/A3=260），
            # 固件 IK 据此计算绳长，否则 A3 会因垂距错而严重畸变
            motor_y = MOTOR_Y_A3 if job.paper == "A3" else MOTOR_Y_A4
            try:
                self.plotter.set_motor_distance(motor_y)
            except Exception as e:
                log.warning("设置电机距离失败（继续用固件默认值）: %s", e)
            return self.plotter.draw_gcode(
                gcode, progress_cb=prog, abort_event=self._abort_flag,
                home_x_mm=self.config.home_x_mm,
                home_y_mm=self.config.home_y_mm,
            )

    # ------------------------------------------------------------------ 查询

    def _queue_len(self) -> int:
        with self._lock:
            return len(self._queue)

    def remove_queue_jobs(self, ids: List[str]) -> int:
        """从等待队列中删除指定任务（只删未开始的排队任务，不影响绘制中的任务）"""
        with self._lock:
            idset = set(ids)
            before = len(self._queue)
            self._queue = deque(j for j in self._queue if j.id not in idset)
            removed = before - len(self._queue)
        if removed:
            self._emit("info", {"text": f"已删除 {removed} 个排队任务"})
        return removed

    def get_state(self) -> dict:
        with self._lock:
            queue = [j.as_dict() for j in self._queue]
            current = self._current.as_dict() if self._current else None
            history = [j.as_dict() for j in self._history[-20:]]
        # 绘制剩余时间估算（当前任务）：按已画行数线性外推
        if current is not None and self._current is not None:
            cur = self._current
            total = cur.total_lines or cur.line_count or 0
            done = cur.progress or 0
            eta = 0
            if cur.started_at and done > 0 and total > done:
                elapsed = time.time() - cur.started_at
                eta = int(elapsed * (total - done) / done)
            current["eta_seconds"] = eta
        # 激活倒计时
        remain = 0
        if self.state == "armed":
            remain = max(0, int(self._armed_until - time.time()))
            if remain == 0:
                self.state = "idle"
                self.state_msg = ""
        return {
            "state": self.state,
            "state_msg": self.state_msg,
            "armed_by": self._armed_by if self.state == "armed" else "",
            "armed_remain": remain,
            "current": current,
            "queue": queue,
            "history": history,
            "port": self.plotter.port if self.plotter else self.config.port,
            "connected": bool(self.plotter and self.plotter.connected),
            "materials": len(self.materials),
            "queue_limit": QUEUE_LIMIT,
        }

    def _persist_history(self):
        try:
            path = os.path.join(self.out_dir, "jobs.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump([j.as_dict() for j in self._history[-50:]], f,
                          ensure_ascii=False, indent=2)
        except Exception:
            pass

    # ------------------------------------------------------------------ 事件

    def _emit(self, kind: str, data: dict):
        if self.on_event:
            try:
                self.on_event({"kind": kind, "time": time.strftime("%H:%M:%S"),
                               **data})
            except Exception:
                log.exception("事件回调异常")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    cfg = Config.load()
    p = Painter(cfg)
    p.on_event = lambda e: print("[event]", e)
    p.start()
    # 自测：模拟礼物 + 弹幕
    p.on_gift({"nick_name": "测试观众"}, "小心心", 3)
    p.on_chat({"nick_name": "测试观众"}, "画一只猫")
    time.sleep(2)
    print(json.dumps(p.get_state(), ensure_ascii=False, indent=2))
    p.stop()
