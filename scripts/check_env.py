#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
环境自检：确认这台机器能不能跑出成片。

    python scripts/check_env.py
    python scripts/check_env.py --json

检查 Python / Pillow / Node / Chrome / ffmpeg 五项，缺哪项会明确告诉你补法。
退出码 0 = 可以直接跑，1 = 有阻塞项。
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    import make_video as mv
except Exception as e:                                    # noqa: BLE001
    print(f"无法导入 make_video.py：{e}")
    sys.exit(1)

MIN_PY = (3, 9)
MIN_NODE = 22


def _try(fn):
    """跑一个探测函数，吞掉异常只留结果，避免自检本身崩掉。"""
    try:
        return fn()
    except Exception:                                      # noqa: BLE001
        return None


def check_python():
    v = sys.version_info
    ok = (v.major, v.minor) >= MIN_PY
    return {
        "name": "Python",
        "ok": ok,
        "detail": f"{v.major}.{v.minor}.{v.micro}",
        "need": "≥ 3.9",
        "fix": "https://www.python.org/downloads/" if not ok else "",
        "blocking": not ok,
    }


def check_pillow():
    def ver():
        import PIL
        return PIL.__version__
    v = _try(ver)
    if v is None:
        return {"name": "Pillow", "ok": False, "detail": "未安装", "need": "≥ 9.0",
                "fix": "pip install -r requirements.txt", "blocking": True}
    major = int(re.split(r"[.\-+]", v)[0] or 0)
    ok = major >= 9
    return {"name": "Pillow", "ok": ok, "detail": v, "need": "≥ 9.0",
            "fix": "" if ok else "pip install -U pillow", "blocking": not ok}


def check_node():
    p = mv.find_node()
    if not p:
        return {"name": "Node.js", "ok": False, "detail": "未找到", "need": "≥ 22",
                "fix": "装 Node ≥22（https://nodejs.org/）；或缺省也能跑，但会慢 5~10 倍",
                "blocking": False, "optional": True}
    out = _try(lambda: subprocess.run([p, "-v"], capture_output=True, text=True,
                                     timeout=15).stdout.strip())
    if not out:
        return {"name": "Node.js", "ok": False, "detail": p, "need": "≥ 22",
                "fix": "node -v 执行失败，检查安装", "blocking": False, "optional": True}
    m = re.match(r"v(\d+)", out)
    major = int(m.group(1)) if m else 0
    ok = major >= MIN_NODE
    return {
        "name": "Node.js", "ok": ok, "detail": f"{out}  ({p})", "need": "≥ 22",
        "fix": "" if ok else "版本低于 22 没有内置 WebSocket；渲染会退化成每帧起一次 Chrome",
        "blocking": False, "optional": not ok,
    }


def check_chrome():
    p = mv.find_chrome()
    if not p:
        return {"name": "Chrome / Edge", "ok": False, "detail": "未找到", "need": "任意近代版本",
                "fix": '装 Chrome，或 export CHROME_PATH="/path/to/chrome"', "blocking": True}
    return {"name": "Chrome / Edge", "ok": True, "detail": p, "need": "任意近代版本",
            "fix": "", "blocking": False}


def check_ffmpeg():
    p = mv.find_ffmpeg()
    if not p:
        return {"name": "ffmpeg", "ok": False, "detail": "未找到", "need": "任意近代版本",
                "fix": "pip install imageio-ffmpeg，或 export FFMPEG_PATH=/path/to/ffmpeg",
                "blocking": True}
    out = _try(lambda: subprocess.run([p, "-version"], capture_output=True, text=True,
                                     timeout=20).stdout.splitlines()[0])
    return {"name": "ffmpeg", "ok": True, "detail": f"{(out or 'ok')[:60]}  ({p})",
            "need": "任意近代版本", "fix": "", "blocking": False}


def main():
    ap = argparse.ArgumentParser(description="cam-shot-video 环境自检")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    args = ap.parse_args()

    rows = [check_python(), check_pillow(), check_node(), check_chrome(), check_ffmpeg()]
    blocking = [r for r in rows if r["blocking"]]
    degraded = [r for r in rows if not r["ok"] and not r["blocking"]]

    if args.json:
        print(json.dumps({"ok": not blocking, "checks": rows,
                          "blocking": [r["name"] for r in blocking],
                          "degraded": [r["name"] for r in degraded]},
                         ensure_ascii=False, indent=1))
    else:
        print("\n环境自检  cam-shot-video\n" + "─" * 62)
        for r in rows:
            mark = "OK  " if r["ok"] else ("缺  " if r["blocking"] else "降级")
            print(f"[{mark}] {r['name']:<14} {r['detail']}")
            if not r["ok"] and r["fix"]:
                print(f"       ↳ 需要 {r['need']}：{r['fix']}")
        print("─" * 62)
        if blocking:
            print(f"不能直接跑，缺 {len(blocking)} 项：{', '.join(r['name'] for r in blocking)}")
        elif degraded:
            print(f"可以跑，但有降级项：{', '.join(r['name'] for r in degraded)}（速度会慢）")
        else:
            print("全部就绪，直接跑：python scripts/make_video.py --images a.jpg b.jpg c.jpg --out out.mp4")
        print()

    sys.exit(1 if blocking else 0)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:                                      # noqa: BLE001
        pass
    main()
