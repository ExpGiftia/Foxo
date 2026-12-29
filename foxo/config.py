"""配置管理：路径常量、配置读写、游戏词典读写、AI 预设"""

import os
import sys
import json
import copy
import tempfile
import time
from urllib.parse import urlsplit

from foxo.ocr_catalog import RECOGNIZERS

# ============================================================
# 路径常量（同时兼容源码运行与 PyInstaller 打包后的单文件 Foxo.exe）
# ============================================================

IS_FROZEN = getattr(sys, 'frozen', False)
PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))

# 只读内置资源目录（assets/ 及默认初始 data/ 种子文件）
BUNDLE_DIR = getattr(sys, '_MEIPASS', os.path.dirname(PACKAGE_DIR)) if IS_FROZEN else os.path.dirname(PACKAGE_DIR)
# 可写用户数据目录（打包为 Foxo.exe 后落盘在 exe 同级目录，退出不丢失）
APP_DIR = os.path.dirname(sys.executable) if IS_FROZEN else os.path.dirname(PACKAGE_DIR)

PROJECT_ROOT = BUNDLE_DIR
LOGS_DIR = os.path.join(APP_DIR, 'logs')
DATA_DIR = os.path.join(APP_DIR, 'data')
MODELS_DIR = os.path.join(APP_DIR, 'models')
OCR_MODELS_DIR = os.path.join(MODELS_DIR, 'ocr')

CONFIG_FILE = os.path.join(APP_DIR, 'config.json')
DEFAULT_DICT_FILE = os.path.join(DATA_DIR, 'game_dict.json')


# ============================================================
# 作者信息
# ============================================================

AUTHOR_NAME = '今天也困得想睡觉'

# ============================================================
# AI 翻译源快捷预设（OpenAI 兼容接口）
# ============================================================

AI_PRESETS = [
    ('百炼 Qwen-Flash', 'https://dashscope.aliyuncs.com/compatible-mode/v1', 'qwen-flash'),
    ('百炼 Qwen-MT', 'https://dashscope.aliyuncs.com/compatible-mode/v1', 'qwen-mt-flash'),
    ('DeepSeek Flash', 'https://api.deepseek.com/v1', 'deepseek-flash'),
    ('豆包', 'https://ark.cn-beijing.volces.com/api/v3', 'doubao-1-5-lite-32k'),
    ('本地 LM Studio', 'http://127.0.0.1:1234/v1', ''),
    ('本地 Ollama', 'http://localhost:11434/v1', ''),
    ('OpenAI', 'https://api.openai.com/v1', 'gpt-4o-mini'),
    ('OpenRouter', 'https://openrouter.ai/api/v1', 'openai/gpt-4o-mini'),
    ('OpenCode Zen', 'https://opencode.ai/zen/v1', 'big-pickle'),
    ('Google Gemini', 'https://generativelanguage.googleapis.com/v1beta/openai', 'gemini-2.5-flash'),
    ('xAI Grok', 'https://api.x.ai/v1', 'grok-4-fast'),
    ('OpenDesign Go', 'https://amr-link.open-design.ai/v1', 'deepseek-v4.1-flash-eco'),
]

# ============================================================
# 默认配置（已针对《蓝色星原：旅谣》3D 动态场景与高密日文 UI 调优）
# ============================================================

DEFAULT_CONFIG = {
    'glossary_resource_url': 'https://github.com/ExpGiftia/Foxo/releases/latest/download/Foxo-ja-zh-CN-v2.zip',
    'glossary_mirror': {'rid': '', 'os': '', 'arch': '', 'channel': ''},
    'client_update_source': 'github',
    'client_mirror': {'rid': '', 'os': '', 'arch': '', 'channel': ''},
    'update_catalog_url': 'https://github.com/ExpGiftia/Foxo/releases/latest/download/releases.json',
    'check_updates_on_start': True,
    # 界面语言
    'language': 'zh',
    'settings_mode': 'simple',  # 设置页显示模式: 'simple'（简约） | 'pro'（专业）

    # 翻译源
    'translation_source': 'mymemory',
    'baidu': {'appid': '', 'secret': ''},
    'youdao': {'appid': '', 'secret': ''},
    'deepl': {'api_key': ''},
    'mymemory': {'email': ''},
    'glossary_miss_api': {'enabled': False, 'base_url': '', 'model': '', 'api_key': ''},
    'ai': {
        'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        'api_key': '',
        'model': 'qwen-flash',
    },
    'ai_disable_thinking': True,    # 翻译直出模式（关闭深度思考，大幅降低延迟）
    'ai_use_glossary': True,        # 将游戏术语词典注入 AI 固定前缀（吃满 Prompt Cache）
    'ai_turbo_concurrency': True,   # AI 高并发极速模式（细粒度并发分片 + 长句快车道）
    'ai_max_concurrency': 16,       # AI 高并发最大在途请求数（2~32）
    'ai_turbo_chunk_size': 2,       # 极速模式短词每批条数（1~6）
    'active_game_pack': 'azur_promilia',  # 当前激活的游戏专属词库包（'none' 表示不启用）
    'pack_fuzzy_threshold': 86,     # 技能/装备描述容错模糊匹配阈值（86 = 0.86）
    'src_lang': 'ja',
    'dest_lang': 'zh-CN',
    'game_dict': {},

    # 性能 - 开关项
    'ocr_warmup': True,
    'frame_hash': True,
    'dyn_interval': True,
    'filter_url_meaningless': True,

    # 性能 - 黄金级引擎 & OCR 后端
    'clipboard_enabled': False,
    'clipboard_tone': 'polite',
    'clipboard_src_lang': 'zh-CN',
    'clipboard_dest_lang': 'ja',
    'diagnostic_logging': False,
    'ui_theme': 'classic',
    'capture_engine': 'dxgi',           # 截图引擎: 'dxgi' | 'wgc' | 'mss'
    'cloud_ocr_on_refresh': False,
    'ocr_engine': 'rapidocr_v5',
    'cloud_ocr_provider': 'google',
    'ocr_rec_variant': 'ja_ui',
    'use_directml': True,               # 启用 DirectML 显卡加速 RapidOCR（需 onnxruntime-directml）
    'ai_batch_max_items': 12,           # 非极速模式 AI 并发分片每批最大条数
    'stable_interval_ms': 500,          # 动态背景稳定后的温和轮询间隔
    'enable_cache': True,               # 翻译结果 SQLite 缓存
    'enable_incremental_ocr': True,     # 增量 OCR（脏矩形，全屏与游戏窗口均生效）
    'menu_prediction': True,           # 本次翻译期间记住已确认的菜单和按钮
    'enable_multi_scale': True,         # 多尺度 OCR（RapidOCR CPU 小字体增强）
    'enable_temporal_filter': True,     # 时空滤波（连续帧确认）
    'temporal_confirm_frames': 1,       # 时空滤波确认帧数
    'dirty_block_size': 32,             # 脏矩形网格大小
    'dirty_threshold': 8,               # 脏矩形 MAD 阈值
    'multi_scale_detect_width': 640,    # 多尺度检测阶段宽度

    # 性能 - OCR 全屏参数
    'ocr_max_width': 1280,
    'ocr_box_thresh': 55,
    'ocr_unclip_ratio': 15,
    'ocr_text_score': 45,
    'ocr_conf_threshold': 40,

    # 性能 - OCR 字幕参数
    'ocr_max_width_subtitle': 896,
    'ocr_box_thresh_subtitle': 60,
    'ocr_unclip_ratio_subtitle': 14,
    'ocr_text_score_subtitle': 48,

    # 性能 - 循环速度
    'subtitle_interval_ms': 100,
    'fullscreen_interval_ms': 150,
    'frame_hash_threshold': 4,
    'frame_confirm_frames': 1,

    # 性能 - 段落合并
    'merge_rel_gap': 120,
    'merge_hard_cut_gap': 200,
    'merge_rel_indent': 150,
    'merge_size_diff': 40,
    'merge_x_overlap': 45,

    # 界面 - 弹层样式（默认开启原位底色采样融合，贴合游戏 UI）
    'adaptive_overlay_color': True,     # 自动采样原 UI 底色与对比字色
    'overlay_show_border': False,       # 是否显示弹层边框（融合模式默认关闭）
    'match_original_font': True,
    'overlay_opacity': 92,
    'font_scale': 80,
    'overlay_border_radius': 4,
    'overlay_pad_x': 8,
    'overlay_pad_y': 4,
    'overlay_min_gap': 2,
    'overlay_pos_tolerance': 30,

    # 界面 - 动效档位（'performance' 轻快 | 'balanced' 均衡 | 'comfort' 丰富）
    'animation_level': 'comfort',

    # 选区模式 - 一句话模式
    'sentence_mode': False,

}

# ============================================================
# 配置读写
# ============================================================


LOOPBACK_HOSTS = ('localhost', '127.0.0.1', '::1')


def api_origin(url):
    """Return a comparable HTTP origin, or None for an invalid API base."""
    if not isinstance(url, str) or '\\' in url or any(c.isspace() for c in url):
        return None
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname or
                parsed.username is not None or parsed.query or parsed.fragment or parsed.port == 0):
            return None
        return parsed.scheme, parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80)
    except ValueError:
        return None


def ai_endpoint_error(url, key):
    origin = api_origin(url)
    if not origin:
        return '请填写有效的 AI 接口地址'
    if not key and origin[1] not in LOOPBACK_HOSTS:
        return '未配置 AI API Key'
    return ''


def backup_api_error(settings):
    """Validate an enabled, independently configured Chat Completions provider."""
    origin = api_origin(settings['base_url'])
    if not origin or (origin[0] == 'http' and origin[1] not in LOOPBACK_HOSTS):
        return '请填写有效的备用 API 地址'
    if not settings['model']:
        return '请填写备用 API 模型名'
    if not settings['api_key'] and origin[1] not in LOOPBACK_HOSTS:
        return '请填写备用 API Key'
    return ''


def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
                merged = copy.deepcopy(DEFAULT_CONFIG)
                for k, v in cfg.items():
                    if k in merged and isinstance(merged[k], dict) and isinstance(v, dict):
                        merged[k].update(v)
                    else:
                        merged[k] = v
                if merged['clipboard_tone'] not in ('polite', 'casual'):
                    merged['clipboard_tone'] = 'polite'
                for obsolete in ('preset', 'ocr_rapid_jp_model', 'winrt_scale', 'auto_check_update', 'first_run_completed'):
                    merged.pop(obsolete, None)
                for section in ('client_mirror', 'glossary_mirror'):
                    options = merged.get(section)
                    options = options if isinstance(options, dict) else {}
                    merged[section] = {k: options[k].strip() if isinstance(options.get(k), str) else ''
                                       for k in DEFAULT_CONFIG[section]}
                if 'client_update_source' not in cfg and merged['client_mirror']['rid']:
                    merged['client_update_source'] = 'mirror'
                old_url = 'https://github.com/ExpGiftia/Foxo/releases/download/v0.2.1/Foxo-ja-zh-CN-v2.zip'
                if merged['glossary_resource_url'] == old_url:
                    merged['glossary_resource_url'] = DEFAULT_CONFIG['glossary_resource_url']
                backup = merged.get('glossary_miss_api')
                if not isinstance(backup, dict):
                    backup = {}
                merged['glossary_miss_api'] = {
                    'enabled': backup.get('enabled') is True,
                    **{k: backup[k].strip() if isinstance(backup.get(k), str) else ''
                       for k in ('base_url', 'model', 'api_key')},
                }
                merged['ocr_engine'] = 'rapidocr_v5'
                variant = merged.get('ocr_rec_variant')
                if not isinstance(variant, str) or variant not in RECOGNIZERS:
                    merged['ocr_rec_variant'] = DEFAULT_CONFIG['ocr_rec_variant']
                for key in ('update_catalog_url', 'glossary_resource_url'):
                    if not merged.get(key):
                        merged[key] = DEFAULT_CONFIG[key]
                if merged.get('language') not in ('zh', 'zh-TW', 'en'):
                    merged['language'] = 'zh'
                merged['src_lang'] = 'ja'
                if merged.get('dest_lang') not in ('en', 'zh-CN'):
                    merged['dest_lang'] = 'zh-CN'
                if merged.get('settings_mode') not in ('simple', 'pro'):
                    merged['settings_mode'] = 'simple'
                if merged.get('animation_level') not in ('performance', 'balanced', 'comfort'):
                    merged['animation_level'] = 'comfort'
                try:
                    merged['ai_max_concurrency'] = max(2, min(32, int(merged.get('ai_max_concurrency', 16))))
                except (TypeError, ValueError):
                    merged['ai_max_concurrency'] = 16
                try:
                    merged['ai_turbo_chunk_size'] = max(1, min(6, int(merged.get('ai_turbo_chunk_size', 2))))
                except (TypeError, ValueError):
                    merged['ai_turbo_chunk_size'] = 2
                return merged
        except Exception:
            pass
    return copy.deepcopy(DEFAULT_CONFIG)


def _atomic_write_json(path, data):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(dir=parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        for attempt in range(5):
            try:
                os.replace(temp_path, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.02 * (attempt + 1))
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


def save_config(cfg):
    _atomic_write_json(CONFIG_FILE, cfg)


def load_game_dict():
    if os.path.exists(DEFAULT_DICT_FILE):
        try:
            with open(DEFAULT_DICT_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_game_dict(d):
    _atomic_write_json(DEFAULT_DICT_FILE, d)


# ============================================================
# 全局状态
# ============================================================

config = load_config()
game_dict = load_game_dict()
