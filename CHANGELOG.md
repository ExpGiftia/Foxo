# 更新日志

## v0.7.2-beta.1 · Windows x64 预发布

- 更新日文界面扩展词库，补充活动、任务、家园和操作提示。保留已有译文，跳过有歧义的新增匹配。
- 通过本机校验后加载扩展内容。未配置扩展的用户可继续使用基础词库。无需更换 OCR 模型。

Updated optional Japanese UI translations for events, quests, home management and controls. Existing translations take priority. The base glossary works independently. No OCR model update is required.

## v0.7.1 · Windows x64

- 新增菜单预测。再次打开相同菜单时复用译文，局部变化时优先显示已核对的按钮并重新识别变化区域。F8 可强制复核。
- 参考上游 v0.7.0 和 PR #2，修正日文右对齐菜单误合并、重复识别内嵌区域、重置模型后沿用旧校验结果等问题。支持词库中的动态计数。
- 截图线程结束时释放 MSS 句柄，设置和通用词典改为原子保存，扩展诊断日志导出的凭据脱敏范围。
- 中日对照词库将日文原文与简体中文译文逐条配对，匹配到的词条可直接在本地显示。
- 主、备用 AI 接口切换站点时清空旧密钥。切换设置页、地址或密钥后忽略过期模型列表。
- 统一翻译、剪贴板和接口测试的本机地址判断，支持 IPv6 回环地址。修复批量翻译漏项时相邻译文错位的问题。
- 清除翻译缓存时同步清理内存，恢复默认设置时清理本次会话填写的 OCR 凭据。

## v0.6.2 · Windows x64

- 修复长译文在复用标签时可能被当成单行绘制的问题。
- 优化大型日服词库的模糊匹配和同分候选排序。
- 修复同一时刻写入多条缓存时的清理顺序，批量写入后按容量上限清理。
- 保留正式版的更新与回滚、WGC 窗口采集、F10 剪贴板翻译和双日文 OCR 模型。

## v0.6.1 · 合并上游 v0.6.0

- 同步 Android 客户端、安装程序和教程。Android 更新源指向 ExpGiftia/Foxo。
- Windows 保留日服词库、双 OCR 模型、便携版、Mirror 酱和失败回滚。安装器封装同一份单文件客户端。
- 设置 → 界面可切换浅暖杏配色，或开启本地诊断日志、F10 剪贴板中译日。后两项默认关闭，启用后重启生效。F10 未匹配词库时将剪贴板文本发送给已配置的 AI 服务。
- 窗口翻译可选 WGC，采集失败时回退到 mss。全屏和选区模式选择 WGC 时使用 mss。
- 项目许可同步为 GNU AGPL-3.0-or-later。第三方声明见 NOTICE。

## v0.4.0

### 新增功能
- 「设置 → 软件更新」可选择 GitHub Releases 或 Mirror 酱，镜像下载使用本次会话输入的个人 CDK。
- 两款日文 OCR 专项模型随本次正式版发布，完整便携包可离线切换模型。

### 关键修复
- 限制更新下载的大小和等待时间。新版启动失败时，更新助手会尝试恢复并重新打开原版。

[完整发布说明 · English release notes](docs/Foxo-v0.4.0-Release-Notes.md)

## v0.1.0 (Foxo 首个公开发布版本，基于时译 v3.0 深度改造)

### 新增功能
- **零注入与防截屏自捕获**：透明覆盖层启用 `WS_EX_TRANSPARENT | WS_EX_NOACTIVATE` 与 `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`，不注入游戏进程、不读写内存，杜绝自捕获闪屏与抢焦点。
- **DirectML GPU + 日文 PP-OCRv4 与 WinRT 混合 OCR**：支持按需镜像下载 `japan_PP-OCRv4_rec_mobile.onnx` 并通过 DirectML 显卡加速识别，不可用时自动回退 Windows 原生 WinRT OCR 或 CPU RapidOCR，支持行首图标误识剥离与 HUD 噪点净化。
- **AI 高并发极速模式与实时测速**：新增 `plan_ai_chunks`（长句 1 条快车道 + 短词细粒度并发分片）、有界滑动窗口、SSE 逐条流式上屏、Prompt Cache 固定排序前缀、11 项 OpenAI 兼容预设与即时测试弹窗（展示 TTFT 与 `tok/s`）。
- **三级游戏词库包引擎与交互编辑器**：内置《蓝色星原：旅谣》日服词库包（354 条术语 + 247 条技能/灵子描述，支持 `{0}` 数值模板与 2-gram 容错模糊匹配）与 1,758 条 BWIKI 官方中文参考库。
- **暖瓷白自绘界面、系统级热键与自动更新**：全 `QPainter` 60fps 动效界面（简约/专业双模式）、原位边缘底色采样融合、全局热键（`F6` 开关、`F7` 隐身、`F8` 抢占重扫）以及 GitHub 官方源/镜像源检查更新。

### 关键修复
- 修复高 DPI（125%/150%/200%）与多屏覆盖层偏移、日文纯汉字词条误判跳过、切页游离旧标签残留与同页闪烁问题。
- 修复 Windows 深色模式下弹出菜单/输入框黑底与分层窗口字体发虚问题，全局采用免版权 `Noto Sans SC` 字体。
