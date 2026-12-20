# -*- coding: utf-8 -*-
"""
USB 授权监控程序
================
开机后驻留系统托盘，检测 U 盘插入：
  1. 发现新插入的可移动磁盘（也兼容被识别为"固定磁盘"的 U 盘）
  2. 检查该盘根目录是否存在 AUTO_UNLOCK_VERIFY.token 且令牌内容正确
  3. 校验通过 -> 运行 Unlock.exe；否则不运行
  4. 同一个 U 盘可多次触发：拔出再插会再次启动，也可点"立即检测"手动触发

托盘菜单：立即检测 / 退出
不产生任何日志文件，完全静默运行。

依赖：pip install pystray pillow
"""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

# ==================== 配置区（可按需修改） ====================

# U 盘根目录需要存在的校验文件名
VERIFY_FILENAME = "AUTO_UNLOCK_VERIFY.token"

# 校验令牌（必须与校验文件中的令牌一致）
EXPECTED_TOKEN = "dc31200bc5962c1f6f98f4b15316a0b24e56d3dbb7c0a397096c47b8a9f814e2"

# 要启动的程序名（优先在触发 U 盘根目录查找，其次本程序所在目录）
UNLOCK_EXE_NAMES = ("Unlock.exe", "AutoUnlock.exe")

# 也可以通过环境变量 UNLOCK_EXE_PATH 指定绝对路径（优先级最高，改完无需重编译）

# 轮询间隔（秒）。间隔越小检测越快，CPU 占用略高
POLL_INTERVAL = 2.0

# =============================================================


def _app_dir() -> Path:
    """兼容源码运行与 PyInstaller onefile 打包后的路径。"""
    if getattr(sys, "frozen", False):
        return Path(os.path.dirname(os.path.abspath(sys.executable)))
    return Path(os.path.dirname(os.path.abspath(__file__)))


APP_DIR = _app_dir()
SYSTEM_DRIVE = (os.environ.get("SystemDrive", "C:").rstrip("\\") + "\\").upper()

_kernel32 = ctypes.windll.kernel32
_kernel32.GetLogicalDrives.restype = ctypes.c_uint
_kernel32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
_kernel32.GetDriveTypeW.restype = ctypes.c_uint

_MUTEX_HANDLE = None  # 保持句柄，防止被 GC 关闭


def ensure_single_instance() -> bool:
    """返回 True 表示本实例是第一个；False 表示已有实例在运行。"""
    global _MUTEX_HANDLE
    name = "Global\\USBMonitor_AutoUnlock_SingleInstance"
    handle = _kernel32.CreateMutexW(None, False, name)
    if not handle:
        return True  # 创建失败时不阻断运行
    _MUTEX_HANDLE = handle
    return _kernel32.GetLastError() != 183  # 183 = ERROR_ALREADY_EXISTS


def log(message: str) -> None:
    """按要求不产生任何日志：空实现，保留调用点以便日后需要时恢复。"""
    return


def get_drives() -> list[str]:
    """返回当前可用的非系统盘（可移动 + 固定），如 ['D:\\', 'E:\\']。"""
    result = []
    mask = _kernel32.GetLogicalDrives()
    for i in range(26):
        if not (mask & (1 << i)):
            continue
        drive = f"{chr(65 + i)}:\\"
        if drive.upper() == SYSTEM_DRIVE:
            continue
        drive_type = _kernel32.GetDriveTypeW(drive)
        if drive_type in (2, 3):  # DRIVE_REMOVABLE / DRIVE_FIXED
            result.append(drive)
    return result


def check_verify_file(drive: str) -> bool:
    """检查校验文件是否存在且令牌正确。"""
    path = Path(drive) / VERIFY_FILENAME
    if not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8-sig", errors="ignore")
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line == EXPECTED_TOKEN:
                return True
        log(f"校验文件存在但令牌不匹配: {path}")
        return False
    except Exception as e:
        log(f"读取校验文件失败 {path}: {e}")
        return False


def find_unlock_exe(drive: str | None = None) -> Path | None:
    """查找要运行的程序。
    优先级：
      1. 环境变量 UNLOCK_EXE_PATH 指定的绝对路径
      2. 触发 U 盘根目录下的程序（与校验文件同目录）
      3. 程序所在目录下的程序
    """
    override = os.environ.get("UNLOCK_EXE_PATH", "").strip().strip('"')
    if override:
        p = Path(override)
        if p.is_file():
            return p
        log(f"环境变量 UNLOCK_EXE_PATH 指向的文件不存在: {override}")
    # 优先在运行触发的 U 盘根目录查找
    if drive:
        for name in UNLOCK_EXE_NAMES:
            p = Path(drive) / name
            if p.is_file():
                return p
    # 退而求其次：程序所在目录
    for name in UNLOCK_EXE_NAMES:
        p = APP_DIR / name
        if p.is_file():
            return p
    return None


def run_unlock(exe: Path, drive: str) -> None:
    try:
        subprocess.Popen([str(exe)], cwd=str(exe.parent), shell=False)
        log(f"已启动 {exe.name}（触发盘符 {drive}）")
    except Exception as e:
        log(f"启动 {exe.name} 失败: {e}")


def make_icon_image() -> Image.Image:
    """用代码画一个 U 盘 + 对勾的托盘图标，无需外部图标文件。"""
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((18, 6, 46, 44), radius=7, fill=(32, 116, 224, 255))
    d.rectangle((25, 44, 39, 58), fill=(205, 205, 210, 255))
    d.rectangle((28, 48, 36, 55), fill=(70, 70, 80, 255))
    d.line(((23, 25), (29, 31), (42, 17)), fill=(255, 255, 255, 255), width=4)
    return img


class Monitor:
    def __init__(self) -> None:
        self.known: set[str] = set(get_drives())  # 启动时已存在的盘不算"新插入"
        self.stop_event = threading.Event()
        self.icon: pystray.Icon | None = None

    def scan(self, force: bool = False) -> None:
        """扫描并触发。force=True 时即使已插着的盘也重新触发（用于托盘"立即检测"）。"""
        current = get_drives()
        for drive in current:
            # 自动轮询时只处理"新插入"的盘；force 时处理所有盘
            if drive in self.known and not force:
                continue
            log(f"检测到驱动器: {drive}")

            if not check_verify_file(drive):
                log(f"{drive} 未通过校验，不启动 Unlock.exe")
                continue

            exe = find_unlock_exe(drive)
            if exe is None:
                log("校验通过但 U 盘和程序目录下均未找到 Unlock.exe，已跳过启动")
                continue

            run_unlock(exe, drive)

        self.known = set(current)
        if self.icon is not None:
            try:
                self.icon.title = f"USB 授权监控（在线 · {len(current)} 个磁盘）"
            except Exception:
                pass

    def loop(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.scan()
            except Exception as e:
                log(f"扫描异常: {e}")
            self.stop_event.wait(POLL_INTERVAL)


def setup_tray(monitor: Monitor) -> pystray.Icon:
    def on_exit(icon, item) -> None:
        log("收到退出指令，程序结束")
        monitor.stop_event.set()
        icon.stop()

    def on_scan(icon, item) -> None:
        # 手动点击时强制重新触发所有已插入且校验通过的盘
        threading.Thread(target=monitor.scan, kwargs={"force": True}, daemon=True).start()

    menu = pystray.Menu(
        pystray.MenuItem("立即检测", on_scan),
        pystray.MenuItem("退出", on_exit),
    )
    icon = pystray.Icon("USBMonitor", make_icon_image(), "USB 授权监控", menu)
    monitor.icon = icon
    return icon


def main() -> None:
    if not ensure_single_instance():
        log("已有实例在运行，本实例退出")
        return

    log("=" * 46)
    log("USB 授权监控程序启动")
    exe = find_unlock_exe()
    log(f"目标程序: {exe if exe else '未找到 Unlock.exe（请核对位置）'}")
    log(f"校验文件: {VERIFY_FILENAME}")

    monitor = Monitor()
    threading.Thread(target=monitor.loop, daemon=True).start()
    setup_tray(monitor).run()
    log("程序已退出")


if __name__ == "__main__":
    main()
