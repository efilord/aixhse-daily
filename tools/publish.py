#!/usr/bin/env python3
"""Publish out/<key>/ as an orphan commit tagged p-<key> (and move branch `outbox` to it),
append the item to content/history.jsonl on main, prune package tags older than KEEP_DAYS.

  python3 tools/publish.py 2026-11-30-am

Only the package files are pushed (no QA frames). Media never enters `main`, so the repo stays small.
"""
import datetime as dt, json, os, re, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = 'efilord/aixhse-daily'
KEEP_DAYS = 10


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
    # 1) orphan commit with only the package files
    env = dict(os.environ, GIT_INDEX_FILE=tempfile.mktemp(prefix='idx'))
    git('--work-tree', pdir, 'add', '-A', '--', '.', ':!qa', env=env)
    tree = git('write-tree', env=env)
    commit = git('commit-tree', tree, '-m', f'package {key}', env=env)
    git('tag', '-f', f'p-{key}', commit)
    push('-f', 'origin', f'refs/tags/p-{key}', f'{commit}:refs/heads/outbox')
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
    # 3) prune old package tags
    cutoff = dt.date.today() - dt.timedelta(days=KEEP_DAYS)
    old = []
    for line in git('ls-remote', '--tags', 'origin', 'refs/tags/p-*').splitlines():
        m = re.search(r'refs/tags/p-(\d{4}-\d{2}-\d{2})-(am|pm)$', line)
        if m and dt.date.fromisoformat(m.group(1)) < cutoff:
            old.append(f'p-{m.group(1)}-{m.group(2)}')
    if old:
        push('origin', '--delete', *[f'refs/tags/{t}' for t in old])
    # 4) verify the public mirror serves it
    url = f'https://raw.githubusercontent.com/{REPO}/p-{key}/package.json'
    err = None
    for i in range(6):
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                got = json.loads(r.read().decode('utf-8'))
            if got.get('key') == key:
                print(json.dumps({'ok': True, 'tag': f'p-{key}', 'url': url, 'pruned': old}, ensure_ascii=False)); return
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(10)
    sys.exit(f'pushed, but {url} is not readable yet: {err}')


if __name__ == '__main__':
    main(sys.argv[1])
