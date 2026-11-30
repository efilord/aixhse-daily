#!/usr/bin/env python3
"""Publish out/<key>/ into the rolling `outbox` branch, then log it in content/history.jsonl on main.

  python3 tools/publish.py 2026-11-30-am

`outbox` is a single orphan commit (force-pushed) that holds the packages of the last KEEP_DAYS days as
<key>/package.json + media, plus index.json. Old commits become unreachable, so media never piles up in
history and never enters `main`. n8n reads  raw.githubusercontent.com/efilord/aixhse-daily/outbox/<key>/package.json
(The session git proxy refuses tags and branch deletion; a force-pushed branch is allowed.)
"""
import datetime as dt, json, os, re, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = 'efilord/aixhse-daily'
KEEP_DAYS = 3


def git(*a, env=None, check=True, cwd=ROOT):
    r = subprocess.run(['git', *a], cwd=cwd, env=env, capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f'git {" ".join(a)} failed:\n{r.stderr}')
    return r.stdout.strip()


def push(*a):
    for i in range(3):
        r = subprocess.run(['git', '-c', 'push.negotiate=true', 'push', *a], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            return
        time.sleep(5 * (i + 1))
    sys.exit('push failed:\n' + r.stderr)


def main(key):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}-(am|pm)', key):
        sys.exit('key must look like 2026-11-30-am')
    pdir = os.path.join(ROOT, 'out', key)
    pkg = json.load(open(os.path.join(pdir, 'package.json'), encoding='utf-8'))
    # 1) rolling orphan commit on `outbox`: previous recent packages + this one
    env = dict(os.environ, GIT_INDEX_FILE=tempfile.mktemp(prefix='idx'))
    keep_from = (dt.date.fromisoformat(key[:10]) - dt.timedelta(days=KEEP_DAYS)).isoformat()
    prev = subprocess.run(['git', 'fetch', '-q', '--depth=1', 'origin', '+refs/heads/outbox:refs/remotes/origin/outbox'],
                          cwd=ROOT, capture_output=True, text=True).returncode == 0
    keys = set()
    if prev:
        git('read-tree', 'origin/outbox', env=env)
        for name in git('ls-tree', '--name-only', 'origin/outbox').splitlines():
            stale = not re.fullmatch(r'\d{4}-\d{2}-\d{2}-(am|pm)', name) or name[:10] < keep_from or name == key
            if stale:
                git('rm', '-r', '-q', '--cached', '--ignore-unmatch', name, env=env)
            else:
                keys.add(name)
    git('--work-tree', os.path.join(ROOT, 'out'), 'add', '-f', '--', key, f':!{key}/qa', f':!{key}/sheet.jpg', env=env)
    keys.add(key)
    index = {'keys': sorted(keys), 'latest': key, 'updated': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
    blob = subprocess.run(['git', 'hash-object', '-w', '--stdin'], cwd=ROOT, input=json.dumps(index, ensure_ascii=False, indent=1),
                          capture_output=True, text=True, check=True).stdout.strip()
    git('update-index', '--add', '--cacheinfo', f'100644,{blob},index.json', env=env)
    tree = git('write-tree', env=env)
    commit = git('commit-tree', tree, '-m', f'outbox: {key}', env=env)
    push('-f', 'origin', f'{commit}:refs/heads/outbox')
    # 2) history on main
    git('fetch', '--depth=20', 'origin', 'main')
    git('checkout', '-q', 'main'); git('reset', '-q', '--keep', 'origin/main', check=False)
    hist = os.path.join(ROOT, 'content', 'history.jsonl')
    draft = json.load(open(os.path.join(pdir, 'draft.json'), encoding='utf-8'))
    row = {'key': key, 'type': pkg['type'], 'topic_id': draft.get('topic_id', ''), 'title': pkg['admin_summary'],
           'sources': [s['u'] for s in pkg['sources']], 'published_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
    lines = [l for l in open(hist, encoding='utf-8').read().splitlines() if l.strip()] if os.path.exists(hist) else []
    lines = [l for l in lines if json.loads(l).get('key') != key] + [json.dumps(row, ensure_ascii=False)]
    open(hist, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    drafts = os.path.join(ROOT, 'drafts', f'{key}.json')
    git('add', 'content/history.jsonl', *( [drafts] if os.path.exists(drafts) else []))
    if git('status', '--porcelain', '--', 'content/history.jsonl', 'drafts'):
        git('commit', '-q', '-m', f'history: {key} ({pkg["type"]})')
        push('origin', 'HEAD:main')
    # 4) verify the public mirror serves it
    url = f'https://raw.githubusercontent.com/{REPO}/outbox/{key}/package.json'
    err = None
    for i in range(6):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                got = json.loads(r.read().decode('utf-8'))
            if got.get('key') == key:
                print(json.dumps({'ok': True, 'url': url, 'outbox_keys': sorted(keys)}, ensure_ascii=False)); return
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(10)
    sys.exit(f'pushed, but {url} is not readable yet: {err}')


if __name__ == '__main__':
    main(sys.argv[1])
