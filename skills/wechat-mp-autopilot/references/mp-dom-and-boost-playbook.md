# 微信公众号后台（WeChat MP）DOM 自动化与内容助推实战手册

## 一、核心后台入口（需携带实时 `token`）

- **后台首页（检查登录态、提取 `token`、查看定时与近期发表）**：
  `https://mp.weixin.qq.com/`（已登录会自动 302 跳转至 `/cgi-bin/home?t=home/index&lang=zh_CN&token=<TOKEN>`）
- **图片素材库（批量上传 `cover_v3.jpg` 与正文插图并反查 `mmbiz.qpic.cn` CDN URL）**：
  `https://mp.weixin.qq.com/cgi-bin/filepage?type=2&begin=0&count=30&token=<TOKEN>&lang=zh_CN`
- **新建原创长文编辑器（`createType=0`）**：
  `https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=77&createType=0&token=<TOKEN>&lang=zh_CN`
- **长文草稿箱列表**：
  `https://mp.weixin.qq.com/cgi-bin/appmsg?begin=0&count=10&type=77&action=list_card&token=<TOKEN>&lang=zh_CN`
- **新建贴图/小绿书编辑器（`createType=8`）**：
  `https://mp.weixin.qq.com/cgi-bin/appmsg?t=media/appmsg_edit_v2&action=edit&isNew=1&type=77&createType=8&token=<TOKEN>&lang=zh_CN`
- **贴图草稿箱列表（`item_show_type=8`）**：
  `https://mp.weixin.qq.com/cgi-bin/appmsg?begin=0&count=15&isFromOldMsg=&type=77&action=list&item_show_type=8&token=<TOKEN>&lang=zh_CN`
- **已发表记录（核验长文已入库后再给贴图挂内容链接）**：
  `https://mp.weixin.qq.com/cgi-bin/appmsgpublish?sub=list&begin=0&count=20&token=<TOKEN>&lang=zh_CN`
- **新版内容分析（`daily_v2`）**：
  `https://mp.weixin.qq.com/misc/appmsganalysis?action=report&type=daily_v2&token=<TOKEN>&lang=zh_CN`
- **流量主广告分成概览（注意等待 4.5s 让异步收益数据渲染完成）**：
  `https://mp.weixin.qq.com/promotion/publisher/publisher_index?&token=<TOKEN>&lang=zh_CN`
- **内容助推控制台**：
  `https://mp.weixin.qq.com/cgi-bin/mptrafficboost?action=dashboard&token=<TOKEN>&lang=zh_CN`

## 二、`bsk` 操控微信后台的五大防坑铁律

1. **优先用 `bsk tab create`（间隔 `>= 0.75s`），少用 `bsk navigate`**：
   微信后台会动态注入 `flow-ai-assistant` 悬浮组件，频繁改变 `observation_id`。每个页面单独开新标签并在用完后 `bsk tab close`，稳定性最高；任务结束必须 `bsk close --session <sid>`。
2. **严禁单次 `bsk evaluate` 内写超长 `async` 死循环**：
   `bsk evaluate` 默认 30s 超时，若页面弹窗状态稍慢会导致 RPC timeout。拆成短小的同步 `evaluate` 步骤，在 Python 循环里每 `0.35s` 轮询检查状态（如等待 `.weui-desktop-switch` 移除 `weui-desktop-switch_loading` 类名后再点击）。
3. **长文编辑器覆盖旧草稿时必须先清空 `innerHTML`**：
   在 `.ProseMirror` 内仅靠 `execCommand('selectAll') + delete` 经常删不掉旧 `<img>` 节点导致配图重复至 6 张。若原位修改，必须先执行 `bodyPm.innerHTML = '<p><br></p>'` 再粘贴，并在保存后校验真实图片 URL 数量 `=== 3`（或直接删旧草稿重建新草稿）。
4. **贴图编辑器必须用 `insertHTML('<br><br>')` 保留分段**：
   贴图编辑器的 `pms[1]` 用 `execCommand('insertText', textWithNewlines)` 会吞掉所有 `\n` 导致整篇挤成一团！必须把各段转义后用 `<br><br>` 拼接，调用 `document.execCommand('insertHTML', false, bodyHtml)`，再逐个 `insertText('#话题')` + 空格触发蓝色 `a.wx_topic_link`。
5. **贴图挂载「内容链接」的标准组合拳**：
   - 先用 `bsk snapshot` + `bsk click` 原生点击 `@eXX button "支持添加内容链接"` -> `@eXX button "内容链接"` 唤出「编辑超链接」模态框；
   - 在模态框内匹配包含目标长文标题关键词的 `<label>` 点击选中单选框，点击「完成」，点击「保存为草稿」，并强校验 `#js_btm-card-link_wording` 文本以 `内容链接：` 开头！
   - 若某标签页已打开「发表」弹窗需补挂链接，必须用 `bsk click` 点击 `@eXX button "取消"` 关闭遮罩层后才能点到底部链接开关。

## 三、官方「内容助推券（300曝光/张）」高性价比投流法则

1. **只推原创长文，不推贴图**：长文拥有文中+底部流量主广告位且贡献 90% 以上涨粉。
2. **只推「150～600 阅读」当日/次日潜力稿，不推万级老爆款**：
   - 已破万的大爆款已有近十万自然曝光，投 300 曝光毫无边际撬动；
   - 实测在晚高峰（`17:30–18:00`）给自然跑进 `150～600 阅读` 的高点击长文投 1 张 `300 曝光` 券，点击率可达 `17%～19.3%`，并能撬动 `1 : 3` 的额外公域自然推荐跃迁。
3. **DOM 勾选注意**：助推弹窗里点击外层 `<label>` 有时不触发状态更新，必须直接点击 `dlg.querySelector('input.weui-desktop-form__checkbox').click()` 并校验出现 `已选择 300` 后再点 `发起助推`。
