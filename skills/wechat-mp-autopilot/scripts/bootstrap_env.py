#!/usr/bin/env python3
"""Check cross-machine dependencies (Python, Pillow, bsk, Chrome extension) and initialize workspace."""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_CONFIG = {
    "account_name": "我的公众号",
    "author": "专栏作者",
    "daily_count": 4,
    "tietu_slots": ["立即发表", "14:30", "18:00", "21:30"],
    "boost_time": "17:30",
    "boost_count": 3,
}


def main():
    ap = argparse.ArgumentParser(description="Bootstrap WeChat MP Autopilot environment & workspace")
    ap.add_argument("--workspace", default=".", help="Target workspace directory")
    ap.add_argument("--account-name", default=None, help="Override account name in mp-config.json")
    ap.add_argument("--author", default=None, help="Override author name in mp-config.json")
    args = ap.parse_args()

    ws = Path(args.workspace).resolve()
    (ws / "content" / "posts").mkdir(parents=True, exist_ok=True)
    (ws / "docs" / "assets").mkdir(parents=True, exist_ok=True)

    cfg_path = ws / "mp-config.json"
    cfg = dict(DEFAULT_CONFIG)
    if cfg_path.exists():
        cfg.update(json.loads(cfg_path.read_text("utf-8")))
    if args.account_name:
        cfg["account_name"] = args.account_name
    if args.author:
        cfg["author"] = args.author
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", "utf-8")

    checks = {"workspace": str(ws), "config_path": str(cfg_path), "issues": []}

    # 1. Check Pillow
    try:
        import PIL  # noqa: F401
        checks["pillow"] = "ok"
    except ImportError:
        checks["pillow"] = "missing"
        checks["issues"].append("缺少 Pillow 图像处理库，请运行: pip3 install pillow")

    # 2. Check bsk CLI
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    bsk_bin = shutil.which("bsk", path=env["PATH"])
    if not bsk_bin:
        checks["bsk_cli"] = "missing"
        checks["issues"].append(
            "未检测到 bsk CLI。请先安装 browser-skill 并将 bsk 加入 PATH（例如 ~/.local/bin/bsk），并在 Chrome 安装配套扩展。"
        )
    else:
        checks["bsk_cli"] = bsk_bin
        r = subprocess.run([bsk_bin, "browsers", "--json"], capture_output=True, text=True, env=env)
        browsers = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip().startswith("[") else []
        checks["connected_browsers"] = browsers
        if not browsers:
            checks["issues"].append(
                "bsk 已安装，但当前没有已连接的 Chrome 实例。请打开 Chrome 并确认 browser-skill 扩展处于 Connected 状态。"
            )

    print(json.dumps(checks, ensure_ascii=False, indent=2))
    sys.exit(1 if checks["issues"] else 0)


if __name__ == "__main__":
    main()
