# -*- coding: utf-8 -*-
"""wxr_brand — 品牌 / 版权 / GitHub / 版本自检（v2.1）

所有 CLI 输出与产出的 HTML 都从这里取标识，避免散落各处。
"""
from __future__ import annotations

import html
import json
import os
import sys

NAME = "wxsave"
VERSION = "2.8.1"
LICENSE = "wxsave License (Apache-2.0)"
AUTHOR = "wxsave contributors"
# 发布时替换成真实仓库地址；也支持环境变量覆盖（新名 WXSAVE_REPO，旧名 WECHAT_READER_REPO 兼容一次）
REPO_URL = os.environ.get("WXSAVE_REPO") or os.environ.get("WECHAT_READER_REPO") or "https://github.com/ikevss/wxsave"
SKILL_MD = "SKILL.md"

# 各产出 HTML 里统一显示的署名横幅（内联样式，不依赖外部 CSS）
BANNER_HTML = (
    '<div style="margin:26px 0 0;max-width:720px;padding:14px 18px;background:#f8fafc;'
    'border-left:4px solid #2563eb;color:#3c4a59;font-size:16px;line-height:1.8">'
    '<b style="color:#1e293b">wxsave</b> v{version} · 由 '
    '<a href="{repo}" style="color:#2563eb;text-decoration:none">{repo}</a> 发布 · '
    '许可 wxsave License（Apache-2.0 + 附加条款：保留署名 · 外部托管/商用需授权）· '
    '本页由该 Skill 自动生成，数据仅存本机。</div>'
)


def banner() -> str:
    return BANNER_HTML.format(version=VERSION, repo=html.escape(REPO_URL), license=LICENSE)


def cli_header() -> str:
    return f"{NAME} v{VERSION} · {LICENSE} · {REPO_URL}"


def version_info() -> dict:
    """本地版本信息；check_update=True 时尝试读 GitHub 最新 release（可选联网）。"""
    info = {"name": NAME, "version": VERSION, "license": LICENSE,
            "repo": REPO_URL, "latest": None, "update_available": None, "note": ""}
    info["note"] = (
        "用 --check-update 查 GitHub 最新版（只查 release，不传任何用户数据）；"
        "仓库地址可用环境变量 WXSAVE_REPO 覆盖。"
    )
    return info


def print_version(verbose: bool = True):
    v = version_info()
    print(cli_header())
    if verbose:
        print("  检查更新: python scripts/wx_reader.py version --check-update")
        print("  " + v["note"])
    return v


def check_update(timeout: int = 8):
    """显式联网检查 GitHub 最新 release tag。失败不报错，只返回说明。"""
    import urllib.request
    url = REPO_URL.rstrip("/") + "/releases/latest"
    if "github.com/" == REPO_URL.rstrip("/") or not REPO_URL.startswith("http"):
        return {"ok": False, "msg": "仓库地址未配置（仍是占位），无法检查更新"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "wxsave-version-check"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            final = r.geturl().rstrip("/")
        latest = final.split("/")[-1].lstrip("v")
        if not latest or latest == "latest":
            return {"ok": False, "msg": "没有找到 release tag"}
        return {"ok": True, "latest": latest, "current": VERSION,
                "update_available": latest != VERSION,
                "msg": f"本地 {VERSION} / 最新 {latest}" + ("（建议升级）" if latest != VERSION else "（已是最新）")}
    except Exception as e:
        return {"ok": False, "msg": f"检查失败（不影响使用）: {e}"}
