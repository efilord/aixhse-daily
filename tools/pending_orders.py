#!/usr/bin/env python3
"""List on-demand orders waiting in the `outbox` branch (order.json present, no package.json / status.json yet).

  python3 tools/pending_orders.py        -> JSON list, oldest first; empty list = nothing to do
"""
import json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEY = re.compile(r'^\d{4}-\d{2}-\d{2}-r\d{6}$')


def git(*a):
    r = subprocess.run(['git', *a], cwd=ROOT, capture_output=True, text=True)
    return r.returncode, r.stdout


rc, _ = git('fetch', '-q', '--depth=1', 'origin', '+refs/heads/outbox:refs/remotes/origin/outbox')
if rc:
    print('[]'); sys.exit(0)
_, tree = git('ls-tree', '-r', '--name-only', 'origin/outbox')
files = set(tree.split())
out = []
for f in sorted(files):
    k = f.split('/')[0]
    if f == f'{k}/order.json' and KEY.match(k) and f'{k}/status.json' not in files and f'{k}/package.json' not in files:
        _, raw = git('show', f'origin/outbox:{f}')
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if o.get('key') == k and o.get('type') in ('news', 'reel', 'quiz'):
            out.append({'type': o['type'], 'key': k, 'topic': str(o.get('topic', ''))[:200]})
print(json.dumps(out, ensure_ascii=False, indent=1))
