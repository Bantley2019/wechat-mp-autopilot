#!/usr/bin/env python3
"""Upload cover_v3.jpg + body images to WeChat MP Media Library and create original longform drafts."""
import argparse
import base64
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path


def make_env():
    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")
    return env


def main():
    ap = argparse.ArgumentParser(description="Upload post folders into WeChat MP Draft Box")
    ap.add_argument("folders", nargs="+", help="Post folder paths")
    ap.add_argument("--workspace", default=".", help="Workspace root")
    ap.add_argument("--author", default=None, help="Override original declaration author")
    ap.add_argument("--screenshot-out", default=None, help="Output Draft Box screenshot PNG")
    args = ap.parse_args()

    ws = Path(args.workspace).resolve()
    cfg_path = ws / "mp-config.json"
    cfg = json.loads(cfg_path.read_text("utf-8")) if cfg_path.exists() else {}
    author = args.author or cfg.get("author", "专栏作者")
    env = make_env()

    def bsk(cmd_args, timeout=50):
        return subprocess.run(["bsk"] + cmd_args, capture_output=True, text=True, env=env, timeout=timeout)

    r_list = bsk(["session", "list", "--json"])
    if r_list.returncode == 0 and r_list.stdout.strip().startswith("["):
        for s in json.loads(r_list.stdout):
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

    def eval_js(st, code, timeout_s="45s"):
        r = bsk(["evaluate", code, "--timeout", timeout_s, "--session", sid, "--context", st["context_id"], "--unverified", "--json"])
        if r.returncode != 0:
            st = sync()
            r = bsk(["evaluate", code, "--timeout", timeout_s, "--session", sid, "--context", st["context_id"], "--unverified", "--json"])
        j = json.loads(r.stdout)
        res = j.get("result", j)
        return res["value"] if isinstance(res, dict) and "value" in res and "ok" in res else res

    try:
        tid0, st0 = open_tab("https://mp.weixin.qq.com/", 3.0)
        cur_u = str(eval_js(st0, "location.href"))
        m_tok = re.search(r"token=(\d+)", cur_u)
        assert m_tok, f"Not logged in to WeChat MP: {cur_u}"
        token = m_tok.group(1)
        (ws / ".mp_token").write_text(token, "utf-8")
        bsk(["tab", "close", tid0, "--session", sid])

        # Prepare unique upload filenames per post
        post_specs = []
        upload_files = []
        for idx, f_str in enumerate(args.folders):
            folder = Path(f_str).resolve()
            md = (folder / "article.md").read_text("utf-8")
            body = re.sub(r"^---[\s\S]*?---\s*", "", md).strip()
            imgs = [re.match(r"^!\[\]\((.+?)\)$", b.strip()).group(1) for b in body.split("\n\n") if re.match(r"^!\[\]\((.+?)\)$", b.strip())]
            tag = hashlib.md5((folder / "cover_v3.jpg").read_bytes()).hexdigest()[:4]
            cov_key = f"c{idx}_{tag}.jpg"
            upload_files.append((cov_key, folder / "cover_v3.jpg"))
            fmap = {}
            for j, im_fn in enumerate(imgs, 1):
                fk = f"f{idx}{j}_{tag}.jpg"
                upload_files.append((fk, folder / im_fn))
                fmap[im_fn] = fk
            post_specs.append((folder, f"c{idx}_{tag}", fmap, len(imgs)))

        all_keys = [k for k, _ in upload_files]
        tid_m, st_m = open_tab(f"https://mp.weixin.qq.com/cgi-bin/filepage?type=2&begin=0&count=35&token={token}&lang=zh_CN", 2.8)
        for name, p in upload_files:
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            eval_js(st_m, f"""(() => {{
              const inp = document.querySelector('.weui-desktop-upload_global-media input[type="file"]') || document.querySelector('input[type="file"]');
              const bin = atob('{b64}');
              const arr = new Uint8Array(bin.length);
              for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
              const dt = new DataTransfer();
              dt.items.add(new File([arr], '{name}', {{ type: 'image/jpeg' }}));
              inp.files = dt.files;
              inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
              return 'ok';
            }})()""")
            time.sleep(2.5)
        bsk(["tab", "close", tid_m, "--session", sid])

        cdn = {}
        for _ in range(2):
            time.sleep(3.2)
            tid_m2, st_m2 = open_tab(f"https://mp.weixin.qq.com/cgi-bin/filepage?type=2&begin=0&count=35&token={token}&lang=zh_CN", 3.0)
            raw_items = eval_js(st_m2, """Array.from(document.querySelectorAll('.weui-desktop-img-picker__item, li')).map(el => {
              const name = (el.innerText || '').replace(/\\s+/g, ' ').trim();
              const st = el.querySelector('[style*="url"]')?.getAttribute('style') || '';
              const im = el.querySelector('img')?.src || '';
              const m = st.match(/url\\(["']?(https?:\\/\\/[^"')]+)["']?\\)/);
              const u = m ? m[1].replace(/&amp;/g, '&') : im;
              return { name, url: u };
            }).filter(x => /_[0-9a-f]{4}/.test(x.name) && x.url)""")
            for it in (raw_items or []):
                for k in all_keys:
                    if k.split(".")[0] in it["name"] and k not in cdn:
                        cdn[k] = re.sub(r"/0\?wx_fmt=", "/640?wx_fmt=", it["url"]) if "mmbiz" in it["url"] else it["url"]
            missing = [x for x in upload_files if x[0] not in cdn]
            if not missing:
                bsk(["tab", "close", tid_m2, "--session", sid])
                break
            for name, p in missing:
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                eval_js(st_m2, f"""(() => {{
                  const inp = document.querySelector('.weui-desktop-upload_global-media input[type="file"]') || document.querySelector('input[type="file"]');
                  const bin = atob('{b64}');
                  const arr = new Uint8Array(bin.length);
                  for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
                  const dt = new DataTransfer();
                  dt.items.add(new File([arr], '{name}', {{ type: 'image/jpeg' }}));
                  inp.files = dt.files;
                  inp.dispatchEvent(new Event('change', {{ bubbles: true }}));
                  return 'ok';
                }})()""")
                time.sleep(2.8)
            bsk(["tab", "close", tid_m2, "--session", sid])

        assert len(cdn) == len(all_keys), f"Missing CDN uploads: {set(all_keys) - set(cdn.keys())}"

        for folder, cov_prefix, fmap, exp_cnt in post_specs:
            md_text = (folder / "article.md").read_text("utf-8")
            title = re.search(r'^title:\s*"(.+?)"', md_text, re.M).group(1)
            summary = re.search(r'^summary:\s*"(.+?)"', md_text, re.M).group(1)
            wx_html = (folder / "wechat.html").read_text("utf-8")
            for local_src, k in fmap.items():
                wx_html = wx_html.replace(f'src="{local_src}"', f'src="{cdn[k]}"')

            tid_ed, st_ed = open_tab(f"https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=77&createType=0&token={token}&lang=zh_CN", 3.0)
            eval_js(st_ed, f"""(async () => {{
              Array.from(document.querySelectorAll('button, a')).filter(b => b.textContent.trim() === '我知道了' && b.offsetWidth > 0).forEach(b => b.click());
              const pms = Array.from(document.querySelectorAll('.ProseMirror'));
              pms[0].focus();
              document.execCommand('selectAll', false, null);
              document.execCommand('insertText', false, {json.dumps(title)});

              const bodyPm = pms[1];
              bodyPm.focus();
              document.execCommand('selectAll', false, null);
              document.execCommand('delete', false, null);
              const dt = new DataTransfer();
              dt.setData('text/html', {json.dumps(wx_html)});
              dt.setData('text/plain', '正文');
              bodyPm.dispatchEvent(new ClipboardEvent('paste', {{ clipboardData: dt, bubbles: true, cancelable: true }}));
              await new Promise(r => setTimeout(r, 1000));

              const ta = document.querySelector('#js_description') || Array.from(document.querySelectorAll('textarea')).find(t => t.maxLength === 120 || t.parentElement?.innerText.includes('/120'));
              if (ta) {{
                const s = Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value').set;
                s.call(ta, {json.dumps(summary)});
                ta.dispatchEvent(new Event('input', {{ bubbles: true }}));
                ta.dispatchEvent(new Event('change', {{ bubbles: true }}));
              }}

              Array.from(document.querySelectorAll('span, div, a, button')).find(e => e.children.length === 0 && e.textContent.trim() === '未声明')?.click();
              await new Promise(r => setTimeout(r, 700));
              const dlg = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).find(d => getComputedStyle(d).display !== 'none');
              if (dlg) {{
                const rewardSw = dlg.querySelector('.js_reward_switch');
                if (rewardSw && rewardSw.checked) rewardSw.click();
                await new Promise(r => setTimeout(r, 200));
                const authInp = dlg.querySelector('input.js_counter.js_author') || dlg.querySelectorAll('input.js_author')[1];
                if (authInp) {{
                  const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
                  s.call(authInp, {json.dumps(author)});
                  authInp.dispatchEvent(new Event('input', {{ bubbles: true }}));
                  authInp.dispatchEvent(new Event('keyup', {{ bubbles: true }}));
                }}
                const agree = dlg.querySelector('input.weui-desktop-form__checkbox');
                if (agree && !agree.checked) agree.click();
                await new Promise(r => setTimeout(r, 200));
                Array.from(dlg.querySelectorAll('button')).find(b => b.textContent.trim() === '确定')?.click();
                await new Promise(r => setTimeout(r, 800));
              }}
              return 'ok';
            }})()""")

            res_b = eval_js(st_ed, f"""(async () => {{
              document.querySelector('#js_cover_area, .select-cover__btn')?.scrollIntoView({{block: 'center'}});
              await new Promise(r => setTimeout(r, 300));
              for (let attempt = 0; attempt < 2; attempt++) {{
                const links = Array.from(document.querySelectorAll('a, li, button, span')).filter(e => e.textContent.trim() === '从图片库选择');
                links[links.length - 1]?.click();
                let opened = false;
                for (let w = 0; w < 8; w++) {{
                  await new Promise(r => setTimeout(r, 400));
                  const myImgTab = Array.from(document.querySelectorAll('a, li, span')).find(e => e.offsetWidth > 0 && (e.innerText||'').startsWith('我的图片'));
                  if (myImgTab) {{ myImgTab.click(); opened = true; break; }}
                }}
                if (opened) break;
              }}
              let item = null;
              for (let w = 0; w < 12; w++) {{
                await new Promise(r => setTimeout(r, 450));
                item = Array.from(document.querySelectorAll('.weui-desktop-img-picker__item')).find(el => el.innerText.includes('{cov_prefix}'));
                if (item) break;
              }}
              if (!item) {{
                const nextPg = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp a, .weui-desktop-dialog__wrp button')).find(b => b.textContent.trim() === '下一页' && b.offsetWidth > 0);
                if (nextPg) {{
                  nextPg.click();
                  await new Promise(r => setTimeout(r, 1200));
                  item = Array.from(document.querySelectorAll('.weui-desktop-img-picker__item')).find(el => el.innerText.includes('{cov_prefix}'));
                }}
              }}
              if (!item) return {{hasCov: false}};
              (item.querySelector('.weui-desktop-img-picker__img-thumb') || item).click();
              await new Promise(r => setTimeout(r, 500));
              Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp button')).find(b => b.textContent.trim() === '下一步' && b.offsetWidth > 0)?.click();
              await new Promise(r => setTimeout(r, 2200));

              const prevBtn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === '上一步' && b.offsetWidth > 0);
              const doneBtn = prevBtn?.parentElement?.parentElement?.querySelector('.weui-desktop-btn_primary') || Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp button.weui-desktop-btn_primary')).find(b => b.offsetWidth > 0 && b.textContent.trim() === '完成');
              doneBtn?.click();

              let covUrl = '';
              for (let i = 0; i < 18; i++) {{
                await new Promise(r => setTimeout(r, 400));
                const covDom = document.querySelector('#js_cover_area, .appmsg_edit_item.cover, .select-cover__preview');
                const m = (covDom?.innerHTML || '').match(/https?:\\/\\/mmbiz\\.qpic\\.cn\\/[^"'&)\\s]+/);
                const dlgOpen = Array.from(document.querySelectorAll('.weui-desktop-dialog__wrp')).some(d => d.innerText.includes('编辑封面') && getComputedStyle(d).display !== 'none');
                if (!dlgOpen && m) {{ covUrl = m[0]; break; }}
              }}
              await new Promise(r => setTimeout(r, 700));
              Array.from(document.querySelectorAll('button')).find(b => b.textContent.trim() === '保存为草稿')?.click();
              await new Promise(r => setTimeout(r, 2800));
              const bodyPm = document.querySelectorAll('.ProseMirror')[1];
              const realImgs = Array.from(bodyPm.querySelectorAll('img')).map(im => im.getAttribute('data-src') || im.src).filter(Boolean);
              return {{hasCov: !!covUrl, realImgCount: realImgs.length, wc: document.body.innerText.match(/正文字数\\d+/)?.[0]}};
            }})()""")
            print(f"[DRAFT_OK] {folder.name}: {res_b}", flush=True)
            bsk(["tab", "close", tid_ed, "--session", sid])
            assert res_b.get("hasCov") and res_b.get("realImgCount") == exp_cnt, f"Draft verification failed: {res_b}"

        tid_l, _ = open_tab(f"https://mp.weixin.qq.com/cgi-bin/appmsg?begin=0&count=10&type=77&action=list_card&token={token}&lang=zh_CN", 5.0)
        shot_out = Path(args.screenshot_out) if args.screenshot_out else (ws / "docs" / "assets" / "drafts-latest.png")
        shot_out.parent.mkdir(parents=True, exist_ok=True)
        bsk(["screenshot", "--session", sid, "--out", str(shot_out)])
        print(f"[DRAFT_SCREENSHOT] {shot_out}")
    finally:
        bsk(["close", "--session", sid])


if __name__ == "__main__":
    main()
