#!/usr/bin/env python3
"""
Read-only export of ONE business (family_groups row) with all of its data, for migration to OneFlow Pro.

Usage (run from export/_tools):
  1) find the business + list what will be exported (no data written except _inventory.json):
       python export_business.py <out_dir> --name "הסושי של מרים" --inventory
  2) full export:
       python export_business.py <out_dir> --id <group_id>
     then:  python fetch_media.py <out_dir>

How tables are found (no hard-coded list):
  level 1  - every table with a column that points at family_groups (declared FK, or a column named
             group_id / business_group_id / family_group_id / owner_group_id / business_id / family_id)
  level 2+ - every table that points at a level-1 (or deeper) table, by declared FK, or by a column
             named <x>_id when a matching table (<prefix>_<x>s / <x>s ...) is already included
             ("name-match" links are listed in the inventory so they can be reviewed)

Safety:
  - SELECT only, READ ONLY + REPEATABLE READ transaction (one consistent snapshot), rollback at end
  - never exported: passwords, tokens, secrets, API keys, OTPs, sessions, password-reset / SSO tables
  - real ids are kept (no masking) so relations stay intact
  - refuses to write inside the git repo (the output contains personal data)
"""
import os, sys, re, json, base64, hashlib, decimal, datetime, uuid, argparse
import psycopg2, psycopg2.extras, psycopg2.extensions

ap = argparse.ArgumentParser()
ap.add_argument('out')
ap.add_argument('--name'); ap.add_argument('--id', type=int)
ap.add_argument('--inventory', action='store_true')
ap.add_argument('--max-depth', type=int, default=3)
ap.add_argument('--exclude', default='', help='comma-separated tables to leave out (after reviewing the inventory)')
ap.add_argument('--manifest', action='store_true', help='only (re)write _manifest.json (SHA-256 of every file). Run after fetch_media.py')
A = ap.parse_args()

if A.manifest:
    root = os.path.abspath(A.out); man = {}
    for dp, _, fs in os.walk(root):
        for fn in fs:
            if fn == '_manifest.json' and dp == root: continue
            fp = os.path.join(dp, fn); h = hashlib.sha256()
            with open(fp, 'rb') as f:
                for ch in iter(lambda: f.read(1 << 20), b''): h.update(ch)
            man[os.path.relpath(fp, root).replace(os.sep, '/')] = {'sha256': h.hexdigest(), 'bytes': os.path.getsize(fp)}
    json.dump(dict(sorted(man.items())), open(os.path.join(root, '_manifest.json'), 'w', encoding='utf-8'), indent=1)
    print(f'manifest: {len(man)} files -> {os.path.join(root, "_manifest.json")}'); sys.exit(0)
if not A.name and not A.id: sys.exit('give --name "..." or --id N')

OUT = os.path.abspath(A.out)
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
if os.path.commonpath([OUT, REPO]) == REPO:
    sys.exit(f'refusing to write inside the project ({REPO}): the export contains personal data. Use a folder outside it, e.g. %USERPROFILE%\\miriam-export')
DB = os.path.join(OUT, 'db'); MEDIA = os.path.join(OUT, 'media')
os.makedirs(DB, exist_ok=True)

conn = psycopg2.connect(os.environ['EXPORT_DATABASE_URL'], connect_timeout=30)
conn.set_session(readonly=True, autocommit=False, isolation_level=psycopg2.extensions.ISOLATION_LEVEL_REPEATABLE_READ)
cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

def q(sql, args=None):
    assert sql.lstrip().upper().startswith(('SELECT', 'WITH', 'SET')), 'read-only guard: ' + sql[:60]
    cur.execute(sql, args)
    return cur.fetchall() if cur.description else []

q("SET statement_timeout = '600s'")

# ───────────── find the business ─────────────
if A.id:
    g = q("SELECT * FROM family_groups WHERE id=%s", (A.id,))
else:
    g = q("SELECT * FROM family_groups WHERE name ILIKE %s ORDER BY id", ('%' + A.name.strip() + '%',))
if len(g) != 1:
    print(f'found {len(g)} matching groups' + (' — run again with --id <id>:' if g else ''))
    for r in g:
        print(f"  id={r['id']}  name={r.get('name')}  type={r.get('type')}  business_type={r.get('business_type')}  created_at={r.get('created_at')}")
    conn.rollback(); sys.exit(1)
G = int(g[0]['id']); GROUP = g[0]
print(f"business: id={G}  name={GROUP.get('name')}  type={GROUP.get('type')}")

# ───────────── schema ─────────────
tables = sorted(r['table_name'] for r in q("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'"))
COLS = {}
for r in q("""SELECT table_name, column_name, data_type, udt_name, is_nullable, column_default
              FROM information_schema.columns WHERE table_schema='public' ORDER BY table_name, ordinal_position"""):
    COLS.setdefault(r['table_name'], []).append(r)
FK = {}   # (table, column) -> (ref_table, ref_column)
for r in q("""SELECT con.conrelid::regclass::text AS t, a.attname AS c, con.confrelid::regclass::text AS rt, ra.attname AS rc
              FROM pg_constraint con
              JOIN LATERAL unnest(con.conkey, con.confkey) AS k(col, rcol) ON true
              JOIN pg_attribute a  ON a.attrelid=con.conrelid  AND a.attnum=k.col
              JOIN pg_attribute ra ON ra.attrelid=con.confrelid AND ra.attnum=k.rcol
              JOIN pg_namespace n ON n.oid=con.connamespace
              WHERE con.contype='f' AND n.nspname='public'"""):
    FK[(r['t'].strip('"'), r['c'])] = (r['rt'].strip('"'), r['rc'])
PK = {}
for r in q("""SELECT tc.table_name, kcu.column_name FROM information_schema.table_constraints tc
              JOIN information_schema.key_column_usage kcu ON kcu.constraint_name=tc.constraint_name AND kcu.table_schema=tc.table_schema
              WHERE tc.constraint_type='PRIMARY KEY' AND tc.table_schema='public' ORDER BY kcu.ordinal_position"""):
    PK.setdefault(r['table_name'], r['column_name'])
EST = {r['relname']: int(r['reltuples']) for r in q("""SELECT c.relname, c.reltuples FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                                                       WHERE n.nspname='public' AND c.relkind='r'""")}

INTISH = ('integer', 'bigint', 'smallint', 'character varying', 'text', 'numeric')
GROUP_COL = re.compile(r'^(group_id|business_group_id|family_group_id|owner_group_id|business_id|family_id|biz_group_id)$', re.I)
SECRET_TABLE = re.compile(r'(password_reset|sso_token|push_subscription|^sessions?$|^(family|storefront|user|login|auth)_sessions?$|^auth_|_otp$|^otp)', re.I)
OWNER_COL = re.compile(r'^(group_id|business_group_id|biz_group_id|owner_group_id)$', re.I)
SECRET_COL = re.compile(r'(password|passwd|pass_hash|pwd|(^|_)token($|_)|secret|api_?key|private_key|access_key|(^|_)otp($|_)|(^|_)auth($|_)|auth_token|webhook_sig|(^|_)salt($|_)|session_key|refresh_|(^|_)pin($|_)|pin_hash|_hash($|_))', re.I)

def lit(t): return '"' + t.replace('"', '""') + '"'

# ───────────── discover ─────────────
cond, how, depth = {}, {}, {}
cond['family_groups'] = f'"id" = {G}'; how['family_groups'] = 'the business row itself'; depth['family_groups'] = 0
excluded = {}
USER_EXCL = {x.strip() for x in A.exclude.split(',') if x.strip()}
for t in tables:
    if t == 'family_groups': continue
    parts, why = [], []
    for c in COLS.get(t, []):
        n = c['column_name']
        if c['data_type'] not in INTISH: continue
        ref = FK.get((t, n))
        if (ref and ref[0] == 'family_groups') or (ref is None and GROUP_COL.match(n)):
            parts.append(f'{lit(n)}::text = \'{G}\''); why.append(f'{n} -> family_groups' + ('' if ref else ' (by name)'))
    # polymorphic owner: <p>_type = 'business' AND <p>_id = G  (e.g. flow_wallets / flow_transactions entity_type+entity_id)
    names = {c['column_name'] for c in COLS.get(t, [])}
    for c in COLS.get(t, []):
        n = c['column_name']
        # only ownership-style pairs; sender_type/sender_id etc. point at users, not at the business
        if n in ('entity_type', 'owner_type', 'target_type') and n[:-5] + '_id' in names and c['data_type'] in ('character varying', 'text'):
            pid = n[:-5] + '_id'
            parts.append(f"(lower({lit(n)}) IN ('business','biz','group','business_group') AND {lit(pid)}::text = '{G}')")
            why.append(f"{pid} -> family_groups (where {n}='business')")
    # a table with an owner column (group_id / business_group_id ...) is filtered by it only; other group columns
    # there (family_group_id, customer_group_id, member_group_id ...) point at customers / other groups
    own = [i for i, w in enumerate(why) if OWNER_COL.match(w.split(' ')[0])]
    if own: parts = [parts[i] for i in own]; why = [why[i] for i in own]
    if parts:
        if SECRET_TABLE.search(t): excluded[t] = 'secrets/sessions table'; continue
        if t in USER_EXCL: excluded[t] = 'excluded by --exclude'; continue
        cond[t] = '(' + ' OR '.join(parts) + ')'; how[t] = ', '.join(why); depth[t] = 1

def name_targets(t, n):
    if not n.endswith('_id') or n in ('id',): return []
    x = n[:-3]; pre = t.split('_')[0] + '_' if '_' in t else ''
    c = [pre + x + 's', pre + x + 'es', pre + x, x + 's', x + 'es', x]
    if x.endswith('y'): c += [pre + x[:-1] + 'ies', x[:-1] + 'ies']
    if x in ('employee', 'staff', 'worker', 'member_user', 'author_user', 'created_by_user'): c.append('users')
    return [z for z in dict.fromkeys(c) if z != t]

for d in range(2, A.max_depth + 1):
    added = {}
    for t in tables:
        if t in cond or t in excluded: continue
        parts, why = [], []
        for c in COLS.get(t, []):
            n = c['column_name']
            if c['data_type'] not in INTISH: continue
            ref = FK.get((t, n)); targets = []
            if ref and ref[0] in cond and depth[ref[0]] == d - 1 and ref[0] != 'family_groups':
                targets = [(ref[0], ref[1], 'fk')]
            elif ref is None:
                targets = [(z, 'id', 'name-match') for z in name_targets(t, n) if z in cond and depth[z] == d - 1 and z != 'family_groups' and any(cc['column_name'] == 'id' for cc in COLS.get(z, []))][:1]
            for p, rc, kind in targets:
                parts.append(f'{lit(n)}::text IN (SELECT {lit(rc)}::text FROM {lit(p)} WHERE {cond[p]})')
                why.append(f'{n} -> {p}.{rc}' + (' (by name)' if kind == 'name-match' else ''))
        if parts:
            if SECRET_TABLE.search(t): excluded[t] = 'secrets/sessions table'; continue
            if t in USER_EXCL: excluded[t] = 'excluded by --exclude'; continue
            added[t] = ('(' + ' OR '.join(parts) + ')', ', '.join(why))
    for t, (cnd, w) in added.items():
        cond[t] = cnd; how[t] = w; depth[t] = d

# ───────────── counts / inventory ─────────────
counts_db = {}
for t in cond:
    counts_db[t] = q(f'SELECT COUNT(*) AS n FROM {lit(t)} WHERE {cond[t]}')[0]['n']
dropped_cols = {t: [c['column_name'] for c in COLS[t] if SECRET_COL.search(c['column_name'])] for t in cond}
not_linked = [{'table': t, 'estimated_rows_all_businesses': EST.get(t)} for t in tables if t not in cond and t not in excluded]
inv = {'business': {'id': G, 'name': GROUP.get('name'), 'type': GROUP.get('type')},
       'tables': [{'table': t, 'depth': depth[t], 'linked_by': how[t], 'rows': counts_db[t], 'secret_columns_dropped': dropped_cols[t]}
                  for t in sorted(cond, key=lambda x: (depth[x], x))],
       'excluded_tables': excluded, 'not_linked_tables': not_linked}
json.dump(inv, open(os.path.join(OUT, '_inventory.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)

print(f"\n{'depth':<6}{'rows':>8}  table  (linked by)")
for x in inv['tables']:
    if x['rows']: print(f"{x['depth']:<6}{x['rows']:>8}  {x['table']}  ({x['linked_by']})")
empty = [x['table'] for x in inv['tables'] if not x['rows']]
print(f"\nlinked tables with 0 rows for this business: {len(empty)}")
print(f"excluded (secrets / --exclude): {', '.join(excluded) or '-'}")
print(f"tables NOT linked to the business: {len(not_linked)}  (rows = all businesses together, estimate):")
for x in sorted(not_linked, key=lambda x: -(x['estimated_rows_all_businesses'] or 0)):
    print(f"   {x['table']}  ~{max(x['estimated_rows_all_businesses'] or 0, 0)}")
if A.inventory:
    conn.rollback(); conn.close()
    print(f"\ninventory written to {os.path.join(OUT, '_inventory.json')} — nothing else exported."); sys.exit(0)

# ───────────── export ─────────────
DATA_URI = re.compile(r'data:(image/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)')
EXT = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/jpg': 'jpg', 'image/gif': 'gif', 'image/webp': 'webp', 'image/svg+xml': 'svg', 'image/avif': 'avif', 'image/bmp': 'bmp'}
MAGIC = [(b'\x89PNG', 'png'), (b'\xff\xd8\xff', 'jpg'), (b'GIF8', 'gif'), (b'RIFF', 'webp'), (b'<svg', 'svg')]
URL_RE = re.compile(r'''(https?://[^\s"'<>)\\]+|(?<=["'(\s])/(?:uploads|kol-haam-assets|games/assets)/[^\s"'<>)\\]+|^/(?:uploads|kol-haam-assets|games/assets)/[^\s"'<>)\\]+)''')
IMG_URL = re.compile(r'(res\.cloudinary\.com|images\.unsplash\.com|plus\.unsplash\.com|\.(png|jpe?g|gif|webp|svg|avif)(\?|$)|/uploads/)', re.I)
IMG_COL = re.compile(r'(image|img|logo|avatar|photo|cover|banner|character|thumbnail|icon|picture|gallery)', re.I)
remote, media_n = {}, {}

def save_media(t, rid, col, n, raw, ext):
    d = os.path.join(MEDIA, t); os.makedirs(d, exist_ok=True)
    fn = f'{rid}_{col}' + (f'_{n}' if n else '') + f'.{ext}'
    open(os.path.join(d, fn), 'wb').write(raw)
    media_n[t] = media_n.get(t, 0) + 1
    return f'media/{t}/{fn}'

def proc(v, t, rid, col, st):
    if isinstance(v, str):
        m = DATA_URI.fullmatch(v.strip())
        if m:
            return save_media(t, rid, col, 0, base64.b64decode(re.sub(r'\s', '', m.group(2))), EXT.get(m.group(1).lower(), 'bin'))
        if IMG_COL.search(col) and len(v) > 200 and re.fullmatch(r'[A-Za-z0-9+/=\s]+', v[:4000]):
            try:
                raw = base64.b64decode(re.sub(r'\s', '', v))
                for mg, e in MAGIC:
                    if raw[:len(mg)] == mg: return save_media(t, rid, col, 0, raw, e)
            except Exception: pass
        if 'data:image/' in v:
            def rep(mm):
                st[0] += 1
                return save_media(t, rid, col, st[0], base64.b64decode(re.sub(r'\s', '', mm.group(2))), EXT.get(mm.group(1).lower(), 'bin'))
            v = DATA_URI.sub(rep, v)
        for u in URL_RE.findall(v):
            if IMG_URL.search(u): remote.setdefault(u, []).append({'table': t, 'column': col, 'row_id': rid})
        return v
    if isinstance(v, list): return [proc(x, t, rid, col, st) for x in v]
    if isinstance(v, dict): return {k: proc(x, t, rid, col, st) for k, x in v.items()}
    if isinstance(v, (bytes, memoryview)):
        b = bytes(v)
        for mg, e in MAGIC:
            if b[:len(mg)] == mg: return save_media(t, rid, col, 0, b, e)
        return {'_binary_base64': base64.b64encode(b).decode()}
    return v

def js(o):
    if isinstance(o, decimal.Decimal): return float(o) if o % 1 else int(o)
    if isinstance(o, (datetime.datetime, datetime.date, datetime.time)): return o.isoformat()
    if isinstance(o, datetime.timedelta): return o.total_seconds()
    if isinstance(o, uuid.UUID): return str(o)
    if isinstance(o, (bytes, memoryview)): return base64.b64encode(bytes(o)).decode()
    return str(o)

schema, written = {}, {}
for t in sorted(cond, key=lambda x: (depth[x], x)):
    keep = [c['column_name'] for c in COLS[t] if c['column_name'] not in dropped_cols[t]]
    pk = PK.get(t)
    sel = ', '.join(lit(c) for c in keep) + (f', {lit(pk)} AS "__pk"' if pk and pk not in keep else '')
    sql = f'SELECT {sel} FROM {lit(t)} WHERE {cond[t]} ORDER BY {lit(pk) if pk else "1"}'
    assert sql.startswith('SELECT')
    nc = conn.cursor(name='exp_' + re.sub(r'\W', '_', t)[:40], cursor_factory=psycopg2.extras.RealDictCursor)
    nc.itersize = 2000; nc.execute(sql)
    n = 0
    with open(os.path.join(DB, f'{t}.json'), 'w', encoding='utf-8') as f:
        f.write('[')
        for r in nc:
            rid = r.get('__pk', r.get(pk) if pk else None) or (n + 1)
            st = [0]
            o = {c: proc(r[c], t, rid, c, st) for c in keep}
            f.write((',\n' if n else '\n') + json.dumps(o, ensure_ascii=False, default=js))
            n += 1
        f.write('\n]\n')
    nc.close()
    written[t] = n
    schema[t] = {'depth': depth[t], 'linked_by': how[t], 'filter_sql': cond[t], 'primary_key': pk,
                 'columns': [{'name': c['column_name'], 'type': c['data_type'] if c['data_type'] != 'USER-DEFINED' else c['udt_name'],
                              'nullable': c['is_nullable'] == 'YES', 'default': c['column_default'],
                              'fk_to': '.'.join(FK[(t, c['column_name'])]) if (t, c['column_name']) in FK else None,
                              'export': 'dropped:secret' if c['column_name'] in dropped_cols[t] else 'kept'} for c in COLS[t]]}
    print(f'  {t}: {n}')

mismatch = {t: {'written': written[t], 'db': counts_db[t]} for t in written if written[t] != counts_db[t]}
os.makedirs(MEDIA, exist_ok=True)
json.dump([{'url': u, 'refs': r} for u, r in remote.items()], open(os.path.join(MEDIA, '_remote_urls.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
json.dump(schema, open(os.path.join(DB, '_schema.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=js)
json.dump(written, open(os.path.join(DB, '_counts.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
log = {'business': inv['business'], 'snapshot': 'single READ ONLY REPEATABLE READ transaction', 'exported_at': datetime.datetime.now().isoformat(timespec='seconds'),
       'count_check': 'OK' if not mismatch else mismatch, 'media_files_from_base64': media_n, 'remote_image_urls': len(remote),
       'excluded_tables': excluded, 'secret_columns_dropped': {t: c for t, c in dropped_cols.items() if c}}
json.dump(log, open(os.path.join(DB, '_export_log.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=js)
conn.rollback(); conn.close()

# README
L = [f"# ייצוא עסק: {GROUP.get('name')} (id={G})", '',
     f"נוצר: {log['exported_at']}. קריאה בלבד (SELECT בלבד, טרנזקציה אחת READ ONLY + REPEATABLE READ, כלומר תמונת מצב עקבית אחת).", '',
     '> **הקבצים מכילים מידע אישי** (לקוחות, צוות, מכירות). המזהים אמיתיים, בלי הסוואה. לשמור ולהעביר רק בערוץ סגור.', '',
     '## מבנה', '', '| נתיב | תוכן |', '|---|---|',
     '| `db/<table>.json` | כל השורות של העסק בטבלה (מערך JSON) |',
     '| `db/_schema.json` | עמודות, טיפוסים, FK, איך הטבלה קושרה לעסק (`linked_by`) והשאילתה שסיננה (`filter_sql`) |',
     '| `db/_counts.json` | מספר השורות שיוצאו לכל טבלה |',
     '| `db/_export_log.json` | בדיקת ספירה מול המסד, עמודות סודיות שהוסרו, טבלאות שהוחרגו |',
     '| `media/<table>/<id>_<column>.<ext>` | תמונות שהיו שמורות במסד כ-base64. בשורה עצמה מופיע הנתיב היחסי במקום ה-base64 |',
     '| `media/_remote_urls.json`, `media/remote/...` | כתובות תמונה (Cloudinary, `/uploads` וכו׳), השורות שמפנות אליהן, והקובץ שהורד |',
     '| `_inventory.json` | כל הטבלאות שנמצאו, ורשימת הטבלאות שלא קושרו לעסק (לבדיקה) |',
     '| `_manifest.json` | SHA-256 לכל קובץ, לבדיקת שלמות |', '',
     f"**בדיקת ספירה:** {'כל הטבלאות תואמות למסד' if not mismatch else 'אי-התאמה: ' + json.dumps(mismatch)}", '',
     '## טבלאות', '', '| טבלה | שורות | עומק | קושרה לעסק דרך |', '|---|---|---|---|']
for t in sorted(written, key=lambda x: (depth[x], x)):
    if written[t]: L.append(f'| `{t}` | {written[t]} | {depth[t]} | {how[t]} |')
L += ['', f"טבלאות שקושרו לעסק אבל אין בהן שורות שלו: {', '.join('`'+t+'`' for t in sorted(written) if not written[t]) or '-'}", '',
      '## מה לא יוצא', '',
      '- **עמודות סודיות** (סיסמאות, טוקנים, מפתחות API, OTP, salt): ' + ('; '.join(f'`{t}`: ' + ', '.join(c) for t, c in log['secret_columns_dropped'].items()) or 'לא נמצאו'),
      '- **טבלאות סשנים / איפוס סיסמה / SSO:** ' + (', '.join(f'`{t}`' for t in excluded) or 'לא נמצאו'),
      '- **סודות בתוך JSON** (למשל שדה הגדרות חופשי) לא מזוהים אוטומטית. כדאי לעבור על טבלאות ההגדרות לפני העברה.',
      f"- **טבלאות שלא קושרו לעסק:** {len(not_linked)}. הרשימה ב-`_inventory.json`. טבלה שמחזיקה נתוני עסק בלי עמודת קבוצה או FK (למשל הגדרה לפי מפתח טקסט) לא תיכנס.", '',
      '## איך קושרו הטבלאות', '',
      '- **עומק 1:** טבלה עם עמודה שמצביעה על `family_groups` (FK מוצהר, או עמודה בשם group_id / business_group_id / family_group_id / owner_group_id / business_id / family_id).',
      '- **עומק 2-3:** טבלה שמצביעה על טבלה שכבר נכללה (FK מוצהר, או עמודה `<x>_id` כשקיימת טבלה מתאימה, מסומן "by name").',
      '- הצוות (`users` לפי `group_id`) נכלל, וכך גם כל טבלה שמצביעה על המשתמשים שלו.']
open(os.path.join(OUT, 'README.md'), 'w', encoding='utf-8').write('\n'.join(L) + '\n')

print(f"\ncount check: {'OK' if not mismatch else mismatch}")
print(f"media from base64: {media_n}   remote image urls: {len(remote)}")
print(f"done -> {OUT}")
print(f'next: python fetch_media.py "{OUT}"   then: python export_business.py "{OUT}" --manifest')
