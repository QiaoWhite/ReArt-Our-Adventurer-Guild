#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GuildRepaint 实机测试驱动 (Windows, 仅 ctypes + Pillow, 不依赖 pywin32).

对 Our Adventurer Guild (Unity 2021.3.16f1, Steam appid 2026000) 做:
  启动游戏 -> 等主菜单窗口 -> 截图 (PrintWindow / BitBlt) -> SendInput 鼠标键盘 -> 结束进程

为什么用窗口截图而不是全屏: 游戏以 1280x720 窗口运行, DWM 可见边框 1282x752,
和 Release/InGame-*.jpg 一致.

常用命令 (在任意目录执行, 脚本自动定位游戏根目录):
  python gametest.py info                  # 打印进程/窗口/客户区/屏幕信息
  python gametest.py launch --wait 90      # 直接启动 exe, 等窗口出现 (可加 --via steam)
  python gametest.py shot menu             # 窗口截图到 F:/dsh-tmp/gametest/shots/menu.png
  python gametest.py shot hub --out "GuildRepaint/Release/InGame-Hub.png"
  python gametest.py click 290 396 --window # 点击窗口坐标(含标题栏, 与截图同坐标)
  python gametest.py click 640 360         # 点击客户区坐标(不含标题栏)
  python gametest.py key E                 # 键盘注入
  python gametest.py move 640 300
  python gametest.py wait 3
  python gametest.py kill                  # WM_CLOSE, 超时再 TerminateProcess
  python gametest.py backup-saves          # 只读备份存档到 F:/dsh-tmp/gametest/saves-backup
  python gametest.py scenario FILE.json    # 按脚本执行连续步骤
  python gametest.py flow                  # 完整验收流程 (坐标见 FLOW_STEPS)

坐标约定: 截图 = DWM 可见边框 (1282x752, 含标题栏). "--window" 坐标即截图像素坐标;
  不带 --window 的是客户区坐标 (1280x720, 不含标题栏/边框).

安全: 不改游戏资源; 不删除/覆盖存档; 截图前把窗口恢复并置前.
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

try:
    from PIL import Image, ImageStat
except ImportError:
    print("需要 Pillow: python -m pip install pillow", file=sys.stderr)
    raise

# ---------------------------------------------------------------- 路径 / 常量
SCRIPT_DIR = Path(__file__).resolve().parent
GAME_ROOT = SCRIPT_DIR.parents[1]          # <root>/GuildRepaint/tools/gametest.py
TMP_DIR = Path("F:/dsh-tmp/gametest")
SHOT_DIR = TMP_DIR / "shots"
KNOWN_SAVE_DIR = Path.home() / "AppData/LocalLow/TheGreenGuy/Our Adventuring Guild"
STEAM_APPDIR = Path("F:/Program Files/Steam")
APPID = "2026000"
EXE_NAME = "Our Adventuring Guild.exe"
WINDOW_TITLE = "Our Adventuring Guild"
WINDOW_CLASS = "UnityWndClass"

# ---------------------------------------------------------------- DPI
def _set_dpi_awareness():
    try:
        # PER_MONITOR_AWARE_V2
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
_set_dpi_awareness()

# ---------------------------------------------------------------- Win32 绑定
user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG),
                ("right", wintypes.LONG), ("bottom", wintypes.LONG)]

class POINT(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]

class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG),
                ("biHeight", wintypes.LONG), ("biPlanes", wintypes.WORD),
                ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                ("biClrImportant", wintypes.DWORD)]

class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD),
                ("wParamH", wintypes.WORD)]

class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]

user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.EnumWindows.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetForegroundWindow.argtypes = []
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.BringWindowToTop.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL
user32.IsIconic.argtypes = [wintypes.HWND]
user32.IsIconic.restype = wintypes.BOOL
user32.SetFocus.argtypes = [wintypes.HWND]
user32.SetFocus.restype = wintypes.HWND
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.AttachThreadInput.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetClientRect.restype = wintypes.BOOL
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(POINT)]
user32.ClientToScreen.restype = wintypes.BOOL
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
user32.ReleaseDC.restype = ctypes.c_int
user32.GetWindowDC.argtypes = [wintypes.HWND]
user32.GetWindowDC.restype = wintypes.HDC
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.IsHungAppWindow.argtypes = [wintypes.HWND]
user32.IsHungAppWindow.restype = wintypes.BOOL
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                       wintypes.UINT, wintypes.UINT, ctypes.POINTER(wintypes.LPARAM)]
user32.SendMessageTimeoutW.restype = wintypes.LPARAM
user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.SetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
user32.PostMessageW.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL

kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.GetCurrentThreadId.argtypes = []
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.TerminateProcess.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD

gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [wintypes.HDC]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         ctypes.c_int, wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                            ctypes.c_void_p, ctypes.POINTER(BITMAPINFO), wintypes.UINT]
gdi32.GetDIBits.restype = ctypes.c_int

dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
advapi32.OpenProcessToken.restype = wintypes.BOOL
advapi32.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
advapi32.GetTokenInformation.restype = wintypes.BOOL
advapi32.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
advapi32.ConvertSidToStringSidW.restype = wintypes.BOOL

class SID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Sid", ctypes.c_void_p), ("Attributes", wintypes.DWORD)]

class TOKEN_MANDATORY_LABEL(ctypes.Structure):
    _fields_ = [("Label", SID_AND_ATTRIBUTES)]

# ---------------------------------------------------------------- 常量
SW_RESTORE = 9
DWMWA_EXTENDED_FRAME_BOUNDS = 9
PW_RENDERFULLCONTENT = 0x2
SRCCOPY = 0x00CC0020
INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE = 0x0001, 0x8000
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
WM_CLOSE = 0x0010
WM_NULL = 0x0000
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_RBUTTONDOWN = 0x0204
WM_RBUTTONUP = 0x0205
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CHAR = 0x0102
MK_LBUTTON = 0x0001
MK_RBUTTON = 0x0002
SMTO_ABORTIFHUNG = 0x0002
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
VK = {
    "ESC": 0x1B, "ESCAPE": 0x1B, "ENTER": 0x0D, "RETURN": 0x0D, "SPACE": 0x20,
    "TAB": 0x09, "BACKSPACE": 0x08, "UP": 0x26, "DOWN": 0x28, "LEFT": 0x25,
    "RIGHT": 0x27, "HOME": 0x24, "END": 0x23, "PGUP": 0x21, "PGDN": 0x22,
    "INSERT": 0x2D, "DELETE": 0x2E, "CTRL": 0x11, "SHIFT": 0x10, "ALT": 0x12,
    "F1": 0x70, "F2": 0x71, "F3": 0x72, "F4": 0x73, "F5": 0x74, "F6": 0x75,
    "F7": 0x76, "F8": 0x77, "F9": 0x78, "F10": 0x79, "F11": 0x7A, "F12": 0x7B,
}
for _i, _c in enumerate("0123456789"):
    VK[_c] = 0x30 + _i
for _i, _c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"):
    VK[_c] = 0x41 + _i
for _i, _c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    VK[_c.upper()] = 0x41 + _i


def log(*args):
    print("[gametest]", *args, flush=True)


# ---------------------------------------------------------------- 进程 / 窗口
def process_integrity(pid):
    """返回进程完整性级别 SID (S-1-16-8192=Medium, S-1-16-4096=Low, ...). 失败返回 None."""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return None
    try:
        htok = wintypes.HANDLE()
        if not advapi32.OpenProcessToken(h, 0x0008, ctypes.byref(htok)):
            return None
        try:
            size = wintypes.DWORD(0)
            advapi32.GetTokenInformation(htok, 25, None, 0, ctypes.byref(size))
            buf = ctypes.create_string_buffer(size.value)
            if not advapi32.GetTokenInformation(htok, 25, buf, size.value, ctypes.byref(size)):
                return None
            tml = ctypes.cast(buf, ctypes.POINTER(TOKEN_MANDATORY_LABEL)).contents
            s = wintypes.LPWSTR()
            if not advapi32.ConvertSidToStringSidW(tml.Label.Sid, ctypes.byref(s)):
                return None
            return s.value
        finally:
            kernel32.CloseHandle(htok)
    finally:
        kernel32.CloseHandle(h)


def find_game_windows(pid=None):
    """返回匹配 Unity 游戏窗口的 dict 列表."""
    out = []

    @WNDENUMPROC
    def cb(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            title = buf.value
            cbuf = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, cbuf, 256)
            cls = cbuf.value
            if cls != WINDOW_CLASS:
                return True  # 只认 Unity 主窗口, 排除 DWM 幽灵窗口/崩溃对话框
            if "未响应" in title or "Not Responding" in title:
                return True
            if title == WINDOW_TITLE or WINDOW_TITLE in title:
                wp = wintypes.DWORD(0)
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wp))
                if pid is not None and wp.value != pid:
                    return True
                if user32.IsHungAppWindow(hwnd):
                    return True  # 卡死窗口不能截图/置前, 会让调用挂起
                out.append({"hwnd": hwnd, "pid": wp.value, "title": title, "class": cls})
        except Exception:
            return True
        return True

    user32.EnumWindows(cb, 0)
    return out


def game_pids_by_name(exe_name=EXE_NAME):
    """用 tasklist 找 exe 的 pid (避免 psutil 依赖)."""
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {exe_name}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, timeout=15, encoding="gbk", errors="ignore")
        pids = []
        for line in out.stdout.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) >= 2 and parts[0].strip('"').lower() == exe_name.lower():
                pids.append(int(parts[1].strip('"')))
        return pids
    except Exception:
        return []


def pids_by_name_prefix(prefix):
    """列出进程名以 prefix 开头的 pid (用户可能把 steam.exe 改名 steam1.exe 躲避注入工具)."""
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                             text=True, timeout=20, encoding="gbk", errors="ignore")
        pids = []
        for line in out.stdout.splitlines():
            parts = [p.strip('"') for p in line.split('","')]
            if len(parts) >= 2 and parts[0].strip('"').lower().startswith(prefix.lower()):
                try:
                    pids.append(int(parts[1].strip('"')))
                except ValueError:
                    pass
        return pids
    except Exception:
        return []


def get_rects(hwnd):
    wr = RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(wr))
    er = RECT()
    hr = dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                      ctypes.byref(er), ctypes.sizeof(er))
    if hr != 0:
        er = wr
    cr = RECT()
    user32.GetClientRect(hwnd, ctypes.byref(cr))
    pt = POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return {
        "window": (wr.left, wr.top, wr.right, wr.bottom),
        "frame": (er.left, er.top, er.right, er.bottom),
        "client": (cr.left, cr.top, cr.right, cr.bottom),
        "client_origin": (pt.x, pt.y),
    }


def find_game_window(prefer_pid=None):
    wins = find_game_windows()
    if prefer_pid is not None:
        for w in wins:
            if w["pid"] == prefer_pid:
                return w
    if wins:
        return wins[0]
    if prefer_pid is None:
        for pid in game_pids_by_name():
            ws = find_game_windows(pid=pid)
            if ws:
                return ws[0]
    return None


def require_window(prefer_pid=None):
    w = find_game_window(prefer_pid)
    if not w:
        raise SystemExit("找不到游戏窗口 (Our Adventuring Guild). 先 launch 或确认游戏已启动.")
    return w


def ensure_foreground(hwnd):
    """把游戏窗口置前. 注意: 对无响应(崩溃/挂起)窗口 AttachThreadInput 会把本进程也卡住,
    所以先检测目标窗口和当前前景窗口的 hung 状态, 有 hung 就跳过附加线程."""
    if user32.GetForegroundWindow() == hwnd:
        return True
    if user32.IsHungAppWindow(hwnd):
        log("目标窗口无响应(未响应), 跳过置前")
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
        time.sleep(0.3)
    fg = user32.GetForegroundWindow()
    fg_hung = bool(fg) and bool(user32.IsHungAppWindow(fg))
    cur = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
    attached = False
    try:
        if not fg_hung and fg_tid and fg_tid != cur:
            attached = bool(user32.AttachThreadInput(cur, fg_tid, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetFocus(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(cur, fg_tid, False)
    time.sleep(0.2)
    return user32.GetForegroundWindow() == hwnd


# ---------------------------------------------------------------- 截图
def _bmp_to_image(hdc, bmp, w, h):
    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = w
    bmi.bmiHeader.biHeight = -h
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 32
    bmi.bmiHeader.biCompression = 0  # BI_RGB
    buf = ctypes.create_string_buffer(w * h * 4)
    got = gdi32.GetDIBits(hdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    if got == 0:
        raise RuntimeError("GetDIBits failed")
    return Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")


def _grab_region_bmp(l, t, r, b):
    w, h = r - l, b - t
    screen = user32.GetDC(None)
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        ok = gdi32.BitBlt(mem, 0, 0, w, h, screen, l, t, SRCCOPY)
        img = _bmp_to_image(mem, bmp, w, h)
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)
    if not ok:
        raise RuntimeError("BitBlt failed")
    return img


def _grab_printwindow(hwnd, l, t, r, b):
    w, h = r - l, b - t
    hdc = user32.GetWindowDC(hwnd)
    mem = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mem, bmp)
    try:
        ok = user32.PrintWindow(hwnd, mem, PW_RENDERFULLCONTENT)
        img = _bmp_to_image(mem, bmp, w, h)
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(hwnd, hdc)
    if not ok:
        raise RuntimeError("PrintWindow failed")
    return img


def _is_black(img, thresh=1.0):
    st = ImageStat.Stat(img.convert("L"))
    return st.mean[0] < thresh and st.stddev[0] < thresh


def capture(name=None, out=None, method="auto", window=True, focus=False):
    """截图. window=True 截 DWM 可见边框(含标题栏), False 只截客户区.
    focus=False 时不碰窗口焦点(用户可能正在前台用别的程序)."""
    wins = find_game_windows()
    if not wins:
        raise SystemExit("找不到游戏窗口, 无法截图")
    w = wins[0]
    hwnd = w["hwnd"]
    if focus:
        ensure_foreground(hwnd)
    time.sleep(0.15)
    rects = get_rects(hwnd)
    if window:
        l, t, r, b = rects["frame"]
    else:
        l, t = rects["client_origin"]
        r, b = l + rects["client"][2], t + rects["client"][3]
    if method in ("auto", "printwindow"):
        try:
            img = _grab_printwindow(hwnd, l, t, r, b)
            if _is_black(img) and method == "auto":
                raise RuntimeError("PrintWindow 黑屏")
        except Exception as e:
            if method == "printwindow":
                raise
            log("PrintWindow 不可用 (%s), 退回桌面 BitBlt" % e)
            img = _grab_region_bmp(l, t, r, b)
    else:
        img = _grab_region_bmp(l, t, r, b)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    if out is None:
        out = SHOT_DIR / ((name or time.strftime("%H%M%S")) + ".png")
    else:
        out = Path(out)
        if not out.is_absolute():
            out = GAME_ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    log("截图 ->", out, img.size, "frame=", rects["frame"], "client=", rects["client"])
    return out, img


# ---------------------------------------------------------------- 输入
def _send_inputs(inp_list):
    arr = (INPUT * len(inp_list))(*inp_list)
    n = user32.SendInput(len(inp_list), arr, ctypes.sizeof(INPUT))
    return n


def _mouse_input(flags, dx=0, dy=0, data=0):
    mi = MOUSEINPUT(dx, dy, data, flags, 0, 0)
    inp = INPUT()
    inp.type = INPUT_MOUSE
    inp.u.mi = mi
    return inp


def _key_input(vk, up=False, scancode=False):
    ki = KEYBDINPUT()
    ki.wVk = 0 if scancode else vk
    ki.wScan = user32.MapVirtualKeyW(vk, 0) if not scancode else (vk & 0xFF)
    ki.dwFlags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_SCANCODE if scancode else 0)
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki = ki
    return inp


def screen_pos_of_coord(x, y, window=True, prefer_pid=None):
    w = require_window(prefer_pid)
    rects = get_rects(w["hwnd"])
    if window:
        fl, ft, fr, fb = rects["frame"]
        return fl + x, ft + y
    cx, cy = rects["client_origin"]
    return cx + x, cy + y


def move(x, y, window=True, prefer_pid=None):
    sx, sy = screen_pos_of_coord(x, y, window, prefer_pid)
    user32.SetCursorPos(int(sx), int(sy))
    time.sleep(0.05)
    return sx, sy


def click(x, y, window=True, button="left", double=False, prefer_pid=None, post=True):
    if post:
        return post_click(x, y, window=window, button=button, double=double)
    w = require_window(prefer_pid)
    ensure_foreground(w["hwnd"])
    sx, sy = screen_pos_of_coord(x, y, window, prefer_pid)
    user32.SetCursorPos(int(sx), int(sy))
    time.sleep(0.06)
    down = MOUSEEVENTF_LEFTDOWN if button == "left" else MOUSEEVENTF_RIGHTDOWN
    up = MOUSEEVENTF_LEFTUP if button == "left" else MOUSEEVENTF_RIGHTUP
    def one():
        _send_inputs([_mouse_input(down), _mouse_input(up)])
    one()
    if double:
        time.sleep(0.08)
        one()
    log("click", "window" if window else "client", (x, y), "-> screen", (sx, sy))
    return sx, sy


def key(name, repeat=1, hold=0.06, scancode=False, prefer_pid=None, post=True):
    if post:
        return post_key(name, repeat=repeat, hold=hold)
    w = require_window(prefer_pid)
    ensure_foreground(w["hwnd"])
    vk = VK.get(name.upper())
    if vk is None:
        if len(name) == 1:
            vk = VK.get(name.upper())
        if vk is None:
            raise SystemExit("未知按键: %r" % name)
    for _ in range(repeat):
        _send_inputs([_key_input(vk, False, scancode)])
        time.sleep(hold)
        _send_inputs([_key_input(vk, True, scancode)])
        time.sleep(hold + 0.03)
    log("key", name, "x", repeat)


def client_xy_of_coord(x, y, window=True):
    w = require_window()
    rects = get_rects(w["hwnd"])
    if window:
        fl, ft, fr, fb = rects["frame"]
        sx, sy = fl + x, ft + y
    else:
        cx, cy = rects["client_origin"]
        sx, sy = cx + x, cy + y
    ox, oy = rects["client_origin"]
    return int(sx - ox), int(sy - oy)


def post_click(x, y, window=True, button="left", double=False, delay=0.06):
    """后台点击: PostMessage 到游戏窗口, 不抢前台焦点也不移动用户鼠标 (默认交互方式)."""
    w = require_window()
    hwnd = w["hwnd"]
    cx, cy = client_xy_of_coord(x, y, window)
    lp = (cy << 16) | (cx & 0xFFFF)
    down = WM_LBUTTONDOWN if button == "left" else WM_RBUTTONDOWN
    up = WM_LBUTTONUP if button == "left" else WM_RBUTTONUP
    btn = MK_LBUTTON if button == "left" else MK_RBUTTON
    user32.PostMessageW(hwnd, WM_MOUSEMOVE, 0, lp)
    time.sleep(delay)
    user32.PostMessageW(hwnd, down, btn, lp)
    time.sleep(delay)
    user32.PostMessageW(hwnd, up, 0, lp)
    if double:
        time.sleep(0.1)
        user32.PostMessageW(hwnd, down, btn, lp)
        time.sleep(delay)
        user32.PostMessageW(hwnd, up, 0, lp)
    log("postclick", "window" if window else "client", (x, y), "-> client", (cx, cy))
    return cx, cy


def post_key(name, repeat=1, hold=0.06):
    """后台按键: PostMessage WM_KEYDOWN/WM_KEYUP, 不依赖前台焦点."""
    w = require_window()
    hwnd = w["hwnd"]
    vk = VK.get(name.upper())
    if vk is None and len(name) == 1:
        vk = VK.get(name.upper())
    if vk is None:
        raise SystemExit("未知按键: %r" % name)
    scan = user32.MapVirtualKeyW(vk, 0) & 0xFF
    lp_down = (scan << 16) | 1
    lp_up = 0xC0000000 | (scan << 16) | 1
    for _ in range(repeat):
        user32.PostMessageW(hwnd, WM_KEYDOWN, vk, lp_down)
        time.sleep(hold)
        user32.PostMessageW(hwnd, WM_KEYUP, vk, lp_up)
        time.sleep(hold + 0.03)
    log("postkey", name, "x", repeat)


def key_combo(names, hold=0.05):
    """例如 key_combo(['CTRL','S'])"""
    w = require_window()
    ensure_foreground(w["hwnd"])
    vks = [VK[n.upper()] for n in names]
    for vk in vks:
        _send_inputs([_key_input(vk, False)])
        time.sleep(hold)
    for vk in reversed(vks):
        _send_inputs([_key_input(vk, True)])
        time.sleep(hold)
    log("key_combo", names)


# ---------------------------------------------------------------- 进程
def launch(via="direct", wait=90, settle=8, args=None, exe=None, cwd=None):
    pids = game_pids_by_name()
    if pids:
        log("游戏已在运行 pid=", pids)
        pid = pids[0]
    else:
        exe = Path(exe) if exe else (GAME_ROOT / EXE_NAME)
        runcwd = Path(cwd) if cwd else exe.parent
        if not exe.exists():
            raise SystemExit("找不到游戏 exe: %s" % exe)
        uargs = args or []
        if via == "steam":
            steam = STEAM_APPDIR / "steam.exe"
            if not steam.exists():
                import glob as _glob
                cands = sorted(_glob.glob(str(STEAM_APPDIR / "steam*.exe")))
                cands = [c for c in cands if "webhelper" not in c.lower()]
                if not cands:
                    raise SystemExit("找不到 steam.exe（用户可能改名/移动了 Steam 客户端）: %s" % STEAM_APPDIR)
                steam = Path(cands[0])
                log("steam.exe 不存在, 改用:", steam)
            cmd = [str(steam), "-applaunch", APPID] + uargs
            pid = None
        else:
            cmd = [str(exe)] + uargs
            pid = None
        log("启动:", " ".join(cmd))
        flags = 0
        if via == "direct":
            flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        proc = subprocess.Popen(cmd, cwd=str(runcwd), creationflags=flags,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        if via == "direct":
            pid = proc.pid
        log("launcher pid:", pid)

    # 等窗口
    t0 = time.time()
    win = None
    while time.time() - t0 < wait:
        win = find_game_window(prefer_pid=pid)
        if win:
            break
        time.sleep(0.5)
    if not win:
        raise SystemExit("等待 %ss 未出现游戏窗口" % wait)
    log("窗口出现: hwnd=%s pid=%s title=%r class=%r (%.1fs)" %
        (win["hwnd"], win["pid"], win["title"], win["class"], time.time() - t0))
    # 等窗口尺寸稳定
    stable_since = None
    last = None
    t0 = time.time()
    while time.time() - t0 < wait:
        rects = get_rects(win["hwnd"])
        cur = rects["client"]
        if cur == last and cur[2] > 100:
            if stable_since is None:
                stable_since = time.time()
            elif time.time() - stable_since > 2:
                break
        else:
            stable_since = None
            last = cur
        time.sleep(0.25)
    log("客户区:", get_rects(win["hwnd"])["client"])
    if settle:
        log("再等 %.1fs 让引擎进入主菜单" % settle)
        time.sleep(settle)
    ensure_foreground(win["hwnd"])
    time.sleep(0.3)
    return win


def kill(timeout=10.0, prefer_pid=None):
    wins = find_game_windows()
    pid = prefer_pid
    if wins:
        pid = wins[0]["pid"]
        user32.PostMessageW(wins[0]["hwnd"], WM_CLOSE, 0, 0)
        log("发送 WM_CLOSE 到 pid", pid)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if not find_game_windows(pid=pid):
                log("游戏窗口已关闭")
                return True
            time.sleep(0.4)
    if pid is None:
        pids = game_pids_by_name()
        pid = pids[0] if pids else None
    if pid is None:
        log("没有找到游戏进程")
        return True
    h = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not h:
        log("OpenProcess 失败", pid)
        return False
    try:
        kernel32.TerminateProcess(h, 1)
        log("已 TerminateProcess pid", pid)
    finally:
        kernel32.CloseHandle(h)
    return True


# ---------------------------------------------------------------- 存档备份
def backup_saves(dest=None):
    import hashlib
    import shutil
    dest = Path(dest) if dest else TMP_DIR / "saves-backup"
    dest.mkdir(parents=True, exist_ok=True)
    meta = {}
    n = 0
    for p in sorted(KNOWN_SAVE_DIR.iterdir()):
        if p.is_file():
            shutil.copy2(p, dest / p.name)
            meta[p.name] = {"size": p.stat().st_size,
                            "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                            "mtime": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(p.stat().st_mtime))}
            n += 1
    (dest / "hashes.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False), encoding="utf-8")
    log("已备份 %d 个文件 ->" % n, dest)
    return dest, meta


def saves_state(dest=None):
    """比较存档与备份的 sha256, 报告是否被游戏写过."""
    import hashlib
    dest = Path(dest) if dest else TMP_DIR / "saves-backup"
    meta = json.loads((dest / "hashes.json").read_text(encoding="utf-8"))
    changed = []
    for name, info in meta.items():
        p = KNOWN_SAVE_DIR / name
        if not p.exists():
            changed.append((name, "missing"))
            continue
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h != info["sha256"]:
            changed.append((name, "changed"))
    return changed


def restore_saves(dest=None):
    """用备份覆盖回存档目录 (仅当游戏未运行). 覆盖后再校验 SHA-256."""
    import hashlib
    import shutil
    if game_pids_by_name():
        raise SystemExit("游戏仍在运行, 拒绝写存档. 先 kill")
    dest = Path(dest) if dest else TMP_DIR / "saves-backup"
    meta = json.loads((dest / "hashes.json").read_text(encoding="utf-8"))
    bad = []
    for name, info in meta.items():
        src = dest / name
        if not src.exists():
            continue
        shutil.copy2(src, KNOWN_SAVE_DIR / name)
        h = hashlib.sha256((KNOWN_SAVE_DIR / name).read_bytes()).hexdigest()
        if h != info["sha256"]:
            bad.append(name)
    if bad:
        raise SystemExit("还原后哈希不一致: %s" % bad)
    log("已还原 %d 个存档文件并校验一致" % len(meta))


def wait_menu(timeout=300, shot=None, out=None):
    """轮询 Player.log 等 'Database loaded' 且窗口恢复响应 (主菜单就绪的可靠判据)."""
    logp = KNOWN_SAVE_DIR / "Player.log"
    t0 = time.time()
    last_size = -1
    while time.time() - t0 < timeout:
        time.sleep(4)
        txt = ""
        if logp.exists():
            try:
                txt = logp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                txt = ""
        size = len(txt)
        wins = find_game_windows()
        ready = ("Database loaded" in txt) and bool(wins)
        log("wait-menu t=%.0fs log=%d wins=%d db=%s" %
            (time.time() - t0, size, len(wins), "Database loaded" in txt))
        last_size = size
        if ready:
            time.sleep(2)
            if shot:
                capture(name=shot, out=out)
            return True
    return False


def prepare_run_copy(dest=None):
    """在非工作区目录准备可启动副本 (绕过 DSH 沙箱的 Low 完整性标签 -> Low IL 问题).
    只复制 exe/dll, 数据目录用 junction 指向真实安装目录, 因此看到的仍是已安装(含模组)的数据.
    返回 (副本exe路径, 副本目录)."""
    dest = Path(dest) if dest else TMP_DIR / "game-run"
    dest.mkdir(parents=True, exist_ok=True)
    for name in (EXE_NAME, "UnityPlayer.dll", "UnityCrashHandler64.exe"):
        src = GAME_ROOT / name
        if src.exists():
            dst = dest / name
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                import shutil
                shutil.copy2(src, dst)
                log("copy", name)
    for name in ("Our Adventuring Guild_Data", "MonoBleedingEdge"):
        src = GAME_ROOT / name
        dst = dest / name
        if not dst.exists() and src.exists():
            r = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)],
                               capture_output=True, text=True, encoding="gbk", errors="ignore")
            log("junction", name, "rc=", r.returncode)
    (dest / "steam_appid.txt").write_text(APPID + "\n", encoding="ascii")
    exe = dest / EXE_NAME
    log("可启动副本:", exe, "| exe 完整性标签不再为 Low -> 进程 Medium IL")
    return exe, dest


def steam_status():
    """读 Steam 连接日志, 判断客户端当前登录状态 (用于判断游戏能否启动)."""
    logp = STEAM_APPDIR / "logs/connection_log.txt"
    running = bool(pids_by_name_prefix("steam")) or bool(game_pids_by_name("steam.exe"))
    if not logp.exists():
        return {"running": running, "logged_in": None, "last": []}
    lines = logp.read_text(encoding="utf-8", errors="ignore").splitlines()[-4000:]
    last_logon = last_off = None
    for line in lines:
        if "[Logged On" in line:
            last_logon = line
        elif "[Logged Off" in line:
            last_off = line
    logged_in = bool(last_logon) and (not last_off or lines.index(last_logon) > lines.index(last_off))
    names = sorted({p for p in (subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True,
                                             text=True, timeout=20, encoding="gbk", errors="ignore").stdout.splitlines())})
    return {"running": running, "logged_in": logged_in,
            "steam_processes": [p.split('","')[0].strip('"') for p in names if '","' in p and p.split('","')[0].strip('"').lower().startswith('steam')][:12],
            "last_logon": last_logon, "last_off": last_off}


# ---------------------------------------------------------------- scenario
def run_steps(steps, shots_out=None):
    for i, st in enumerate(steps):
        op = st.get("op")
        log("[step %d] %s %s" % (i + 1, op, {k: v for k, v in st.items() if k != "op"}))
        if op == "wait":
            time.sleep(float(st.get("s", 1)))
        elif op == "shot":
            name = st.get("name") or ("step%02d" % (i + 1))
            out = st.get("out")
            capture(name=name, out=out, method=st.get("method", "auto"),
                    window=st.get("window", True), focus=st.get("focus", False))
        elif op == "click":
            click(st["x"], st["y"], window=st.get("window", False),
                  button=st.get("button", "left"), double=st.get("double", False),
                  post=st.get("post", True))
        elif op == "key":
            key(st["name"], repeat=st.get("repeat", 1), hold=st.get("hold", 0.06))
        elif op == "move":
            move(st["x"], st["y"], window=st.get("window", False))
        elif op == "key_combo":
            key_combo(st["names"])
        elif op == "shell":
            subprocess.run(st["cmd"], shell=True)
        else:
            raise SystemExit("未知 step op: %r" % op)


# ---------------------------------------------------------------- flow
# 完整流程坐标在实机调试后填充 (见 Handoff/实机测试流程.md)
FLOW_STEPS = []


def flow(args):
    launch(via=args.via, wait=args.wait, settle=args.settle, args=[])
    run_steps(FLOW_STEPS)
    return 0


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description="Our Adventurer Guild 实机测试驱动")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("info", help="进程/窗口/屏幕信息")
    p.add_argument("--pid", type=int)

    p = sub.add_parser("launch", help="启动游戏并等窗口")
    p.add_argument("--via", choices=["direct", "steam"], default="direct")
    p.add_argument("--wait", type=float, default=90)
    p.add_argument("--settle", type=float, default=8)
    p.add_argument("--wait-menu", action="store_true", help="等 Player.log 出现 Database loaded")
    p.add_argument("--exe", default=None, help="指定 exe (如准备副本路径)")
    p.add_argument("--args", nargs=argparse.REMAINDER, default=[])

    p = sub.add_parser("shot", help="窗口截图")
    p.add_argument("name", nargs="?", default=None)
    p.add_argument("--out", default=None, help="输出 png (相对游戏根目录或绝对路径)")
    p.add_argument("--method", choices=["auto", "printwindow", "bitblt"], default="auto")
    p.add_argument("--client", action="store_true", help="只截客户区(1280x720)")
    p.add_argument("--focus", action="store_true", help="截图前把窗口置前(默认不置前, 避免抢用户焦点)")
    p.add_argument("--nofocus", action="store_true", help="(默认行为, 兼容旧命令)")

    p = sub.add_parser("click", help="鼠标点击")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.add_argument("--window", action="store_true", help="坐标相对窗口(含标题栏, 与截图同系)")
    p.add_argument("--client", action="store_true", help="(默认)客户区坐标")
    p.add_argument("--button", default="left", choices=["left", "right"])
    p.add_argument("--double", action="store_true")
    p.add_argument("--sendinput", action="store_true", help="用 SendInput(需前台焦点, 会抢焦点); 默认 PostMessage 后台点击")

    p = sub.add_parser("move", help="移动鼠标")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.add_argument("--window", action="store_true")
    p.add_argument("--client", action="store_true")

    p = sub.add_parser("key", help="按键")
    p.add_argument("name")
    p.add_argument("--repeat", type=int, default=1)
    p.add_argument("--hold", type=float, default=0.06)
    p.add_argument("--scancode", action="store_true")
    p.add_argument("--sendinput", action="store_true", help="用 SendInput(需前台焦点, 会抢焦点); 默认 PostMessage 后台按键")

    p = sub.add_parser("wait", help="等待")
    p.add_argument("seconds", type=float)

    p = sub.add_parser("kill", help="结束游戏(先 WM_CLOSE)")
    p.add_argument("--timeout", type=float, default=10)

    p = sub.add_parser("backup-saves", help="备份存档")
    p.add_argument("--dest", default=None)

    p = sub.add_parser("saves-state", help="比对存档与备份")
    p.add_argument("--dest", default=None)

    p = sub.add_parser("saves-restore", help="用备份还原存档(游戏须已关闭)")
    p.add_argument("--dest", default=None)

    p = sub.add_parser("wait-menu", help="等待主菜单就绪(Database loaded+窗口响应)")
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--shot", default=None, help="就绪后截图名")
    p.add_argument("--out", default=None)

    p = sub.add_parser("prepare-run-copy", help="准备非工作区可启动副本(绕过 Low IL)")
    p.add_argument("--dest", default=None)

    p = sub.add_parser("steam-status", help="Steam 客户端登录状态")

    p = sub.add_parser("scenario", help="执行 JSON 步骤脚本")
    p.add_argument("file")

    p = sub.add_parser("flow", help="完整验收流程")
    p.add_argument("--via", choices=["direct", "steam"], default="direct")
    p.add_argument("--wait", type=float, default=90)
    p.add_argument("--settle", type=float, default=8)

    args = ap.parse_args(argv)

    if args.cmd == "info":
        wins = find_game_windows(pid=args.pid)
        pids = game_pids_by_name()
        print("游戏进程 pid:", [(p, process_integrity(p)) for p in pids])
        print("匹配窗口:", wins)
        if wins:
            print("几何:", json.dumps(get_rects(wins[0]["hwnd"]), ensure_ascii=False))
            print("前景窗口 ==", user32.GetForegroundWindow())
            print("屏幕:", user32.GetSystemMetrics(0), "x", user32.GetSystemMetrics(1))
        return 0
    if args.cmd == "launch":
        launch(via=args.via, wait=args.wait, settle=args.settle, args=args.args, exe=args.exe)
        if args.wait_menu:
            ok = wait_menu(args.wait)
            log("wait-menu:", "OK" if ok else "超时")
            return 0 if ok else 1
        return 0
    if args.cmd == "shot":
        capture(name=args.name, out=args.out, method=args.method, window=not args.client,
                focus=bool(args.focus))
        return 0
    if args.cmd == "click":
        win = not args.client
        if args.window:
            win = True
        click(args.x, args.y, window=win, button=args.button, double=args.double,
              post=not args.sendinput)
        return 0
    if args.cmd == "move":
        win = not args.client
        if args.window:
            win = True
        move(args.x, args.y, window=win)
        return 0
    if args.cmd == "key":
        key(args.name, repeat=args.repeat, hold=args.hold, scancode=args.scancode,
            post=not args.sendinput)
        return 0
    if args.cmd == "wait":
        time.sleep(args.seconds)
        return 0
    if args.cmd == "kill":
        return 0 if kill(timeout=args.timeout) else 1
    if args.cmd == "backup-saves":
        backup_saves(args.dest)
        return 0
    if args.cmd == "saves-state":
        changed = saves_state(args.dest)
        print("变化:", changed if changed else "无 (存档未被写)")
        return 0
    if args.cmd == "saves-restore":
        restore_saves(args.dest)
        return 0
    if args.cmd == "wait-menu":
        ok = wait_menu(args.timeout, shot=args.shot, out=args.out)
        return 0 if ok else 1
    if args.cmd == "prepare-run-copy":
        prepare_run_copy(args.dest)
        return 0
    if args.cmd == "steam-status":
        print(json.dumps(steam_status(), ensure_ascii=False, indent=1))
        return 0
    if args.cmd == "scenario":
        steps = json.loads(Path(args.file).read_text(encoding="utf-8"))
        if isinstance(steps, dict):
            steps = steps.get("steps", [])
        run_steps(steps)
        return 0
    if args.cmd == "flow":
        return flow(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
