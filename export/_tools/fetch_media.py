import json, os, sys, urllib.parse, urllib.request, hashlib
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/user/family-flow/export'
M = os.path.join(OUT, 'media'); f = os.path.join(M, '_remote_urls.json')
items = json.load(open(f, encoding='utf-8')); ok = fail = 0
for it in items:
    u = it['url']; full = u if u.startswith('http') else 'https://weflowz.co.il' + u
    p = urllib.parse.urlparse(full)
    path = urllib.parse.unquote(p.path).lstrip('/') or 'index'
    if p.query: path += '_' + hashlib.md5(p.query.encode()).hexdigest()[:8]
    rel = os.path.join('media', 'remote', p.netloc, path)
    try:
        req = urllib.request.Request(full, headers={'User-Agent': 'export-bot/1.0'})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read(); ct = r.headers.get('Content-Type', '')
        if not ct.startswith('image/') and not path.endswith('.svg'):
            it['download'] = {'status': 'skipped-not-image', 'content_type': ct}; fail += 1; continue
        if not os.path.splitext(path)[1]:
            ext = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp', 'image/gif': '.gif', 'image/avif': '.avif', 'image/svg+xml': '.svg'}.get(ct.split(';')[0].strip())
            if ext: rel += ext
        os.makedirs(os.path.dirname(os.path.join(OUT, rel)), exist_ok=True)
        open(os.path.join(OUT, rel), 'wb').write(data)
        it['download'] = {'status': 'ok', 'local_file': rel, 'bytes': len(data)}; ok += 1
    except Exception as e:
        it['download'] = {'status': 'failed', 'error': str(e)[:200]}; fail += 1
json.dump(items, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print({'ok': ok, 'failed_or_skipped': fail})
