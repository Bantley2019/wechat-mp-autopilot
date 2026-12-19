json_spec = '\n\n请只输出纯 JSON（不要加 ```json 代码块，不要任何额外解释），严格包含以下字段：\n{\n  "mobile_card_verdict": "0.5秒刷到[封面图+22字截断标题]的第一眼心理反应",\n  "scores": {\n    "click_appeal_20": 0,\n    "opening_and_pacing_20": 0,\n    "financial_depth_25": 0,\n    "share_impulse_20": 0,\n    "comment_tension_15": 0\n  },\n  "total_score": 0,\n  "verdict": "PASS_FLAGSHIP 或 BORDERLINE_POLISH 或 REJECT_REWRITE",\n  "personas": [\n    {"persona_name": "老陈(43岁实体小老板)", "will_share": true, "share_target": "转给哪个群", "simulated_comment": "看完会留的真评论", "blunt_feedback": "毒舌真实评价"},\n    {"persona_name": "林姐(38岁财务主管)", "will_share": true, "share_target": "转给哪个群", "simulated_comment": "看完会留的真评论", "blunt_feedback": "毒舌真实评价"},\n    {"persona_name": "阿哲(33岁毒舌产品经理)", "will_share": false, "share_target": "不转或转哪里", "simulated_comment": "看完会留的真评论", "blunt_feedback": "毒舌真实评价"}\n  ],\n  "weakest_spot_and_fix": "毫不留情指出全文最平庸、最像套话或逻辑还不够狠的一处段落，并给出具体改法",\n  "best_share_quote": "全文最让人拍大腿、最适合截图转发的一句硬核原话"\n}\n'
#!/usr/bin/env python3
"""Independent User-Perspective Editorial Critic Bot (dot/bot).

Evaluates a WeChat MP post folder blindly from the perspective of 3 real target readers
(42yo business owner / family breadwinner, 38yo detail-obsessed finance mom, 33yo cynical PM),
seeing ONLY the mobile card preview (cover_v3.jpg + 22-char truncated title + full title + body).
Outputs a structured JSON + Markdown scorecard and fails (exit 1) if total_score < min_score.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "mobile_card_verdict",
        "scores",
        "total_score",
        "verdict",
        "personas",
        "weakest_spot_and_fix",
        "best_share_quote"
    ],
    "properties": {
        "mobile_card_verdict": {
            "type": "string",
            "description": "0.5秒刷到[封面图+22字截断标题]的第一眼真实心理反应：会不会点开？为什么？"
        },
        "scores": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "click_appeal_20",
                "opening_and_pacing_20",
                "financial_depth_25",
                "share_impulse_20",
                "comment_tension_15"
            ],
            "properties": {
                "click_appeal_20": {"type": "integer"},
                "opening_and_pacing_20": {"type": "integer"},
                "financial_depth_25": {"type": "integer"},
                "share_impulse_20": {"type": "integer"},
                "comment_tension_15": {"type": "integer"}
            }
        },
        "total_score": {"type": "integer"},
        "verdict": {
            "type": "string",
            "enum": ["PASS_FLAGSHIP", "BORDERLINE_POLISH", "REJECT_REWRITE"]
        },
        "personas": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["persona_name", "will_share", "share_target", "simulated_comment", "blunt_feedback"],
                "properties": {
                    "persona_name": {"type": "string"},
                    "will_share": {"type": "boolean"},
                    "share_target": {"type": "string"},
                    "simulated_comment": {"type": "string"},
                    "blunt_feedback": {"type": "string"}
                }
            }
        },
        "weakest_spot_and_fix": {
            "type": "string",
            "description": "毫不留情指出全文最平庸、最像套话或逻辑还不够狠的一处段落，并给出具体改法"
        },
        "best_share_quote": {
            "type": "string",
            "description": "全文最让人拍大腿、最适合截图转发的一句硬核原话"
        }
    }
}


def main():
    ap = argparse.ArgumentParser(description="Run blind User-Perspective Critic Bot on a post folder")
    ap.add_argument("folder", help="Post folder containing article.md and cover_v3.jpg")
    ap.add_argument("--min-score", type=int, default=85, help="Minimum passing score out of 100")
    ap.add_argument("--out-json", default=None, help="Optional path to save JSON evaluation")
    args = ap.parse_args()

    folder = Path(args.folder).resolve()
    md = (folder / "article.md").read_text("utf-8")
    cover_p = folder / "cover_v3.jpg"
    assert cover_p.exists(), f"Missing {cover_p}"

    title = re.search(r'^title:\s*"(.+?)"', md, re.M).group(1)
    summary = re.search(r'^summary:\s*"(.+?)"', md, re.M).group(1)
    body = re.sub(r"^---[\s\S]*?---\s*", "", md).strip()
    clean_body = re.sub(r"!\[\]\([^)]+\)", "[配图]", body)
    clean_len = len(re.sub(r"\[配图\]|\s+", "", clean_body))
    trunc_22 = (title[:22] + "...") if len(title) > 22 else title

    prompt = f"""你现在是完全独立、冷酷毒舌、绝不讨好作者的「微信公众号真实读者评审团（Reader Critic Bot）」。
你对作者的写作过程一无所知，只站在手机屏幕前真实读者的视角，对下面这篇准备发在商业民生专栏《深流札记》上的推文进行盲测打分。
参考标杆：头部深度财经博主「小Lin说」「一鸣先森」的信息密度、算账颗粒度与剥洋葱叙事张力（拒绝流水线新闻复读机、拒绝温吞水正确废话、同时确保事实客观不踩政治红线）。

【你在手机信息流里刷到的第一眼画面】
- 附带图片即为文章横版封面 `cover_v3.jpg`
- 公众号主页单行截断标题（前22字）：`{trunc_22}`
- 推荐流双行完整标题（{len(title)}字）：`{title}`
- 摘要：`{summary}`
- 正文净字数：{clean_len} 字

【正文全文】
{clean_body}

请你严格按以下 5 个维度独立打分（严禁给人情分，平庸流水线通稿一律打 60~75 分，只有真正有穿透力、算透底层利益死局、让人忍不住转发和留言的专刊好文才能给 85+ 分）：
1. `click_appeal_20`（满分20）：结合所附封面图与22字截断标题/完整标题，在拥挤的微信信息流里能否0.5秒抓住眼球骗到点击？
2. `opening_and_pacing_20`（满分20）：前三段是否一刀见血扎进具体账单/痛点（有无新闻联播播音腔铺垫）？2000字左右篇幅读下来是否环环相扣、丝滑不水？
3. `financial_depth_25`（满分25）：对标「小Lin说 / 一鸣先森」，是否剥开了至少3层反常识利益链（微观现金流细账 + 算法/规则漏洞 + 系统性囚徒困境），而非浅尝辄止？
4. `share_impulse_20`（满分20）：普通读者看完有没有强烈的群转发冲动（社交货币或防坑情报差）？
5. `comment_tension_15`（满分15）：是否在保持100%事实客观、零政治错误的前提下，刺痛了真实的社会现实痛点或两难博弈，让不同立场的人看完手痒非在评论区盖楼不可？

同时请分别代入以下 3 位本号核心真实读者画像给出大实话反馈与拟留评论：
- 画像1「老陈（43岁，二线城市做实体生意的小老板/家庭顶梁柱，平时爱看一鸣先森，极烦空话套话）」
- 画像2「林姐（38岁，公司财务主管，精明算账派，只把真材实料的文章往家庭群和同事群转）」
- 画像3「阿哲（33岁，资深互联网产品经理，毒舌挑刺王，专挑逻辑漏洞、水词和无聊结尾）」

注意：`total_score` 必须严格等于五项子分数之和；` total_score >= 88 ` 为 `PASS_FLAGSHIP`，`80..87` 为 `BORDERLINE_POLISH`，`< 80` 为 `REJECT_REWRITE`。哪怕给高分，也必须在 `weakest_spot_and_fix` 中揪出全文最值得再狠磨一刀的具体段落！
"""

    env = os.environ.copy()
    env["PATH"] = f"{Path.home() / '.local/bin'}:/opt/homebrew/bin:/usr/local/bin:" + env.get("PATH", "")

    with tempfile.TemporaryDirectory() as td:
        schema_p = Path(td) / "schema.json"
        out_p = Path(td) / "result.json"
        schema_p.write_text(json.dumps(SCHEMA, ensure_ascii=False), "utf-8")

        cmd = [
            "codex", "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "-s", "read-only",
            "-c", 'model_reasoning_effort="medium"',
            "-i", str(cover_p),
            "-o", str(out_p),
            "-"
        ]
        proc = subprocess.run(cmd, input=prompt + json_spec, text=True, capture_output=True, env=env, timeout=180)
        if proc.returncode != 0 or not out_p.exists():
            print("CRITIC EXEC STDERR:", proc.stderr[-1500:], file=sys.stderr)
            raise RuntimeError(f"codex exec failed with code {proc.returncode}")

        raw_txt = out_p.read_text("utf-8").strip()
        m_json = re.search(r"\{[\s\S]*\}", raw_txt)
        assert m_json, f"No JSON object found in critic output: {raw_txt[:400]}"
        report = json.loads(m_json.group(0))

    out_json_path = Path(args.out_json) if args.out_json else (folder / "critic_report.json")
    out_json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", "utf-8")

    sc = report["scores"]
    print(f"============================================================")
    print(f"[READER CRITIC BOT] {folder.name}")
    print(f"  Title (22-char mobile): {trunc_22}")
    print(f"  Total Score: {report['total_score']}/100  [{report['verdict']}]")
    print(f"  - 点击吸引力: {sc['click_appeal_20']}/20 | 开篇与节奏: {sc['opening_and_pacing_20']}/20")
    print(f"  - 财经拆解深度: {sc['financial_depth_25']}/25 | 转发冲动: {sc['share_impulse_20']}/20 | 评论张力: {sc['comment_tension_15']}/15")
    print(f"  First-Glance Verdict: {report['mobile_card_verdict']}")
    print(f"  Best Share Quote: 「{report['best_share_quote']}」")
    for p in report["personas"]:
        sh_tag = f"会转 -> {p['share_target']}" if p["will_share"] else "不转发"
        print(f"  * {p['persona_name']} [{sh_tag}]: {p['blunt_feedback']}")
        print(f"    拟留评论: “{p['simulated_comment']}”")
    print(f"  Weakest Spot & Fix: {report['weakest_spot_and_fix']}")
    print(f"============================================================")

    if report["total_score"] < args.min_score:
        sys.exit(1)


if __name__ == "__main__":
    main()
