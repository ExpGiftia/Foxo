**《蓝色星原：旅谣》日服 · 日语 → 简体中文 · Windows x64**

首次使用请下载完整便携包，解压到可写入的目录，运行 `Foxo.exe`。选择「应用窗口翻译」，再选中游戏窗口。包内含日中词库和两款日文 OCR 模型。[下载 v0.4.0 完整便携包](https://github.com/ExpGiftia/Foxo/releases/download/v0.4.0/Foxo-OCR-JP-win-x64-v0.4.0.zip)

## 本版变化

| 功能 | v0.4.0 的变化 |
| --- | --- |
| 软件更新 | 在「设置 → 软件更新」选择 GitHub Releases 或 Mirror 酱。查询版本无需 CDK。通过 Mirror 酱下载客户端时，请输入自己的 CDK，仅在本次运行中使用。 |
| 更新失败时恢复 | 下载有大小和时间限制。更新助手校验下载内容，再替换客户端并确认新版能否启动。如果启动失败，会尝试恢复并重新打开原版。若文件仍被占用，请关闭 Foxo，按提示从 `.foxo-client-update/previous.exe` 恢复。设置、模型和词库保存在原目录。 |
| 日文模型下载 | 两款专项模型随正式版提供。在「设置 → 性能」可离线切换默认的 PP-OCRv6 medium 和 PP-OCRv5 server。只用单文件 EXE 的用户也可以按需下载，Foxo 会校验压缩包和模型的 SHA-256。 |

## 下载与使用

- **完整便携 ZIP** 适合首次使用。匹配词库的文字可离线翻译，使用在线翻译时，服务商会收到需要翻译的文字。
- **单文件 EXE、词库 ZIP 和更新清单** 用于单独安装或客户端更新。手动更换文件前请先关闭 Foxo。
- **两款 OCR 模型 ZIP** 可单独下载。模型和依赖的许可说明随包提供。[模型归属](https://github.com/ExpGiftia/Foxo/blob/v0.4.0/foxo/ocr_assets/NOTICE.txt)

## 实际验证

Windows 上通过 179 项自动化测试。使用独立目录验证了客户端升级、启动失败后的恢复和用户文件保留。本次未使用付费 CDK 实际下载，也未在游戏内测量翻译延迟。

<details>
<summary><b>English release notes</b></summary>

**Foxo for Azur Promilia JP on Windows x64** translates Japanese game text into Simplified Chinese. Extract the full portable ZIP into a writable folder, run `Foxo.exe`, choose application-window translation and select the game window. The glossary and both Japanese OCR models are included. [Portable download](https://github.com/ExpGiftia/Foxo/releases/download/v0.4.0/Foxo-OCR-JP-win-x64-v0.4.0.zip)

- **Software updates.** Choose GitHub Releases or MirrorChyan in Settings. Version checks are free. Mirror downloads use your personal CDK for the current session.
- **Recovery.** Foxo limits download size and duration, verifies the package and checks that the replacement client starts. If startup fails, the updater attempts to restore and reopen the previous client. If a file is in use, close Foxo and follow the prompt to recover from `.foxo-client-update/previous.exe`.
- **OCR models.** The portable package includes PP-OCRv6 medium (default) and PP-OCRv5 server. Switch between them offline under Settings → Performance. Both model archives are also available below for standalone installations.
- **Verification.** All 179 automated tests passed on Windows. Isolated upgrade and recovery tests covered user files. Paid mirror downloads and live game translation latency were outside this test run.

[User guide](https://github.com/ExpGiftia/Foxo/blob/v0.4.0/README_EN.md) · [Upstream Foxo](https://github.com/miaoyu2233/Foxo)

</details>
