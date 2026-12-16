"""剪贴板中译日口语翻译、反向词库匹配与会话短暂回显直替单元测试（全 Mock，零真实 API 与落盘缓存）"""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch


from foxo import clipboard_translate as clip_mod
from foxo import config as config_mod
from foxo import translate_cache as cache_mod
from foxo.config import DEFAULT_CONFIG, config
from foxo.game_pack import GamePack


def _make_mock_resp(status_code=200, json_data=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data if json_data is not None else {}
    return resp


class TestClipboardTranslationCore(unittest.TestCase):
    def setUp(self):
        clip_mod.clear_clipboard_echo()

    def tearDown(self):
        clip_mod.clear_clipboard_echo()

    def test_config_defaults_and_validation(self):
        self.assertEqual(DEFAULT_CONFIG['clipboard_tone'], 'polite')
        self.assertEqual(DEFAULT_CONFIG['clipboard_src_lang'], 'zh-CN')
        self.assertEqual(DEFAULT_CONFIG['clipboard_dest_lang'], 'ja')

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, 'config.json')
            with open(cfg_path, 'w', encoding='utf-8') as f:
                json.dump({'clipboard_tone': 'invalid_tone'}, f)
            with patch.object(config_mod, 'CONFIG_FILE', cfg_path):
                loaded = config_mod.load_config()
            self.assertEqual(loaded['clipboard_tone'], 'polite')

    def test_reverse_glossary_priority_filter_and_longest_scan(self):
        pack = GamePack('demo', {
            'meta': {'id': 'demo', 'name': 'Demo'},
            'terms': {
                'キボ': '奇波',
                '星原キボ': '星原奇波',
                '最高': '最高',  # 同形词应跳过
            },
            'entries': [
                {'category': 'skill', 'src': '火炎斬', 'dst': '烈焰斩'},
                {'category': 'skill', 'src': '攻撃力が{0}%上昇する。', 'dst': '攻击力提升{0}%。'},
                {'category': 'skill', 'src': '敵に120%のダメージを与える。', 'dst': '对敌人造成120%伤害。'},
                {'category': 'item', 'src': '旧キボ', 'dst': '奇波'},  # 应被 terms 优先级覆盖
                {'category': 'item', 'src': '無効アイテム', 'dst': '停用道具', 'enabled': False},
            ],
        })
        global_dict = {'ギルド': '公会', 'キボ2': '奇波', 'HP': 'HP'}
        rev = clip_mod.build_reverse_glossary(pack=pack, global_dict=global_dict)

        self.assertEqual(rev['奇波'], 'キボ')
        self.assertEqual(rev['星原奇波'], '星原キボ')
        self.assertEqual(rev['烈焰斩'], '火炎斬')
        self.assertEqual(rev['公会'], 'ギルド')
        self.assertNotIn('最高', rev)
        self.assertNotIn('停用道具', rev)
        self.assertNotIn('攻击力提升{0}%。', rev)
        self.assertNotIn('对敌人造成120%伤害。', rev)

        # 最长优先无重叠扫描：命中「星原奇波」后不再重复拆分出「奇波」
        hits = clip_mod.get_relevant_reverse_glossary('等下带星原奇波去公会用烈焰斩', reverse_glossary=rev)
        hit_map = dict(hits)
        self.assertIn('星原奇波', hit_map)
        self.assertNotIn('奇波', hit_map)
        self.assertEqual(hit_map['烈焰斩'], '火炎斬')
        self.assertEqual(hit_map['公会'], 'ギルド')

        # 精确专有名词 0ms 直替
        self.assertEqual(clip_mod.lookup_reverse_glossary_exact('星原奇波', reverse_glossary=rev), '星原キボ')
        self.assertIsNone(clip_mod.lookup_reverse_glossary_exact('等下带星原奇波去打本', reverse_glossary=rev))

    def test_static_system_prompt_tones(self):
        p_polite = clip_mod.build_clipboard_system_prompt('polite')
        p_casual = clip_mod.build_clipboard_system_prompt('casual')
        self.assertNotEqual(p_polite, p_casual)
        self.assertIn('です/ます', p_polite)
        self.assertIn('タメ口', p_casual)
        self.assertIn('ヒーラー', p_polite)
        self.assertIn('Output ONLY the final Japanese chat message', p_polite)
        # 静态确定性
        self.assertEqual(p_polite, clip_mod.build_clipboard_system_prompt('polite'))

    def test_input_validation_guardrails(self):
        self.assertEqual(clip_mod.validate_clipboard_input('   ')[2], 'empty')
        self.assertEqual(clip_mod.validate_clipboard_input('好' * (clip_mod.CLIPBOARD_MAX_CHARS + 1))[2], 'too_long')

        # 纯汉字中文绝不误判为日文
        ok, cleaned, code = clip_mod.validate_clipboard_input('  等下一起打本谢谢  ')
        self.assertTrue(ok)
        self.assertEqual(cleaned, '等下一起打本谢谢')
        self.assertEqual(code, '')

        # 纯日文拦截
        self.assertEqual(clip_mod.validate_clipboard_input('ちょっと待ってください〜')[2], 'already_japanese')

        # 刚写回的译文拦截连按重复翻译
        clip_mod.record_clipboard_echo('OK！', '好的')
        self.assertEqual(clip_mod.validate_clipboard_input('OK！')[2], 'already_translated')

    def test_provider_resolution_and_qwen_mt_borrow(self):
        res_local = clip_mod.resolve_clipboard_ai_config({'translation_mode': 'local', 'translation_source': 'ai'})
        self.assertFalse(res_local['ok'])
        self.assertEqual(res_local['error_code'], 'local_mode')

        res_non_ai = clip_mod.resolve_clipboard_ai_config({'translation_mode': 'online', 'translation_source': 'google'})
        self.assertFalse(res_non_ai['ok'])
        self.assertEqual(res_non_ai['error_code'], 'non_ai_provider')

        res_no_key = clip_mod.resolve_clipboard_ai_config({
            'translation_mode': 'online',
            'translation_source': 'ai',
            'ai': {'base_url': 'https://api.deepseek.com/v1', 'api_key': '', 'model': 'deepseek-flash'},
        })
        self.assertFalse(res_no_key['ok'])
        self.assertEqual(res_no_key['error_code'], 'missing_api_key')

        res_borrow = clip_mod.resolve_clipboard_ai_config({
            'translation_mode': 'online',
            'translation_source': 'ai',
            'ai': {
                'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
                'api_key': 'sk-test-key',
                'model': 'qwen-mt-flash',
            },
        })
        self.assertTrue(res_borrow['ok'])
        self.assertEqual(res_borrow['model'], 'qwen-flash')
        self.assertTrue(res_borrow['borrowed_model'])

    def test_translate_clipboard_ai_call_no_sqlite_cache_and_400_fallback(self):
        cfg = {
            'translation_mode': 'online',
            'translation_source': 'ai',
            'ai_use_glossary': True,
            'ai_disable_thinking': True,
            'clipboard_tone': 'polite',
            'clipboard_src_lang': 'zh-CN',
            'clipboard_dest_lang': 'ja',
            'ai': {
                'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
                'api_key': 'sk-test-key',
                'model': 'qwen-mt-flash',
            },
        }
        rev = {'奇波': 'キボ'}
        calls = []

        def fake_post(url, json=None, headers=None, timeout=None, allow_redirects=True):
            self.assertFalse(allow_redirects)
            calls.append(dict(json or {}))
            if len(calls) == 1:
                return _make_mock_resp(400, {'error': {'message': 'enable_thinking unsupported'}})
            return _make_mock_resp(200, {
                'choices': [{'message': {'content': '「キボの育成ちょっと待ってください〜」'}, 'finish_reason': 'stop'}],
            })

        with patch.object(clip_mod._session, 'post', side_effect=fake_post), \
             patch.object(cache_mod, 'put_batch') as mock_put_batch:
            res = clip_mod.translate_clipboard_text('等下养一下奇波', cfg=cfg, reverse_glossary=rev)

        self.assertTrue(res['ok'])
        self.assertEqual(res['translated'], 'キボの育成ちょっと待ってください〜')
        self.assertTrue(res['borrowed_model'])
        self.assertEqual(res['glossary_hits'], 1)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]['model'], 'qwen-flash')
        self.assertIn('enable_thinking', calls[0])
        self.assertNotIn('enable_thinking', calls[1])
        self.assertIn('奇波 => キボ', calls[1]['messages'][1]['content'])
        # 严格不写入屏幕翻译 SQLite 缓存
        mock_put_batch.assert_not_called()
        # 成功后已写入会话短暂回显直替表
        self.assertEqual(
            clip_mod.lookup_clipboard_echo('キボの育成ちょっと待ってください〜'),
            '等下养一下奇波',
        )

    def test_ephemeral_echo_lookup_variants_prefix_ttl_and_clear(self):
        t0 = 1000.0
        clip_mod.record_clipboard_echo(
            'キボのダンジョン一緒に行きませんか？',
            '一起去打奇波副本吗？',
            now=t0,
        )
        # 1. 精确命中
        self.assertEqual(
            clip_mod.lookup_clipboard_echo('キボのダンジョン一緒に行きませんか？', now=t0 + 1),
            '一起去打奇波副本吗？',
        )
        # 2. 标点/空格抖动命中
        self.assertEqual(
            clip_mod.lookup_clipboard_echo('キボのダンジョン 一緒に行きませんか?', now=t0 + 2),
            '一起去打奇波副本吗？',
        )
        # 3. 假名去浊音命中（キボ -> キホ）
        self.assertEqual(
            clip_mod.lookup_clipboard_echo('キホのタンション一緒に行きませんか', now=t0 + 3),
            '一起去打奇波副本吗？',
        )
        # 4. 长句 OCR 轻度偏差模糊命中
        self.assertEqual(
            clip_mod.lookup_clipboard_echo('キボのダンジョン一緒に行きませんあ？', now=t0 + 4),
            '一起去打奇波副本吗？',
        )
        # 5. 游戏聊天昵称/频道冒号前缀保留
        self.assertEqual(
            clip_mod.lookup_clipboard_echo('[世界] FoxoPlayer：キボのダンジョン一緒に行きませんか？', now=t0 + 5),
            '[世界] FoxoPlayer：一起去打奇波副本吗？',
        )
        # 6. TTL 过期后不再命中
        self.assertIsNone(
            clip_mod.lookup_clipboard_echo(
                'キボのダンジョン一緒に行きませんか？',
                now=t0 + clip_mod.CLIPBOARD_ECHO_TTL_SEC + 10.0,
            )
        )
        # 7. clear 后立即清空
        clip_mod.record_clipboard_echo('おつかれさまでした！', '辛苦了！', now=t0)
        clip_mod.clear_clipboard_echo()
        self.assertIsNone(clip_mod.lookup_clipboard_echo('おつかれさまでした！', now=t0))
