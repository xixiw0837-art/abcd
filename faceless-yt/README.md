# 无脸 YouTube 频道 · 火柴人视频生产线

按截图里的流程实现：**脚本 → 真人旁白 → 时间戳 → 每 2–3 秒一张手绘火柴人图 → 合成视频**。
图像不需要 Higgsfield，也不用付费生成：`make_video.py` 直接画出 MS Paint 风格的火柴人画面，并用 ffmpeg 合成。

## 已经做好的
- **频道**：头像 `channel/avatar.png`、横幅 `channel/banner.png`、频道名和简介（见 `UPLOAD.md`）
- **3 期草稿**：`script.txt`（第1期）、`ep02/script.txt`（复利）、`ep03/script.txt`（50/30/20 预算），每期都有 `out/video.mp4`、`thumbnail.png`、`timeline.srt`、`chapters.txt`
- **上传文案**：`UPLOAD.md` 里有每期的标题、简介、标签、置顶评论和上传设置

脚本开头的 `# thumb: 第一行|第二行` 控制封面文字，`# chapter: 行号 标题` 用来生成 YouTube 章节。

### 第 1 期文件
| 文件 | 内容 |
|---|---|
| `script.txt` | 第 1 期脚本《为什么你总是存不下钱？5 个隐形花钱陷阱》，24 句，约 2 分钟 |
| `out/video.mp4` | 草稿视频（1080p，50 个画面，无声，按估算语速对齐） |
| `out/thumbnail.png` | 1280×720 封面 |
| `out/timeline.srt` | 字幕/时间轴，可直接上传到 YouTube 作为字幕 |

## 你需要自己做的 3 步
1. **录旁白**：手机照着 `script.txt` 逐句读，每句之间停半秒，存成 `narration.mp3`。
2. **拿时间戳**：上传到 TurboScribe（或剪映的“识别字幕”），导出 `narration.srt`。
3. **生成成片**：
   ```bash
   # 直接用录音：按句间停顿自动对齐（每句之间停半秒）
   python3 make_video.py script.txt --audio narration.m4a
   # 或者用 TurboScribe 导出的字幕
   python3 make_video.py narration.srt --audio narration.mp3
   ```
   `out/video.mp4` 就是成片，画面会自动对齐你的真实语速。然后上传到 YouTube。

常用参数：`--max-shot 2.5` 调整每张图最长停留时间；`--no-captions` 关闭画面内字幕。

## 做下一期
新建一个 `script2.txt`，一行一句。画面根据关键词自动选择（`scene_for()` 里的规则：咖啡、订阅、购物车、存钱罐、灯泡、日历等）。
换主题时，可以在 `scene_for()` 加关键词规则，在 `draw_scene()` 加对应的画面。

## 关于“赚钱”，实话实说
- YouTube 开通收益（YPP）需要 **1000 订阅 + 12 个月内 4000 小时观看**（或 90 天 1000 万 Shorts 播放）。新频道一般要持续发几十期，才可能达到这个门槛。
- YouTube 2025 年起明确打击 **“批量生产、重复模板”的低质内容**，这类内容不能开收益。所以每期要有真正有用的信息和你自己的声音，不要只换几个字就批量发布。
- 中文理财类内容在 YouTube 上的单价（RPM）一般高于娱乐类，所以第 1 期选了这个方向。可以先固定一个系列，比如“省钱/理财小常识”，每周更新 2–3 期。
- 从中国大陆访问 YouTube 和收取 AdSense 收入，需要自行确认合规路径和收款方式。
