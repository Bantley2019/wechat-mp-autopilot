#!/usr/bin/env python3
"""Lint post folders against 7.0 editorial & dual-species visual rules, render wechat.html, and build contact sheet."""
import argparse
import json
import re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BANNED_AI = [
    "说白了", "意味着什么", "这意味着", "本质上", "换句话说", "不可否认",
    "值得注意的是", "不难发现", "综上所述", "总的来说", "——", "“", "”", "：",
    "PART 0", "扣1", "扣2", "阅读原文", "点个赞", "点在看", "潮水退去",
]
BANNED_FORMULA = [
    "第一，", "第二，", "第三，", "第一条", "第二条", "第三条",
    "第一个", "第二个", "三条建议", "三句", "三条硬逻辑",
    "有什么关系", "有什么实际启发", "给咱们普通",
]
BANNED_TITLE_EPHEMERAL = ["今早", "昨晚", "刚刚", "今日凌晨", "今天刚"]
BANNED_TITLE_FIN_RISK = ["追高", "跳水", "狂泻", "抄底", "牛市", "熊市", "涨停", "跌停", "暴赚", "稳赚", "躺赚", "翻倍"]
BANNED_REFERRAL = ["微信搜", "搜公众号", "小程序", "云闪付", "支付宝", "下载App", "一账通", "金事通"]
BANNED_TIETU_TITLE = ["比特币", "加密货币", "裁员", "差评", "退款", "目标价", "买入评级", "网贷", "借贷", "贷款", "免广告", "暴赚", "被罚"]



def _flat(im):
    return list(im.get_flattened_data()) if hasattr(im, "get_flattened_data") else list(im.getdata())


def compute_dhash(img_path: Path, hash_size: int = 8) -> tuple[int, int]:
    with Image.open(img_path) as im:
        w, h = im.size
        gray_full = im.convert("L").resize((hash_size + 1, hash_size), Image.LANCZOS)
        # Also hash the center square so 2.35:1 vs 3:4 crops of the same photo always match!
        side = int(min(w, h) * 0.85)
        cx, cy = (w - side) // 2, (h - side) // 2
        gray_center = im.crop((cx, cy, cx + side, cy + side)).convert("L").resize((hash_size + 1, hash_size), Image.LANCZOS)
        out = []
        for g in (gray_full, gray_center):
            pixels = _flat(g)
            bits = 0
            for row in range(hash_size):
                offset = row * (hash_size + 1)
                for col in range(hash_size):
                    bits = (bits << 1) | (1 if pixels[offset + col] > pixels[offset + col + 1] else 0)
            out.append(bits)
    return (out[0], out[1])


def hamming_dist(h1: tuple[int, int], h2: tuple[int, int]) -> int:
    return min((h1[0] ^ h2[0]).bit_count(), (h1[1] ^ h2[1]).bit_count())



TRACK_KEYWORDS = {
    "车市养车": ["汽车", "买车", "车企", "尊界", "奔驰", "宝马", "奥迪", "比亚迪", "特斯拉", "新能源车", "电车", "燃油车", "4S店", "召回"],
    "数码AI": ["手机", "iPhone", "苹果账户", "Apple", "安卓", "鸿蒙", "芯片", "显卡", "大模型", "OpenAI", "打码", "马赛克"],
    "家庭钱袋": ["银行", "存款", "降息", "理财", "养老金", "纪念币", "纪念钞", "消费税", "个税", "社保"],
}


def infer_track(md_text: str, title: str) -> str:
    m_tr = re.search(r'^track:\s*"(.+?)"', md_text, re.M)
    if m_tr:
        return m_tr.group(1).strip()
    for tr, kws in TRACK_KEYWORDS.items():
        if any(k in title for k in kws):
            return tr
    return "多元民生商业"


def process_folder(folder: Path, legacy: bool = False):
    md_path = folder / "article.md"
    tm_path = folder / "tietu_meta.json"
    assert md_path.exists(), f"Missing {md_path}"
    assert tm_path.exists(), f"Missing {tm_path}"

    md = md_path.read_text("utf-8")
    body = re.sub(r"^---[\s\S]*?---\s*", "", md).strip()
    m_title = re.search(r'^title:\s*"(.+?)"', md, re.M)
    m_sum = re.search(r'^summary:\s*"(.+?)"', md, re.M)
    assert m_title and m_sum, f"{folder.name}: frontmatter must contain title and summary"
    title, summary = m_title.group(1), m_sum.group(1)

    max_title = 64 if legacy else 36
    assert 12 <= len(title) <= max_title, (
        f"{folder.name}: longform title must be 12..{max_title} chars to avoid mobile '...' truncation, got {len(title)} ({title})"
    )
    if not legacy:
        bad_ephem = [w for w in BANNED_TITLE_EPHEMERAL if w in title]
        assert not bad_ephem, f"{folder.name}: title contains 1-day ephemeral timestamp {bad_ephem} ({title})"
        bad_fin = [w for w in BANNED_TITLE_FIN_RISK if w in title]
        assert not bad_fin, f"{folder.name}: title contains unlicensed market-speculation trigger word {bad_fin} ({title})"
        if any(m in title for m in ["金价", "黄金", "白银", "A股", "美股"]):
            assert not any(r in title for r in ["暴跌", "亏十万", "浮亏", "暴涨", "大跌"]), (
                f"{folder.name}: title combines precious-metal/equity with price-swing/loss words ({title})"
            )
    assert len(summary) <= 120, f"{folder.name}: summary > 120 chars ({len(summary)})"

    hits_ai = [w for w in BANNED_AI if w in body]
    hits_fm = [w for w in BANNED_FORMULA if w in body]
    assert not hits_ai, f"{folder.name}: BANNED_AI hit {hits_ai}"
    assert not hits_fm, f"{folder.name}: BANNED_FORMULA hit {hits_fm}"
    if not legacy:
        hits_ref = [w for w in BANNED_REFERRAL if w in body]
        assert not hits_ref, f"{folder.name}: BANNED_REFERRAL external traffic-diversion word hit {hits_ref}"

    blocks = [b.strip() for b in body.split("\n\n") if b.strip()]
    imgs = [re.match(r"^!\[\]\((.+?)\)$", b).group(1) for b in blocks if re.match(r"^!\[\]\((.+?)\)$", b)]
    assert len(imgs) >= 3, f"{folder.name}: expected >= 3 body images, got {imgs}"
    assert "cover_v3.jpg" not in imgs, f"{folder.name}: cover_v3.jpg must be distinct from body images"
    assert len(set(imgs)) == len(imgs), f"{folder.name}: duplicate body image filenames {imgs}"

    longform_imgs = ["cover_v3.jpg"] + imgs
    for fn in longform_imgs:
        p = folder / fn
        assert p.exists(), f"{folder.name}: missing longform image file {fn}"
        with Image.open(p) as im:
            w, h = im.size
            assert w > h, f"{folder.name}/{fn}: longform image must be horizontal landscape, got {(w, h)}"

    # Render wechat.html & preview.html
    html_parts = [
        "<section style=\"max-width:677px;margin:0 auto;padding:6px 2px;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;word-wrap:break-word;\">"
    ]
    for b in blocks:
        m_im = re.match(r"^!\[\]\((.+?)\)$", b)
        if m_im:
            html_parts.append(
                f'<section style="margin:28px 0;text-align:center;"><img src="{m_im.group(1)}" style="max-width:100%;height:auto;border-radius:6px;border:1px solid #EFEFEF;display:block;margin:0 auto;" /></section>'
            )
        else:
            html_parts.append(
                f'<p style="margin:0 0 22px 0;font-size:16px;line-height:1.85;color:#222222;letter-spacing:0.4px;text-align:left;">{b}</p>'
            )
    html_parts.append("</section>")
    wx_html = "\n".join(html_parts)
    (folder / "wechat.html").write_text(wx_html, "utf-8")
    (folder / "preview.html").write_text(
        f"<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{title}</title></head>"
        f"<body style='background:#f5f5f5;margin:0;padding:20px;'><div style='max-width:677px;margin:0 auto;background:#fff;padding:24px;border-radius:8px;'>"
        f"<h1 style='font-size:22px;line-height:1.4;'>{title}</h1>{wx_html}</div></body></html>",
        "utf-8",
    )

    # Validate tietu_meta.json (7.0 Dual-Species Independent 3:4 Portrait Rules)
    tm = json.loads(tm_path.read_text("utf-8"))
    tt_title = tm.get("title", "")
    tt_body = tm.get("body", "")
    assert 1 <= len(tt_title) <= 20, f"{folder.name}: tietu title must be <= 20 chars, got {len(tt_title)} ({tt_title})"
    bad_tt = [w for w in BANNED_TIETU_TITLE if w in tt_title]
    assert not bad_tt, f"{folder.name}: tietu title contains filter word {bad_tt}"
    assert "图1" not in tt_body and "图2" not in tt_body, f"{folder.name}: tietu body must not contain (图1/图2)"
    paras = [x.strip() for x in tt_body.split("\n\n") if x.strip()]
    assert len(paras) >= 2, f"{folder.name}: tietu body must have >= 2 short paragraphs separated by blank lines"

    tt_imgs = tm.get("images", [])
    assert len(tt_imgs) >= 3, f"{folder.name}: tietu must have >= 3 images, got {tt_imgs}"
    for fn in tt_imgs:
        tp = folder / fn
        assert tp.exists(), f"{folder.name}: missing tietu image {fn}"
        if not legacy:
            assert fn not in longform_imgs, (
                f"{folder.name}: tietu image {fn} must be independent from longform images {longform_imgs}"
            )
            with Image.open(tp) as tim:
                tw, th = tim.size
                assert th > tw, f"{folder.name}/{fn}: tietu image must be vertical 3:4 portrait (h > w), got {(tw, th)}"

    clean_chars = len(re.sub(r"!\[\]\([^)]+\)|\s+", "", body))
    if not legacy:
        assert 1650 <= clean_chars <= 2550, (
            f"{folder.name}: boutique flagship mode requires 1650..2550 clean chars (to unlock 2 in-article ads & 2min+ dwell time), got {clean_chars}"
        )
    return longform_imgs[:4], clean_chars


def main():
    ap = argparse.ArgumentParser(description="Lint posts, render wechat.html, and build contact sheet")
    ap.add_argument("folders", nargs="+", help="Post folder paths")
    ap.add_argument("--sheet-out", default=None, help="Optional output path for longform visual contact sheet JPG")
    ap.add_argument("--tietu-sheet-out", default=None, help="Optional output path for 3:4 tietu visual contact sheet JPG")
    ap.add_argument("--legacy", action="store_true", help="Allow legacy >25-char titles and shared landscape tietu images")
    args = ap.parse_args()

    rows_spec = []
    tietu_rows = []
    seen_hashes = []  # (dhash, label)

    # Pre-load dHashes of the immediately preceding batch (last 8 sibling folders not in current args)
    arg_set = {Path(x).resolve() for x in args.folders}
    parent_dir = next(iter(arg_set)).parent
    recent_siblings = sorted([d for d in parent_dir.iterdir() if d.is_dir() and d.resolve() not in arg_set])[-8:]
    if not args.legacy:
        for sib in recent_siblings:
            cov_p = sib / "cover_v3.jpg"
            if cov_p.exists():
                seen_hashes.append((compute_dhash(cov_p), f"{sib.name}/cover_v3.jpg"))
            tm_sib = sib / "tietu_meta.json"
            if tm_sib.exists():
                for tfn in json.loads(tm_sib.read_text("utf-8")).get("images", [])[:1]:
                    tp = sib / tfn
                    if tp.exists():
                        seen_hashes.append((compute_dhash(tp), f"{sib.name}/{tfn}"))

    for f_str in args.folders:
        folder = Path(f_str).resolve()
        fnames, body_len = process_folder(folder, legacy=args.legacy)
        tm = json.loads((folder / "tietu_meta.json").read_text("utf-8"))
        tt_fnames = tm.get("images", [])[:4]

        if not args.legacy:
            # Check cover visual punch (std-dev of luminance & color saturation warning/guard)
            with Image.open(folder / "cover_v3.jpg") as cim:
                hsv = cim.convert("HSV")
                sat_avg = sum(p[1] for p in _flat(hsv)) / (cim.size[0] * cim.size[1])
                lum = list(_flat(cim.convert("L")))
                mean_l = sum(lum) / len(lum)
                std_l = (sum((x - mean_l) ** 2 for x in lum) / len(lum)) ** 0.5
                assert std_l >= 38.0, (
                    f"{folder.name}/cover_v3.jpg: cover contrast too flat/grey (std_l={std_l:.1f} < 38). Pick a high-contrast iconic photo!"
                )
                if sat_avg < 35:
                    print(f"[WARN] {folder.name}/cover_v3.jpg has low color saturation ({sat_avg:.1f}); prefer vivid brand/landmark colors.")

            # Cross-post & cross-species perceptual dHash deduplication (cover + body + tietu)
            for fn in fnames + tt_fnames:
                cur_h = compute_dhash(folder / fn)
                for prev_h, prev_lbl in seen_hashes:
                    dist = hamming_dist(cur_h, prev_h)
                    assert dist > 10, (
                        f"DUPLICATE IMAGE DETECTED: {folder.name}/{fn} visually matches {prev_lbl} (dHash dist={dist} <= 10)!"
                    )
                seen_hashes.append((cur_h, f"{folder.name}/{fn}"))

        md_raw = (folder / "article.md").read_text("utf-8")
        t_raw = re.search(r'^title:\s*"(.+?)"', md_raw, re.M).group(1)
        tr_name = infer_track(md_raw, t_raw)
        rows_spec.append((folder.name, folder, fnames, tr_name))
        tietu_rows.append((folder.name, folder, tt_fnames))
        print(f"[PASS] {folder.name} [{tr_name}]: len={body_len}, long_imgs={fnames}, tietu_imgs={tt_fnames}")

    if not args.legacy and len(rows_spec) >= 2:
        batch_tracks = [x[3] for x in rows_spec]
        for over_tr in ("车市养车", "数码AI", "家庭钱袋"):
            cnt = batch_tracks.count(over_tr)
            assert cnt <= 1, (
                f"TOPIC FATIGUE BLOCKED: Track '{over_tr}' appeared {cnt} times in the same batch! Max 1 per day allowed."
            )
        classic_three_cnt = sum(1 for t in batch_tracks if t in ("车市养车", "数码AI", "家庭钱袋"))
        assert classic_three_cnt <= max(1, len(rows_spec) // 2), (
            f"TOPIC FATIGUE BLOCKED: {classic_three_cnt}/{len(batch_tracks)} posts are in (车市/数码/银行)! "
            f"At least half of daily posts MUST come from fresh tracks (衣食消费实测 / 商业大佬兴衰 / 医疗教育职场 / 房产出行生活 / 司法判例防坑)!"
        )

    font = None
    for fp in ["/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Light.ttc"]:
        if Path(fp).exists():
            font = ImageFont.truetype(fp, 17)
            break

    if args.sheet_out and rows_spec:
        cw, ch = 560, 360
        sheet = Image.new("RGB", (cw * 4, (ch + 44) * len(rows_spec)), (255, 255, 255))
        draw = ImageDraw.Draw(sheet)
        for r_idx, (label, folder, fnames, *_) in enumerate(rows_spec):
            for c_idx, fn in enumerate(fnames[:4]):
                im = Image.open(folder / fn).convert("RGB")
                im.thumbnail((cw - 24, ch - 16), Image.LANCZOS)
                x0 = c_idx * cw + 12
                y0 = r_idx * (ch + 44) + 36
                sheet.paste(im, (x0, y0))
                draw.text((x0, r_idx * (ch + 44) + 8), f"{label[-9:]}: {fn}", fill=(20, 20, 20), font=font)
        out_p = Path(args.sheet_out).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_p, "JPEG", quality=91)
        print(f"[SHEET] {out_p}")

    if args.tietu_sheet_out and tietu_rows:
        cw, ch = 420, 560
        sheet = Image.new("RGB", (cw * 4, (ch + 44) * len(tietu_rows)), (255, 255, 255))
        draw = ImageDraw.Draw(sheet)
        for r_idx, (label, folder, fnames) in enumerate(tietu_rows):
            for c_idx, fn in enumerate(fnames[:4]):
                im = Image.open(folder / fn).convert("RGB")
                im.thumbnail((cw - 24, ch - 16), Image.LANCZOS)
                x0 = c_idx * cw + 12
                y0 = r_idx * (ch + 44) + 36
                sheet.paste(im, (x0, y0))
                draw.text((x0, r_idx * (ch + 44) + 8), f"{label[-9:]}: {fn}", fill=(20, 20, 20), font=font)
        out_tp = Path(args.tietu_sheet_out).resolve()
        out_tp.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_tp, "JPEG", quality=91)
        print(f"[TIETU_SHEET] {out_tp}")


if __name__ == "__main__":
    main()
