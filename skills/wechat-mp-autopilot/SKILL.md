---
name: wechat-mp-autopilot
description: 微信公众号（服务号/订阅号）端到端日常运营流水线：检查环境与后台登录态、复盘昨日阅读/粉丝/广告分成/助推转化、按7.0常青高转发标准采编写作（长文标题<=25字防截断+1500字财经解剖）、长文横版实拍与贴图独立3:4竖版吸睛大字卡双物种分家、电脑全自动上传今日长文草稿与挂载好昨日原文链接的T+1贴图草稿（支持手机5G国内纯净IP一键错峰发表或网页端错峰弹码）、晚高峰自动筛选潜力稿投内容助推券。用于用户要求分析公众号数据并完成今天推文、上传草稿、发表推文/贴图或安排助推时。
---

# WeChat MP Autopilot（微信公众号 7.0 双物种正向飞轮流水线）

将任意电脑变成具备「全量漏斗复盘 -> 常青高转发财经写作 -> 长文连贯横图 + 贴图独立 `3:4` 吸睛竖卡双轨制 -> 草稿箱全自动装填（今日长文 + 昨日挂链贴图）-> 手机 5G 国内纯净 IP 错峰发表 -> 晚高峰自动助推」能力的日更工作站。

## 前置依赖与首次引导

> 注：下文 `<SKILL_DIR>` 指当前 `SKILL.md` 所在的技能目录。

1. 在目标工作区运行环境自检与目录初始化：
   ```bash
   python3 <SKILL_DIR>/scripts/bootstrap_env.py --workspace <WORKSPACE_DIR>
   ```

## 标准五步日常运营工作流（7.0 双日滚动飞轮版）

### 第 1 步：登录态检测与全盘漏斗复盘
1. 运行数据抓取脚本：
   ```bash
   python3 <SKILL_DIR>/scripts/mp_analytics.py --workspace <WORKSPACE_DIR> --out-json /tmp/mp_analytics_latest.json
   ```
   - 若返回退出码 `2`（未登录），直接用 Markdown 图片语法展示 `docs/assets/qr-mp-login.png` 请用户扫码，扫完重跑。
2. 生成当日复盘文档（存入 `docs/`），重点汇报：昨日独立阅读 UV 与公域推荐占比、私域群转发（聊天会话）撬动表现、流量主累计与单日结算收入、单篇完读率及助推转化。

### 第 2 步：常青高转发选题、去截断写作与「长文/贴图双物种视觉分家」
动笔与作图前，**必须先读取** [`references/writing-and-visual-sop.md`](references/writing-and-visual-sop.md) 并严格执行以下硬红线：
1. **常青高转发与受众锚定**：紧扣 `30～60 岁家庭顶梁柱` 核心受众与「群转发社交货币」检验；**标题严禁出现 `今早/昨晚/刚刚` 等 24 小时过期时间戳**，确保 30 天长尾可推；严禁证券 K 线截图与荐股。
2. **长文防截断标题 + 1,500 字高完读财经解剖**：
   - **长文标题硬锁 `16～24 字`（`<=25` 字硬门槛）**，避免手机卡片第 23 字被 `...` 截断吞掉反转；
   - 正文控制在 **`1,450～1,650 字`**，按「反差切口 -> 掀桌算底层利益账 -> 家庭实操标尺 -> 评论区站队真问题」自然推进，严禁「第一、第二、第三」列点模板。
3. **长文与贴图配图彻底分家（双物种独立标准）**：
   - **长文配图（追求叙事连贯性）**：`1` 张单主体高辨识度横版封面 `cover_v3.jpg`（`2.35:1`，严禁左右拼图或裁字）+ 正文 `3` 张无字无水印原生实拍横图（`16:10`，与紧邻上文 100% 咬合）；
   - **贴图配图（追求瀑布流吸睛度与滑图导流）**：单独准备 **`4` 张独立 `3:4` 竖版高清图（`1080×1440`，`tietu_1.jpg`～`tietu_4.jpg`，严禁复用长文横图）**，采用「竖构图高冲击实拍底图 + 醒目杂志大字卡」四步连环设计（图1封面镇场 -> 图2核心数字 -> 图3内幕拆解 -> 图4留悬念引导点左下角原文链接），贴图正文精简至 `80～120 字`。
4. **双重质检与双总览图目视审查**：
   ```bash
   python3 <SKILL_DIR>/scripts/lint_and_render.py \
     <WORKSPACE_DIR>/content/posts/202X-XX-XX-issue-* \
     --sheet-out <WORKSPACE_DIR>/docs/assets/visual-longform-today.jpg \
     --tietu-sheet-out <WORKSPACE_DIR>/docs/assets/visual-tietu-today.jpg
   ```
   必须调用 `view_image` 逐张审查长文横图总览与贴图 `3:4` 竖图总览，确认零水印、零截字、零二维码。

### 第 2.5 步：独立毒舌读者评审团盲测（`reader_critic_bot.py`）
上传草稿箱前，必须对每篇精品长文运行零上下文多模态盲测 Bot（模拟 43 岁实体小老板、38 岁精算财务主管、33 岁毒舌产品经理三位真实核心受众盲审封面+22字截断标题+全文），针对 `weakest_spot_and_fix` 打磨财务颗粒度与博弈纵深后再入库：
```bash
python3 <SKILL_DIR>/scripts/reader_critic_bot.py <WORKSPACE_DIR>/content/posts/202X-XX-XX-issue-XXX
```

### 第 3 步：全自动双草稿箱装填（今日 4 篇长文 ＋ 昨日 4 篇挂链贴图）
1. 上传今日 4 篇原创长文至「草稿箱 -> 文章」：
   ```bash
   python3 <SKILL_DIR>/scripts/mp_upload_drafts.py \
     --workspace <WORKSPACE_DIR> \
     --screenshot-out <WORKSPACE_DIR>/docs/assets/drafts-today.png \
     <WORKSPACE_DIR>/content/posts/202X-XX-TODAY-issue-*
   ```
2. 将**前一日（T-1）已发表长文**对应的 4 篇独立 `3:4` 竖版贴图自动填好分段、`#话题` 并挂载昨日原文「内容链接」，存入「草稿箱 -> 贴图」（不弹网页发表码）：
   ```bash
   python3 <SKILL_DIR>/scripts/mp_publish.py stage-tietu \
     --workspace <WORKSPACE_DIR> \
     --draft-only \
     <WORKSPACE_DIR>/content/posts/202X-XX-YESTERDAY-issue-*
   ```

### 第 4 步：国内纯净 IP 错峰发表（优先手机 5G 从草稿箱发，或网页端弹码）
- **默认推荐模式（`publish_mode: "mobile_5g_from_drafts"`，完全不动电脑 VPN/企业网）**：
  向用户汇报复盘摘要、展示草稿箱与双视觉总览图，附上错峰排期清单供用户用手机 **国内 5G 流量** 在《订阅号助手》App 内 1 分钟完成错峰定时：
  - **今日 4 篇长文（免群发通知）**：`立即发表` / `12:30` / `17:30` / `20:45`
  - **昨日 4 篇引流贴图（已挂好原文链接）**：`11:30` / `15:00` / `19:15` / `21:45`
- **备选纯国内网络网页弹码模式**：当电脑本身处于纯正国内宽带环境且用户要求网页扫码时，运行 `mp_publish.py pop-longform` 与 `stage-tietu`。

### 第 5 步：晚高峰内容助推券自动投流
```bash
python3 <SKILL_DIR>/scripts/mp_auto_boost.py --workspace <WORKSPACE_DIR> --count 3 --schedule 17:30
```
