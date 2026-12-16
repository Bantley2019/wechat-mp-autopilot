#!/usr/bin/env python3
"""Two-round QR publisher: (1) pop-longform, (2) stage-tietu, (3) refresh-tietu, (4) verify-home."""
import argparse
import base64
import html
import json
import os
import re
import subprocess
import time
from pathlib import Path
from PIL import Image, ImageOps


def make_env():
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    return env


class BskHelper:
    def __init__(self, sid=None):
        self.env = make_env()
        self.sid = sid

    def run(self, args, timeout=25):
        return subprocess.run(["bsk"] + args, capture_output=True, text=True, env=self.env, timeout=timeout)

    def start_fresh(self):
        r_l = self.run(["session", "list", "--json"])
        if r_l.returncode == 0 and r_l.stdout.strip().startswith("["):
            for s in json.loads(r_l.stdout):
                self.run(["close", "--session", s["session_id"]])
        time.sleep(0.3)
        b_id = json.loads(self.run(["browsers", "--json"]).stdout)[0]["instance_id"]
        self.sid = json.loads(self.run(["session", "start", "--browser", b_id, "--json"]).stdout)["session_id"]
        return self.sid

    def sync(self):
        for _ in range(6):
            r = self.run(["cooperate", "sync", "--session", self.sid, "--settle", "--json"])
            if r.returncode == 0:
                return json.loads(r.stdout)
            time.sleep(0.4)
        raise RuntimeError("bsk sync failed")

    def open_tab(self, url, wait_s=2.6):
        for _ in range(6):
            time.sleep(0.75)
            r = self.run(["tab", "create", "--session", self.sid, "--url", url, "--json"])
            if r.returncode == 0:
                tid = str(json.loads(r.stdout)["tab_id"])
                break
        else:
            raise RuntimeError(f"open_tab failed: {url}")
        time.sleep(wait_s)
        return tid, self.sync()

    def eval_sync(self, code, timeout_s="12s"):
        st = self.sync()
        r = self.run(["evaluate", code, "--timeout", timeout_s, "--session", self.sid, "--context", st["context_id"], "--unverified", "--json"])
        if r.returncode != 0:
            time.sleep(0.35)
            st = self.sync()
            r = self.run(["evaluate", code, "--timeout", timeout_s, "--session", self.sid, "--context", st["context_id"], "--unverified", "--json"])
        j = json.loads(r.stdout)
        res = j.get("result", j)
        return res["value"] if isinstance(res, dict) and "value" in res and "tab_id" in res else res

    def click_snap(self, pattern):
        for _ in range(5):
            txt = self.run(["snapshot", "--session", self.sid]).stdout
            m = re.search(pattern, txt)
            if not m:
                time.sleep(0.35)
                continue
            st = self.sync()
            r = self.run(["click", m.group(1), "--session", self.sid, "--context", st["context_id"]])
            if r.returncode == 0:
                return True
            time.sleep(0.35)
        return False


def save_qr_png(data_url: str, out_path: Path):
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
    with Image.open(out_path) as im:
        ImageOps.expand(im.convert("RGB"), border=36, fill="white").save(out_path)


def pop_qr_on_current_tab(bh: BskHelper, slot: str, is_tietu: bool):
    bh.eval_sync("Array.from(document.querySelectorAll('.weui-desktop-dialog__close-btn, .weui-desktop-icon-btn_close')).filter(b => b.offsetWidth > 0).forEach(b => b.click())")
    time.sleep(0.25)
    bh.click_snap(r'(@e\d+)\s+button "取消"')
    time.sleep(0.25)

    for _ in range(15):
        if bh.eval_sync("""(() => {
          Array.from(document.querySelectorAll('button, a')).filter(b => b.textContent.trim() === '我知道了' && b.offsetWidth > 0).forEach(b => b.click());
          const pb = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === '发表' && b.offsetWidth > 0);
          if (pb) { pb.click(); return true; }
          return false;
        })()"""):
            break
        time.sleep(0.35)

    for _ in range(15):
        time.sleep(0.35)
        if bh.eval_sync("""(() => {
          const pd = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none' && d.innerText.includes('定时发表'));
          const switches = Array.from(pd?.querySelectorAll('.weui-desktop-switch') || []);
          return switches.length > 0 && !switches.some(s => s.classList.contains('weui-desktop-switch_loading'));
        })()"""):
            break

    if not is_tietu:
        bh.eval_sync("""(() => {
          const pd = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none' && d.innerText.includes('定时发表'));
          const sw0Inp = pd?.querySelectorAll('.weui-desktop-switch input')?.[0];
          if (pd?.innerText.includes('群发通知') && sw0Inp?.checked) sw0Inp.click();
        })()""")
        time.sleep(0.6)

    if slot in ("立即发表", "", None):
        bh.eval_sync("""(() => {
          const pd = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none' && d.innerText.includes('定时发表'));
          const inps = pd?.querySelectorAll('.weui-desktop-switch input') || [];
          const timerInp = inps[inps.length - 1];
          if (timerInp?.checked) timerInp.click();
          pd?.querySelector('.weui-desktop-btn_primary')?.click();
        })()""")
        chosen_time = "立即发表"
    else:
        hh, mm = slot.split(":")
        timer_ok = bh.eval_sync("""(() => {
          const pd = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none' && d.innerText.includes('定时发表'));
          const inps = pd?.querySelectorAll('.weui-desktop-switch input') || [];
          const timerInp = inps[inps.length - 1];
          if (timerInp && !timerInp.checked) timerInp.click();
          return !!timerInp?.checked;
        })()""")
        assert timer_ok, f"Failed to toggle 定时发表 switch ON for slot={slot}"
        time.sleep(0.55)
        bh.eval_sync("""(() => {
          const pd = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none' && d.innerText.includes('定时发表'));
          const dts = pd?.querySelectorAll('.weui-desktop-picker__dt, input[placeholder*="时间"]') || [];
          dts[dts.length - 1]?.click();
        })()""")
        time.sleep(0.4)
        bh.eval_sync(f"Array.from(document.querySelectorAll('.weui-desktop-picker__time__hour li, .weui-desktop-picker__dd ul:first-of-type li')).find(li => li.textContent.trim() === '{hh}' && !li.className.includes('disabled'))?.click()")
        time.sleep(0.3)
        bh.eval_sync(f"Array.from(document.querySelectorAll('.weui-desktop-picker__time__minute li, .weui-desktop-picker__dd ul:last-of-type li')).find(li => li.textContent.trim() === '{mm}' && !li.className.includes('disabled'))?.click()")
        time.sleep(0.3)
        chosen_time = bh.eval_sync(f"""(() => {{
          const pd = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none' && d.innerText.includes('定时发表'));
          const inp = Array.from(pd?.querySelectorAll('input[type="text"], .weui-desktop-form__input') || []).find(i => /\\d+:\\d+/.test(i.value||''));
          const v = inp?.value || '{slot}';
          pd?.querySelector('.weui-desktop-btn_primary')?.click();
          return v;
        }})()""")

    for _ in range(35):
        time.sleep(0.35)
        qr_obj = bh.eval_sync("""(() => {
          const contBtn = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp button')).find(b => b.offsetWidth > 0 && ['继续发表', '确定'].includes(b.innerText.trim()));
          if (contBtn) contBtn.click();
          const im = Array.from(document.querySelectorAll('img')).filter(x => x.src.includes('safeqrcode') && x.offsetWidth > 0).pop();
          if (im && im.complete && im.naturalWidth > 50) {
            const c = document.createElement('canvas');
            c.width = im.naturalWidth; c.height = im.naturalHeight;
            c.getContext('2d').drawImage(im, 0, 0);
            return {ok: true, qr: c.toDataURL('image/png'), src: im.src.slice(-24)};
          }
          return {ok: false};
        })()""")
        if isinstance(qr_obj, dict) and qr_obj.get("ok"):
            return chosen_time, qr_obj
    raise RuntimeError(f"Timed out waiting for safeqrcode (slot={slot})")


def cmd_pop_longform(args):
    ws = Path(args.workspace).resolve()
    assets_dir = ws / "docs" / "assets"
    state_path = ws / ".mp_pub_state.json"

    bh = BskHelper()
    sid = bh.start_fresh()
    tid0, _ = bh.open_tab("https://mp.weixin.qq.com/", 2.8)
    m = re.search(r"token=(\d+)", str(bh.eval_sync("location.href")))
    assert m, "WeChat MP login expired"
    token = m.group(1)
    bh.run(["tab", "close", tid0, "--session", sid])

    tid_l, _ = bh.open_tab(f"https://mp.weixin.qq.com/cgi-bin/appmsg?begin=0&count=15&type=77&action=list_card&token={token}&lang=zh_CN", 2.6)
    items = bh.eval_sync("""(window.wx?.cgiData?.item || window.cgiData?.item || []).map(x => ({
      app_id: String(x.app_id),
      title: x.multi_item?.[0]?.title || ''
    }))""")
    bh.run(["tab", "close", tid_l, "--session", sid])

    drafts = []
    tab_ids = []
    for f_str in args.folders:
        folder = Path(f_str).resolve()
        md = (folder / "article.md").read_text("utf-8")
        title = re.search(r'^title:\s*"(.+?)"', md, re.M).group(1)
        hit = next((it for it in items if title[:12] in it["title"]), None)
        assert hit, f"Draft not found in MP for: {title}"
        u = f"https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&action=edit&type=77&appmsgid={hit['app_id']}&isMul=1&replaceScene=0&isSend=0&isFreePublish=0&token={token}&lang=zh_CN"
        tid, _ = bh.open_tab(u, 0.9)
        lf_slot = json.loads((folder / "tietu_meta.json").read_text("utf-8")).get("longform_slot", "立即发表") if (folder / "tietu_meta.json").exists() else "立即发表"
        drafts.append({"folder": str(folder), "name": folder.name, "title": title, "app_id": hit["app_id"], "longform_slot": lf_slot})
        tab_ids.append(tid)

    time.sleep(3.8)
    for d, tid in zip(drafts, tab_ids):
        bh.run(["tab", "select", tid, "--session", sid])
        time.sleep(0.4)
        chosen_t, qr_obj = pop_qr_on_current_tab(bh, d.get("longform_slot", "立即发表"), is_tietu=False)
        out_p = assets_dir / f"qr-{d['name']}-longform.png"
        save_qr_png(qr_obj["qr"], out_p)
        d["longform_qr"] = str(out_p)
        print(f"[LONG_QR] {d['name']} ({chosen_t}) -> {out_p}", flush=True)

    state_path.write_text(json.dumps({"sid": sid, "token": token, "long_tabs": tab_ids, "drafts": drafts}, ensure_ascii=False, indent=2), "utf-8")


def cmd_refresh_longform(args):
    ws = Path(args.workspace).resolve()
    assets_dir = ws / "docs" / "assets"
    state_path = ws / ".mp_pub_state.json"
    st_data = json.loads(state_path.read_text("utf-8"))
    bh = BskHelper(st_data["sid"])
    for d, tid in zip(st_data["drafts"], st_data["long_tabs"]):
        bh.run(["tab", "select", tid, "--session", bh.sid])
        time.sleep(0.3)
        chosen_t, qr_obj = pop_qr_on_current_tab(bh, d.get("longform_slot", "立即发表"), is_tietu=False)
        out_p = assets_dir / f"qr-{d['name']}-longform.png"
        save_qr_png(qr_obj["qr"], out_p)
        print(f"[REFRESHED_LONG_QR] {d['name']} ({chosen_t}) -> {out_p}", flush=True)


def cmd_stage_tietu(args):
    ws = Path(args.workspace).resolve()
    assets_dir = ws / "docs" / "assets"
    state_path = ws / ".mp_pub_state.json"
    if getattr(args, "folders", None):
        bh = BskHelper()
        sid = bh.start_fresh()
        tid0, _ = bh.open_tab("https://mp.weixin.qq.com/", 2.8)
        m = re.search(r"token=(\d+)", str(bh.eval_sync("location.href")))
        assert m, "WeChat MP login expired"
        token = m.group(1)
        bh.run(["tab", "close", tid0, "--session", sid])
        drafts = []
        for f_str in args.folders:
            folder = Path(f_str).resolve()
            md = (folder / "article.md").read_text("utf-8")
            title = re.search(r'^title:\s*"(.+?)"', md, re.M).group(1)
            drafts.append({"folder": str(folder), "name": folder.name, "title": title})
        st_data = {"sid": sid, "token": token, "long_tabs": [], "drafts": drafts}
    else:
        st_data = json.loads(state_path.read_text("utf-8"))
        bh = BskHelper(st_data["sid"])
        token = st_data["token"]
        for tid in st_data.get("long_tabs", []):
            bh.run(["tab", "select", tid, "--session", bh.sid])
            time.sleep(0.7)

    tid_pub, _ = bh.open_tab(f"https://mp.weixin.qq.com/cgi-bin/appmsgpublish?sub=list&begin=0&count=15&token={token}&lang=zh_CN", 2.6)
    pub_links = bh.eval_sync("""Array.from(document.querySelectorAll('a[href*="mp.weixin.qq.com/s"]')).map(a => ({title: a.innerText.replace(/\\s+/g,' ').trim(), href: a.href})).filter(x => x.title && x.href).slice(0, 14)""")
    for d in st_data["drafts"]:
        hit_pub = next((x for x in (pub_links or []) if d["title"][:12] in x["title"]), None)
        assert hit_pub, f"Longform not yet published: {d['title']}"
        d["pub_url"] = hit_pub["href"]

    for tid in st_data.get("long_tabs", []) + [tid_pub]:
        bh.run(["tab", "close", tid, "--session", bh.sid])

    for d in st_data["drafts"]:
        folder = Path(d["folder"])
        meta = json.loads((folder / "tietu_meta.json").read_text("utf-8"))
        d["tietu_title"] = meta["title"]
        d["slot"] = meta.get("slot", "立即发表")

        tid_t, _ = bh.open_tab(f"https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=77&createType=8&token={token}&lang=zh_CN", 2.6)
        for idx, fn in enumerate(meta["images"], 1):
            b64 = base64.b64encode((folder / fn).read_bytes()).decode("ascii")
            bh.eval_sync(f"""(() => {{
              const inp = document.querySelector('.image-selector input[type="file"]') || document.querySelectorAll('input[type="file"]')[1] || document.querySelector('input[type="file"]');
              const bin = atob('{b64}');
              const arr = new Uint8Array(bin.length);
              for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
              const dt = new DataTransfer();
              dt.items.add(new File([arr], 'tt_{idx}.jpg', {{ type: 'image/jpeg' }}));
              inp.files = dt.files;
              inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
              return 'ok';
            }})()""")
            time.sleep(1.3)

        paras = [p.strip() for p in meta["body"].split("\n\n") if p.strip()]
        body_html = "<br><br>".join(html.escape(p) for p in paras) + "<br><br>"
        bh.eval_sync(f"""(async () => {{
          Array.from(document.querySelectorAll('button, a')).filter(b => b.textContent.trim() === '我知道了' && b.offsetWidth > 0).forEach(b => b.click());
          const pms = Array.from(document.querySelectorAll('.ProseMirror'));
          if (pms[0]) {{
            pms[0].focus();
            document.execCommand('selectAll', false, null);
            document.execCommand('insertText', false, {json.dumps(meta['title'])});
          }}
          const pm = pms[1];
          pm.focus();
          document.execCommand('selectAll', false, null);
          document.execCommand('delete', false, null);
          document.execCommand('insertHTML', false, {json.dumps(body_html)});
          await new Promise(r => setTimeout(r, 250));
          for (const tg of {json.dumps(meta['tags'])}) {{
            document.execCommand('insertText', false, tg);
            await new Promise(r => setTimeout(r, 120));
            document.execCommand('insertText', false, ' ');
            await new Promise(r => setTimeout(r, 220));
          }}
          await new Promise(r => setTimeout(r, 250));
          document.querySelector('#js_btm-card-link_switch')?.scrollIntoView({{block:'center'}});
        }})()""", "20s")

        bh.click_snap(r'(@e\d+)\s+button "支持添加内容链接')
        time.sleep(0.45)
        bh.click_snap(r'(@e\d+)\s+button "内容链接"')
        time.sleep(1.6)
        wording = bh.eval_sync(f"""(async () => {{
          const dlg = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => d.offsetWidth > 0 && d.innerText.includes('编辑超链接'));
          const lbl = Array.from(dlg?.querySelectorAll('label') || []).find(l => (l.innerText || '').includes({json.dumps(d['title'][:12])}));
          if (lbl) {{
            (lbl.querySelector('input') || lbl).click();
          }} else {{
            dlg?.querySelector('input[value="url"]')?.click();
            await new Promise(r => setTimeout(r, 400));
            const inp = dlg?.querySelector('input[placeholder*="链接"], input[type="text"]');
            if (inp) {{
              const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
              s.call(inp, {json.dumps(d['pub_url'])});
              inp.dispatchEvent(new Event('input', {{bubbles: true}}));
              inp.dispatchEvent(new Event('change', {{bubbles: true}}));
            }}
          }}
          await new Promise(r => setTimeout(r, 500));
          Array.from(dlg?.querySelectorAll('button') || []).find(b => ['完成', '确定'].includes(b.innerText.trim()) && b.offsetWidth > 0)?.click();
          await new Promise(r => setTimeout(r, 800));
          Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === '保存为草稿' && b.offsetWidth > 0)?.click();
          await new Promise(r => setTimeout(r, 2000));
          return document.querySelector('#js_btm-card-link_wording')?.innerText?.trim() || '';
        }})()""", "20s")
        assert "内容链接：" in wording, f"Content link failed on {d['name']}: {wording}"
        bh.run(["tab", "close", tid_t, "--session", bh.sid])

    if getattr(args, "draft_only", False):
        print("[TIETU_DRAFTS_SAVED] All tietu drafts with content links saved to Draft Box for mobile 5G publishing.")
        bh.run(["close", "--session", bh.sid])
        return

    tid_tl, _ = bh.open_tab(f"https://mp.weixin.qq.com/cgi-bin/appmsg?begin=0&count=15&isFromOldMsg=&type=77&action=list&item_show_type=8&token={token}&lang=zh_CN", 2.6)
    tietu_items = bh.eval_sync("""(window.wx?.cgiData?.item || window.cgiData?.item || []).map(x => ({
      app_id: String(x.app_id),
      title: x.multi_item?.[0]?.title || ''
    }))""")
    bh.run(["tab", "close", tid_tl, "--session", bh.sid])

    tietu_tabs = []
    for d in st_data["drafts"]:
        hit = next((it for it in tietu_items if d["tietu_title"][:8] in it["title"]), None)
        assert hit, f"Saved tietu not found: {d['tietu_title']}"
        u = f"https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit&action=edit&reprint_confirm=0&type=77&appmsgid={hit['app_id']}&token={token}&lang=zh_CN"
        tid_ed, _ = bh.open_tab(u, 0.9)
        tietu_tabs.append(tid_ed)

    time.sleep(3.8)
    for d, tid in zip(st_data["drafts"], tietu_tabs):
        bh.run(["tab", "select", tid, "--session", bh.sid])
        time.sleep(0.35)
        chosen_time, qr_obj = pop_qr_on_current_tab(bh, d["slot"], is_tietu=True)
        out_p = assets_dir / f"qr-{d['name']}-tietu.png"
        save_qr_png(qr_obj["qr"], out_p)
        print(f"[TIETU_QR] {d['name']} ({chosen_time}) -> {out_p}", flush=True)

    st_data["tietu_tabs"] = tietu_tabs
    state_path.write_text(json.dumps(st_data, ensure_ascii=False, indent=2), "utf-8")


def cmd_refresh_tietu(args):
    ws = Path(args.workspace).resolve()
    assets_dir = ws / "docs" / "assets"
    state_path = ws / ".mp_pub_state.json"
    st_data = json.loads(state_path.read_text("utf-8"))
    bh = BskHelper(st_data["sid"])

    for d, tid in zip(st_data["drafts"], st_data["tietu_tabs"]):
        bh.run(["tab", "select", tid, "--session", bh.sid])
        time.sleep(0.3)
        chosen_time, qr_obj = pop_qr_on_current_tab(bh, d["slot"], is_tietu=True)
        out_p = assets_dir / f"qr-{d['name']}-tietu.png"
        save_qr_png(qr_obj["qr"], out_p)
        print(f"[REFRESHED_TIETU_QR] {d['name']} ({chosen_time}) -> {out_p}", flush=True)


def cmd_verify_home(args):
    ws = Path(args.workspace).resolve()
    state_path = ws / ".mp_pub_state.json"
    st_data = json.loads(state_path.read_text("utf-8"))
    bh = BskHelper(st_data["sid"])
    token = st_data["token"]
    try:
        for tid in st_data.get("long_tabs", []) + st_data.get("tietu_tabs", []):
            bh.run(["tab", "select", tid, "--session", bh.sid])
            time.sleep(0.8)
        bh.open_tab(f"https://mp.weixin.qq.com/cgi-bin/home?t=home/index&lang=zh_CN&token={token}", 2.8)
        print(bh.eval_sync("document.body.innerText.replace(/\\n{2,}/g, '\\n').slice(60, 1600)"))
        bh.eval_sync("""(() => {
          const el = Array.from(document.querySelectorAll('h2, h3, div, span')).find(e => e.textContent.trim() === '定时发表');
          if (el) el.scrollIntoView({block: 'start'});
          window.scrollBy(0, -20);
        })()""")
        time.sleep(0.5)
        out_png = Path(args.screenshot_out) if args.screenshot_out else (ws / "docs" / "assets" / "published-latest.png")
        bh.run(["screenshot", "--session", bh.sid, "--out", str(out_png)])
        print(f"[VERIFIED_HOME] {out_png}")
    finally:
        r_l = bh.run(["session", "list", "--json"])
        if r_l.returncode == 0 and r_l.stdout.strip().startswith("["):
            for s in json.loads(r_l.stdout):
                bh.run(["close", "--session", s["session_id"]])


def main():
    ap = argparse.ArgumentParser(description="WeChat MP QR publishing workflow")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("pop-longform")
    p1.add_argument("--workspace", default=".")
    p1.add_argument("folders", nargs="+")
    p1.set_defaults(func=cmd_pop_longform)

    p1r = sub.add_parser("refresh-longform")
    p1r.add_argument("--workspace", default=".")
    p1r.set_defaults(func=cmd_refresh_longform)

    p2 = sub.add_parser("stage-tietu")
    p2.add_argument("--workspace", default=".")
    p2.add_argument("--draft-only", action="store_true", help="Save tietu with attached content links to Draft Box without popping web QR")
    p2.add_argument("folders", nargs="*")
    p2.set_defaults(func=cmd_stage_tietu)

    p3 = sub.add_parser("refresh-tietu")
    p3.add_argument("--workspace", default=".")
    p3.set_defaults(func=cmd_refresh_tietu)

    p4 = sub.add_parser("verify-home")
    p4.add_argument("--workspace", default=".")
    p4.add_argument("--screenshot-out", default=None)
    p4.set_defaults(func=cmd_verify_home)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
