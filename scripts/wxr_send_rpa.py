# -*- coding: utf-8 -*-
"""wxr_send_rpa — 在 wechatbot-new-debug 的 .venv 里跑的发送桥（由 wxr_send.py 调用）。

为什么单独一个脚本：wechatauto-replica 只装在独立的 wechatbot-new-debug/.venv 里，
wxsave 主环境不需要（也不应该）装它。父进程用那个 .venv 的 python 执行本脚本，
把请求/结果用 JSON 文件传递，避免 UI 自动化库的日志污染 stdout。

用法（父进程调用）：
  <venv>/python wxr_send_rpa.py <request.json> <result.json>

请求字段：app_dir（wechatbot-new-debug 目录）、who（会话显示名/wxid/群id）、kind(text/image/file)、
          text（kind=text）、path（kind=image/file 的本地文件路径）、verify(bool)
结果字段：ok(bool)、status(成功/失败/错误)、message、target、kind、data
"""
import json
import os
import sys
import time


def main():
    if len(sys.argv) < 3:
        print("usage: wxr_send_rpa.py <request.json> <result.json>", file=sys.stderr)
        return 2
    req_path, res_path = sys.argv[1], sys.argv[2]
    t0 = time.time()
    out = {"ok": False, "status": "错误", "message": "", "target": "", "data": None}
    try:
        with open(req_path, encoding="utf-8") as f:
            req = json.load(f)
        app_dir = req.get("app_dir") or ""
        who = str(req.get("who") or "").strip()
        kind = str(req.get("kind") or "text").strip().lower()
        text = str(req.get("text") or "")
        path = str(req.get("path") or "")
        verify = bool(req.get("verify", True))
        out["target"] = who
        out["kind"] = kind
        if not app_dir or not os.path.isdir(app_dir):
            raise RuntimeError("找不到 wechatbot-new-debug 目录: %r" % app_dir)
        sys.path.insert(0, app_dir)
        os.chdir(app_dir)
        from wxbot import WeChat  # noqa: E402
        w = WeChat(debug=False)
        name = who
        try:
            name = w._display_name(who) or who
        except Exception:
            pass
        out["target"] = name
        if kind == "image":
            ret = w._gui.send_image(path, who=name, verify=verify)
        elif kind == "file":
            ret = w._gui.send_file(path, who=name, verify=verify)
        else:
            ret = w._gui.send_msg(text, who=name, verify=verify)
        try:
            d = ret.to_dict() if hasattr(ret, "to_dict") else dict(ret)
        except Exception:
            d = {"status": "成功" if bool(ret) else "失败", "message": str(ret), "data": None}
        out["status"] = d.get("status") or ("成功" if d.get("ok") else "失败")
        out["message"] = d.get("message") or ""
        out["data"] = d.get("data")
        out["ok"] = (out["status"] == "成功")
    except Exception as e:
        out["ok"] = False
        out["status"] = "错误"
        out["message"] = "%s: %s" % (type(e).__name__, e)
    out["elapsed_ms"] = int(round((time.time() - t0) * 1000))
    try:
        with open(res_path, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
    except Exception:
        pass
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
