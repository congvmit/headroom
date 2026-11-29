#!/usr/bin/env python3
"""Send a minimal smoke request through Headroom using existing Codex login.
Never print or persist credentials. Requires the Headroom environment's requests.
"""
import json
from pathlib import Path
import requests
import tomllib

codex_dir = Path.home() / '.codex'
config = tomllib.loads((codex_dir / 'config.toml').read_text())
auth = json.loads((codex_dir / 'auth.json').read_text())
tokens = auth.get('tokens') or {}
access_token = tokens.get('access_token')
if not access_token:
    raise SystemExit('No file-backed ChatGPT login found. Run codex login first.')
headers = {'Authorization': 'Bearer ' + access_token, 'Content-Type': 'application/json'}
if tokens.get('account_id'):
    headers['ChatGPT-Account-ID'] = tokens['account_id']
payload = {
    'model': config['model'],
    'instructions': 'You are running a connectivity check. Follow the user instruction exactly.',
    'input': [{'role': 'user', 'content': [{'type': 'input_text', 'text': 'Reply exactly HEADROOM_OK'}]}],
    'store': False,
    'stream': True,
}
with requests.post('http://127.0.0.1:8787/v1/responses', headers=headers,
                   json=payload, stream=True, timeout=(10, 90)) as response:
    print('HTTP status:', response.status_code)
    if response.status_code != 200:
        raise SystemExit('Proxy request failed; inspect local Headroom logs.')
    output = []
    completed = False
    for line in response.iter_lines():
        if not line.startswith(b'data: '):
            continue
        data = line[6:]
        if data == b'[DONE]':
            continue
        event = json.loads(data)
        if event.get('type') == 'response.output_text.delta':
            output.append(event.get('delta', ''))
        if event.get('type') == 'response.completed':
            completed = True
        if event.get('type') in ('error', 'response.failed'):
            raise SystemExit('Upstream reported a failure; inspect local Headroom logs.')
    result = ''.join(output).strip()
    print('Response:', result)
    print('Completed:', completed)
    if result != 'HEADROOM_OK' or not completed:
        raise SystemExit('Unexpected response.')
