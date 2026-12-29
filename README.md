# 抖音短视频自动化生成与投放管线

一套**换台电脑 clone 下来就能跑**的全链路脚本：文案 → 画面（PIL 文字卡片 / 素材烧字幕）→ 配音（edge-tts）→ 成片（FFmpeg）→ 抖音发布（选 BGM、强制公开、查播放量）。

本仓库同时沉淀了一份**经三臂隔离测试验证的限流方法论**（见文末 + [`docs/限流实验_结论.md`](docs/限流实验_结论.md)）。

---

## 一、环境要求

| 依赖 | 版本 | 说明 |
|---|---|---|
| Python | 3.10+ | 生成脚本；依赖见 `requirements.txt` |
| FFmpeg / ffprobe | 4.0+ | 需在 `PATH` 中（`ffmpeg -version` 能跑即可） |
| Node.js | 18+（建议 22） | 发布脚本；依赖见 `package.json` |
| 中文字体 | 任意 .ttf/.ttc | Windows 自带黑体；其他系统见下方「字体」 |
| Chrome / Edge | 任意近期版本 | 发布脚本自动探测；也可用 `CHROME_PATH` 指定 |

---

## 二、快速开始

```bash
# 1) 克隆并安装依赖
git clone https://github.com/zhkazhk/douyin-video-pipeline.git
cd douyin-video-pipeline
pip install -r requirements.txt
npm install

# 2) 环境自检（换机器后建议先跑这个）
python scripts/check_env.py

# 3) 生成一条「复印机的3个坑」视频 + 对应投放包
python scripts/gen_pitfalls.py
#    → samples/复印机的3个坑.mp4
#    → publish-packs/复印机的3个坑-投放包.json

# 4) 发布到抖音（首次会弹出 Chrome，请扫码登录创作者后台）
node publisher/douyin-upload4.js 复印机的3个坑.mp4

# 5) 查播放量（多关键词用 | 表示 AND）
node publisher/check-views.js "复印机的3个坑" json
```

> 第 4 步首次运行会打开一个真实 Chrome 窗口并停在登录页；扫码登录一次后登录态保存在
> `publisher/.browser-profile/`，之后不用再登。该目录已被 `.gitignore` 排除，不会上传。

### 字体（非 Windows 必看）

脚本按以下顺序找中文字体，都不需要改代码：

1. 环境变量 `FONT_PATH`（或 `PIPELINE_FONT`）
2. `assets/fonts/` 下的任意 `.ttf/.ttc/.otf`
3. 系统常见路径（Windows `simhei/msyh`，macOS `PingFang`，Linux `Noto Sans CJK`）

Linux 上可一键安装：`sudo apt-get install -y fonts-noto-cjk`；
或者把自己的字体扔进 `assets/fonts/` 即可。

### 浏览器（Chrome）

发布脚本用 [`publisher/_browser.js`](publisher/_browser.js) 自动探测本机 Chrome / Edge：
Windows 读 `PROGRAMFILES` / `LOCALAPPDATA`，macOS 读 `/Applications`，Linux 读 `/usr/bin/google-chrome` 等。
探测不到时用环境变量兜底：

```bash
# Windows (cmd)
set CHROME_PATH=D:\Program Files\Google\Chrome\Application\chrome.exe
# macOS / Linux
export CHROME_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
```

---

## 三、目录结构

```
douyin-video-pipeline/
├── README.md
├── requirements.txt               # Python 依赖（edge-tts、Pillow）
├── package.json                   # Node 依赖（playwright-core）
├── .gitignore
├── docs/
│   ├── 限流实验_结论.md           # 三臂隔离测试完整记录与定论
│   └── 示例投放包.json            # 投放包 JSON 结构示例
├── videokit/                      # Python 工具包（FFmpeg 封装 + 集中配置）
│   ├── config.py                  # 路径 / 字体 / 编码规格 / 外部二进制
│   ├── ffmpeg.py                  # 滤镜构造器 + FFmpegClient
│   ├── __main__.py                # python -m videokit config|filters|probe
│   └── __init__.py
├── scripts/                       # 视频生成器（Python）
│   ├── _common.py                 # 路径与字体解析（跨平台）
│   ├── _bootstrap.py              # 让脚本能 import videokit
│   ├── check_env.py               # 环境自检（新机器先跑这个）
│   ├── gen_pitfalls.py            # PIL 文字卡片版「X的3个坑」★零素材依赖
│   ├── gen_pitfalls_10s.py        # 10秒实拍素材版（需自备底片）
│   ├── gen_isolation_test.py      # 三臂隔离测试生成器（需自备素材）
│   ├── gen_cover_text.py          # 封面黄字叠加（需自备封面）
│   ├── assemble_video.py          # 多段素材 xfade 拼接（需自备素材）
│   └── gen_material.py            # B-roll/封面/快闪（需自备产品图）
├── publisher/                     # 发布与运维（Node.js + Python）
│   ├── _browser.js                # 浏览器路径跨平台解析
│   ├── _bootstrap.py
│   ├── douyin-upload4.js          # 上传 + 选BGM + 强制公开 + 发布
│   ├── douyin-repost.js           # 重发（烧录新封面等）
│   ├── check-views.js             # 查单条播放量（支持多关键词 AND）
│   ├── list-videos.js             # 列出主页全部视频 + 播放量
│   ├── douyin-make-public.js      # 设公开
│   ├── douyin-make-private.js     # 设私密
│   ├── douyin-delete.js           # 删除视频
│   ├── bgm-select.js              # 抖音内选曲逻辑
│   ├── visibility.js              # 强制公开性校验
│   ├── compliance-pack.js         # 合规投放包生成
│   ├── make-voiceover.py          # 云希配音分段合成（edge-tts）
│   └── dub-video.py               # 配音 + 混音（依赖 videokit）
├── skill/                         # 可独立安装的 WorkBuddy 技能模板
│   └── douyin-card-video-generator/
└── assets/
    └── 复印机的3个坑_封面.png      # 示例黄字封面

运行时自动创建（均在 .gitignore 中）：
  samples/          成片输出，发布脚本从这里取视频
  publish-packs/    投放包 JSON，发布脚本从这里取文案
  work/             中间产物（分段 mp3 / 卡片 png / 临时 mp4）
  assets/voice/     配音临时文件
```

---

## 四、环境变量

| 变量 | 作用 | 默认值 |
|---|---|---|
| `PROJ_ROOT` | 覆盖仓库根目录 | 本仓库所在目录（自动推导） |
| `FONT_PATH` / `PIPELINE_FONT` | 指定中文字体文件 | 自动探测（见上） |
| `CHROME_PATH` | 指定 Chrome/Edge 可执行文件 | 自动探测 |
| `SRC_VIDEO` | `gen_pitfalls_10s.py` 的实拍底片 | `assets/material/底片.mp4` |
| `HTTPS_PROXY` / `HTTP_PROXY` | edge-tts 需要走代理时设置 | 不设，走系统网络 |
| `VIDEOKIT_FFMPEG` / `VIDEOKIT_FFPROBE` | 覆盖 ffmpeg 路径 | `PATH` 中的 ffmpeg |
| `VIDEOKIT_TTS_PYTHON` | 生成配音用的 Python 解释器 | 当前解释器 |

> 环境自检请用 `python scripts/check_env.py`。
> （`python -m videokit config` 也能打印解析后的路径，但它检查的是 videokit 默认的
> `assets/fonts/msyh.ttc` 与 BGM 文件；本仓库字体由 `scripts/_common.py` 自动探测，
> 因此那里出现「字体缺失 / BGM 缺失」提示属正常现象，不影响运行。）

---

## 五、脚本速查

### 生成（`scripts/`）

| 命令 | 产物 | 素材依赖 |
|---|---|---|
| `python scripts/gen_pitfalls.py` | `samples/复印机的3个坑.mp4` + 投放包 | **无**（PIL 自产画面） |
| `python scripts/gen_pitfalls_10s.py` | 10 秒实拍版成片 + 投放包 | 需 `assets/material/底片.mp4` 或 `SRC_VIDEO` |
| `python scripts/gen_isolation_test.py` | 三臂测试素材 + 投放包 | 需 `assets/material/佳能iRC3322L/` 下素材 |
| `python scripts/gen_cover_text.py` | 封面黄字叠加图 | 需 `assets/material/佳能iRC3322L/covers/` |
| `python scripts/assemble_video.py` | 多段 xfade 合成成片 | 需 AI 开场视频 + 三张产品图 |
| `python scripts/gen_material.py` | B-roll / 封面 / 快闪 | 需三张产品图 |

> 只有 `gen_pitfalls.py` 是**零素材依赖**的，适合用来验证环境。
> 其余脚本缺少素材时会直接给出缺失路径提示并以非零退出。

### 配音（`publisher/`）

```bash
# 给成片换配音 / 混音（默认不烧 BGM，BGM 在抖音发布时选）
python publisher/dub-video.py samples/复印机的3个坑.mp4 "第一句|第二句|第三句" samples/out_配音版.mp4
# 加 --bgm 可把 assets/the-truth-that-you-leave.mp3 以 0.10 音量烧进文件
```

### 发布与运维（`publisher/`）

```bash
node publisher/douyin-upload4.js <视频文件名>     # 上传→选BGM→强制公开→发布
node publisher/douyin-repost.js <视频文件名>      # 删旧+重发
node publisher/check-views.js "关键词" json        # 查单条播放量
node publisher/list-videos.js json                # 列主页全部视频与播放量
node publisher/douyin-make-public.js <关键词>     # 批量设公开
node publisher/douyin-make-private.js <关键词>    # 批量设私密
node publisher/douyin-delete.js <关键词>          # 按关键词删除
```

---

## 六、常见问题

**Q: edge-tts 报 `WSServerHandshakeError: 403`**
A: 解释器里的 `edge-tts` 版本太旧（微软更新了鉴权 token 算法）。执行
`pip install -U edge-tts` 升级到 7.4+ 即可。`requirements.txt` 已限制 `>=7.4.3`。

**Q: `Cannot find module 'playwright-core'`**
A: 在仓库根执行 `npm install`。

**Q: 字体找不到 / 画面中文变成方块**
A: 把任意中文字体放进 `assets/fonts/`，或设 `FONT_PATH`。

**Q: Chrome 启动失败 / 找不到浏览器**
A: 设 `CHROME_PATH`，或 `npx playwright install chromium` 装 playwright 自带浏览器。

**Q: `NODE_OPTIONS` 相关报错（Node 22.12 的 `--use-system-ca`）**
A: 执行前清空 `NODE_OPTIONS=`。

**Q: 发布脚本停在这里不动**
A: 首次运行需要扫码登录抖音创作者后台；登录后窗口会继续自动操作。

---

## 七、⚠️ 内容红线（经三臂隔离测试验证）

同一账号、同一机制，**只改一个文本变量**，发布后 6.5 小时连续观测，得出一条高置信度结论：

> **具体型号（如「佳能 iRC3322L」）+ 地域 + 年限人设句（如「我在上海徐汇修复印机20多年」），
> 任一出现在标题 / 封面 / 正文，都会触发抖音推流压制（≈ 0 播放）。两者各自独立都能触发。**

| 视频 | 含型号 | 含地域句 | 播放走势 |
|---|---|---|---|
| arm1 基线（全无敏感文案） | ❌ | ❌ | 0→1→2→**3**（单调上升） |
| arm2 仅型号 | ✅ | ❌ | 稳定 **0** |
| arm3 仅地域句 | ❌ | ✅ | 稳定 **0** |
| 旧实验（同屏） | ✅ | ✅ | 稳定 **0** |

**已固化为硬规则**：

1. 标题 / 封面 / 正文**永不出现具体型号** —— 改用「这台机器」「复印机」等模糊指代。
2. **地域 + 年限人设句**不用具体地名 / 年数 —— 改成「干了大半辈子复印机维修」这类。
3. 「频率风控」假设已排除：三臂 1 分钟内连发，干净版仍持续起量。

完整记录见 [`docs/限流实验_结论.md`](docs/限流实验_结论.md)。

---

## 八、爆款机制（经验沉淀）

- **黄字封面**：深灰底 + 顶部小黄字标签 + 居中大黄字（粗黑描边）+ 白字副标题 + 底部品牌
- **钩子标题**：「XXX的3个坑 / 3个秘密 / 3个真相」，`XXX` 必须模糊化
- **配音**：edge-tts 云希 `zh-CN-YunxiNeural`，语速 rate +5%
- **BGM**：走抖音 App 内置音乐库选曲，不烧进视频文件
- **封面烧录**：Web 端不支持传自定义封面，改为把封面图拼到视频首帧 0.5 秒，抖音自动取首帧

---

## 九、合规与安全

- 曲库中歌曲受版权保护，**只用于抖音内选曲，不下载 / 不转存 MP3**
- 项目密钥（`*.env`、浏览器 profile 等）已在 `.gitignore` 排除，**绝不上传**
- 自动化发布请控制频率，遵守平台社区公约与相关法律法规；因违规操作导致的账号风险由使用者自行承担
