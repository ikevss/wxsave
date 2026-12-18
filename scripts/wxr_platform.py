# -*- coding: utf-8 -*-
"""wxr_platform — 平台 / 微信版本探测与支持矩阵（v2.0）

只读探测：不启动/不修改微信。
"""
from __future__ import annotations

import glob
import os
import plistlib
import subprocess
import sys


def _win_file_version(path: str) -> str:
    try:
        import ctypes
        from ctypes import wintypes
        ver = ctypes.windll.version
        ver.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(wintypes.DWORD)]
        ver.GetFileVersionInfoSizeW.restype = wintypes.DWORD
        ver.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
        ver.GetFileVersionInfoW.restype = wintypes.BOOL
        ver.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR,
                                       ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(wintypes.UINT)]
        ver.VerQueryValueW.restype = wintypes.BOOL

        size = ver.GetFileVersionInfoSizeW(path, None)
        if not size:
            return ""
        buf = ctypes.create_string_buffer(size)
        if not ver.GetFileVersionInfoW(path, 0, size, buf):
            return ""

        class VS_FIXEDFILEINFO(ctypes.Structure):
            _fields_ = [("dwSignature", wintypes.DWORD), ("dwStrucVersion", wintypes.DWORD),
                        ("dwFileVersionMS", wintypes.DWORD), ("dwFileVersionLS", wintypes.DWORD),
                        ("dwProductVersionMS", wintypes.DWORD), ("dwProductVersionLS", wintypes.DWORD),
                        ("dwFileFlagsMask", wintypes.DWORD), ("dwFileFlags", wintypes.DWORD),
                        ("dwFileOS", wintypes.DWORD), ("dwFileType", wintypes.DWORD),
                        ("dwFileSubtype", wintypes.DWORD), ("dwFileDateMS", wintypes.DWORD),
                        ("dwFileDateLS", wintypes.DWORD)]

        p = ctypes.c_void_p()
        n = wintypes.UINT()
        if ver.VerQueryValueW(ctypes.cast(buf, ctypes.c_void_p), "\\",
                              ctypes.byref(p), ctypes.byref(n)) and p.value:
            fi = ctypes.cast(p, ctypes.POINTER(VS_FIXEDFILEINFO)).contents
            return "%d.%d.%d.%d" % (fi.dwFileVersionMS >> 16, fi.dwFileVersionMS & 0xFFFF,
                                     fi.dwFileVersionLS >> 16, fi.dwFileVersionLS & 0xFFFF)
    except Exception:
        pass
    return ""


def _find_win_exe():
    pats = []
    for d in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        for pf in ("Program Files", "Program Files (x86)"):
            base = f"{d}:\\{pf}\\Tencent"
            pats += [os.path.join(base, "Weixin", "Weixin.exe"), os.path.join(base, "WeChat", "WeChat.exe")]
    for p in pats:
        if os.path.exists(p):
            return p
    return ""


def _find_mac_app():
    for p in ("/Applications/Weixin.app", "/Applications/WeChat.app",
              os.path.expanduser("~/Applications/Weixin.app"),
              os.path.expanduser("~/Applications/WeChat.app")):
        if os.path.isdir(p):
            return p
    return ""


def detect_wechat():
    """返回 {platform, version, exe, running, support}"""
    info = {"platform": sys.platform, "version": "", "exe": "", "running": False, "support": ""}
    if sys.platform == "win32":
        exe = _find_win_exe()
        info["exe"] = exe
        if exe:
            info["version"] = _win_file_version(exe)
        try:
            r = subprocess.run(["tasklist"], capture_output=True, timeout=15)
            raw = r.stdout or b""
            low = raw.decode("gbk", "ignore").lower() + raw.decode("utf-8", "ignore").lower()
            info["running"] = ("weixin.exe" in low) or ("wechat.exe" in low)
        except Exception:
            pass
        v = info["version"]
        vt = _vt(v)
        if v == "4.2.0.53":
            info["support"] = "已实测（Windows 4.2.0.53；Config.Cipher 扫描 30/30 库）"
        elif vt and vt >= (4, 1, 10):
            info["support"] = "预期可用（>=4.1.10 走 Config.Cipher 扫描；该版本未单独实测）"
        elif vt and vt[0] == 4:
            info["support"] = "老版本回退（4.0.x 走 raw-key 内存扫描，wcdb-key-tool 自带）"
        elif v:
            info["support"] = "未知版本：仍会尝试，失败请见报错指引"
        else:
            info["support"] = "未找到 Weixin.exe 或读不到版本"
    elif sys.platform == "darwin":
        app = _find_mac_app()
        info["exe"] = app
        if app:
            try:
                with open(os.path.join(app, "Contents/Info.plist"), "rb") as fh:
                    pl = plistlib.load(fh)
                info["version"] = pl.get("CFBundleShortVersionString", "")
            except Exception:
                pass
        try:
            r = subprocess.run(["pgrep", "-x", "Weixin"], capture_output=True, text=True, timeout=10)
            ok = bool(r.stdout.strip())
            if not ok:
                r = subprocess.run(["pgrep", "-f", "Weixin.app/Contents/MacOS"], capture_output=True, text=True, timeout=10)
                ok = bool(r.stdout.strip())
            info["running"] = ok
        except Exception:
            pass
        info["support"] = "macOS 未实测（代码兼容：路径探测/解密导出/读归档；自动扫 key 可能不适用 4.1+）"
    else:
        info["support"] = "非 Windows/macOS：需手动 --db-storage + --keys-file"
    return info


def _vt(v: str):
    parts = []
    for x in (v or "").split("."):
        try:
            parts.append(int(x))
        except Exception:
            parts.append(0)
    return tuple(parts[:4]) if parts else None


def print_wechat(info: dict):
    print("微信平台:", info.get("platform", ""), "| 版本:", info.get("version") or "未探测到")
    if info.get("exe"):
        print("  程序:", info["exe"])
    print("  运行中:", "是" if info.get("running") else "否（取密钥需微信运行）")
    print("  支持度:", info.get("support", ""))
