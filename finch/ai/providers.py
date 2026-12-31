"""Connect and manage LLM providers (Ollama, Claude, Gemini, ChatGPT/OpenAI, and OpenAI-compatible).

Settings are stored locally on this PC in ~/.finch/providers.json. API keys stay on this PC
and are never logged or bundled into shared executables.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from types import SimpleNamespace

from finch import assistant
from finch.ai import brain

CONFIG = Path.home() / '.finch' / 'providers.json'

PRESETS = {
    'auto': {
        'label': 'Auto',
        'subtitle': 'Use saved key or local Ollama',
        'base_url': '',
        'model': '',
        'env': '',
        'needs_key': False,
        'models': [],
    },
    'ollama': {
        'label': 'Ollama (Local)',
        'subtitle': 'Runs privately on this PC (127.0.0.1)',
        'base_url': 'http://127.0.0.1:11434',
        'model': 'qwen3.5:9b',
        'env': '',
        'needs_key': False,
        'models': ['qwen3.5:9b', 'qwen3.5:4b', 'qwen2.5:14b', 'llama3.2'],
    },
    'claude': {
        'label': 'Claude (Anthropic)',
        'subtitle': 'Anthropic Messages API',
        'base_url': 'https://api.anthropic.com',
        'model': 'claude-sonnet-4-6',
        'env': 'ANTHROPIC_API_KEY',
        'needs_key': True,
        'models': ['claude-sonnet-4-6', 'claude-opus-4-6', 'claude-haiku-4-5'],
    },
    'gemini': {
        'label': 'Gemini (Google)',
        'subtitle': 'Google AI Studio / Gemini API',
        'base_url': 'https://generativelanguage.googleapis.com/v1beta',
        'model': 'gemini-2.5-flash',
        'env': 'GEMINI_API_KEY',
        'needs_key': True,
        'models': ['gemini-2.5-flash', 'gemini-2.5-pro', 'gemini-2.0-flash'],
    },
    'openai': {
        'label': 'ChatGPT (OpenAI)',
        'subtitle': 'OpenAI Chat Completions API',
        'base_url': 'https://api.openai.com/v1',
        'model': 'gpt-4.1',
        'env': 'OPENAI_API_KEY',
        'needs_key': True,
        'models': ['gpt-4.1', 'gpt-4o', 'o4-mini'],
    },
    'other': {
        'label': 'Other (OpenAI-compatible)',
        'subtitle': 'OpenRouter, Groq, LM Studio, vLLM, or custom URL',
        'base_url': 'https://openrouter.ai/api/v1',
        'model': '',
        'env': '',
        'needs_key': False,
        'models': [],
    },
}


def default_config():
    return {
        'active': 'auto',
        'providers': {
            pid: {
                'label': p['label'],
                'base_url': p['base_url'],
                'model': p['model'],
                'api_key': '',
            }
            for pid, p in PRESETS.items() if pid != 'auto'
        },
    }


def load_config(path=None):
    target = path or CONFIG
    data = default_config()
    if target.exists():
        try:
            saved = json.loads(target.read_text(encoding='utf-8'))
            if isinstance(saved, dict):
                if saved.get('active') in PRESETS:
                    data['active'] = saved['active']
                for pid, vals in (saved.get('providers') or {}).items():
                    if pid in data['providers'] and isinstance(vals, dict):
                        for key in ('label', 'base_url', 'model', 'api_key'):
                            if isinstance(vals.get(key), str):
                                data['providers'][pid][key] = vals[key]
        except (OSError, ValueError):
            pass
    return data


def save_config(data, path=None):
    target = path or CONFIG
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2), encoding='utf-8')
    if os.name != 'nt':
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
    return target


def effective_key(pid, cfg):
    key = (cfg.get('api_key') or '').strip()
    if key:
        return key
    env = PRESETS.get(pid, {}).get('env', '')
    return os.environ.get(env, '').strip() if env else ''


def active_summary(data=None):
    """Short human-readable pill label for the active provider."""
    data = data or load_config()
    active = data.get('active', 'auto')
    if active == 'auto':
        return 'Auto AI'
    cfg = data.get('providers', {}).get(active, {})
    name = (cfg.get('label') or PRESETS[active]['label']).split(' (')[0]
    model = (cfg.get('model') or PRESETS[active]['model']).strip()
    if active == 'other' and cfg.get('label'):
        name = cfg['label'].strip()
    return f'{name} · {model}' if model else name


def _http_json(url, payload=None, headers=None, timeout=30):
    raw = json.dumps(payload).encode('utf-8') if payload is not None else None
    hdrs = {'Accept': 'application/json', **(headers or {})}
    if raw is not None:
        hdrs.setdefault('Content-Type', 'application/json')
    req = urllib.request.Request(url, data=raw, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as e:
        detail = e.read().decode('utf-8', 'replace')[:240]
        try:
            parsed = json.loads(detail)
            msg = parsed.get('error', {}).get('message') or parsed.get('message') or detail
        except ValueError:
            msg = detail
        raise assistant.Stop(f'API error ({e.code}): {msg}') from None
    except urllib.error.URLError as e:
        raise assistant.Stop(f'Could not connect: {e.reason}') from None
    except OSError as e:
        raise assistant.Stop(f'Connection error: {e}') from None


def test_connection(pid, cfg):
    """Check whether a provider is reachable and return (ok, message, discovered_models)."""
    base = (cfg.get('base_url') or PRESETS.get(pid, {}).get('base_url', '')).strip().rstrip('/')
    key = effective_key(pid, cfg)

    if pid == 'auto':
        if assistant.signed_in():
            return True, 'Ready · Using Claude key from environment.', []
        for candidate in ('claude', 'openai', 'gemini'):
            if effective_key(candidate, cfg.get(candidate, {})):
                return True, f'Ready · Will use {PRESETS[candidate]["label"]}.', []
        return test_connection('ollama', cfg.get('ollama', PRESETS['ollama']))

    try:
        if pid == 'ollama':
            url = (base or 'http://127.0.0.1:11434') + '/api/tags'
            data = _http_json(url, timeout=6)
            models = [m['name'] for m in data.get('models', []) if m.get('name')]
            if not models:
                return True, 'Ollama is running, but no models are installed yet.', []
            return True, f'Connected · {len(models)} model{"s" if len(models) != 1 else ""} found.', models

        if PRESETS[pid]['needs_key'] and not key:
            return False, f'Enter an API key (or set {PRESETS[pid]["env"]}).', PRESETS[pid]['models']

        if pid == 'claude':
            url = (base or 'https://api.anthropic.com') + '/v1/models'
            data = _http_json(url, headers={'x-api-key': key, 'anthropic-version': '2023-06-01'}, timeout=10)
            models = [m['id'] for m in data.get('data', []) if m.get('id')]
            return True, f'Connected · {len(models) or "Claude"} models ready.', models or PRESETS['claude']['models']

        if pid == 'gemini':
            root = base or 'https://generativelanguage.googleapis.com/v1beta'
            url = f'{root}/models?key={urllib.parse.quote(key)}'
            data = _http_json(url, timeout=10)
            models = [m['name'].removeprefix('models/') for m in data.get('models', [])
                      if 'generateContent' in m.get('supportedGenerationMethods', [])]
            return True, f'Connected · {len(models) or "Gemini"} models ready.', models or PRESETS['gemini']['models']

        # openai / other (OpenAI-compatible)
        if not base:
            return False, 'Enter a base URL (for example https://api.openai.com/v1).', []
        hdrs = {'Authorization': f'Bearer {key}'} if key else {}
        data = _http_json(f'{base}/models', headers=hdrs, timeout=10)
        models = [m['id'] for m in data.get('data', []) if m.get('id')]
        return True, f'Connected · {len(models)} models listed.' if models else 'Connected.', models
    except assistant.Stop as e:
        return False, str(e), PRESETS.get(pid, {}).get('models', [])


def _openai_messages(messages):
    out = [{'role': 'system', 'content': assistant.SYSTEM}]
    for m in messages:
        c = m['content']
        if isinstance(c, str):
            out.append({'role': m['role'], 'content': c})
        elif m['role'] == 'assistant':
            calls = [{'id': b.id, 'type': 'function', 'function': {'name': b.name, 'arguments': json.dumps(b.input)}}
                     for b in c if getattr(b, 'type', None) == 'tool_use']
            texts = ' '.join(b.text for b in c if getattr(b, 'type', None) == 'text').strip()
            msg = {'role': 'assistant', 'content': texts or None}
            if calls:
                msg['tool_calls'] = calls
            out.append(msg)
        else:
            for r in c:
                out.append({
                    'role': 'tool',
                    'tool_call_id': r['tool_use_id'],
                    'content': ('ERROR: ' if r.get('is_error') else '') + str(r['content']),
                })
    return out


def _openai_think(base_url, api_key, model):
    tools = [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'], 'parameters': t['input_schema']}}
             for t in assistant.TOOLS]
    headers = {'Authorization': f'Bearer {api_key}'} if api_key else {}
    url = base_url.rstrip('/') + '/chat/completions'

    def think(messages):
        body = {'model': model, 'messages': _openai_messages(messages), 'tools': tools, 'tool_choice': 'auto'}
        data = _http_json(url, payload=body, headers=headers, timeout=120)
        choice = (data.get('choices') or [{}])[0]
        msg = choice.get('message') or {}
        tool_calls = msg.get('tool_calls') or []
        usage = data.get('usage') or {}
        cost = ((usage.get('prompt_tokens') or 0) * 2 + (usage.get('completion_tokens') or 0) * 8) / 1e6
        if tool_calls:
            calls = []
            for tc in tool_calls:
                fn = tc.get('function') or {}
                try:
                    args = json.loads(fn.get('arguments') or '{}')
                except ValueError:
                    args = {}
                calls.append(SimpleNamespace(type='tool_use', id=tc.get('id') or fn.get('name', 'call'),
                                             name=fn.get('name', ''), input=args))
            return 'tool_use', calls, cost
        return 'end_turn', [SimpleNamespace(type='text', text=msg.get('content') or '')], cost

    return think


def _gemini_messages(messages):
    id_to_name = {}
    contents = []
    for m in messages:
        c = m['content']
        if isinstance(c, str):
            contents.append({'role': 'user', 'parts': [{'text': c}]})
        elif m['role'] == 'assistant':
            parts = []
            for b in c:
                if getattr(b, 'type', None) == 'tool_use':
                    id_to_name[b.id] = b.name
                    parts.append({'functionCall': {'name': b.name, 'args': b.input}})
                elif getattr(b, 'type', None) == 'text' and b.text:
                    parts.append({'text': b.text})
            if parts:
                contents.append({'role': 'model', 'parts': parts})
        else:
            parts = []
            for r in c:
                name = id_to_name.get(r['tool_use_id'], 'tool')
                parts.append({'functionResponse': {
                    'name': name,
                    'response': {'result': str(r['content']), 'is_error': bool(r.get('is_error'))},
                }})
            if parts:
                contents.append({'role': 'user', 'parts': parts})
    return contents


def _gemini_think(base_url, api_key, model):
    tools = [{'functionDeclarations': [
        {'name': t['name'], 'description': t['description'], 'parameters': t['input_schema']} for t in assistant.TOOLS
    ]}]
    root = base_url.rstrip('/') or 'https://generativelanguage.googleapis.com/v1beta'
    url = f'{root}/models/{urllib.parse.quote(model)}:generateContent?key={urllib.parse.quote(api_key)}'

    def think(messages):
        body = {'systemInstruction': {'parts': [{'text': assistant.SYSTEM}]},
                'contents': _gemini_messages(messages),
                'tools': tools}
        data = _http_json(url, payload=body, timeout=120)
        cand = (data.get('candidates') or [{}])[0]
        parts = (cand.get('content') or {}).get('parts') or []
        usage = data.get('usageMetadata') or {}
        cost = ((usage.get('promptTokenCount') or 0) * 0.3 + (usage.get('candidatesTokenCount') or 0) * 2.5) / 1e6
        calls, texts = [], []
        for i, part in enumerate(parts):
            if 'functionCall' in part:
                fc = part['functionCall']
                calls.append(SimpleNamespace(type='tool_use', id=f'{len(messages)}.{i}',
                                             name=fc.get('name', ''), input=fc.get('args') or {}))
            elif part.get('text'):
                texts.append(SimpleNamespace(type='text', text=part['text']))
        if calls:
            return 'tool_use', calls, cost
        return 'end_turn', texts, cost

    return think


def _claude_think(base_url, api_key, model):
    import anthropic
    kwargs = {'api_key': api_key, 'timeout': 120}
    if base_url and base_url.rstrip('/') != 'https://api.anthropic.com':
        kwargs['base_url'] = base_url.rstrip('/')
    client = anthropic.Anthropic(**kwargs)
    tools = [{k: t[k] for k in ('name', 'description', 'input_schema')} for t in assistant.TOOLS]

    def think(messages):
        try:
            r = client.messages.create(model=model, max_tokens=8192, system=assistant.SYSTEM,
                                       tools=tools, messages=messages)
        except anthropic.AuthenticationError:
            raise assistant.Stop('Claude did not accept the API key.') from None
        except anthropic.RateLimitError:
            raise assistant.Stop('Claude is busy or your usage limit was reached. Try again later.') from None
        except anthropic.APIStatusError as e:
            raise assistant.Stop(f'Claude returned an error: {e.message}') from None
        except anthropic.APIConnectionError:
            raise assistant.Stop('Could not reach Claude. Check your internet connection.') from None
        u = r.usage
        cost = (u.input_tokens * 3 + u.output_tokens * 15) / 1e6
        return r.stop_reason, r.content, cost

    return think


def make_think(pid, cfg, shared=False):
    """Build a think(messages) callable for the selected provider."""
    base = (cfg.get('base_url') or PRESETS.get(pid, {}).get('base_url', '')).strip()
    model = (cfg.get('model') or PRESETS.get(pid, {}).get('model', '')).strip()
    key = effective_key(pid, cfg)

    if pid == 'ollama':
        if base:
            brain.SERVER = base.rstrip('/') + '/api/'
        return brain.Brain(model=model or None)
    if pid == 'claude':
        if not key:
            raise assistant.Stop('Add your Claude API key in AI Connections first.')
        return _claude_think(base, key, model or PRESETS['claude']['model'])
    if pid == 'gemini':
        if not key:
            raise assistant.Stop('Add your Gemini API key in AI Connections first.')
        return _gemini_think(base, key, model or PRESETS['gemini']['model'])
    if pid in ('openai', 'other'):
        if not base:
            raise assistant.Stop('Set a Base URL in AI Connections first.')
        if PRESETS[pid]['needs_key'] and not key:
            raise assistant.Stop('Add your OpenAI API key in AI Connections first.')
        if not model:
            raise assistant.Stop('Enter a model name in AI Connections first.')
        return _openai_think(base, key, model)
    raise assistant.Stop(f'Unknown provider: {pid}')


def make_writer(pid, cfg):
    """Build a builder/looks writer(prompt) -> (reply, tokens) for the selected provider, or None for Auto."""
    if pid == 'auto':
        return None
    base = (cfg.get('base_url') or PRESETS.get(pid, {}).get('base_url', '')).strip()
    model = (cfg.get('model') or PRESETS.get(pid, {}).get('model', '')).strip()
    key = effective_key(pid, cfg)

    if pid == 'ollama':
        if base:
            brain.SERVER = base.rstrip('/') + '/api/'
        from finch.websites import builder
        return builder.Local(model or None)

    if pid == 'claude':
        if not key:
            raise assistant.Stop('Add your Claude API key in AI Connections first.')
        import anthropic
        kwargs = {'api_key': key, 'timeout': 180}
        if base and base.rstrip('/') != 'https://api.anthropic.com':
            kwargs['base_url'] = base.rstrip('/')
        client = anthropic.Anthropic(**kwargs)

        def write(prompt):
            r = client.messages.create(model=model or PRESETS['claude']['model'], max_tokens=4096,
                                       messages=[{'role': 'user', 'content': prompt}])
            text = ''.join(getattr(b, 'text', '') for b in r.content)
            return text, getattr(r.usage, 'output_tokens', len(text) // 4)
        write.name, write.designer = 'claude', True
        return write

    if pid == 'gemini':
        if not key:
            raise assistant.Stop('Add your Gemini API key in AI Connections first.')
        root = base.rstrip('/') or 'https://generativelanguage.googleapis.com/v1beta'
        m = model or PRESETS['gemini']['model']
        url = f'{root}/models/{urllib.parse.quote(m)}:generateContent?key={urllib.parse.quote(key)}'

        def write(prompt):
            data = _http_json(url, payload={'contents': [{'parts': [{'text': prompt}]}]}, timeout=180)
            pieces = (data.get('candidates') or [{}])[0].get('content', {}).get('parts', [])
            text = ''.join(p.get('text', '') for p in pieces)
            return text, (data.get('usageMetadata') or {}).get('candidatesTokenCount', len(text) // 4)
        write.name, write.designer = 'gemini', True
        return write

    if pid in ('openai', 'other'):
        if not base or not model:
            raise assistant.Stop('Set both Base URL and Model in AI Connections first.')
        if PRESETS[pid]['needs_key'] and not key:
            raise assistant.Stop('Add your OpenAI API key in AI Connections first.')
        url = base.rstrip('/') + '/chat/completions'
        headers = {'Authorization': f'Bearer {key}'} if key else {}

        def write(prompt):
            data = _http_json(url, payload={'model': model, 'messages': [{'role': 'user', 'content': prompt}]},
                              headers=headers, timeout=180)
            text = ((data.get('choices') or [{}])[0].get('message') or {}).get('content') or ''
            return text, (data.get('usage') or {}).get('completion_tokens', len(text) // 4)
        write.name = 'chatgpt' if pid == 'openai' else (cfg.get('label') or 'custom').lower().split()[0]
        write.designer = True
        return write

    return None
