#!/usr/bin/env python3
"""Analyze real-time longform performance and apply WeChat MP Traffic Boost vouchers (or schedule via OS)."""
import argparse
import datetime
import json
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path


def make_env():
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin:" + env.get("PATH", "")
    return env


def install_os_schedule(ws: Path, count: int, hm: str):
    hh, mm = [int(x) for x in hm.split(":")]
    today = datetime.date.today()
    script_path = Path(__file__).resolve()
    py_bin = sys.executable

    if platform.system() == "Darwin":
        label = f"com.wechatmp.autoboost.{today.strftime('%Y%m%d')}"
        plist_p = Path.home() / "Library" / "LaunchAgents" / f"{label}.plist"
        plist_p.parent.mkdir(parents=True, exist_ok=True)
        plist_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{label}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{py_bin}</string>
        <string>{script_path}</string>
        <string>--workspace</string>
        <string>{ws}</string>
        <string>--count</string>
        <string>{count}</string>
        <string>--cleanup-plist</string>
        <string>{plist_p}</string>
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
        <key>TZ</key>
        <string>Asia/Shanghai</string>
    </dict>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Month</key><integer>{today.month}</integer>
        <key>Day</key><integer>{today.day}</integer>
        <key>Hour</key><integer>{hh}</integer>
        <key>Minute</key><integer>{mm}</integer>
    </dict>
    <key>StandardOutPath</key><string>/tmp/{label}.out.log</string>
    <key>StandardErrorPath</key><string>/tmp/{label}.err.log</string>
</dict>
</plist>
"""
        plist_p.write_text(plist_xml, "utf-8")
        uid = str(os.getuid())
        subprocess.run(["/bin/launchctl", "bootout", f"gui/{uid}/{label}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["/bin/launchctl", "bootstrap", f"gui/{uid}", str(plist_p)], check=True)
        print(f"[SCHEDULED_LAUNCHD] {label} at {today} {hm} -> {plist_p}")
    else:
        print(f"Unsupported auto-scheduler OS ({platform.system()}); run manually at {hm}: {py_bin} {script_path} --workspace {ws} --count {count}")


def main():
    ap = argparse.ArgumentParser(description="Analyze & boost top potential WeChat MP longform posts")
    ap.add_argument("--workspace", default=".")
    ap.add_argument("--count", type=int, default=3, help="Number of 300-impression vouchers to use")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--schedule", default=None, help="Install one-shot OS schedule for HH:MM today (e.g. 17:30)")
    ap.add_argument("--cleanup-plist", default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()

    ws = Path(args.workspace).resolve()
    if args.schedule:
        install_os_schedule(ws, args.count, args.schedule)
        return

    env = make_env()
    posts_dir = ws / "content" / "posts"
    docs_dir = ws / "docs"
    assets_dir = docs_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    today_str = datetime.date.today().strftime("%Y-%m-%d")

    known_longforms = {}
    for d in sorted(posts_dir.glob("20*-issue-*")):
        md_p = d / "article.md"
        if not md_p.exists():
            continue
        m_d = re.match(r"(\d{4}-\d{2}-\d{2})-issue-(\d+)", d.name)
        mt = re.search(r'^title:\s*"(.+?)"', md_p.read_text("utf-8"), re.M)
        if m_d and mt:
            known_longforms[mt.group(1).strip()] = {"date": m_d.group(1), "issue": m_d.group(2)}

    def bsk(cmd_args, timeout=25):
        return subprocess.run(["bsk"] + cmd_args, capture_output=True, text=True, env=env, timeout=timeout)

    r_l = bsk(["session", "list", "--json"])
    if r_l.returncode == 0 and r_l.stdout.strip().startswith("["):
        for s in json.loads(r_l.stdout):
            bsk(["close", "--session", s["session_id"]])
    time.sleep(0.3)

    b_id = json.loads(bsk(["browsers", "--json"]).stdout)[0]["instance_id"]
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

    try:
        tid_h, _ = open_tab("https://mp.weixin.qq.com/", 3.0)
        m_tok = re.search(r"token=(\d+)", str(eval_sync("location.href")))
        assert m_tok, "WeChat MP login expired"
        token = m_tok.group(1)
        bsk(["tab", "close", tid_h, "--session", sid])

        tid_b, _ = open_tab(f"https://mp.weixin.qq.com/cgi-bin/mptrafficboost?action=dashboard&token={token}&lang=zh_CN", 3.0)
        dash_top = eval_sync("document.body.innerText.replace(/\\n{2,}/g, '\\n')")
        m_v = re.search(r"可用数量\(个\)\n(\d+)", dash_top)
        avail = int(m_v.group(1)) if m_v else 0

        already_boosted = set()
        if "我的助推" in dash_top:
            for line in dash_top.split("我的助推", 1)[1].splitlines():
                if len(line.strip()) >= 12:
                    already_boosted.add(line.strip())

        candidates = []
        seen = set()
        for pg in range(1, 5):
            rows = eval_sync("""Array.from(document.querySelectorAll('.content_boost_btn')).map(btn => {
              let r = btn.parentElement;
              while (r && (r.innerText || '').trim().length < 15) r = r.parentElement;
              return (r?.innerText || '').replace(/\\n+/g, ' | ').trim();
            })""")
            for r_txt in (rows or []):
                for lf_title, meta in known_longforms.items():
                    if lf_title in r_txt and lf_title not in seen:
                        seen.add(lf_title)
                        nums = [int(x.replace(",", "")) for x in re.findall(r"(?<=\|\s)[\d,]+(?=\s*\|)", r_txt)]
                        reads = nums[0] if nums else 0
                        likes = nums[1] if len(nums) > 1 else 0
                        shares = nums[2] if len(nums) > 2 else 0
                        comments = nums[4] if len(nums) > 4 else 0
                        candidates.append({
                            "title": lf_title,
                            "date": meta["date"],
                            "issue": meta["issue"],
                            "reads": reads,
                            "likes": likes,
                            "shares": shares,
                            "already_boosted": lf_title in already_boosted,
                            "score": reads + shares * 15 + likes * 10 + comments * 10,
                        })
            if pg < 4:
                if not eval_sync("""(() => {
                  const nx = Array.from(document.querySelectorAll('a, button')).find(e => e.textContent.trim() === '下一页' && e.offsetWidth > 0);
                  if (nx) { nx.click(); return true; }
                  return false;
                })()"""):
                    break
                time.sleep(1.5)
        bsk(["tab", "close", tid_b, "--session", sid])

        eligible = [c for c in candidates if not c["already_boosted"] and 5 <= c["reads"] < 3000]
        eligible.sort(key=lambda c: (1 if c["date"] == today_str else 0, c["score"]), reverse=True)
        chosen = eligible[:min(args.count, avail)]
        print(json.dumps({"available_vouchers": avail, "chosen": chosen}, ensure_ascii=False, indent=2), flush=True)

        if not args.dry_run:
            for item in chosen:
                tid_a, _ = open_tab(f"https://mp.weixin.qq.com/cgi-bin/mptrafficboost?action=dashboard&token={token}&lang=zh_CN", 2.8)
                for _ in range(4):
                    if eval_sync(f"""(() => {{
                      const b = Array.from(document.querySelectorAll('.content_boost_btn')).find(el => {{
                        let r = el.parentElement;
                        while (r && (r.innerText || '').trim().length < 15) r = r.parentElement;
                        return (r?.innerText || '').includes({json.dumps(item['title'])});
                      }});
                      if (b) {{ b.click(); return true; }}
                      return false;
                    }})()"""):
                        break
                    eval_sync("Array.from(document.querySelectorAll('a, button')).find(e => e.textContent.trim() === '下一页' && e.offsetWidth > 0)?.click()")
                    time.sleep(1.5)
                time.sleep(0.9)
                eval_sync("Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => d.offsetWidth > 0 && d.innerText.includes('选择助推曝光额度'))?.querySelector('input.weui-desktop-form__checkbox')?.click()")
                time.sleep(0.4)
                eval_sync("Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => d.offsetWidth > 0 && d.innerText.includes('选择助推曝光额度')) && Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp button')).find(b => b.innerText.trim() === '发起助推' && b.offsetWidth > 0)?.click()")
                time.sleep(2.4)
                bsk(["tab", "close", tid_a, "--session", sid])

            tid_v, _ = open_tab(f"https://mp.weixin.qq.com/cgi-bin/mptrafficboost?action=dashboard&token={token}&lang=zh_CN", 2.8)
            eval_sync("Array.from(document.querySelectorAll('div, h2, h3, span')).find(e => e.textContent.trim() === '我的助推')?.scrollIntoView({block: 'start'})")
            time.sleep(0.5)
            shot_p = assets_dir / f"boost-{today_str}.png"
            bsk(["screenshot", "--session", sid, "--out", str(shot_p)])
            bsk(["tab", "close", tid_v, "--session", sid])
            rep_p = docs_dir / f"boost-{today_str}-report.md"
            rep_p.write_text(f"# {today_str} 自动助推报告\n\n" + "\n".join(f"- 《{x['title']}》（基准 `{x['reads']}` 阅读）" for x in chosen) + f"\n\n![助推截图]({shot_p})\n", "utf-8")
    finally:
        bsk(["close", "--session", sid])

    if args.cleanup_plist and Path(args.cleanup_plist).exists():
        p = Path(args.cleanup_plist)
        label = p.stem
        p.unlink(missing_ok=True)
        subprocess.Popen(["/bin/launchctl", "bootout", f"gui/{os.getuid()}/{label}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
