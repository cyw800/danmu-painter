# -*- coding: utf-8 -*-
"""
抖音登录窗口：启动 Edge 应用模式窗口显示抖音，用户登录后自动提取 Cookie
被 server.py 的 /api/douyin/login 接口调用（subprocess）

方案（2026-08-16 v3）：WebView2 在本机渲染损坏（白屏/冻结，连本地HTML都不显示），
弃用 pywebview，改用 Edge --app 模式 + CDP 调试端口读 Cookie：
  - 弹出的是真正的 Edge 浏览器窗口，抖音页面可正常显示
  - 后台每 2 秒通过 CDP Storage.getCookies 读取全部 Cookie
  - 检测到 sessionid（登录成功标志）→ 写输出文件 → 自动关闭 Edge 窗口
  - 注意：新版 Edge 必须加 --remote-allow-origins=* 才允许 WebSocket 调试连接（已实测）
  - 使用固定独立数据目录 %TEMP%/dy_login_profile：登录态可保留，
    下次再点登录可能直接检测到已登录、秒关窗

输出：将 JSON {"cookie":"ttwid=xxx; sessionid=yyy; ...","ok":true}
     写入 argv[1] 指定的文件
"""
import sys
import os
import json
import time
import socket
import subprocess
import tempfile
import urllib.request

EDGE_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]
LOGIN_URL = "https://www.douyin.com"
LOGIN_KEY = "sessionid"          # 出现即视为登录成功
POLL_INTERVAL = 2                # Cookie 轮询间隔（秒）
# 固定独立数据目录（与用户日常 Edge 完全隔离，互不影响）
USER_DATA_DIR = os.path.join(tempfile.gettempdir(), "dy_login_profile")


def find_edge():
    for p in EDGE_PATHS:
        if os.path.exists(p):
            return p
    return None


def pick_port():
    """挑一个空闲端口作为调试端口"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def get_page_ws_url(port, timeout):
    """等待调试端口就绪，返回页面目标的 WebSocket 调试地址"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            raw = urllib.request.urlopen(
                f"http://127.0.0.1:{port}/json", timeout=2).read()
            for t in json.loads(raw):
                if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                    return t["webSocketDebuggerUrl"]
        except Exception:
            pass
        time.sleep(1)
    return None


def read_cookies_via_cdp(ws_url):
    """连接页面调试端口，读取浏览器全部 Cookie，拼成请求头格式字符串"""
    import websocket
    ws = websocket.create_connection(ws_url, timeout=10)
    try:
        seq = [0]

        def cdp(method, params=None):
            seq[0] += 1
            ws.send(json.dumps({"id": seq[0], "method": method,
                                "params": params or {}}))
            deadline = time.time() + 10
            while time.time() < deadline:
                msg = json.loads(ws.recv())
                if msg.get("id") == seq[0]:
                    return msg
            return {}

        cookies = []
        r = cdp("Storage.getCookies")
        if "result" in r:
            cookies = r["result"].get("cookies", [])
        else:  # 老版本协议回退
            cdp("Network.enable")
            r = cdp("Network.getAllCookies")
            if "result" in r:
                cookies = r["result"].get("cookies", [])
        return "; ".join(f"{c['name']}={c['value']}"
                         for c in cookies if c.get("name"))
    finally:
        try:
            ws.close()
        except Exception:
            pass


def kill_edge_tree(proc):
    """结束我们启动的 Edge 进程树（独立数据目录，不影响用户其他Edge窗口）"""
    try:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                       capture_output=True)
    except Exception:
        pass


def write_result(output_file, result):
    if not output_file:
        return
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False)
    except Exception:
        pass


def main():
    output_file = sys.argv[1] if len(sys.argv) > 1 else None

    edge = find_edge()
    if not edge:
        write_result(output_file, {"cookie": "", "ok": False,
                                   "error": "未找到Edge浏览器"})
        return

    port = pick_port()
    os.makedirs(USER_DATA_DIR, exist_ok=True)

    proc = subprocess.Popen([
        edge,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={USER_DATA_DIR}",
        "--app=" + LOGIN_URL,          # 应用模式：干净的独立窗口
        "--no-first-run",
        "--no-default-browser-check",
        "--remote-allow-origins=*",    # 新版Edge必需，否则WS连接403
        "--window-size=520,860",
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    last_cookie = ""
    try:
        # 等调试端口就绪（最多30秒）
        ws_url = get_page_ws_url(port, timeout=30)
        if ws_url is None:
            write_result(output_file, {"cookie": "", "ok": False,
                                       "error": "调试端口未就绪"})
            kill_edge_tree(proc)
            return

        while True:
            if proc.poll() is not None:
                # 用户手动关闭了窗口 → 走兜底逻辑
                break
            try:
                cookie_str = read_cookies_via_cdp(ws_url)
                if cookie_str:
                    last_cookie = cookie_str
                if LOGIN_KEY in cookie_str:
                    # 登录成功：写文件 → 关窗 → 退出
                    write_result(output_file, {"cookie": cookie_str,
                                               "ok": True, "error": ""})
                    time.sleep(1)   # 稍等确保其他cookie写入
                    kill_edge_tree(proc)
                    return
            except Exception:
                # 页面跳转/WS断开等临时错误，重取地址后重试
                ws_url = get_page_ws_url(port, timeout=3) or ws_url
            time.sleep(POLL_INTERVAL)

        # 兜底：用户手动关窗时，用最后一次读到的 Cookie 落盘
        write_result(output_file, {"cookie": last_cookie,
                                   "ok": LOGIN_KEY in last_cookie,
                                   "error": ""})
    finally:
        # 确保没有残留的 Edge 进程
        if proc.poll() is None:
            kill_edge_tree(proc)


if __name__ == "__main__":
    main()
