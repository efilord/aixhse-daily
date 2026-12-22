#!/usr/bin/env python3
"""Publish out/<key>/ into the rolling `outbox` branch, then log it in content/history.jsonl on main.

  python3 tools/publish.py 2026-11-30-am
  python3 tools/publish.py 2026-11-30-r153207 --fail "why nothing was published"   (on-demand: tell n8n it failed)

`outbox` is a single orphan commit (force-pushed) that holds the packages of the last KEEP_DAYS days as
<key>/package.json + media, plus index.json. Old commits become unreachable, so media never piles up in
history and never enters `main`. n8n reads  raw.githubusercontent.com/efilord/aixhse-daily/outbox/<key>/package.json
(The session git proxy refuses tags and branch deletion; a force-pushed branch is allowed.)
"""
import datetime as dt, json, os, re, subprocess, sys, tempfile, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = 'efilord/aixhse-daily'
KEEP_DAYS = 3
KEY_RE = r'\d{4}-\d{2}-\d{2}-(am|pm|r\d{6})'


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


def outbox_commit(key, keys_out):
    """Build the rolling outbox tree (recent packages + this key) and force-push it with a lease, so a
    concurrent publish is never silently overwritten. Returns the set of keys now in the outbox."""
    for attempt in range(4):
        env = dict(os.environ, GIT_INDEX_FILE=tempfile.mktemp(prefix='idx'))
        keep_from = (dt.date.fromisoformat(key[:10]) - dt.timedelta(days=KEEP_DAYS)).isoformat()
        prev = subprocess.run(['git', 'fetch', '-q', '--depth=1', 'origin', '+refs/heads/outbox:refs/remotes/origin/outbox'],
                              cwd=ROOT, capture_output=True, text=True).returncode == 0
        keys, lease = set(), ''
        if prev:
            lease = git('rev-parse', 'origin/outbox')
            git('read-tree', 'origin/outbox', env=env)
            for name in git('ls-tree', '--name-only', 'origin/outbox').splitlines():
                stale = not re.fullmatch(KEY_RE, name) or name[:10] < keep_from or name == key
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
        lease_arg = f'--force-with-lease=refs/heads/outbox:{lease}' if lease else '--force'
        r = subprocess.run(['git', '-c', 'push.negotiate=true', 'push', lease_arg, 'origin', f'{commit}:refs/heads/outbox'],
                           cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            keys_out.update(keys); return
        time.sleep(5 + 5 * attempt)            # someone else published meanwhile: rebuild on top of theirs
    sys.exit('outbox push failed:\n' + r.stderr)


def verify(url, check):
    err = None
    for _ in range(6):
        try:
            with urllib.request.urlopen(f'{url}?t={int(time.time())}', timeout=20) as r:
                got = json.loads(r.read().decode('utf-8'))
            if check(got):
                return
        except Exception as e:  # noqa: BLE001
            err = e
        time.sleep(10)
    sys.exit(f'pushed, but {url} is not readable yet: {err}')


def main(key, fail=None):
    if not re.fullmatch(KEY_RE, key):
        sys.exit('key must look like 2026-11-30-am or 2026-11-30-r153207')
    pdir = os.path.join(ROOT, 'out', key)
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    keys = set()
    if fail is not None:                       # on-demand request that could not be built: publish only a status marker
        os.makedirs(pdir, exist_ok=True)
        for f in os.listdir(pdir):
            if f != 'status.json' and os.path.isfile(os.path.join(pdir, f)):
                os.remove(os.path.join(pdir, f))
        json.dump({'ok': False, 'key': key, 'reason': str(fail)[:300], 'at': now},
                  open(os.path.join(pdir, 'status.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        outbox_commit(key, keys)
        url = f'https://raw.githubusercontent.com/{REPO}/outbox/{key}/status.json'
        verify(url, lambda g: g.get('key') == key)
        print(json.dumps({'ok': True, 'failed_marker': url}, ensure_ascii=False)); return
    pkg = json.load(open(os.path.join(pdir, 'package.json'), encoding='utf-8'))
    json.dump({'ok': True, 'key': key, 'type': pkg['type'], 'title': pkg.get('admin_summary', ''), 'at': now},
              open(os.path.join(pdir, 'status.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    # 1) rolling orphan commit on `outbox`: previous recent packages + this one
    outbox_commit(key, keys)
    # 2) history on main (rebuilt on the newest main if another run pushed meanwhile)
    draft = json.load(open(os.path.join(pdir, 'draft.json'), encoding='utf-8'))
    row = {'key': key, 'type': pkg['type'], 'topic_id': draft.get('topic_id', ''), 'title': pkg['admin_summary'],
           'sources': [s['u'] for s in pkg['sources']], 'published_at': now}
    if pkg.get('theme'):
        row['theme'] = pkg['theme']
    hist = os.path.join(ROOT, 'content', 'history.jsonl')
    drafts = os.path.join(ROOT, 'drafts', f'{key}.json')
    saved_draft = open(drafts, encoding='utf-8').read() if os.path.exists(drafts) else None
    for attempt in range(4):
        git('fetch', '-q', '--depth=20', 'origin', 'main')
        git('checkout', '-q', 'main'); git('reset', '-q', '--hard', 'origin/main')
        lines = [l for l in open(hist, encoding='utf-8').read().splitlines() if l.strip()] if os.path.exists(hist) else []
        lines = [l for l in lines if json.loads(l).get('key') != key] + [json.dumps(row, ensure_ascii=False)]
        open(hist, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        if saved_draft is not None:
            os.makedirs(os.path.dirname(drafts), exist_ok=True); open(drafts, 'w', encoding='utf-8').write(saved_draft)
        git('add', 'content/history.jsonl', *([drafts] if saved_draft is not None else []))
        if not git('status', '--porcelain', '--', 'content/history.jsonl', 'drafts'):
            break
        git('commit', '-q', '-m', f'history: {key} ({pkg["type"]})')
        r = subprocess.run(['git', '-c', 'push.negotiate=true', 'push', 'origin', 'HEAD:main'], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            break
        time.sleep(5 + 5 * attempt)
    else:
        print('warning: history push failed; the package itself is published', file=sys.stderr)
    # 3) verify the public mirror serves it
    url = f'https://raw.githubusercontent.com/{REPO}/outbox/{key}/package.json'
    verify(url, lambda g: g.get('key') == key)
    print(json.dumps({'ok': True, 'url': url, 'outbox_keys': sorted(keys)}, ensure_ascii=False))


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument('key'); ap.add_argument('--fail', metavar='REASON')
    a = ap.parse_args()
    main(a.key, a.fail)
