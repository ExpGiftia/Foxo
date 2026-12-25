<div align="center">

<img src=".github/assets/hero-en.svg" alt="Foxo — Zero-injection, anti-cheat safe real-time in-place OCR overlay translator" width="100%">

<br/>

[简体中文](README.md) &nbsp;·&nbsp; **English** &nbsp;&nbsp;|&nbsp;&nbsp; [Preview](#interface-preview) &nbsp;·&nbsp; [Capabilities](#core-capabilities) &nbsp;·&nbsp; [Pipeline](#pipeline--security) &nbsp;·&nbsp; [Quick Start](#quick-start) &nbsp;·&nbsp; [Hotkeys](#global-hotkeys) &nbsp;·&nbsp; [AI &amp; Packs](#ai-providers--game-packs) &nbsp;·&nbsp; [Development](#project-structure--development)

<br/>

<img src="https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011-DC7B45?style=flat-square&labelColor=292524" alt="Windows 10 / 11">
<img src="https://img.shields.io/badge/Python-3.9%2B-57534E?style=flat-square&labelColor=292524" alt="Python 3.9+">
<img src="https://img.shields.io/badge/UI-PySide6%20%C2%B7%20Warm%20Porcelain-DC7B45?style=flat-square&labelColor=292524" alt="PySide6 Warm Porcelain UI">
<img src="https://img.shields.io/badge/OCR-PaddleOCR%20%2F%20DirectML-57534E?style=flat-square&labelColor=292524" alt="PaddleOCR and DirectML">
<img src="https://img.shields.io/badge/Release-v0.7.2-B55E31?style=flat-square&labelColor=292524" alt="Release v0.7.2">
<a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL--3.0--or--later-059669?style=flat-square&labelColor=292524" alt="GNU AGPL-3.0-or-later"></a>

</div>

**Release v0.7.2** improves window capture and reduces flicker when Japanese menu counters change. [Changelog](CHANGELOG.md) · [Third-party notices](NOTICE)

**Same-version fix** · Foxo checks visible labels when menus change, restores matching translations on return and rescans unmatched areas. If you already use v0.7.2, close Foxo and replace [Foxo.exe](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/Foxo.exe) manually to keep your settings and glossaries.

Menu prediction and translation caching are enabled by default. Window and fullscreen modes keep 16 recent pages in memory and up to 512 in local SQLite storage. After a restart, only an exact page match skips OCR. Records include fingerprints, positions, recognized text and translations, potentially including chat. No screenshots are stored. Disable translation caching for session-only prediction. Clear the cache to remove existing records. F8 forces a fresh scan. Region capture and multi-frame confirmation bypass prediction.

**Windows x64** · [Full portable ZIP](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/Foxo-OCR-JP-win-x64-v0.7.2.zip) · [Foxo.exe for upgrades](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/Foxo.exe) · [SHA-256](https://github.com/ExpGiftia/Foxo/releases/download/v0.7.2/SHA256SUMS.txt) · [Latest release](https://github.com/ExpGiftia/Foxo/releases/latest)

Extract the ZIP to a new writable folder and run `Foxo.exe`. It includes the Japanese to Simplified Chinese glossary and both Japanese OCR models. To update a stable installation, close Foxo and replace only the executable.

**Japanese–Chinese glossary.** Each entry pairs Japanese text with its Simplified Chinese translation. Foxo displays matches locally and gives personal entries priority. In online mode, unmatched text goes to the selected translation service. Re-enter your API key after changing the scheme, host or port.

> **Anti-cheat safe, zero-injection real-time in-place OCR overlay translator for PC games (Windows).**
>
> Forked and heavily re-engineered from [ShiYi (shiyi-overlay-trans)](https://github.com/Tangruwo/shiyi-overlay-trans), tailored for Japanese and foreign-language PC game UIs with stable static labels, instant local game packs, and low-latency streaming AI.

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## Interface Preview

<div align="center">
  <img src=".github/assets/ui-showcase.png" alt="Foxo Main Window and Settings Panel Preview" width="100%">
  <p><sub><b>Warm Porcelain &amp; Soft Fox Ginger</b> design system: custom <code>QPainter</code> 60fps animated controls, royalty-free <code>Noto Sans SC</code> typography, and an instant <b>Simple / Pro</b> mode switch in Settings.</sub></p>
</div>

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## Core Capabilities

<div align="center">
  <img src=".github/assets/features-en.svg" alt="Foxo Core Capabilities Overview" width="100%">
</div>

### Out-of-the-Box Azur Promilia Default Tuning

Foxo ships pre-tuned for Azur Promilia's 3D dynamic backgrounds and stylized Japanese UI—no preset switching required (advanced Pro mode overrides remain available):

| Component | Default Setting | Behavior |
| :--- | :--- | :--- |
| **OCR Resolution** | Fullscreen `1280 px` / Subtitle `896 px` | Crisp small outlined text; `unclip_ratio=1.5/1.4` + box tightening match native glyph height |
| **Menu OCR** | PP-OCRv6 medium Japanese UI | Automatic refresh runs locally. Online OCR is optional and manual. |
| **Polling Cadence** | Fullscreen `150 ms` / Subtitle `100 ms` / Stable `500 ms` | Instant 1-frame trigger on menu switches with quiet 3D background anchoring |
| **AI Turbo Concurrency** | `16` max concurrent · `2` short items/chunk | Longest-first 1-item fast lane for long lines while sharing one Prompt Cache prefix |
| **Game Pack** | `azur_promilia` active (`86%` fuzzy threshold) | 354 terms + 247 skill/anima/gear direct replacements resolved at 0ms |

### Streaming AI Translation and OCR Noise Filtering

- **AI Turbo Concurrency (`ai_turbo_concurrency`, on by default)**: `plan_ai_chunks` routes long sentences (`>= 45` chars) into a 1-item-per-request express lane first while batching short strings into fine chunks (`ai_turbo_chunk_size` default `2`, range `1~6`) across a bounded concurrent sliding window (`ai_max_concurrency` default `16`, range `2~32`; `32` worker threads and `32/48` HTTP pool) sharing one deterministic **Prompt Cache** prefix, paired with `warmup_ai_connection` TLS/Keep-Alive preheating and jittered `429` retry.
- **Streaming translation** updates the overlay as translated lines arrive. Open the speed test under **Settings → Translation Provider**. Each run sends the displayed Japanese sample to the selected provider and shows its translation and elapsed time. Streaming AI also reports time to first token and output speed. MyMemory reports response time.
- **HUD noise filtering**: The worker filters stray symbols and long numeric IDs before translation.
- **SQLite WAL Cache**: Translations persist in `data/translate_cache.db` (WAL mode) for zero-cost repeat UIs, with live disk-usage reporting and safe `VACUUM` cleanup in **Settings -> Performance**.

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## Pipeline & Security

<div align="center">
  <img src=".github/assets/pipeline-en.svg" alt="Foxo Four-Stage Real-Time Pipeline" width="100%">
</div>

| Guarantee | Module | Technical Implementation |
| :--- | :--- | :--- |
| **`WS_EX_TRANSPARENT \| WS_EX_NOACTIVATE`** | `foxo/capture.py` / `foxo/ui/overlay.py` | Click-through, non-activating external overlay. Never injects DLLs, reads process memory, or hooks rendering APIs; safe alongside kernel anti-cheat systems (ACE, NGS, etc.). |
| **`WDA_EXCLUDEFROMCAPTURE`** | `foxo/capture.py` / `foxo/dxgi_capture.py` | Native Windows 10 (2004+) / 11 display affinity hides Foxo labels from screen capture while keeping them visible to the player, preventing OCR self-capture flicker loops. |
| **Physical-Pixel DPR Sync & Worker Threading** | `foxo/worker.py` / `foxo/ui/overlay.py` | Capture, dirty-rect merging, local PaddleOCR recognition, and network IO run off the Qt main thread; coordinates convert cleanly per-monitor DPR at UI boundaries (125% / 150% / 200%). |

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## Quick Start

### Requirements

- **OS**: Windows 10 (2004+) / Windows 11
- **Python**: 3.9+ (when running from source)
- Choose or download a Japanese recognition model in **Settings → Performance**. CPU inference works with the standard dependencies. DirectML GPU acceleration is optional.

### Run from Source

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

# 2. Install core dependencies
pip install -r requirements.txt

# (Optional) Enable DirectML GPU acceleration for RapidOCR (NVIDIA / AMD / Intel)
pip install "onnxruntime-directml>=1.19.0"
# Or install the optional gpu extra: pip install -e ".[gpu]"

# 3. Launch Foxo (or double-click run_foxo.bat)
python -m foxo
```

### Portable Single-File Executable (`Foxo.exe`)

- Building with `pyinstaller foxo.spec --clean --noconfirm` produces a standalone `dist/Foxo.exe`.
- The portable build uses a separate glossary pack and stores its settings and translation cache beside the client.

### Japanese menu OCR

The portable ZIP includes both Japanese UI models, **PP-OCRv6 medium** (the default) and **PP-OCRv5 server**. Under **Settings → Performance**, select the specialized **PP-OCRv5 server Japanese UI** for comparison, **PP-OCRv6 small** for CPU-only use, or the original v5 mobile/server. Existing model selections carry over from v0.2.0. Foxo downloads missing weights on request, verifies their SHA-256 and stores them in `models/ocr/`. The specialized model archives are verified before extraction. [Japanese UI model packages](https://github.com/ExpGiftia/Foxo/releases/tag/v0.4.0)

Local OCR works on CPU or supported DirectML adapters. The default translation provider, MyMemory, receives recognized text for glossary misses. Online OCR is off by default. If enabled, F8 or a manual tray refresh sends a screenshot of the captured area, including overlapping windows, to Google Vision or your configured Baidu relay. These credentials stay in memory for the session. [Baidu relay setup](deploy/baidu_ocr/README.md)

Run `python -m tests.benchmark_jp_menu` to measure local recognition accuracy and latency on five synthetic menu labels. Use `--model server` or `--model mobile` to compare installed models. The benchmark prints the active recognition provider. Add `--cpu` to measure CPU execution. With the environment variable set, add `--cloud` to send that same generated image once and measure Google Vision latency including the network round trip.

### Recommended In-Game Setup

1. Set your game display mode to **Borderless Windowed** (exclusive fullscreen prevents OS-level topmost overlays).
2. Open **Settings -> Provider**, pick an AI preset (such as **Bailian Qwen-Flash** or **DeepSeek Flash**) and fill in your API Key, or select a zero-config provider / local **Ollama**.
3. On the main window, choose **Fullscreen**, **App Window** (bind the game window), or **Region** (with optional **Sentence Mode**).
4. Start translating and control everything in-game via `F6` / `F7` / `F8`.

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

### First-run Japanese glossary

You can skip glossary setup and use your configured translation provider, or import your own dictionary.

Distributors can set `glossary_resource_url` in `config.json` to an HTTPS link to the full pack. To enable MirrorChyan, set the assigned `rid` in `glossary_mirror` and only add `os`, `arch` and `channel` as agreed with the service. The stable client uses GitHub Releases by default. The assigned resource ID is `Foxo`. First-run setup requests a full pack. An optional CDK is held in memory for this session. If the mirror returns no download URL, Foxo can use the configured direct link or a local ZIP. Resource requests contain no screenshots or recognized text. [MirrorChyan integration guide](https://github.com/MirrorChyan/docs/blob/main/Integration.md)

Foxo supports base terms, description templates and user dictionaries. Installed dictionaries are editable compact UTF-8 JSON. Foxo does not keep a second copy of a downloaded archive.

### Update the client and glossary

Choose **检查更新** (Check for updates) in the main window and select the executable or the glossary. Select the publisher's local `releases.json`, or set `update_catalog_url` to an HTTPS catalog hosted alongside its two files. Use a catalog from a publisher you trust. When a source is configured, the client checks versions in the background at startup. Disable this in the update window if desired. Downloads start after confirmation.

Configure the officially assigned MirrorChyan details separately in `client_mirror` and `glossary_mirror`. Open **Settings → Software updates** to choose GitHub Releases or MirrorChyan. Version checks are free. Mirror downloads require your own CDK for the current session. Foxo verifies the direct executable or portable Windows x64 archive, stages only `Foxo.exe`, closes the running client, replaces the executable and restarts Foxo. The previous executable is kept at `.foxo-client-update/previous.exe`. Settings, models and dictionaries are preserved. Glossary updates accept full or incremental ZIPs including removals. The installer checks SHA-256 and validates the JSON, backs up files it replaces (including edits) to `data/.foxo-updates/previous.zip`, and recovers interrupted transactions on startup. Restart to use an updated glossary.

If the new client fails to start, the updater attempts to restore and reopen the previous version. If a file is in use, close Foxo and follow the recovery prompt.

To generate a release catalog, place the executable and glossary ZIP together and run `python tools/build_update_catalog.py DIST --client-version v0.7.2 --glossary-version VERSION --glossary-file PUBLIC_GLOSSARY.zip`. The CDK is session-only. Upload credentials belong in the release repository's secrets.

### Local glossary and backup translation

The optional local glossary is a UTF-8 JSON object mapping Japanese labels to Simplified Chinese translations. Save it as `data/local_glossaries/azur_promilia.json`, select the Azur Promilia game pack and restart Foxo. Exact matches are translated locally. Numeric placeholders match whole labels and preserve the values on screen.

To translate new labels after a game update, enable **Use a backup API for glossary and cache misses**, enter a Chat Completions URL, model and API key, and save. This option defaults to off. A loopback endpoint may use an empty key. When enabled, the backup takes over unresolved text, deduplicates it within each frame, and uses the existing cache setting. The request contains the model name, fixed instructions and unmatched OCR text. F8 online OCR has a separate screenshot-sharing setting.

## Global Hotkeys

Works system-wide while your game stays in focus:

| Key | Action | Behavior |
| :--- | :--- | :--- |
| <kbd>F6</kbd> | **Toggle Translation** | Start or stop the background capture, OCR, and translation worker |
| <kbd>F7</kbd> | **Show / Hide Overlay** | Instantly hide or restore translated labels without interrupting background tracking |
| <kbd>F8</kbd> | **Force Rescan** | Preempt in-flight requests and re-capture / re-translate the current frame immediately |

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## AI Providers & Game Packs

### Built-in OpenAI-Compatible AI Presets

Foxo ships with `11` quick presets, live `/models` discovery with fuzzy dropdown filtering (preserving custom manual entries), deterministic sorted system-prompt prefixes for server **Prompt Cache** hits, and automatic non-thinking speed flags:

| Preset | Default Model | Base URL | Notes |
| :--- | :--- | :--- | :--- |
| **Bailian Qwen-Flash** | `qwen-flash` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | Default recommendation, low latency |
| **Bailian Qwen-MT** | `qwen-mt-flash` | `https://dashscope.aliyuncs.com/compatible-mode/v1` | Dedicated machine-translation model |
| **DeepSeek Flash** | `deepseek-flash` | `https://api.deepseek.com/v1` | Cost-efficient natural game localization |
| **Doubao** | `doubao-1-5-lite-32k` | `https://ark.cn-beijing.volces.com/api/v3` | Auto-disables thinking overhead |
| **Local Ollama** | `qwen2.5:7b` | `http://localhost:11434/v1` | Offline local inference, no API key required |
| **OpenAI** | `gpt-4o-mini` | `https://api.openai.com/v1` | Standard OpenAI endpoint |
| **OpenRouter** | `openai/gpt-4o-mini` | `https://openrouter.ai/api/v1` | Multi-model aggregator |
| **OpenCode Zen** | `big-pickle` | `https://opencode.ai/zen/v1` | Compatible endpoint preset |
| **Google Gemini** | `gemini-2.5-flash` | `https://generativelanguage.googleapis.com/v1beta/openai` | OpenAI-compatible endpoint, non-thinking mode |
| **xAI Grok** | `grok-4-fast` | `https://api.x.ai/v1` | Fast inference preset |
| **OpenDesign Go** | `deepseek-v4.1-flash-eco` | `https://amr-link.open-design.ai/v1` | Injects zero-reasoning speed flag |

> Traditional providers are also built in: **MyMemory (no key required)**, **Baidu**, **Youdao**, **DeepL**, and **Google Free (proxy)**.

### Three-Tier Game Pack Engine (`foxo/game_pack.py`)

To make skill upgrades, stat changes, and common UI labels instant and immune to minor OCR typos:

1. **Exact Proper-Noun Hit (`0 ms`)**: Checks the active game pack before the general dictionary (`data/game_dict.json`), with UI decorator normalization and unambiguous katakana dakuten fallback.
2. **Numeric Parameter Templates (`{0}`)**: Extracts numbers and percentages into placeholders automatically so upgraded skills/items match and refill live values.
3. **2-Gram Fuzzy Matching**: Inverted 2-gram index tolerates 1-2 OCR character errors on long descriptions.

The portable build installs the JP glossary separately. The source checkout also includes the optional BWIKI reference catalog for glossary editing.

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

<details>
<summary><b>Design System &amp; Motion Tokens (Warm Porcelain &amp; Soft Fox Ginger)</b></summary>

<br/>

| Token Layer | Values | Source |
| :--- | :--- | :--- |
| **Surfaces** | `#FFFFFF` -> `#FDFCFB` -> `#FAF8F5` -> `#F6F3EF` | `foxo/ui/widgets.py` (`THEME`) |
| **Borders & Cards** | `#EAE6E1` (hairline), `#DDD7D0` (control), `#F8F6F3` (soft surface) | `foxo/ui/widgets.py` |
| **Brand Accent** | Soft Fox Ginger `#DC7B45` / `#E8925E` / `#B55E31`, Warm Apricot `#FDF5EE` | `foxo/ui/widgets.py` & `foxo/logo.py` |
| **Typography** | Royalty-free `Noto Sans SC` (`SIL OFL 1.1`), Medium 500 / Bold 700, `PreferNoHinting` + grayscale AA | `foxo/ui/widgets.py` (`ui_font`) |
| **Motion Profiles** | `performance`, `balanced`, `comfort` — driving floating indicators, damped wheel scroll, cascades, and springs | `foxo/ui/motion.py` |
| **Overlay Defaults** | Borderless perimeter color blending, `92%` background opacity, `0.96x` antialiased rendering | `foxo/ui/overlay.py` & `foxo/color_sampler.py` |

</details>

## Project Structure & Development

<details>
<summary><b>Expand repository layout</b></summary>

```text
Foxo/
├── foxo/
│   ├── __main__.py              # Entry point (python -m foxo)
│   ├── config.py                # Dual-mode paths, Azur Promilia defaults & 11 AI presets
│   ├── capture.py               # Window enumeration, mss capture, block hash & Win32 flags
│   ├── dxgi_capture.py          # Singleton DXGI capture & dirty-rect merge/expand
│   ├── hotkey.py                # System-wide global hotkeys (F6 / F7 / F8)
│   ├── ocr_cloud.py             # Google Vision requests and line coordinates
│   ├── ocr_advanced.py          # Multi-scale RapidOCR, DirectML safety & temporal filter
│   ├── ocr_models.py            # PP-OCRv5 model download, verification and DirectML detection
│   ├── color_sampler.py         # Perimeter median bg sampling & contrast ink selection
│   ├── game_pack.py             # 3-tier game pack engine & reference loader
│   ├── translation.py           # Providers, turbo express-lane chunking & Prompt Cache
│   ├── translate_cache.py       # SQLite WAL persistent cache & VACUUM cleanup
│   ├── worker.py                # Async pipeline (noise cleaning / sliding-window AI / preemption)
│   ├── state.py                 # Cross-frame state container
│   ├── i18n.py                  # Bilingual UI string dictionary
│   ├── logo.py                  # Sharp fox-ear vector logo renderer & alpha trimming
│   └── ui/
│       ├── motion.py            # 60fps easing, smooth scroll, indicators & cascades
│       ├── widgets.py           # Pure QPainter controls & light porcelain palette
│       ├── settings_window.py   # Main window, settings panel & tray menu integration
│       ├── overlay.py           # Adaptive-blending transparent click-through overlay
│       ├── game_dict_dialog.py  # 3-tab dictionary, game pack & reference editor
│       └── region_selector.py   # High-DPI region selection overlay
├── data/
│   ├── game_dict.json           # General game UI glossary seed
│   ├── packs/
│   │   └── azur_promilia.json   # Azur Promilia (JP) terms & description pack
│   └── references/
│       └── azur_promilia.json   # Azur Promilia BWIKI reference dataset
├── assets/                      # Runtime icons & provider emblems
├── tests/                       # pytest unit tests & OCR benchmarks
├── foxo.spec                    # PyInstaller single-file build spec
├── requirements.txt
├── pyproject.toml
├── run_foxo.bat
├── CHANGELOG.md
└── LICENSE
```

</details>

```bash
# Run full unit test suite
.venv\Scripts\python.exe -m pytest tests/

# Build standalone executable (outputs dist/Foxo.exe)
pip install pyinstaller
pyinstaller foxo.spec --clean --noconfirm
```

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>

## Acknowledgments, Author & License

- **Upstream**: Built upon [Tangruwo/shiyi-overlay-trans (ShiYi v3.0)](https://github.com/Tangruwo/shiyi-overlay-trans).
- **Author**: [今天也困得想睡觉](https://space.bilibili.com/284856636) (Bilibili)
- **License**: Licensed under the [GNU AGPL-3.0-or-later](LICENSE).

<div align="center">
  <img src=".github/assets/divider.svg" alt="" width="100%">
</div>
