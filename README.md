<div align="center">

<img src=".github/assets/hero-zh.svg" alt="Foxo — 零注入、反作弊安全的实时游戏 UI 原地覆盖翻译工具" width="100%">

<br/>

**简体中文** &nbsp;·&nbsp; [English](README_EN.md) &nbsp;&nbsp;|&nbsp;&nbsp; [界面预览](#界面预览) &nbsp;·&nbsp; [核心能力](#核心能力) &nbsp;·&nbsp; [工作原理](#工作原理与安全边界) &nbsp;·&nbsp; [快速开始](#快速开始) &nbsp;·&nbsp; [全局热键](#全局热键) &nbsp;·&nbsp; [AI 与词库包](#ai-翻译源与游戏词库包) &nbsp;·&nbsp; [开发与打包](#项目结构与开发打包)

<br/>

<img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-DC7B45?style=flat-square&labelColor=292524" alt="Windows 10 / 11">
<img src="https://img.shields.io/badge/Python-3.9%2B-57534E?style=flat-square&labelColor=292524" alt="Python 3.9+">
<img src="https://img.shields.io/badge/UI-PySide6%20%C2%B7%20Warm%20Porcelain-DC7B45?style=flat-square&labelColor=292524" alt="PySide6 Warm Porcelain UI">
<img src="https://img.shields.io/badge/OCR-PaddleOCR%20%2F%20DirectML-57534E?style=flat-square&labelColor=292524" alt="PaddleOCR and DirectML">
<img src="https://img.shields.io/badge/Release-v0.7.2-B55E31?style=flat-square&labelColor=292524" alt="Release v0.7.2">
<a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0--or--later-059669?style=flat-square&labelColor=292524" alt="GNU AGPL-3.0-or-later"></a>

</div>

**正式版 v0.7.2** 改进窗口截图和遮挡判断，减少菜单计数变化时的译文闪烁。[更新日志](CHANGELOG.md) · [第三方声明](NOTICE)

**同版本修复**：菜单切换后核对实际显示的译文，返回上一页时优先恢复匹配的预测，未命中再识别。已安装 v0.7.2 请退出后手动替换 [Foxo.exe](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/Foxo.exe)，保留原有词库和设置。

「菜单预测」和「翻译结果缓存」默认开启。全屏与窗口模式在内存保留最近 16 页，SQLite 在本机最多保留 512 页。跨重启仅在整页指纹匹配时直接复用译文，变化区域重新识别。记录包括图像指纹、位置、识别文字和译文，可能含聊天内容，不保存截图。关闭翻译结果缓存后只使用会话内预测，已有磁盘记录可用「清除缓存」删除。按 F8 强制复核。选区模式和多帧确认不使用预测。

**Windows x64** · [完整便携包 ZIP](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/Foxo-OCR-JP-win-x64-v0.7.2.zip) · [单独更新 Foxo.exe](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/Foxo.exe) · [SHA-256](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/SHA256SUMS.txt) · [最新正式版](https://github.com/ExpGiftia/Foxo/releases/latest)

首次使用请解压到新的可写目录，运行 `Foxo.exe`。完整包内含日中词库和两款日文 OCR 模型。已有正式版可退出后只替换程序，保留原有配置、词库和模型。

**中日对照词库** 将日文原文与简体中文译文逐条配对。命中时直接显示本地译文，个人词条优先。启用在线翻译后，未命中的文字会发送给所选翻译服务。更换 API 的协议、主机或端口后请重新填写 Key。

> **零注入、反作弊安全的 Windows PC 游戏实时原地覆盖翻译工具**
>
> 基于 [时译 (shiyi-overlay-trans)](https://github.com/Tangruwo/shiyi-overlay-trans) 深度重构与演进，专注日服与外服游戏 UI 场景：固定界面稳如原生，点击详情局部刷新，词库直替毫秒出字。

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## 界面预览

<div align="center">
  <img src=".github/assets/ui-showcase.png" alt="Foxo 主控窗口与设置面板预览" width="100%">
  <p><sub><b>Warm Porcelain &amp; Soft Fox Ginger</b> 视觉语言：暖瓷白多层表面与淡柔狐毛橙强调，全 <code>QPainter</code> 自绘 60fps 动效，全局免版权 <code>Noto Sans SC</code> 字体，支持「简约 / 专业」设置模式实时切换。</sub></p>
</div>

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## 核心能力

<div align="center">
  <img src=".github/assets/features-zh.svg" alt="Foxo 核心能力概览" width="100%">
</div>

### 《蓝色星原：旅谣》开箱即用调优默认参数

软件已按 3D 动态背景与高密度描边日文 UI 预设好最优默认配置，无需再在多档场景预设之间反复切换（专业模式下仍支持按需微调）：

| 模块 | 默认参数 | 说明 |
| :--- | :--- | :--- |
| **OCR 识别分辨率** | 全屏 `1280 px` / 字幕 `896 px` | 保留小字描边细节；RapidOCR `unclip_ratio=1.5/1.4` 配合边框收紧，贴合原字尺寸 |
| **菜单 OCR** | PP-OCRv6 medium 日文专项 | 自动刷新在本地识别，可手动开启在线复核。 |
| **轮询与帧差节奏** | 全屏 `150 ms` / 字幕 `100 ms` / 稳定 `500 ms` | `1 帧` 快速触发，切页实时响应，3D 动画背景不反复跳动 |
| **AI 高并发极速** | `16` 最大在途并发 · 短词 `2` 条/片 | 长句独立 1 条快车道优先，同前缀共享服务端 Prompt Cache |
| **专属词库包** | 默认启用 `azur_promilia`（`86%` 模糊阈值） | 354 条专有名词 + 247 条技能/灵子/装备描述优先 0ms 直替 |

### AI 流式翻译与 OCR 噪点过滤

- **AI 高并发极速模式（`ai_turbo_concurrency`，默认开启）**：`plan_ai_chunks` 将长句（`>= 45` 字）优先拆入 1 条/批独立快车道，短词按细粒度小分片（`ai_turbo_chunk_size` 默认 `2`，可调 `1~6`）通过有界滑动窗口（`ai_max_concurrency` 默认 `16`，可调 `2~32`；底层 `32` 线程与 `32/48` HTTP 连接池）并发请求并共享同一排序 **Prompt Cache** 前缀，配合 `warmup_ai_connection` 提前建立 TLS/Keep-Alive 连接与 `429` 限流抖动重试，大幅压缩整屏等待时间。
- **流式翻译**：AI 逐条返回译文，覆盖层随结果刷新。在 **设置 → 翻译源 → 测试日译中效果** 打开测速面板。每次测试向所选服务发送面板内的日文示例，显示译文和总耗时。流式 AI 还显示首字延迟和输出速度，MyMemory 显示响应耗时。
- **HUD 噪点过滤**：翻译前过滤杂符和长串数字 ID。
- **SQLite WAL 持久缓存**：翻译结果保存在 `data/translate_cache.db`（WAL 模式），重复菜单零延迟零费用；在 **设置 -> 性能** 中可查看实际磁盘占用并安全执行 `VACUUM` 清理。

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## 工作原理与安全边界

<div align="center">
  <img src=".github/assets/pipeline-zh.svg" alt="Foxo 四阶段实时翻译管线" width="100%">
</div>

| 底层机制 | 实现模块 | 工程保障 |
| :--- | :--- | :--- |
| **`WS_EX_TRANSPARENT \| WS_EX_NOACTIVATE`** | `foxo/capture.py` / `foxo/ui/overlay.py` | 透明覆盖层对鼠标点击完全穿透且永不抢占游戏焦点；绝不注入 DLL、不读写内存、不挂钩渲染管线，对 ACE / NGS 等内核级反作弊零侵入。 |
| **`WDA_EXCLUDEFROMCAPTURE`** | `foxo/capture.py` / `foxo/dxgi_capture.py` | Windows 10 (2004+) / 11 原生截屏隔离：玩家屏幕可见清晰中文译文，DXGI / mss 每次采到的仍是纯净原版游戏画面，彻底避免自捕获循环闪烁。 |
| **物理像素坐标系 + 后台全异步** | `foxo/worker.py` / `foxo/ui/overlay.py` | 截图、脏矩形合并、本地 PaddleOCR 识别 与网络请求全部留在后台线程；125% / 150% / 200% 高 DPI 多屏环境统一按屏幕 DPR 双向换算，杜绝覆盖偏移。 |

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## 快速开始

### 运行环境

- **操作系统**：Windows 10 (2004+) / Windows 11
- **Python**：3.9 及以上版本（源码运行）
- 在 **设置 → 性能** 选择或下载日文识别模型。安装标准依赖即可使用 CPU 识别，也可选用 DirectML 显卡加速。

### 方式一：从源码运行

```bash
# 1. 创建并激活虚拟环境
python -m venv .venv
.venv\Scripts\activate

# 2. 安装基础依赖
pip install -r requirements.txt

# （可选）启用 DirectML GPU 显卡加速 RapidOCR（支持 NVIDIA / AMD / Intel）
pip install "onnxruntime-directml>=1.19.0"
# 或以可编辑模式安装 gpu 扩展组：pip install -e ".[gpu]"

# 3. 启动 Foxo（或直接双击根目录 run_foxo.bat）
python -m foxo
```

### 方式二：单文件便携版（`Foxo.exe`）

- 通过 `pyinstaller foxo.spec --clean --noconfirm` 构建的 `dist/Foxo.exe` 为单文件绿色程序。
- 便携版使用独立的日中词库资源包。配置和翻译缓存位于客户端目录。

### 日文菜单 OCR

便携 ZIP 内含 **PP-OCRv6 medium 日文专项**（默认）和 **PP-OCRv5 server 日文专项** 两款模型。在 **设置 → 性能** 可切换 **PP-OCRv5 server 日文专项** 做对比，也可选用纯 CPU 的 **PP-OCRv6 small**，或沿用原版 v5 mobile/server。v0.2.0 的模型选择会保留。点击下载后，Foxo 校验 SHA-256 并把模型放入 `models/ocr/`；专项包还会在解压前校验整个 ZIP。[日文专项模型下载](https://github.com/ExpGiftia/Foxo/releases/tag/v0.4.0)

本地 OCR 支持 CPU 和 DirectML。默认翻译源 MyMemory 会收到需要联网翻译的识别文字。在线 OCR 默认关闭。启用后，按 F8 或点击托盘的手动刷新，会把捕获区域的一张截图发给所选的 Google Vision 或自建百度中转，截图可能包含遮挡窗口。复核凭据仅用于当前会话。[百度中转配置](deploy/baidu_ocr/README.md)

运行 `python -m tests.benchmark_jp_menu` 可用内置合成菜单测量本地识别耗时和五行文字的命中数。用 `--model server` 或 `--model mobile` 对比已下载的模型，输出含实际识别后端。加 `--cpu` 可测量 CPU 耗时。配置环境变量后，加 `--cloud` 会向 Google 发送一次相同的合成图，测量含网络往返的耗时。

### 游戏内推荐配置流程

1. 将目标游戏设为 **无边框窗口化（Borderless Windowed）**（独占全屏下系统级悬浮窗无法置顶显示）。
2. 打开右上角设置图标 -> **翻译源**，选择 **AI 智能翻译** 并在 **快捷预设** 中点选常用服务（如 **百炼 Qwen-Flash** 或 **DeepSeek Flash**），填入 API Key；也可切换 **免配置免费体验** 或连接本地 **Ollama**。
3. 回到主控窗口，确认翻译方向（默认 `日语 JA -> 简体中文 ZH`），点选 **全屏翻译**、**应用窗口翻译**（绑定游戏窗口）或 **选取翻译**（可开启 **一句话模式** 合并整框字幕）。
4. 点击 **开始翻译** 或在游戏内直接通过 `F6` / `F7` / `F8` 控制。

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

### 首次安装日中词库

可跳过词库安装并使用已配置的翻译服务，也可导入自建词库。

发行者可在 `config.json` 填写 `glossary_resource_url` 作为完整包的 HTTPS 直链。使用 Mirror 酱时，在 `glossary_mirror` 配置官方分配的 `rid`，并仅填写官方指定的 `os`、`arch` 和 `channel`。正式版默认从 GitHub Releases 下载，Foxo 使用 RID `Foxo`。首次安装请求全量包，CDK 可留空，仅在本次运行使用；镜像未返回下载地址时，可回退到已配置的直链或选用本地 ZIP。下载请求不含截图或识别文字。[Mirror 酱接入文档](https://github.com/MirrorChyan/docs/blob/main/Integration.md)

支持基础术语、描述模板及用户自建词库。词库以紧凑 UTF-8 JSON 保存，安装后可以编辑。下载的压缩包不会额外缓存在磁盘。

### 更新客户端和词库

在主窗口点 **检查更新**，选择“Foxo.exe”或“日中词库”。可以选发行者提供的本地 `releases.json`。在线发行可把同一清单与两个文件放在同一 HTTPS 目录，在 `config.json` 设置 `update_catalog_url`。只从自己信任的发行者取得清单。配置了更新源后，启动时后台检查版本，有更新会改变按钮文字。可在更新窗口关闭此检查。用户确认安装后才下载文件。

Mirror 酱为客户端和词库分别使用 `client_mirror` 和 `glossary_mirror`。只填写官方分配的参数。在 **设置 → 软件更新** 中选择 GitHub Releases 或 Mirror 酱。镜像可免费查版本，下载需填写个人 CDK，仅本次运行使用。GitHub 提供独立 EXE，国内镜像提供 Windows x64 完整便携包。校验后只提取其中的 Foxo.exe，确认后退出、替换并重启，旧 EXE 保存在 `.foxo-client-update/previous.exe`。现有配置、模型和词库继续可用。词库可请求全量或增量，支持增删改；程序验证 SHA-256 与 JSON 结构，并在 `data/.foxo-updates/previous.zip` 保留本次被替换的文件（包括自定义修改）。重启后使用新词库，安装意外中断时下次启动会恢复。

若更新后的客户端无法启动，更新助手会尝试恢复并重新打开原版。若程序文件被占用，请先关闭 Foxo，再按提示使用备份恢复。

本地生成清单：将 `Foxo.exe` 和词库 ZIP 放入同一目录，运行 `python tools/build_update_catalog.py 发行目录 --client-version v0.7.2 --glossary-version VERSION --glossary-file PUBLIC_GLOSSARY.zip`。CDK 只在内存中使用，上传 Token 仅配置在发行仓库。

### 本地词库与备用翻译

可选的本地日中词库使用 UTF-8 JSON 对象，键为日文原文，值为简体中文。将文件保存为 `data/local_glossaries/azur_promilia.json`，启用《蓝色星原》词库包并重启 Foxo。命中的词条直接在本地翻译。带数字占位符的词条按整行匹配，保留画面上的数值。

需要自动翻译游戏更新后的新文字时，在翻译源设置中启用 **词库和缓存未命中时使用备用 API**，填入兼容 Chat Completions 的地址、模型名和 Key，再点保存。备用 API 默认关闭。本机回环地址可留空 Key。启用后，此接口接手未命中的文字，同帧重复文字只发送一次；成功的译文按现有缓存开关保存。请求含模型名、固定翻译指令和未命中的 OCR 文字。截图仅用于本地识别，另行启用的 F8 在线 OCR 复核遵循其原有设置。

## 全局热键

在游戏窗口前台运行时随时可用（无需切出游戏）：

| 热键 | 功能 | 说明 |
| :--- | :--- | :--- |
| <kbd>F6</kbd> | **开关翻译** | 全局启动或停止后台截屏与翻译流水线 |
| <kbd>F7</kbd> | **隐身 / 恢复覆盖层** | 仅隐藏或恢复译文覆盖层，不中断后台状态（跑图战斗时一键隐身） |
| <kbd>F8</kbd> | **立即抢占重扫** | 强制丢弃进行中的旧帧并立刻对当前画面执行一次完整识别与翻译 |

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## AI 翻译源与游戏词库包

### 内置 AI 快捷预设（OpenAI 兼容接口）

Foxo 内置 `11` 项一键预设（支持下拉自动拉取官方 `/models` 列表并保留自定义模型名），固定排序 System Prompt 与术语词典前缀以吃满服务端 **Prompt Cache**，并为支持深度思考的模型自动注入直出参数降低延迟：

| 预设名称 | 默认模型 | 接口 Base URL | 备注 |
| :--- | :--- | :--- | :--- |
| **百炼 Qwen-Flash** | `qwen-flash` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | 默认推荐，低延迟直出 |
| **百炼 Qwen-MT** | `qwen-mt-flash` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | 阿里机器翻译专精模型 |
| **DeepSeek Flash** | `deepseek-flash` | `https://api.deepseek.com/v1` | 性价比高，中文游戏润色自然 |
| **豆包** | `doubao-1-5-lite-32k` | `https://ark.cn-beijing.volces.com/api/v3` | 自动注入关闭思考参数 |
| **本地 Ollama** | `qwen2.5:7b` | `http://localhost:11434/v1` | 本地离线运行，无需 API Key |
| **OpenAI** | `gpt-4o-mini` | `https://api.openai.com/v1` | 标准 OpenAI 官方接口 |
| **OpenRouter** | `openai/gpt-4o-mini` | `https://openrouter.ai/api/v1` | 多模型聚合路由 |
| **OpenCode Zen** | `big-pickle` | `https://opencode.ai/zen/v1` | 兼容接入预设 |
| **Google Gemini** | `gemini-2.5-flash` | `https://generativelanguage.googleapis.com/v1beta/openai` | OpenAI 兼容端点，自动关闭思考 |
| **xAI Grok** | `grok-4-fast` | `https://api.x.ai/v1` | 高速响应预设 |
| **OpenDesign Go** | `deepseek-v4.1-flash-eco` | `https://amr-link.open-design.ai/v1` | 自动注入无推理加速参数 |

> 传统与免费翻译源同样开箱可用：**MyMemory（免 Key 免费）**、**百度翻译**、**有道翻译**、**DeepL** 与 **Google 免费（需代理）**。

### 三级游戏专属词库包引擎（`foxo/game_pack.py`）

针对游戏技能升级、装备属性变化和 OCR 偶发错字，Foxo 设计了独立于大模型之外的三级本地直替引擎：

1. **专有名词精确直替（0 ms）**：先查当前激活词库包再查通用游戏词典（`data/game_dict.json`），支持 UI 装饰符归一化与无歧义片假名去浊音兜底。
2. **数值参数化模板 `{0}`**：自动将日文技能/装备描述中的数字与百分比提取为占位符模板，升级后数值改变也能精准匹配并回填实时数值。
3. **2-gram 倒排模糊直替**：对长文本描述建立 2-gram 倒排索引，容忍 OCR 识别错 1~2 个字符直接命中官方译文。

便携版通过独立资源包安装日服词库。源码目录另含 BWIKI 参考库，供词库编辑器选用。

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

<details>
<summary><b>设计语言与动效系统（Warm Porcelain &amp; Soft Fox Ginger）</b></summary>

<br/>

| 视觉维度 | 规范取值 | 实现位置 |
| :--- | :--- | :--- |
| **表面梯度** | `#FFFFFF` -> `#FDFCFB` -> `#FAF8F5` -> `#F6F3EF` | `foxo/ui/widgets.py` (`THEME`) |
| **描边与分层** | `#EAE6E1`（浅分隔） / `#DDD7D0`（控件边框） / `#F8F6F3`（柔底卡片） | `foxo/ui/widgets.py` |
| **品牌强调色** | 淡柔狐毛橙 `#DC7B45` / `#E8925E` / `#B55E31`，浅狐腹暖杏 `#FDF5EE` | `foxo/ui/widgets.py` & `foxo/logo.py` |
| **字体排印** | 免版权开源字体 `Noto Sans SC`（`SIL OFL 1.1`），Medium 500 / Bold 700，`PreferNoHinting` + 灰度平滑抗锯齿 | `foxo/ui/widgets.py` (`ui_font`) |
| **动效档位** | 三档可调：轻快 (`performance`) / 均衡 (`balanced`) / 丰富 (`comfort`)，覆盖滑行指示器、阻尼滚轮、级联入场与按压物理曲线 | `foxo/ui/motion.py` |
| **覆盖层默认样式** | 原位边缘底色采样融合、无边框、默认 `92%` 不透明度、字号按原文 `0.96x` 自绘抗锯齿 | `foxo/ui/overlay.py` & `foxo/color_sampler.py` |

</details>

## 项目结构与开发打包

<details>
<summary><b>展开查看完整工程目录结构</b></summary>

```text
Foxo/
├── foxo/
│   ├── __main__.py              # 程序入口 (python -m foxo)
│   ├── config.py                # 路径双态、蓝色星原默认配置与 11 项 AI 快捷预设
│   ├── capture.py               # 窗口枚举、mss 截图、局部块帧差与 Win32 穿透/防自捕获
│   ├── dxgi_capture.py          # DXGI 单实例高速截图与脏矩形合并/外扩
│   ├── hotkey.py                # Windows 全局热键 (F6 / F7 / F8)
│   ├── ocr_cloud.py             # Google Vision 截图识别与文字坐标解析
│   ├── ocr_advanced.py          # RapidOCR 多尺度识别、DirectML 线程安全与时空滤波
│   ├── ocr_models.py            # PP-OCRv5 模型下载与校验、DirectML 检测
│   ├── color_sampler.py         # 原位 UI 边缘底色中位数采样与高对比字色计算
│   ├── game_pack.py             # 游戏词库包三级直替引擎与中文参考库加载
│   ├── translation.py           # 多源翻译、AI 高并发快车道分片与 Prompt Cache 固定前缀
│   ├── translate_cache.py       # SQLite WAL 持久缓存与磁盘空间回收
│   ├── worker.py                # 后台异步流水线（噪点净化 / 滑动窗口并发 / 抢占取消）
│   ├── state.py                 # 跨帧稳定态与锚定记录容器
│   ├── i18n.py                  # 中英双语界面键值表
│   ├── logo.py                  # 尖耳狐狸矢量图标生成与透明裁边处理
│   └── ui/
│       ├── motion.py            # 60fps 动效引擎、平滑滚动、浮动指示器与级联入场
│       ├── widgets.py           # 纯 QPainter 自绘组件库与暖瓷白浅色主题
│       ├── settings_window.py   # 主控窗口、设置面板与托盘状态联动
│       ├── overlay.py           # 原位底色融合透明置顶覆盖层（DPR 物理换算）
│       ├── game_dict_dialog.py  # 术语表 / 直替表 / 中文参考库三标签交互编辑器
│       └── region_selector.py   # 高 DPI 选区框选器
├── data/
│   ├── game_dict.json           # 通用游戏 UI 术语种子词典
│   ├── packs/
│   │   └── azur_promilia.json   # 《蓝色星原：旅谣》日服专有名词与直替词库包
│   └── references/
│       └── azur_promilia.json   # 《蓝色星原：旅谣》BWIKI 官方中文参考库
├── assets/                      # 程序运行期图标与翻译源标识资源
├── tests/                       # pytest 单元测试与 OCR 基准调优脚本
├── foxo.spec                    # PyInstaller 单文件打包配置
├── requirements.txt
├── pyproject.toml
├── run_foxo.bat
├── CHANGELOG.md
└── LICENSE
```

</details>

```bash
# 运行全部单元测试
.venv\Scripts\python.exe -m pytest tests/

# 打包为单文件可执行程序 (输出至 dist/Foxo.exe)
pip install pyinstaller
pyinstaller foxo.spec --clean --noconfirm
```

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## 致谢、作者与许可证

- **上游致谢**：基于开源项目 [Tangruwo/shiyi-overlay-trans (时译 v3.0)](https://github.com/Tangruwo/shiyi-overlay-trans) 二次开发与深度重构，感谢原作者的架构基础。
- **作者**：[今天也困得想睡觉](https://space.bilibili.com/284856636)（Bilibili 主页）
- **开源协议**：本项目采用 [GNU AGPL-3.0-or-later](LICENSE) 开源。

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>
