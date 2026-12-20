# -*- coding: utf-8 -*-
"""
激活码全自动工具：二维码扫描解密 + 屏幕自动点击输入
流程：
1. 全屏循环捕捉二维码（多尺度+图像增强，识别率高）
2. 解析 URL 参数 -> MD5 派生密钥 -> AES-CBC 解密出激活码
3. 自动切换到「激活码解锁」页，逐位点击数字键盘输入激活码
依赖：pip install pycryptodome pillow pyzbar opencv-python numpy pyautogui
"""

import base64
import ctypes
import hashlib
import sys
import time
from urllib.parse import unquote_plus

import cv2
import numpy as np
from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from PIL import ImageGrab
from pyzbar.pyzbar import decode as zbar_decode
import pyautogui

# ================= 0. 环境初始化 =================

# Windows DPI 感知，解决 125%/150% 缩放导致的坐标偏移
if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        ctypes.windll.user32.SetProcessDPIAware()

pyautogui.FAILSAFE = True     # 鼠标甩到左上角紧急停止
pyautogui.PAUSE = 0.05


# ================= 1. 解密核心逻辑 =================

def md5(s: str) -> str:
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def evp_bytes_to_key(password: bytes, salt: bytes, key_len=32, iv_len=16):
    derived = b""
    prev = b""
    while len(derived) < key_len + iv_len:
        prev = hashlib.md5(prev + password + salt).digest()
        derived += prev
    return derived[:key_len], derived[key_len:key_len + iv_len]


def crypto_js_aes_decrypt(ciphertext_b64: str, password: str) -> str:
    raw = base64.b64decode(ciphertext_b64)
    if raw[:8] != b"Salted__":
        raise ValueError("不是 CryptoJS/OpenSSL 格式（缺少 Salted__ 头）")
    salt = raw[8:16]
    actual_ct = raw[16:]
    key, iv = evp_bytes_to_key(password.encode("utf-8"), salt)
    cipher = AES.new(key, AES.MODE_CBC, iv)
    plain = unpad(cipher.decrypt(actual_ct), AES.block_size, style="pkcs7")
    return plain.decode("utf-8")


def parse_url(url: str) -> dict:
    params = {}
    if "?" not in url:
        return params
    query = url.split("?", 1)[1]
    for pair in query.split("&"):
        if not pair:
            continue
        k, _, v = pair.partition("=")
        params[k] = unquote_plus(v)
    return params


def decrypt_activation_code(url: str) -> str:
    params = parse_url(url)
    _d = params.get("_d", "")
    _k = params.get("_k", "")
    _p = params.get("_p", "")
    if not _p:
        raise ValueError("URL 中缺少 _p 参数")
    key_md5 = md5(_k + _d)
    return crypto_js_aes_decrypt(_p, key_md5)


# ================= 2. 二维码识别（多尺度 + 图像增强） =================

SCALE_FACTORS = (1.0, 1.5, 2.0, 3.0)


def pil_to_cv(img_pil) -> np.ndarray:
    return cv2.cvtColor(np.array(img_pil), cv2.COLOR_RGB2BGR)


def build_candidates(bgr: np.ndarray):
    """生成候选图像：灰度 / CLAHE增强 / Otsu二值化 × 多尺度"""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    enhanced = clahe.apply(gray)
    _, otsu = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    for base in (gray, enhanced, otsu):
        for scale in SCALE_FACTORS:
            if scale == 1.0:
                yield base
            else:
                yield cv2.resize(base, None, fx=scale, fy=scale,
                                 interpolation=cv2.INTER_NEAREST)


def decode_qr_from_screen(bbox=None):
    """截取屏幕并识别二维码，成功返回内容字符串，否则返回 None"""
    img = ImageGrab.grab(bbox=bbox)
    bgr = pil_to_cv(img)
    for candidate in build_candidates(bgr):
        for r in zbar_decode(candidate):
            data = r.data.decode("utf-8", errors="ignore").strip()
            if data:
                return data
    return None


# ================= 3. 屏幕自动点击（分辨率自适应） =================

SW, SH = pyautogui.size()           # 当前屏幕真实分辨率

# 按键比例坐标表（相对于屏幕宽高的百分比）
KEYS = {
    '1': (0.448, 0.367), '2': (0.500, 0.367), '3': (0.552, 0.367),
    '4': (0.448, 0.465), '5': (0.500, 0.465), '6': (0.552, 0.465),
    '7': (0.448, 0.564), '8': (0.500, 0.564), '9': (0.552, 0.564),
    '0':   (0.500, 0.662),
    'del': (0.552, 0.662),
    'scan': (0.586, 0.786),
    'code': (0.531, 0.786),
}


def tap(key, delay=0.15):
    """按逻辑键名点击，自动换算到当前分辨率"""
    if key not in KEYS:
        return False
    rx, ry = KEYS[key]
    x, y = int(SW * rx), int(SH * ry)
    pyautogui.click(x, y)
    time.sleep(delay)
    return True


def input_code(code, delay=0.2):
    """逐位点击输入激活码"""
    for ch in str(code):
        tap(ch, delay)


def clear_code(times=6, delay=0.1):
    """清空已输入内容"""
    for _ in range(times):
        tap('del', delay)


def switch_to_code_tab():
    """切换到「激活码解锁」页"""
    tap('code')
    time.sleep(0.5)


# ================= 4. 主流程：扫描 -> 解密 -> 自动输入 =================

def scan_and_fill(timeout=30, interval=0.4, bbox=None, auto_click=True):
    """
    全屏捕捉二维码 -> 解密激活码 -> 自动点击输入
    :param auto_click: True 则自动点击输入，False 则只打印激活码
    """
    print("\n🚀 程序已启动，正在全屏捕捉二维码...")
    print(f"⏳ 请在 {timeout} 秒内将二维码显示在屏幕上！\n")

    start_time = time.time()
    last_data = None
    fail_count = 0

    while time.time() - start_time < timeout:
        try:
            data = decode_qr_from_screen(bbox=bbox)

            if data and data != last_data:
                print(f"✅ 识别到二维码: {data[:60]}{'...' if len(data) > 60 else ''}")
                try:
                    code = decrypt_activation_code(data)
                    print(f"🔑 解密成功，激活码为: {code}")
                    last_data = data
                    fail_count = 0

                    if auto_click:
                        print("🖱️ 开始自动输入激活码...")
                        switch_to_code_tab()
                        clear_code(6)          # 先清空可能残留的输入
                        input_code(code, delay=0.2)
                        print("✅ 激活码输入完成！")
                    return code

                except Exception as e:
                    fail_count += 1
                    print(f"⚠️ 识别到二维码，但解密失败: {e}")
                    if fail_count >= 3:
                        print("❌ 连续 3 次解密失败，跳过该二维码继续扫描...\n")
                        last_data = data
                        fail_count = 0

        except Exception as e:
            print(f"[截图异常] {e}")

        time.sleep(interval)

    print("⏱️ 捕捉超时，程序自动退出。")
    return None


if __name__ == "__main__":
    # 倒计时，留时间切到目标窗口
    for i in range(3, 0, -1):
        print(f"{i} 秒后开始扫描...")
        time.sleep(1)

    # 只扫描屏幕中央区域可提速（按需修改坐标）
    # CENTER_BOX = (400, 150, 880, 630)
    # scan_and_fill(timeout=30, interval=0.4, bbox=CENTER_BOX, auto_click=True)

    scan_and_fill(timeout=30, interval=0.4, auto_click=True)
