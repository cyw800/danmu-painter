# -*- coding: utf-8 -*-
"""
弹幕绘画机器人 —— FastAPI 后端

提供：
  - REST API：状态 / 配置 / 素材 / 串口 / 测试绘制 / 素材导入
  - WebSocket /ws：实时事件流（弹幕、礼物、任务进度）
  - 抖音直播间直连的启停控制

启动：python web/server.py  （默认 http://127.0.0.1:8000）
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from typing import List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import Config
from core.painter import Painter
from danmaku.douyin_live import DouyinLiveClient
from draw.material import Material, load_materials
from serial_io.plotter import PlotterSerial, find_ports

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
log = logging.getLogger("server")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_STATIC = os.path.join(ROOT, "web", "static")
MATERIALS_DIR = os.path.join(ROOT, "static", "materials")
INDEX_FILE = os.path.join(MATERIALS_DIR, "index.json")

app = FastAPI(title="弹幕绘画机器人", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

# 全局单例
config = Config.load()
painter = Painter(config)
painter.start()
douyin: Optional[DouyinLiveClient] = None

# 抖音登录进程（subprocess）
_login_process: Optional[subprocess.Popen] = None
_login_cookie_file: Optional[str] = None

# WebSocket 客户端集合
ws_clients: set = set()
_loop: Optional[asyncio.AbstractEventLoop] = None


def broadcast(event: dict):
    """把 painter 事件推给所有网页客户端（线程安全）"""
    if _loop is None or not ws_clients:
        return
    try:
        msg = json.dumps(event, ensure_ascii=False)
        for ws in list(ws_clients):
            asyncio.run_coroutine_threadsafe(ws.send_text(msg), _loop)
    except Exception:
        pass


def safe_broadcast(kind: str, data: dict):
    try:
        broadcast({"kind": kind, "time": time.strftime("%H:%M:%S"), **data})
    except Exception:
        pass


painter.on_event = broadcast


# ---------------------------------------------------------------- 基础 API

@app.get("/api/state")
def get_state():
    return painter.get_state()


class QueueDeleteBody(BaseModel):
    ids: List[str] = []


@app.post("/api/queue/delete")
def queue_delete(body: QueueDeleteBody):
    """删除排队中的任务（只删未开始的，不影响当前绘制）"""
    removed = painter.remove_queue_jobs(body.ids)
    return {"removed": removed}


@app.get("/api/config")
def get_config():
    return config.as_dict()


class ConfigUpdate(BaseModel):
    data: dict


@app.post("/api/config")
def update_config(body: ConfigUpdate):
    global config, painter
    for k, v in body.data.items():
        if hasattr(config, k):
            setattr(config, k, v)
    config.save()
    # 触发礼物/直连开关实时生效
    safe_broadcast("info", {"text": "配置已保存"})
    return config.as_dict()


@app.get("/api/materials")
def list_materials():
    mats = load_materials()
    return {
        "count": len(mats),
        "materials": [m.as_dict() for m in mats],
    }


class MaterialBody(BaseModel):
    material: str
    paper: str = "A4"


@app.post("/api/test_draw")
def test_draw(body: MaterialBody):
    """手动触发一次绘制（不依赖弹幕），用于调试/演示"""
    mats = {m.key: m for m in load_materials()}
    m = mats.get(body.material)
    if not m:
        return JSONResponse({"ok": False, "error": f"素材不存在: {body.material}"}, 404)
    job = painter.submit_job(m, paper=body.paper, user="手动测试", gift="手动")
    return {"ok": job is not None, "job": job.as_dict() if job else None}


class CalibBody(BaseModel):
    paper: str = ""
    mode: str = "border"   # border=校准边框 | center=中心定位点(1cm圆)
    x_mm: Optional[float] = None   # 定位点 X 覆盖（不传用 config 偏移）
    y_mm: Optional[float] = None   # 定位点 Y 覆盖（不传用 config 偏移）


@app.post("/api/calibration_draw")
def calibration_draw(body: CalibBody):
    """校准绘制：mode=border 画纸张边界矩形+十字；mode=center 画中心定位点（1cm 圆）
    可传 x_mm/y_mm 指定位置，便于同一张纸多处测试、避免换纸"""
    mode = body.mode if body.mode in ("border", "center") else "border"
    job = painter.submit_calibration(body.paper or config.default_paper, mode=mode,
                                     x_mm=body.x_mm, y_mm=body.y_mm)
    return {"ok": job is not None, "job": job.as_dict() if job else None}


class AbortBody(BaseModel):
    action: str = "home"   # "home"=停止并归位 | "stay"=停止但笔不动


@app.post("/api/abort")
def abort_draw(body: AbortBody = None):
    """中止当前绘制。action=home: 停止并抬笔归位；action=stay: 停止但笔留在当前位置"""
    go_home = not (body and body.action == "stay")
    painter.abort_current(go_home=go_home)
    return {"ok": True, "action": "home" if go_home else "stay"}


@app.post("/api/home")
def home_plotter():
    """抬笔归位（独立调用，任何时候可用）。
    画图进行中调用会在串口锁上排队，等当前任务结束（含自动归位）后立即执行，
    不再返回 409 拒绝 —— 避免"终止绘画后马上点归位被拒、看起来没反应"。"""
    ok = painter.home()
    result = {"ok": ok}
    if not ok:
        result["error"] = "串口连接失败，请检查 USB 线是否插好"
    return result


class HomeAdjustBody(BaseModel):
    dx: float = 0.0
    dy: float = 0.0


class CalibrateBody(BaseModel):
    x: float
    y: float


@app.post("/api/calibrate")
def calibrate_plotter(body: CalibrateBody):
    """校准坐标系：告知固件"笔架当前物理位置 = (x, y)"（M111，只记录不移动）。
    手动把笔架摆到纸面某点后调用，固件从此按该点计算所有移动，重建坐标系。"""
    if body.x < -130 or body.x > 130 or body.y < -230 or body.y > 141:
        return {"ok": False, "error": f"校准点超出机器安全行程: X{body.x} Y{body.y}"}
    ok = painter.calibrate(body.x, body.y)
    result = {"ok": ok, "home_x_mm": config.home_x_mm, "home_y_mm": config.home_y_mm}
    if not ok:
        result["error"] = "串口连接失败，请检查 USB 线是否插好"
    return result


@app.post("/api/home_adjust")
def home_adjust(body: HomeAdjustBody):
    """微调归位坐标并立即移动笔到新位置（不蜂鸣，方便连续点）。
    dx/dy 为偏移量（mm），正X=右、正Y=上。
    画图进行中调用会在串口锁上排队：先更新坐标，等当前任务结束后笔再移动
    （画图时禁止并发写串口，这是防止数据错乱的串行化手段）。"""
    config.home_x_mm = round(config.home_x_mm + body.dx, 1)
    config.home_y_mm = round(config.home_y_mm + body.dy, 1)
    config.save()
    ok = painter.home(beep=False)
    result = {"ok": ok, "home_x_mm": config.home_x_mm, "home_y_mm": config.home_y_mm}
    if not ok:
        result["error"] = "串口连接失败，请检查 USB 线是否插好"
    return result


class SimulateBody(BaseModel):
    type: str = "chat"     # chat | gift
    user: str = "演示观众"
    content: str = "画一只猫"
    gift: str = "小心心"
    combo: int = 1


@app.post("/api/simulate")
def simulate(body: SimulateBody):
    """无直播间时模拟弹幕/礼物，用于演示与调试"""
    if body.type == "gift":
        safe_broadcast("douyin", {"type": "gift", "user": body.user, "gift": body.gift, "combo": body.combo})
        painter.on_gift({"nick_name": body.user}, body.gift, body.combo)
        return {"ok": True, "event": "gift"}
    safe_broadcast("douyin", {"type": "chat", "user": body.user, "content": body.content})
    painter.on_chat({"nick_name": body.user}, body.content)
    return {"ok": True, "event": "chat"}


@app.get("/api/ports")
def ports():
    """枚举串口 + 快速探测墙画机"""
    results = []
    for port in find_ports():
        results.append({
            "port": port,
            "plotter": PlotterSerial.probe(port, config.baud),
        })
    return {"ports": results}


@app.post("/api/upload_material")
async def upload_material(file: UploadFile = File(...), keywords: str = Form(""),
                          category: str = Form(""), name: str = Form("")):
    """上传素材入库。支持两种格式：
    - 图片（AI 生图 / 线稿）-> 转为可绘制 SVG 素材
    - .nc / .gcode 文件 -> 原样保存为 GCode 素材（坐标由文件本身决定）
    name 可选：自定义文件名（作为素材名与 key）；留空用上传文件原名。
    category 可选：指定素材分类（默认"自定义"）。"""
    raw = await file.read()
    fname = file.filename or "custom"
    ext = os.path.splitext(fname)[1].lower()

    # 自定义文件名：去非法字符（保留中文/字母/数字/-_），防路径穿越
    if name and name.strip():
        base = re.sub(r"[^\w\u4e00-\u9fff\-_]+", "_", name.strip()).strip("_")
    else:
        base = re.sub(r"[^\w\u4e00-\u9fff\-_]+", "_", os.path.splitext(fname)[0]).strip("_")
    base = base[:40] or "custom"
    try:
        custom_dir = os.path.join(MATERIALS_DIR, "custom")
        os.makedirs(custom_dir, exist_ok=True)
        index = {}
        if os.path.exists(INDEX_FILE):
            with open(INDEX_FILE, "r", encoding="utf-8") as f:
                index = json.load(f)
        # key 唯一化：重名自动加序号
        key = base
        n = 1
        while key in index:
            n += 1
            key = f"{base}_{n}"

        kw = [base] + [k.strip() for k in keywords.split(",") if k.strip()]
        cat = (category or "").strip() or "自定义"

        # ---- NC / GCode 素材：原样保存 ----
        if ext in (".nc", ".gcode", ".gc", ".tap"):
            text = raw.decode("utf-8", errors="ignore")
            if not re.search(r"^\s*[GM]\s*\d", text, re.MULTILINE):
                return JSONResponse({"ok": False,
                                     "error": "文件中未找到 G/M 指令，不是有效的 NC/GCode 文件"}, 400)
            # 有效绘制指令检查：必须有不少于 3 条带 X/Y 坐标的指令，
            # 否则文件画不出任何线条（防"图片改名 .nc / 损坏文件"混入）
            xy_cmds = [ln for ln in text.splitlines()
                       if re.match(r"^\s*[GM]\d+", ln.strip())
                       and re.search(r"[XY]-?\d", ln)]
            if len(xy_cmds) < 3:
                return JSONResponse({"ok": False,
                                     "error": "文件几乎没有任何 X/Y 绘制指令，不是有效的 NC/GCode"
                                              "（内容可能是图片被改名了，请直接上传图片文件）"}, 400)
            # 注：入库时不再做行程校验——绘制端会把 NC 自动等比缩放到
            # 纸张内（四周留白）并居中，坐标必然落回安全区；超行程的原始
            # 文件（如 A3 大图）也能正常入库，由绘制端统一适配。
            save_name = f"{key}.nc"
            file_path = os.path.join(custom_dir, save_name)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(text)
            index[key] = {
                "name": base, "keywords": kw, "category": cat,
                "file": f"custom/{save_name}", "format": "nc",
            }
            with open(INDEX_FILE, "w", encoding="utf-8") as f:
                json.dump(index, f, ensure_ascii=False, indent=2)
            painter.materials = load_materials()
            line_count = len([ln for ln in text.splitlines()
                              if ln.strip() and not ln.strip().startswith(("(", ";", "/", "%"))])
            safe_broadcast("info", {"text": f"NC 素材「{base}」导入成功（{line_count} 行指令）"})
            return {"ok": True, "key": key, "name": base, "format": "nc",
                    "lines": line_count}

        # ---- SVG 素材：原样保存 ----
        if ext == ".svg":
            text = raw.decode("utf-8", errors="ignore")
            if "<svg" not in text.lower():
                return JSONResponse({"ok": False,
                                     "error": "不是有效的 SVG 文件（未找到 <svg 标签）"}, 400)
            from draw.svg_path import svg_to_polylines
            try:
                polys = svg_to_polylines(text)
            except Exception:
                polys = []
            if not polys:
                return JSONResponse({"ok": False,
                                     "error": "SVG 中未识别出可绘制的线条（path/line/rect/circle 等）"}, 400)
            save_name = f"{key}.svg"
            file_path = os.path.join(custom_dir, save_name)
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(text)
            index[key] = {
                "name": base, "keywords": kw, "category": cat,
                "file": f"custom/{save_name}", "format": "svg",
            }
            with open(INDEX_FILE, "w", encoding="utf-8") as f:
                json.dump(index, f, ensure_ascii=False, indent=2)
            painter.materials = load_materials()
            safe_broadcast("info", {"text": f"SVG 素材「{base}」导入成功（{len(polys)} 条线条，分类：{cat}）"})
            return {"ok": True, "key": key, "name": base, "format": "svg",
                    "lines": len(polys)}

        # ---- 不支持的格式 ----
        return JSONResponse({"ok": False,
                             "error": "不支持的文件格式，请上传 .svg 或 .nc/.gcode 文件"}, 400)
    except Exception as e:
        log.exception("导入素材失败")
        return JSONResponse({"ok": False, "error": str(e)}, 500)


@app.delete("/api/materials/{key}")
def delete_material(key: str):
    """删除素材：删除文件 + 清理 index.json 记录。
    正在绘制/排队中的素材禁止删除（文件被删会导致绘制中断）。"""
    try:
        index = {}
        if os.path.exists(INDEX_FILE):
            with open(INDEX_FILE, "r", encoding="utf-8") as f:
                index = json.load(f)
        if key not in index:
            return JSONResponse({"ok": False, "error": f"素材不存在: {key}"}, 404)
        meta = index[key]

        # 保护：当前任务或排队任务正在引用该素材时拒绝删除
        busy_jobs = []
        if painter._current and painter._current.material_key == key:
            busy_jobs.append(painter._current)
        for qj in painter._queue:
            if qj.material_key == key:
                busy_jobs.append(qj)
        if any(j.status in ("queued", "drawing") for j in busy_jobs):
            return JSONResponse({"ok": False,
                                 "error": f"素材「{meta.get('name', key)}」正在绘制/排队中，无法删除"}, 409)

        # 删除文件（路径必须限定在素材库目录内，防路径穿越越权删除）
        rel = meta.get("file", f"{key}.svg")
        file_path = os.path.normpath(os.path.join(MATERIALS_DIR, rel))
        if os.path.commonpath([MATERIALS_DIR, file_path]) != os.path.normpath(MATERIALS_DIR):
            return JSONResponse({"ok": False, "error": "非法素材路径，拒绝删除"}, 400)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            os.remove(file_path)

        # 清理索引记录
        del index[key]
        with open(INDEX_FILE, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
        painter.materials = load_materials()
        safe_broadcast("info", {"text": f"素材「{meta.get('name', key)}」已删除"})
        return {"ok": True, "key": key}
    except Exception as e:
        log.exception("删除素材失败")
        return JSONResponse({"ok": False, "error": str(e)}, 500)


# ---------------------------------------------------------------- 抖音连接

class DouyinBody(BaseModel):
    live_url: str


@app.post("/api/douyin/connect")
def douyin_connect(body: DouyinBody):
    global douyin
    raw = (body.live_url or "").strip()
    if not raw:
        return JSONResponse({"ok": False, "error": "请输入直播间链接"}, 400)
    # 去掉 query / fragment，兼容短链 v.douyin.com/xxx
    clean = re.sub(r"[?#].*$", "", raw)
    m = re.search(r"(?:live|v)\.douyin\.com/([0-9A-Za-z]+)", clean)
    live_id = m.group(1) if m else clean.rstrip("/").split("/")[-1]
    if not re.fullmatch(r"[0-9A-Za-z]+", live_id or ""):
        return JSONResponse({"ok": False, "error": f"无法从链接中解析直播间 ID: {raw[:80]}"}, 400)

    if douyin:
        try:
            douyin.stop()
        except Exception:
            pass

    def on_open(room_id):
        safe_broadcast("douyin", {"type": "open", "room_id": str(room_id)})

    def on_chat(user, content):
        safe_broadcast("douyin", {"type": "chat", "user": user.get("nick_name", ""),
                                  "content": content})
        painter.on_chat(user, content)

    def on_gift(user, gift, combo):
        safe_broadcast("douyin", {"type": "gift", "user": user.get("nick_name", ""),
                                  "gift": gift, "combo": combo})
        painter.on_gift(user, gift, combo)

    def on_close(reason):
        safe_broadcast("douyin", {"type": "close", "msg": reason})

    def on_error(err):
        safe_broadcast("douyin", {"type": "error", "msg": str(err)})

    client = DouyinLiveClient(live_id, cookie=config.douyin_cookie, callbacks={
        "on_open": on_open, "on_chat": on_chat, "on_gift": on_gift,
        "on_close": on_close, "on_error": on_error,
    })
    # 同步预检：先解析 ttwid 与 room_id，失败立即返回具体原因，
    # 避免后台线程静默失败、用户只看到"连不上"
    try:
        client.fetch_ttwid()
        room_id = client.resolve_room_id()
    except Exception as e:
        log.warning("直播间预检失败: %s", e)
        return JSONResponse({"ok": False, "error": f"预检失败：{e}"}, 502)

    douyin = client
    douyin.connect()
    return {"ok": True, "live_id": live_id, "room_id": room_id}


@app.post("/api/douyin/disconnect")
def douyin_disconnect():
    global douyin
    if douyin:
        douyin.stop()
        douyin = None
    return {"ok": True}


@app.get("/api/douyin/status")
def douyin_status():
    return {"connected": douyin is not None and douyin._running,
            "room_id": douyin._room_id if douyin else None}


@app.post("/api/douyin/login")
def douyin_login():
    """启动抖音登录窗口（pywebview），用户登录后自动提取 Cookie"""
    global _login_process, _login_cookie_file
    # 终止已有登录进程
    if _login_process and _login_process.poll() is None:
        _login_process.terminate()
        _login_process.wait(timeout=3)
    # 准备 Cookie 输出文件
    _login_cookie_file = os.path.join(tempfile.gettempdir(), "douyin_cookie.json")
    if os.path.exists(_login_cookie_file):
        os.remove(_login_cookie_file)
    # 启动登录脚本
    login_script = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "danmaku", "douyin_login.py")
    _login_process = subprocess.Popen(
        [sys.executable, login_script, _login_cookie_file],
        # 注意：不能用 PIPE——没人读管道，WebView2 的调试输出会填满 64KB
        # 缓冲区导致子进程被阻塞（登录窗口卡死的根因）
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return {"ok": True, "msg": "登录窗口已打开，请在弹出的窗口中登录抖音"}


@app.get("/api/douyin/cookie_status")
def douyin_cookie_status():
    """查询抖音登录状态：检查登录进程是否完成、Cookie 文件是否已写入"""
    global _login_process, _login_cookie_file, config
    running = _login_process is not None and _login_process.poll() is None
    # 检查 Cookie 文件（登录刚完成）
    if _login_cookie_file and os.path.exists(_login_cookie_file):
        try:
            with open(_login_cookie_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            cookie = data.get("cookie", "")
            if cookie:
                config.douyin_cookie = cookie
                config.save()
                os.remove(_login_cookie_file)
                _login_cookie_file = None
                log.info("抖音登录成功，Cookie 已保存")
                return {"logged_in": True, "msg": "已登录抖音，可以接收礼物了"}
        except Exception as e:
            log.warning("读取登录 Cookie 失败: %s", e)
    # 检查已有 Cookie
    if config.douyin_cookie and not running:
        return {"logged_in": True, "msg": "已登录抖音"}
    return {"logged_in": False, "running": running,
            "msg": "等待登录..." if running else "未登录"}


# ---------------------------------------------------------------- WebSocket

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    global _loop
    _loop = asyncio.get_running_loop()
    await ws.accept()
    ws_clients.add(ws)
    try:
        # 连接即推送当前状态
        await ws.send_text(json.dumps({"kind": "state", **painter.get_state()},
                                      ensure_ascii=False))
        while True:
            await ws.receive_text()  # 保持连接，忽略客户端消息
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        ws_clients.discard(ws)


# ---------------------------------------------------------------- 静态文件

app.mount("/static", StaticFiles(directory=WEB_STATIC), name="web-static")
app.mount("/materials", StaticFiles(directory=MATERIALS_DIR), name="materials-static")
app.mount("/out", StaticFiles(directory=os.path.join(ROOT, config.out_dir)),
          name="out-static")


@app.get("/")
def index():
    return FileResponse(os.path.join(WEB_STATIC, "index.html"))


if __name__ == "__main__":
    import socket
    import sys
    import uvicorn
    host = os.environ.get("DANMU_PAINTER_HOST", "127.0.0.1")
    port = int(os.environ.get("DANMU_PAINTER_PORT", "8000"))
    # 单实例锁：防止重复启动导致两个进程抢 COM 串口。
    # 双进程抢串口 → 归位指令 PermissionError → 自动重连会复位 Arduino 丢位置 → 盲动拉断拉线。
    _lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        _lock.bind((host, port))
    except OSError:
        print(f"[错误] 端口 {port} 已被占用：检测到另一个服务器实例已在运行。")
        print("      禁止双开！两个进程同时抢串口会损坏机器。请先关闭旧实例再启动。")
        sys.exit(1)
    finally:
        _lock.close()
    print(f"弹幕绘画机器人控制台: http://{host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
