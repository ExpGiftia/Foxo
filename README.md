# Foxo · 日文游戏屏幕翻译

**简体中文** · [English](README_EN.md) · [下载 Windows x64](https://github.com/ExpGiftia/Foxo/releases/latest) · [更新日志](CHANGELOG.md)

Foxo 在 Windows 上识别日文游戏画面，把译文显示在原文附近。这个由 [ExpGiftia](https://github.com/ExpGiftia/Foxo) 维护的 Fork 主要针对《蓝色星原：旅谣》日服的菜单、背包、编队和技能说明，默认输出简体中文。

| 选择版本 | 可以使用的功能 |
| --- | --- |
| [正式版 v0.7.3](https://github.com/ExpGiftia/Foxo/releases/tag/v0.7.3) | 日译中、两款本地 OCR、菜单缓存、F8 复核 |
| 当前开发分支 | 增加日译英、内置英文词库、LM Studio 和 Ollama 模型检测，改进本地推理和词库保存 |

开发分支参考了[上游 Foxo v0.8.0](https://github.com/miaoyu2233/Foxo/releases/tag/v0.8.0)。此 Fork 的屏幕识别源语言仍为日语。下文标为「开发版」的功能需要从源码运行。

## 快速上手

1. 首次使用请下载 [v0.7.3 完整便携包](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.3/Foxo-OCR-JP-win-x64-v0.7.3.zip)，解压到有写入权限的新目录，运行 `Foxo.exe`。保留同目录下的 `data` 和 `models`。
2. 建议游戏使用无边框窗口。在 Foxo 选择「应用窗口翻译」，点选游戏窗口。如果只想翻译一块区域，选择「选取翻译」并框住菜单。
3. 在「设置 → 翻译源」选择 MyMemory 或 AI 翻译。MyMemory 无需 Key，未命中的文字会联网翻译。
4. 按 **F6** 开始，切换背包和设置页查看译文。切换窗口或遮挡后发现旧译文，按 **F8** 刷新。

已有便携版可先退出程序，再替换 [Foxo.exe](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.3/Foxo.exe)。如缺少模型或词库，请下载完整包。[核对文件 SHA-256](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.3/SHA256SUMS.txt)

## 中文与英文词库

**开发版** 在停止翻译后打开「设置 → 翻译源」，从顶部下拉框选择「日语 → 简体中文」或「日语 → 英语」，再按 F6。这里改变的是覆盖层译文，不会改变游戏语音、软件界面语言或 F10 的翻译方向。

| 日文 | 简体中文 | English |
| --- | --- | --- |
| バッグ | 背包 | Backpack |
| 回避カウンター | 极限反击 | Dodge Counter |
| 残り3回 | 剩余3次 | Attempts left: 3 |

中文模式支持个人词条和游戏词库。英文模式内置独立的[日英词库](foxo/english_ui.py)，包含菜单、技能名和数值模板，专名采用社区译法。两种语言分别匹配词库和缓存。未命中时按当前目标语言直接翻译日文，不需要先请求一次中文译文。启用备用 API 时也要确认该服务支持所选目标语言。

开发版内置 1,340 条英文词条和模板，可覆盖仓库中文基础包的 818 个短词和 247 条描述，包括技能、灵子和装备。该统计按词库原文计算。游戏画面的识别结果会受字号、换行、特效和版本差异影响。可在安装模型后运行下方的合成菜单测试。

## 本地部署与在线翻译

**开发版** 可在「AI 智能翻译」的预设中选择以下服务。先在本机安装服务、加载可对话的模型并启动本地接口，再点选预设。

| 预设 | 默认接口 |
| --- | --- |
| LM Studio | `http://127.0.0.1:1234/v1` |
| Ollama | `http://localhost:11434/v1` |

Foxo 在选择本地预设时请求该地址的模型列表，不扫描局域网，也不会安装模型。确认模型名后点「测试翻译效果」。如果列表为空，请检查服务和端口，按需填写本地 Key，再点「获取列表」或手动输入模型名。本机屏幕翻译批次依次执行，避免多个请求同时争用显存。

在线 AI 可使用兼容 OpenAI Chat Completions 的接口。填写地址、模型名和 Key，切换服务后重新填写对应 Key。翻译服务会收到待译文字，AI 请求还可能包含术语。仅使用本机翻译时，请同时关闭在线复核和远程备用 API，并确认模型服务在本机执行。

## OCR 与快捷键

日文识别默认使用 PP-OCRv6 Medium，可切换 PP-OCRv5 Server。两者都在本机运行，Server 是模型规格。设备支持时可使用 DirectML，如遇异常可切换 CPU 对照。

| 热键 | 用途 |
| --- | --- |
| F6 | 开始或停止翻译 |
| F7 | 显示或隐藏覆盖层，翻译任务继续 |
| F8 | 强制刷新。开启在线复核后会上传当前捕获范围的图像 |
| F10 | 可选的剪贴板中译日，启用并重启后生效。词库未命中时会将文字发给 AI |

F8 在线复核默认关闭，支持 Google Vision 或[自建百度智能云中转](deploy/baidu_ocr/README.md)。请避免捕获账号、聊天或支付信息。开启缓存后，本机可能保存页面指纹、文字、位置和译文，可在设置中清除。全屏和窗口模式可复用已识别菜单，选区模式不使用整页预测。

Foxo 通过屏幕捕获和独立窗口显示译文，不修改游戏资源、不注入游戏进程。不同游戏对覆盖层的规则和兼容性各异，请遵守游戏规定。

## 从源码运行

在 Windows 10/11 x64 上建议使用 Python 3.12。以下命令在仓库根目录的 PowerShell 中执行。

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r requirements.txt
.\.venv312\Scripts\python.exe -m unittest discover -s tests
.\.venv312\Scripts\python.exe -m tests.benchmark_english_overlay --model ja_ui
.\run_foxo.bat
```

运行前请将完整便携包中的 `models\ocr` 和 `data\local_glossaries` 复制到项目同名目录。已有个人词库请保留。构建配置见 [foxo.spec](foxo.spec)。提交问题时请附上版本、OCR 模型、捕获模式和复现步骤，移除个人信息、Key 和配置文件。

## 致谢与许可

本项目基于 [miaoyu2233/Foxo](https://github.com/miaoyu2233/Foxo)，感谢上游作者[今天也困得想睡觉](https://space.bilibili.com/284856636)、[时译](https://github.com/Tangruwo/shiyi-overlay-trans)、[PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) 与 [RapidOCR](https://github.com/RapidAI/RapidOCR) 的贡献。代码采用 [GNU AGPL-3.0-or-later](LICENSE)，归属及第三方声明见 [NOTICE](NOTICE)。
