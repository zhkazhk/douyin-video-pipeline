# 抖音短视频自动化生成与投放管线

一套用于**批量生产抖音口播短视频并自动发布**的脚本集合：从文案 → 配音 → 画面（PIL 文字卡片 / 真拍素材烧字幕）→ 成片 → 抖音发布（选 BGM、强制公开、查播放量）全链路。

本仓库同时沉淀了一份**经三臂隔离测试验证的限流方法论**（见下文），这是整个项目里最有价值、最值得反复参考的部分。

---

## ⚠️ 核心结论：抖音文案红线（已验证）

通过一次 **三臂隔离测试**（同账号、同机制，只改一个文本变量，发布后 6.5h 连续观测），得出高置信度结论：

> **具体型号（如「佳能 iRC3322L」）+ 地域+年限人设句（如「我在上海徐汇修复印机20多年」），任一出现在标题/封面/正文，都会触发抖音推流压制，视频基本拿不到推荐流量（≈0 播放）。两者各自独立都能触发，不须同屏。**

测试数据：

| 视频 | 含型号 | 含地域句 | 播放走势 |
|---|---|---|---|
| arm1 基线（全无敏感文案） | ❌ | ❌ | 0→1→2→**3**（单调上升，有自然推流） |
| arm2 仅型号 | ✅ | ❌ | 稳定 **0** |
| arm3 仅地域句 | ❌ | ✅ | 稳定 **0** |
| 旧实验（型号+地域句同屏） | ✅ | ✅ | 稳定 **0** |

### 已固化为硬规则（所有视频必须遵守）

1. **标题 / 封面 / 正文永不出现具体型号** —— 推荐类用「这台机器」「某品牌机型」「复印机」等模糊指代。
   - ❌ 佳能 iRC3322L 的3个坑
   - ✅ 复印机的3个坑
2. **地域+年限人设句禁用具体地名/年数** —— 确需体现经验时弱化为「干了大半辈子复印机维修」之类。
   - ❌ 我在上海徐汇修复印机20多年
   - ✅ 干了大半辈子复印机维修，今天说点实在的
3. **频率风控假设已排除**：三臂是 1 分钟内连发的，干净版 arm1 仍持续起量，说明"连发"不是限流原因；敏感文案才是"最后一刀"。

> 完整实验记录见 [`docs/限流实验_结论.md`](docs/限流实验_结论.md)。

---

## 仓库结构

```
douyin-video-pipeline/
├── README.md                      # 本文件
├── .gitignore                     # 排除大媒体/密钥/浏览器profile
├── docs/
│   ├── 限流实验_结论.md           # 三臂隔离测试完整记录与定论
│   └── 示例投放包.json            # 抖音发布用的标题/正文/标签结构示例
├── scripts/                       # 视频生成器（Python）
│   ├── gen_pitfalls.py            # PIL 文字卡片版「X的3个坑」（19~47s，自产画面）
│   ├── gen_pitfalls_10s.py        # 10秒真拍素材版（复印机实拍+时序字幕）
│   ├── gen_isolation_test.py      # 三臂隔离测试生成器（限流实验用）
│   ├── gen_cover_text.py          # 黄字封面生成（爆款样式）
│   ├── assemble_video.py          # 多段素材 xfade 拼接成片
│   └── gen_material.py            # B-roll/封面/快闪素材生成
├── publisher/                     # 抖音发布与运维（Node.js + Python）
│   ├── douyin-upload4.js          # 上传+选BGM+强制公开+发布
│   ├── douyin-repost.js           # 重发（烧录新封面等）
│   ├── check-views.js             # 查单条播放量（支持多关键词AND）
│   ├── list-videos.js             # 列出主页全部视频+播放量（需 hover）
│   ├── douyin-make-public.js      # 设公开（支持关键词定位）
│   ├── douyin-make-private.js     # 设私密
│   ├── douyin-delete.js           # 删除视频
│   ├── bgm-select.js              # 抖音内选曲逻辑
│   ├── visibility.js              # 强制公开性校验
│   ├── compliance-pack.js         # 合规投放包生成
│   ├── make-voiceover.py          # 云希配音分段合成（edge-tts）
│   └── dub-video.py               # 配音混音
├── skill/                         # WorkBuddy 技能（可独立安装复用）
│   └── douyin-card-video-generator/
│       ├── SKILL.md
│       └── scripts/               # gen_pitfalls_template.py 等模板
└── assets/
    └── 复印机的3个坑_封面.png      # 示例黄字封面
```

---

## 运行环境

- **Python**：3.13+（生成脚本）；配音依赖 `edge-tts`，封面/卡片依赖 `Pillow`（系统 Python 3.14 通常已自带，managed 3.13 装包可能被网络掐断，可用系统 Python 兜底）
- **Node.js**：22.12+（发布脚本用 `playwright-core` 驱动已登录的浏览器 profile）
- **字体**：`simhei.ttf`（黑体），放脚本同目录或改 `FONT` 路径
- **FFmpeg**：需 `ffmpeg` / `ffprobe` 在 PATH
- **抖音登录态**：发布脚本复用本地浏览器 profile（`.browser-profile`），不含明文密码

> ⚠️ 脚本内路径目前是作者本机绝对路径（如 `C:\Users\CCL\WorkBuddy\...`），克隆后请按需改成你的目录，或设置 `PROJ_ROOT` 环境变量（若脚本已支持）。

---

## 快速开始

### 1. 生成一条「N个坑」视频

```bash
# PIL 文字卡片版（完全自产画面，零型号露出风险）
python scripts/gen_pitfalls.py

# 10秒真拍素材版（需自备复印机实拍底片）
python scripts/gen_pitfalls_10s.py
```

产物：`video-publish-agent/samples/复印机的3个坑.mp4` + 同名 `-投放包.json`。

### 2. 发布到抖音

```bash
cd video-publish-agent
NODE_OPTIONS= NODE_PATH=/path/to/node_modules \
node scripts/douyin-upload4.js 复印机的3个坑.mp4
```

发布脚本会自动：上传 → 处理 → 抖音内选 BGM → 强制公开 → 发布。

### 3. 查播放量

```bash
# 单条（多关键词用 | 分隔表示 AND）
node scripts/check-views.js "复印机的3个坑|干了大半辈子" json

# 列主页全部视频
node scripts/list-videos.js json
```

> 注意：`NODE_OPTIONS=` 必须清空，否则 Node 22.12 因 `--use-system-ca` 拒跑。`list-videos.js` 必须 hover 卡片才能抓到播放量（抖音管理页默认不显示）。

---

## 爆款机制（经验沉淀）

- **黄字封面**：深灰底 + 顶部小黄字标签 + 居中大黄字（粗黑描边）+ 白字副标题 + 底部品牌
- **钩子标题**：「XXX的3个坑 / 3个秘密 / 3个真相」与置顶爆款同构，点击率高；`XXX` 必须模糊化
- **配音**：edge-tts 云希 `zh-CN-YunxiNeural`，语速 rate+5%（剪映"小帅"音色替代）
- **BGM**：走抖音 App 内置音乐库选曲（10 首经典老歌池），不烧进视频文件
- **封面烧录**：抖音 Web 端不支持上传自定义封面，改为把封面图拼到视频首帧 0.5s，抖音自动取首帧

---

## 合规与安全

- 曲库 10 首老歌受版权保护，**只用于抖音内选曲，不下载/转存 MP3**
- 项目密钥（`agnes.env`、浏览器 profile 等）已在 `.gitignore` 排除，**绝不上传**
- 本仓库为方法论沉淀与脚本归档，运行依赖作者本机目录结构，迁移时需调整路径
