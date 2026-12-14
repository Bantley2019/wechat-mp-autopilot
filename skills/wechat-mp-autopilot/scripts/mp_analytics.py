#!/usr/bin/env python3
"""Check WeChat MP login (exporting login QR if needed) and scrape full daily analytics."""
import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from PIL import Image, ImageOps


def make_env():
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    return env


def main():
    ap = argparse.ArgumentParser(description="Pull WeChat MP analytics or export login QR")
    ap.add_argument("--workspace", default=".", help="Workspace root")
    ap.add_argument("--out-json", default="/tmp/mp_analytics_latest.json", help="Output JSON path")
    args = ap.parse_args()

    ws = Path(args.workspace).resolve()
    assets_dir = ws / "docs" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    env = make_env()

    def bsk(cmd_args, timeout=25):
        return subprocess.run(["bsk"] + cmd_args, capture_output=True, text=True, env=env, timeout=timeout)

    r_list = bsk(["session", "list", "--json"])
    if r_list.returncode == 0 and r_list.stdout.strip().startswith("["):
        for s in json.loads(r_list.stdout):
            bsk(["close", "--session", s["session_id"]])
    time.sleep(0.3)

    browsers = json.loads(bsk(["browsers", "--json"]).stdout)
    assert browsers, "No connected Chrome browser in `bsk browsers --json`"
    b_id = browsers[0]["instance_id"]
    sid = json.loads(bsk(["session", "start", "--browser", b_id, "--json"]).stdout)["session_id"]

    def sync():
        for _ in range(6):
            r = bsk(["cooperate", "sync", "--session", sid, "--settle", "--json"])
            if r.returncode == 0:
                return json.loads(r.stdout)
            time.sleep(0.4)
        raise RuntimeError("bsk sync failed")

    def open_tab(url, wait_s=2.8):
        for _ in range(6):
            time.sleep(0.75)
            r = bsk(["tab", "create", "--session", sid, "--url", url, "--json"])
            if r.returncode == 0:
                tid = str(json.loads(r.stdout)["tab_id"])
                break
        else:
            raise RuntimeError(f"open_tab failed: {url}")
        time.sleep(wait_s)
        return tid, sync()

    def eval_sync(code, timeout_s="15s"):
        st = sync()
        r = bsk(["evaluate", code, "--timeout", timeout_s, "--session", sid, "--context", st["context_id"], "--unverified", "--json"])
        if r.returncode != 0:
            time.sleep(0.4)
            st = sync()
            r = bsk(["evaluate", code, "--timeout", timeout_s, "--session", sid, "--context", st["context_id"], "--unverified", "--json"])
        j = json.loads(r.stdout)
        res = j.get("result", j)
        return res["value"] if isinstance(res, dict) and "value" in res and "tab_id" in res else res

    tid0, _ = open_tab("https://mp.weixin.qq.com/", 3.2)
    cur_url = str(eval_sync("location.href"))
    m = re.search(r"token=(\d+)", cur_url)
    if not m:
        # Export login QR code and keep session open so user can scan!
        qr_obj = None
        for _ in range(20):
            qr_obj = eval_sync("""(() => {
              const im = document.querySelector('img.login__type__container__scan__qrcode') || Array.from(document.querySelectorAll('img')).find(x => x.src.includes('scanloginqrcode') && x.offsetWidth > 0);
              if (im && im.complete && im.naturalWidth > 50) {
                const c = document.createElement('canvas');
                c.width = im.naturalWidth; c.height = im.naturalHeight;
                c.getContext('2d').drawImage(im, 0, 0);
                return {ok: true, qr: c.toDataURL('image/png')};
              }
              return {ok: false};
            })()""")
            if isinstance(qr_obj, dict) and qr_obj.get("ok"):
                break
            time.sleep(0.35)
        qr_path = assets_dir / "qr-mp-login.png"
        if qr_obj and qr_obj.get("ok"):
            qr_path.write_bytes(base64.b64decode(qr_obj["qr"].split(",", 1)[1]))
            with Image.open(qr_path) as im:
                ImageOps.expand(im.convert("RGB"), border=36, fill="white").save(qr_path)
        out = {"logged_in": False, "session_id": sid, "login_qr_path": str(qr_path)}
        Path(args.out_json).write_text(json.dumps(out, ensure_ascii=False, indent=2), "utf-8")
        print(json.dumps(out, ensure_ascii=False, indent=2))
        sys.exit(2)

    try:
        token = m.group(1)
        (ws / ".mp_token").write_text(token, "utf-8")
        data = {"logged_in": True, "token": token}
        data["home"] = eval_sync("document.body.innerText.replace(/\\n{2,}/g, '\\n').slice(0, 2400)")
        bsk(["tab", "close", tid0, "--session", sid])

        pages = [
            ("published_list", f"https://mp.weixin.qq.com/cgi-bin/appmsgpublish?sub=list&begin=0&count=20&token={token}&lang=zh_CN", 3.0),
            ("daily_v2", f"https://mp.weixin.qq.com/misc/appmsganalysis?action=report&type=daily_v2&token={token}&lang=zh_CN", 3.2),
            ("user_analysis", f"https://mp.weixin.qq.com/misc/useranalysis?&token={token}&lang=zh_CN", 3.0),
            ("publisher_revenue", f"https://mp.weixin.qq.com/promotion/publisher/publisher_index?&token={token}&lang=zh_CN", 4.8),
            ("traffic_boost", f"https://mp.weixin.qq.com/cgi-bin/mptrafficboost?action=dashboard&token={token}&lang=zh_CN", 3.0),
            ("comments", f"https://mp.weixin.qq.com/misc/appmsgcomment?action=list_latest_comment&begin=0&count=15&mp_version=7&token={token}&lang=zh_CN", 3.0),
        ]
        for key, url, w_s in pages:
            tid, _ = open_tab(url, w_s)
            data[key] = eval_sync("document.body.innerText.replace(/\\n{2,}/g, '\\n').slice(60, 3800)")
            bsk(["tab", "close", tid, "--session", sid])

        Path(args.out_json).write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
        print(f"SAVED_ANALYTICS: {args.out_json} (token={token})")
    finally:
        bsk(["close", "--session", sid])


if __name__ == "__main__":
    main()
