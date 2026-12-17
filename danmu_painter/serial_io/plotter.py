# -*- coding: utf-8 -*-
"""
墙画机串口驱动 —— 对接 Walldraw_Serial.ino 固件

协议（每行一确认的流控）：
  主机 -> 固件: "G01 X.. Y..\n" / "M100\n" ...
  固件 -> 主机: "OK ...\n"   （执行完一行后回复）
                "ER ...\n"   （出错）

M 指令：
  M100 握手     M101 开始一单    M102 结束一单
  M110 回零     M120 蜂鸣
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, List, Optional

import serial
from serial.tools import list_ports

log = logging.getLogger("plotter")

DEFAULT_BAUD = 115200

# 不同固件版本的确认前缀：
#   我们配套的 Walldraw_Serial.ino: "OK ..." / "ER ..."
#   厂家串口版固件:                 "RESULT: OK" / "RESULT: ER"
#   grbl 系:                        "ok" / "error"
_OK_PREFIXES = ("OK", "RESULT: OK", "RESULT:OK", "RESULT OK", "ok")
_ER_PREFIXES = ("ER", "RESULT: ER", "RESULT:ER", "RESULT ER", "ERROR", "error")

# CH340 打开串口时 DTR 会复位 Arduino，固件重启需要的时间
_BOOT_DELAY = 1.8


def _ack_kind(text: str) -> str:
    """判断一行固件响应是确认还是错误。返回 'ok' / 'er' / ''（未完成）。"""
    t = (text or "").strip()
    for p in _ER_PREFIXES:
        if t.startswith(p):
            return "er"
    for p in _OK_PREFIXES:
        if t.startswith(p):
            return "ok"
    return ""

_PORTS_CACHE: tuple = None  # (time, [ports])


def find_ports() -> List[str]:
    """枚举可用串口（返回端口号列表）。结果缓存 10 秒，避免频繁枚举卡顿。"""
    global _PORTS_CACHE
    now = time.time()
    if _PORTS_CACHE and now - _PORTS_CACHE[0] < 10:
        return _PORTS_CACHE[1]
    try:
        ports = [p.device for p in list_ports.comports()]
    except Exception:
        ports = []
    _PORTS_CACHE = (now, ports)
    return ports


class PlotterSerial:
    """墙画机串口控制器。线程安全，一次只允许一个任务在画。"""

    def __init__(self, port: str, baud: int = DEFAULT_BAUD, timeout: float = 2.0):
        self.port = port
        self.baud = baud
        self.timeout = timeout
        self._ser: Optional[serial.Serial] = None
        self._lock = threading.Lock()
        self._abort = threading.Event()
        self._no_home = False

    # ---- 连接 ------------------------------------------------------------

    @property
    def connected(self) -> bool:
        return self._ser is not None and self._ser.is_open

    def open(self) -> bool:
        """打开串口并握手。成功返回 True。"""
        with self._lock:
            if self.connected:
                return True
            try:
                self._ser = serial.Serial(
                    self.port, self.baud, timeout=self.timeout, write_timeout=2
                )
                # 打开串口会复位 Arduino，等固件启动完成再握手
                time.sleep(_BOOT_DELAY)
            except Exception as e:
                log.error("打开串口 %s 失败: %s", self.port, e)
                self._ser = None
                return False
        # 握手：发 M100，等 READY 或任意有效确认
        for attempt in range(3):
            try:
                ack = self._send_cmd("M100")
                if ack and ("READY" in ack or _ack_kind(ack) == "ok"):
                    log.info("串口握手成功: %s", ack)
                    return True
            except Exception:
                pass
            time.sleep(0.3)
        log.warning("串口握手失败（%s）", self.port)
        self.close()
        return False

    @staticmethod
    def probe(port: str, baud: int = DEFAULT_BAUD, timeout: float = 0.6) -> bool:
        """快速探测：该端口是否有墙画机固件（发 M100 等确认）。

        注意：CH340 打开串口会复位 Arduino，必须先等固件启动再发指令。
        """
        try:
            s = serial.Serial(port, baud, timeout=timeout, write_timeout=1)
            time.sleep(_BOOT_DELAY)  # 等复位后固件就绪
            s.reset_input_buffer()
            s.write(b"M100\n")
            s.flush()
            deadline = time.time() + max(2.5, timeout * 3)
            buf = b""
            while time.time() < deadline:
                chunk = s.readline()
                if chunk:
                    buf += chunk
                    if (b"RESULT" in buf or b"READY" in buf
                            or b"OK" in buf or b"ok" in buf):
                        s.close()
                        return True
            s.close()
        except Exception:
            pass
        return False

    def close(self):
        with self._lock:
            if self._ser:
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None

    # ---- 底层收发 --------------------------------------------------------

    def _send_cmd(self, cmd: str, wait_ack: bool = True,
                  timeout: Optional[float] = None) -> Optional[str]:
        """
        发送一行指令，可选等待确认。返回确认文本。
        :param timeout: 等待确认超时（秒）。默认 self.timeout*3。
                        G 代码行是阻塞执行（画完才回 OK），长线段需传大超时。
        """
        if not self.connected:
            raise ConnectionError("串口未连接")
        timeout = timeout if timeout is not None else self.timeout * 3
        line = (cmd + "\n").encode("utf-8")
        self._ser.reset_input_buffer()
        self._ser.write(line)
        self._ser.flush()
        if not wait_ack:
            return None
        deadline = time.time() + timeout
        buf = b""
        while time.time() < deadline:
            if self._abort.is_set():
                # 任务被中止：由"当前持有串口的线程"自己发 M109 急停，
                # 避免与其他线程并发读写串口（pyserial Windows 并发会 ctypes 崩溃）。
                # 固件 V7.0 的 moveto 每步读串口，收到 M109 立即打断长线段；
                # 它回的 "OK ESTOP" 由 finally 归位前的 reset_input_buffer 清掉。
                try:
                    self._ser.reset_input_buffer()
                    self._ser.write(b"M109\n")
                    self._ser.flush()
                except Exception:
                    pass
                raise InterruptedError("任务被中止")
            chunk = self._ser.readline()
            if chunk:
                buf += chunk
                text = buf.decode("utf-8", "ignore").strip()
                if _ack_kind(text):
                    return text
        raise TimeoutError(f"等待确认超时: {cmd[:40]}")

    # ---- 绘图任务 --------------------------------------------------------

    def start_job(self) -> None:
        self._abort.clear()
        self._send_cmd("M101")

    def end_job(self, beep: bool = True) -> None:
        try:
            self._send_cmd("M102")
            if beep:
                self._send_cmd("M120")
        except Exception:
            pass

    def home(self, x_mm: float = 0.0, y_mm: float = 0.0) -> None:
        """抬笔并物理移动回指定归位点（默认机器原点 0,0）。

        用 GCode 实现（先抬笔、再移动到归位坐标），而不是 M110——
        因为 M110 在部分固件里只是"逻辑回零"（仅改内部坐标记录，不动电机），
        且厂家串口版固件不认 M110。GCode 抬笔+移动对两种固件都会真正驱动电机。

        关键：先偏移 5mm 再回归位。固件 moveto() 计算的是目标线长与当前
        线长的差值，如果内部坐标已在 (0,0)（刚复位 teleport(0,0) 或画完图
        已自动归位），直接发 G0X0Y0 的步数差为 0 → 电机不转。先偏移强制
        产生非零步数差，再回归位点，确保有可见的物理移动。

        超时给足：终止绘画后固件可能还在收尾（M109 急停减速中），
        抬笔/归位指令需要等固件就绪，6s 默认超时不够 → 会"归位失败"。
        """
        self._abort.clear()
        self._send_cmd("G0Z20.000", timeout=30)                        # 抬笔
        self._send_cmd(f"G0X{x_mm+5:.3f}Y{y_mm+5:.3f}", timeout=120)  # 先偏移5mm
        self._send_cmd(f"G0X{x_mm:.3f}Y{y_mm:.3f}", timeout=120)      # 再回归位点

    def abort(self, no_home: bool = False):
        """请求中止当前任务（等当前行画完后停止）。
        no_home=True: 停止后仅抬笔，不归位；False: 停止后抬笔并归位。"""
        self._abort.set()
        self._no_home = no_home

    def calibrate(self, x_mm: float, y_mm: float) -> str:
        """校准坐标系：告诉固件"笔架现在物理上位于 (x_mm, y_mm)"。
        只记录位置、不移动电机（M111），用于手动归位/换纸后重建坐标系。
        返回固件确认文本，如 "OK CAL X-65.00 Y105.00"。"""
        ack = self._send_cmd(f"M111 X{x_mm:.3f} Y{y_mm:.3f}", timeout=30)
        if ack and ack.startswith("ER"):
            raise RuntimeError(f"固件拒绝校准: {ack}")
        return ack or ""

    def set_motor_distance(self, mm: float) -> str:
        """设置电机到原点(纸中心)的垂直距离（M112）。
        A4=161, A3=260。固件 IK 逆运动学据此计算绳长。"""
        ack = self._send_cmd(f"M112 X{mm:.3f}", timeout=30)
        if ack and ack.startswith("ER"):
            raise RuntimeError(f"固件拒绝设置电机距离: {ack}")
        return ack or ""


    def draw_gcode(
        self,
        gcode_text: str,
        progress_cb: Optional[Callable[[int, int], None]] = None,
        abort_event: Optional[threading.Event] = None,
        home_x_mm: float = 0.0,
        home_y_mm: float = 0.0,
    ) -> bool:
        """
        逐行发送 GCode 并等待每行 OK。画完（无论成功/失败/中止）都会抬笔归位。
        :return: 全部成功 True；被中止或失败 False
        """
        lines = [ln.strip() for ln in gcode_text.splitlines()]
        lines = [ln for ln in lines if ln and not ln.startswith("(")]
        total = len(lines)
        done = 0
        try:
            # 画图前先归位：确保笔在 home 位置（纸面中心），
            # 避免服务器重启后 Arduino teleport(0,0) 导致坐标漂移
            self.home(home_x_mm, home_y_mm)
            self.start_job()
            for ln in lines:
                if self._abort.is_set() or (abort_event and abort_event.is_set()):
                    log.info("任务被中止，已画 %d/%d 行", done, total)
                    return False
                # G 行阻塞执行，长线段可能耗时数十秒：给足 120s 超时
                ack = self._send_cmd(ln, timeout=120)
                if ack and _ack_kind(ack) == "er":
                    log.warning("固件拒绝: %s (%s)", ln, ack)
                done += 1
                if progress_cb:
                    try:
                        progress_cb(done, total)
                    except Exception:
                        pass
            return True
        except (TimeoutError, ConnectionError, InterruptedError) as e:
            log.error("发送 GCode 中断: %s", e)
            return False
        finally:
            # 必须先清除 abort 标志，否则 home() 里的 _send_cmd 会立刻
            # 抛 InterruptedError，抬笔和归位指令根本发不出去
            self._abort.clear()
            no_home = self._no_home
            self._no_home = False
            if no_home:
                # 仅抬笔，不归位（用户选"继续"=笔留在当前位置）
                try:
                    self._send_cmd("G0Z20.000", timeout=30)
                except Exception as e:
                    log.warning("抬笔失败: %s", e)
            else:
                try:
                    self.home(home_x_mm, home_y_mm)   # 画完抬笔归位（物理移动）
                except Exception as e:
                    log.warning("归位失败: %s", e)
            self.end_job(beep=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    print("可用串口:", find_ports())
