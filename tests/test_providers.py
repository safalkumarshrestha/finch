"""Tests for multi-provider LLM connections (Ollama, Claude, Gemini, ChatGPT, and OpenAI-compatible)."""
import json
import secrets
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from finch import assistant
from finch.ai import providers as p

SECRET = secrets.token_hex(8)       # a new one each time, so no fixed one is in the code


class Config(unittest.TestCase):
    def test_save_and_load_roundtrip_and_summary(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'providers.json'
            data = p.load_config(path)
            self.assertEqual(data['active'], 'auto')
            self.assertEqual(p.active_summary(data), 'Auto AI')

            data['active'] = 'openai'
            data['providers']['openai']['api_key'] = SECRET
            data['providers']['openai']['model'] = 'gpt-4.1'
            p.save_config(data, path)

            loaded = p.load_config(path)
            self.assertEqual(loaded['active'], 'openai')
            self.assertEqual(loaded['providers']['openai']['api_key'], SECRET)
            self.assertEqual(p.active_summary(loaded), 'ChatGPT · gpt-4.1')

    def test_custom_provider_summary(self):
        data = p.default_config()
        data['active'] = 'other'
        data['providers']['other'].update(label='OpenRouter', model='anthropic/claude-sonnet-4')
        self.assertEqual(p.active_summary(data), 'OpenRouter · anthropic/claude-sonnet-4')


class ConnectionTests(unittest.TestCase):
    def test_ollama_discovery(self):
        with patch.object(p, '_http_json', return_value={'models': [{'name': 'qwen3.5:9b'}, {'name': 'llama3.2'}]}):
            ok, msg, models = p.test_connection('ollama', {'base_url': 'http://127.0.0.1:11434'})
        self.assertTrue(ok)
        self.assertIn('2 models', msg)
        self.assertEqual(models, ['qwen3.5:9b', 'llama3.2'])

    def test_missing_api_key_reports_clean_error(self):
        with patch.dict('os.environ', {}, clear=True):
            ok, msg, _ = p.test_connection('claude', {'api_key': ''})
        self.assertFalse(ok)
        self.assertIn('API key', msg)

    def test_gemini_discovery(self):
        payload = {'models': [
            {'name': 'models/gemini-2.5-flash', 'supportedGenerationMethods': ['generateContent']},
            {'name': 'models/embedding-001', 'supportedGenerationMethods': ['embedContent']},
        ]}
        with patch.object(p, '_http_json', return_value=payload):
            ok, msg, models = p.test_connection('gemini', {'api_key': SECRET})
        self.assertTrue(ok)
        self.assertEqual(models, ['gemini-2.5-flash'])

    def test_openai_compatible_discovery(self):
        with patch.object(p, '_http_json', return_value={'data': [{'id': 'gpt-4.1'}, {'id': 'gpt-4o'}]}):
            ok, msg, models = p.test_connection('other', {'base_url': 'https://api.groq.com/openai/v1', 'api_key': SECRET})
        self.assertTrue(ok)
        self.assertEqual(models, ['gpt-4.1', 'gpt-4o'])


class ToolAdapters(unittest.TestCase):
    def test_openai_tool_call_and_result_roundtrip(self):
        seen = []

        def fake_http(url, payload=None, headers=None, timeout=120):
            seen.append((url, payload, headers))
            return {
                'choices': [{'message': {'tool_calls': [{
                    'id': 'call_1',
                    'function': {'name': 'open_app', 'arguments': json.dumps({'app': 'notepad'})},
                }]}}],
                'usage': {'prompt_tokens': 100, 'completion_tokens': 20},
            }

        think = p.make_think('openai', {'base_url': 'https://api.openai.com/v1', 'api_key': SECRET, 'model': 'gpt-4.1'})
        history = [
            {'role': 'user', 'content': 'Open notepad'},
            {'role': 'assistant', 'content': [SimpleNamespace(type='tool_use', id='c0', name='propose_plan', input={'apps': ['notepad'], 'steps': ['Open'], 'result': 'Open'})]},
            {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 'c0', 'content': 'Approved.', 'is_error': False}]},
        ]
        with patch.object(p, '_http_json', fake_http):
            reason, calls, cost = think(history)
        self.assertEqual(reason, 'tool_use')
        self.assertEqual((calls[0].name, calls[0].input), ('open_app', {'app': 'notepad'}))
        self.assertGreater(cost, 0)
        self.assertEqual(seen[0][0], 'https://api.openai.com/v1/chat/completions')
        self.assertEqual(seen[0][1]['messages'][-1]['role'], 'tool')

    def test_gemini_tool_call_and_result_roundtrip(self):
        seen = []

        def fake_http(url, payload=None, headers=None, timeout=120):
            seen.append((url, payload))
            return {
                'candidates': [{'content': {'parts': [{'functionCall': {'name': 'finish', 'args': {'done': 'Opened', 'not_done': ''}}}]}}],
                'usageMetadata': {'promptTokenCount': 50, 'candidatesTokenCount': 10},
            }

        think = p.make_think('gemini', {'api_key': SECRET, 'model': 'gemini-2.5-flash'})
        history = [
            {'role': 'user', 'content': 'Open edge'},
            {'role': 'assistant', 'content': [SimpleNamespace(type='tool_use', id='1.0', name='open_app', input={'app': 'edge'})]},
            {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': '1.0', 'content': 'Opened', 'is_error': False}]},
        ]
        with patch.object(p, '_http_json', fake_http):
            reason, calls, cost = think(history)
        self.assertEqual(reason, 'tool_use')
        self.assertEqual((calls[0].name, calls[0].input), ('finish', {'done': 'Opened', 'not_done': ''}))
        self.assertIn('gemini-2.5-flash:generateContent?key=' + SECRET, seen[0][0])
        self.assertEqual(seen[0][1]['contents'][-1]['parts'][0]['functionResponse']['name'], 'open_app')

    def test_writer_for_builder_works_for_gemini_and_openai(self):
        with patch.object(p, '_http_json', return_value={'candidates': [{'content': {'parts': [{'text': '<h1>Hi</h1>'}]}}]}):
            w = p.make_writer('gemini', {'api_key': SECRET, 'model': 'gemini-2.5-flash'})
            self.assertEqual(w('make html')[0], '<h1>Hi</h1>')
            self.assertTrue(w.designer)

        with patch.object(p, '_http_json', return_value={'choices': [{'message': {'content': 'body{}'}}]}):
            w2 = p.make_writer('other', {'label': 'Groq', 'base_url': 'https://api.groq.com/openai/v1', 'api_key': SECRET, 'model': 'llama3'})
            self.assertEqual(w2('make css')[0], 'body{}')
            self.assertEqual(w2.name, 'groq')


if __name__ == '__main__':
    unittest.main()
