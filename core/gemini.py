import re
import json
import requests

BASE = 'https://generativelanguage.googleapis.com/v1beta'


class GeminiError(Exception):
    pass


def _err(r):
    try:
        msg = r.json().get('error', {}).get('message', '')
    except Exception:
        msg = r.text[:120]
    c = r.status_code
    if c in (400, 403) and ('API key' in msg or 'api key' in msg or c == 403):
        return 'API key galat ya blocked lag rahi hai, Settings me check karo'
    if c == 404:
        return 'ye model ab available nahi hai - Settings me "Refresh models" dabao'
    if c == 429:
        return 'API limit ho gayi, thodi der baad try karo'
    return f'Gemini error {c}: {msg[:100]}'


def _post(model, key, body):
    if not key:
        raise GeminiError('API key missing - Settings me daalo')
    try:
        r = requests.post(f'{BASE}/models/{model}:generateContent',
                          headers={'x-goog-api-key': key, 'Content-Type': 'application/json'},
                          json=body, timeout=60)
    except requests.RequestException:
        raise GeminiError('internet connection check karo')
    if r.status_code != 200:
        raise GeminiError(_err(r))
    try:
        parts = r.json()['candidates'][0]['content']['parts']
        return ''.join(p.get('text', '') for p in parts).strip()
    except (KeyError, IndexError, ValueError):
        raise GeminiError('jawab khaali aaya (shayad safety filter)')


def chat(model, key, system, msgs):
    msgs = list(msgs)
    while msgs and msgs[0][0] != 'user':
        msgs.pop(0)
    contents = [{'role': r, 'parts': [{'text': c}]} for r, c in msgs]
    body = {'systemInstruction': {'parts': [{'text': system}]}, 'contents': contents}
    return _post(model, key, body)


def generate(model, key, prompt, system=None, json_mode=False):
    body = {'contents': [{'role': 'user', 'parts': [{'text': prompt}]}]}
    if system:
        body['systemInstruction'] = {'parts': [{'text': system}]}
    if json_mode:
        body['generationConfig'] = {'responseMimeType': 'application/json'}
    return _post(model, key, body)


def parse_json(text):
    text = re.sub(r'^```(?:json)?|```$', '', text.strip(), flags=re.M).strip()
    m = re.search(r'\{.*\}', text, re.S)
    if not m:
        raise GeminiError('JSON samajh nahi aaya')
    return json.loads(m.group(0))


def list_models(key):
    if not key:
        raise GeminiError('API key missing - Settings me daalo')
    try:
        r = requests.get(f'{BASE}/models', params={'pageSize': 100},
                         headers={'x-goog-api-key': key}, timeout=30)
    except requests.RequestException:
        raise GeminiError('internet connection check karo')
    if r.status_code != 200:
        raise GeminiError(_err(r))
    out = []
    for m in r.json().get('models', []):
        if 'generateContent' in m.get('supportedGenerationMethods', []):
            n = m['name'].replace('models/', '')
            if n.startswith('gemini'):
                out.append(n)
    return sorted(out)
