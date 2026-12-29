# Foxo · Japanese game screen translator

[简体中文](README.md) · **English** · [Download for Windows x64](https://github.com/ExpGiftia/Foxo/releases/latest) · [Changelog](CHANGELOG.md)

Foxo reads Japanese text on screen and displays translations over the game window. [ExpGiftia’s fork](https://github.com/ExpGiftia/Foxo) focuses on menus, inventory, party setup and skill descriptions in the Japanese client of Azur Promilia. Simplified Chinese is the default output.

| Version | Features |
| --- | --- |
| [Stable v0.7.3](https://github.com/ExpGiftia/Foxo/releases/tag/v0.7.3) | Japanese to Simplified Chinese, two local OCR models, menu caching and optional online OCR |
| This development branch | Adds English output, an English glossary, LM Studio and Ollama model discovery, local inference improvements and safer glossary saves |

This branch incorporates selected changes from [upstream Foxo v0.8.0](https://github.com/miaoyu2233/Foxo/releases/tag/v0.8.0). Screen OCR in this fork still uses Japanese as its source. **For English output, run this branch from source** using the instructions below.

## Quick start

1. Download the [v0.7.3 portable ZIP](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.3/Foxo-OCR-JP-win-x64-v0.7.3.zip). Extract it to a new writable directory and launch `Foxo.exe`. Keep the `data` and `models` directories beside it.
2. Set the game to borderless windowed mode. Select application window translation in Foxo and pick the game window. To capture just a menu, select region translation and draw a rectangle around it.
3. In Settings, open the translation provider tab. Choose MyMemory for online translation without a key or configure an AI provider.
4. Press **F6** to start. Open the inventory and settings menus. Press **F8** to refresh if a translation remains on screen after the window changes.

To update a complete portable installation, quit Foxo and replace [Foxo.exe](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.3/Foxo.exe). Use the full ZIP if models or dictionaries are missing. [SHA-256 checksums](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.3/SHA256SUMS.txt)

## English and Chinese glossaries

**Development branch** — Stop translation, open the translation provider tab in Settings and choose **Japanese → English** or **Japanese → Simplified Chinese** at the top. Press F6 to resume. This changes the overlay language only. Game audio, the Foxo interface language and clipboard translation remain independent.

| Japanese | English | Simplified Chinese |
| --- | --- | --- |
| バッグ | Backpack | 背包 |
| 回避カウンター | Dodge Counter | 极限反击 |
| 残り3回 | Attempts left: 3 | 剩余3次 |

The built-in [English glossary](foxo/english_ui.py) covers menus, skills and labels with changing numbers. Names are community translations. Chinese output uses its own game pack and user entries. Each target has separate glossary lookups and cached results. Unmatched Japanese text goes directly to the selected provider in the requested language. If you enable a fallback API, check that it supports your target language.

The development branch includes 1,340 English entries and templates covering all 818 short labels and 247 skill, Anima and equipment descriptions in the base Chinese glossary. These counts measure dictionary coverage. Recognition in the game depends on font size, wrapping, visual effects and the game version. After installing the models, you can run the synthetic menu test below.

## Local and online translation

**Development branch** — Start a local server and load a chat model, then choose a preset in the AI translation panel.

| Preset | Default endpoint |
| --- | --- |
| LM Studio | `http://127.0.0.1:1234/v1` |
| Ollama | `http://localhost:11434/v1` |

Choosing a local preset requests its model list. Foxo does not scan your network or download a language model. Check the selected name and click **Test Translation**. If the list is empty, check the port and server, enter a local key if required, then click **Fetch Models** or type the model name. Local screen translation batches run one at a time to reduce GPU memory contention.

For online AI translation, enter an OpenAI-compatible Chat Completions endpoint, model and key. Re-enter the corresponding key after switching providers. Translation providers receive the text to translate and AI requests may also contain glossary terms. To keep translation local, use an on-device model, disable online OCR and turn off remote fallback APIs.

## OCR and shortcuts

PP-OCRv6 Medium is the default Japanese recognizer. PP-OCRv5 Server is also included. Both run locally. Try DirectML on compatible devices or compare against CPU inference if you encounter issues.

| Key | Action |
| --- | --- |
| F6 | Start or stop translation |
| F7 | Show or hide the overlay while translation continues |
| F8 | Force a refresh. With online OCR enabled, this uploads an image of the current capture area |
| F10 | Optional Chinese-to-Japanese clipboard translation. Restart after enabling it. Unmatched text is sent to the AI provider |

Online OCR is off by default. Options include Google Vision and a [self-hosted Baidu OCR relay](deploy/baidu_ocr/README.md). Avoid capturing private chats, credentials or payment screens. Local caching can store page fingerprints, positions, text and translations. Clear the cache in Settings. Full-screen and window modes can reuse recognized menus. Region mode skips whole-page prediction.

Foxo uses screen capture and a separate overlay window. It does not modify game files or inject code into the game. Check the rules for your game before using overlays.

## Run from source

Use Python 3.12 on Windows 10 or 11 x64. Run these commands in PowerShell from the repository root.

```powershell
py -3.12 -m venv .venv312
.\.venv312\Scripts\python.exe -m pip install -r requirements.txt
.\.venv312\Scripts\python.exe -m unittest discover -s tests
.\.venv312\Scripts\python.exe -m tests.benchmark_english_overlay --model ja_ui
.\run_foxo.bat
```

Before launching, copy `models\ocr` and `data\local_glossaries` from the portable ZIP into the corresponding folders under the repository root. Keep any existing personal glossary. See [foxo.spec](foxo.spec) for the build configuration. When reporting a bug, include the version, OCR model, capture mode and steps to reproduce it. Remove keys, configuration files and personal information.

## Credits and license

Based on [miaoyu2233/Foxo](https://github.com/miaoyu2233/Foxo). Thanks to [the upstream author](https://space.bilibili.com/284856636), [ShiYi](https://github.com/Tangruwo/shiyi-overlay-trans), [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) and [RapidOCR](https://github.com/RapidAI/RapidOCR). Licensed under [GNU AGPL-3.0-or-later](LICENSE). See [NOTICE](NOTICE) for attribution and third-party notices.
