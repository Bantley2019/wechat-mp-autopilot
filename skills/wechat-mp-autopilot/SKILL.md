---
name: wechat-mp-autopilot
description: 微信公众号（服务号/订阅号）端到端日常运营流水线：检查环境与后台登录态、复盘昨日阅读/粉丝/广告分成/助推转化、实时采编热点并校验事实日历、生成去模板化深度长文与双空行分段小绿书贴图、搜集无水印原生实拍图触发公域三图大卡、自动上传草稿箱、分两轮弹出发表与错峰定时二维码并挂载内容链接、晚高峰自动筛选潜力稿投内容助推券。用于用户要求分析公众号昨天数据并完成今天推文、上传草稿、发表推文/贴图或安排助推时；不用于无需对接公众号后台的单篇纯文案代写或纯标题头脑风暴。
---

# WeChat MP Autopilot（微信公众号全链路运营流水线）

将任意电脑快速变成一套具备「数据复盘 -> 实时取证写作 -> 6.0 原生实拍审图 -> 草稿箱上传 -> 长文+错峰贴图双轮扫码发表 -> 晚高峰自动助推」能力的微信公众号日更工作站。

## 前置依赖与新电脑首次引导

1. 在目标工作区运行环境自检与目录初始化：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/bootstrap_env.py --workspace <WORKSPACE_DIR>
   ```
   - 自动创建 `content/posts/`、`docs/assets/` 及账号配置文件 `mp-config.json`（含 `account_name`、`author`、`daily_count`、`tietu_slots`、`boost_time`）。
   - 若提示缺少 `Pillow` 或 `bsk`（`browser-skill` CLI 与 Chrome 扩展），先完成安装并确认 `bsk browsers --json` 返回已连接的 Chrome 实例。

## 标准五步日常运营工作流

### 第 1 步：登录态检测与昨日数据复盘
1. 运行数据抓取脚本：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_analytics.py --workspace <WORKSPACE_DIR> --out-json /tmp/mp_analytics_latest.json
   ```
   - 若返回退出码 `2`（未登录或登录超时），脚本已自动导出登录二维码至 `docs/assets/qr-mp-login.png` 并保持会话开启，直接在回复中用 Markdown 图片语法展示该绝对路径二维码请用户扫码，扫完重跑即可。
2. 基于 `/tmp/mp_analytics_latest.json` 生成当日复盘文档（存入 `docs/`），重点汇报：昨日独立阅读人数与公域推荐占比、总粉丝与净增来源、流量主广告结算收入、单篇表现及助推券点击率/自然撬动比、专业读者留言拟回复建议（需先经用户确认再发）。

### 第 2 步：热点取证、去模板化写作与 6.0 原生实拍配图
动笔与搜图前，**必须先读取** [`references/writing-and-visual-sop.md`](references/writing-and-visual-sop.md) 并严格执行以下硬约束：
1. **实时取证与非持牌风控**：抓取当日权威热榜（百度热搜、第一财经、新浪财经/科技、IT之家等）并回溯一手原文核实每个数字与日期星期；**严禁使用任何股票/期货看盘软件截图（K线/分时/盘口）或写荐股收息股评**，避免非持牌财经风控静默限流。
2. **去列点深度算账**：围绕普通读者的买车残值、换机国补、医保钱袋、防骗设置或职场手艺算透利益账；**严禁出现「第一、第二、第三 / 三条建议 / 第一个误区」等列点说教套路**，每篇随题材自然生长叙事结构。
3. **三图大卡实拍审图**：每篇准备 `1` 张独立横版封面 `cover_v3.jpg`（`2.35:1`）+ 正文 `3` 张互不重复的无水印实拍横图（`16:10`），确保段落实体与下方配图 100% 咬合且无旧型号穿帮。
4. **质检、渲染与总览图目视审查**：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/lint_and_render.py \
     <WORKSPACE_DIR>/content/posts/202X-XX-XX-issue-* \
     --sheet-out <WORKSPACE_DIR>/docs/assets/visual-contact-sheet.jpg
   ```
   必须调用 `view_image` 目视检查生成的 `visual-contact-sheet.jpg`，确认四角无残留媒体水印或裁剪截断。

### 第 3 步：自动上传草稿箱与发布前确认
1. 将通过质检的稿件批量上传至公众号素材库并创建原创长文草稿：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_upload_drafts.py \
     --workspace <WORKSPACE_DIR> \
     --screenshot-out <WORKSPACE_DIR>/docs/assets/drafts-today.png \
     <WORKSPACE_DIR>/content/posts/202X-XX-XX-issue-*
   ```
2. 向用户汇报昨日复盘摘要、今日选题看点，并附上草稿箱截图与 `4×4` 配图总览图，等待用户回复「发吧」后再进入发表环节。

### 第 4 步：两轮扫码发表（长文入池 + 分段贴图挂载内容链接错峰定时）
详细后台 DOM 细节参见 [`references/mp-dom-and-boost-playbook.md`](references/mp-dom-and-boost-playbook.md)。
1. **弹出长文发表二维码**（默认关闭群发通知直接进入公域推荐池）：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_publish.py pop-longform \
     --workspace <WORKSPACE_DIR> \
     <WORKSPACE_DIR>/content/posts/202X-XX-XX-issue-*
   ```
   展示生成的长文二维码供用户扫码。
2. **用户回复「已扫」后，自动核验长文并弹出错峰贴图二维码**（强制双 `<br><br>` 分段留白 + 4 个 `#话题` 蓝字 + 底部挂载对应长文「内容链接」）：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_publish.py stage-tietu --workspace <WORKSPACE_DIR>
   ```
   若用户反馈二维码过期，运行 `mp_publish.py refresh-tietu --workspace <WORKSPACE_DIR>` 秒级刷新。
3. **贴图扫完后截图验收并关闭后台浏览器会话**：
   ```bash
   python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_publish.py verify-home \
     --workspace <WORKSPACE_DIR> \
     --screenshot-out <WORKSPACE_DIR>/docs/assets/published-today.png
   ```

### 第 5 步：晚高峰内容助推券自动投流（按需或定时）
- 仅对自然跑进 `150～600 阅读` 黄金晋级区的**原创长文**投放 `300 曝光` 助推券，不推贴图，也不给已破万的老爆款浪费额度。
- 立即执行或注册当日晚高峰（如 `17:30`）系统定时任务：
  ```bash
  # 先做干跑预览入选名单
  python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_auto_boost.py --workspace <WORKSPACE_DIR> --count 3 --dry-run
  # 注册今日 17:30 自动分析并助推任务
  python3 ~/.codex/skills/wechat-mp-autopilot/scripts/mp_auto_boost.py --workspace <WORKSPACE_DIR> --count 3 --schedule 17:30
  ```
