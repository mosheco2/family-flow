#!/usr/bin/env python3
"""
Read-only DB export for WEFLOWZ -> OneFlow Pro migration.
- Connects with EXPORT_DATABASE_URL (role export_readonly) and forces READ ONLY session.
- Only SELECT statements. No writes to DB.
- Writes JSON per table to export/db/, media to export/media/.
- Masks user/family ids with a random permutation (mapping kept OUTSIDE export dir).
"""
import os, sys, re, json, base64, hashlib, secrets, decimal, datetime, uuid, urllib.parse
import psycopg2, psycopg2.extras

OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/user/family-flow/export'
PRIVATE_MAP = sys.argv[2] if len(sys.argv) > 2 else '/tmp/claude-0/s/594012746175/scratchpad/PRIVATE_mask_map.json'
HOST_OVERRIDE = os.environ.get('EXPORT_DB_HOST_OVERRIDE')

DB = os.path.join(OUT, 'db'); MEDIA = os.path.join(OUT, 'media')
os.makedirs(DB, exist_ok=True); os.makedirs(MEDIA, exist_ok=True)

url = os.environ['EXPORT_DATABASE_URL']
if HOST_OVERRIDE:
    p = urllib.parse.urlparse(url)
    url = p._replace(netloc=f'{p.username}:{p.password}@{HOST_OVERRIDE}:{p.port or 5432}').geturl()
conn = psycopg2.connect(url, connect_timeout=30)
conn.set_session(readonly=True, autocommit=False)
cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
cur.execute("SET statement_timeout = '300s'")

def q(sql, args=None):
    s = sql.lstrip().upper()
    assert s.startswith('SELECT') or s.startswith('WITH') or s.startswith('SET'), 'read-only guard: ' + sql[:60]
    cur.execute(sql, args)
    return cur.fetchall() if cur.description else []

# ───────────────────────── inventory ─────────────────────────
tables = {r['table_name'] for r in q("SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE'")}
def cols_of(t):
    return q("""SELECT column_name, data_type, udt_name, is_nullable, column_default
                FROM information_schema.columns WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position""", (t,))
fks = {}
for r in q("""SELECT tc.table_name, kcu.column_name, ccu.table_name AS ref_table
              FROM information_schema.table_constraints tc
              JOIN information_schema.key_column_usage kcu ON tc.constraint_name=kcu.constraint_name AND tc.table_schema=kcu.table_schema
              JOIN information_schema.constraint_column_usage ccu ON ccu.constraint_name=tc.constraint_name AND ccu.table_schema=tc.table_schema
              WHERE tc.constraint_type='FOREIGN KEY' AND tc.table_schema='public'"""):
    fks[(r['table_name'], r['column_name'])] = r['ref_table']
est = {r['relname']: int(r['reltuples']) for r in q("""SELECT c.relname, c.reltuples FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                                                         WHERE n.nspname='public' AND c.relkind='r'""")}
KW = re.compile(r'(game|trivia|quest|quiz|challenge|academy|lesson|mission|qa_|course|training|content_|kh_|author|achievement|editor_pick|solution|collection|campaign|flw_kid|live_)', re.I)
inventory = sorted([{'table': t, 'estimated_rows': est.get(t), 'keyword_match': bool(KW.search(t))} for t in tables], key=lambda x: x['table'])
json.dump(inventory, open(os.path.join(DB, '_inventory_all_tables.json'), 'w'), ensure_ascii=False, indent=1)

# ───────────────────────── masking ─────────────────────────
rng = secrets.SystemRandom()
def build_map(table, prefix):
    ids = [r['id'] for r in q(f"SELECT id FROM {table}")] if table in tables else []
    rng.shuffle(ids)
    return {i: f'{prefix}_{n+1:05d}' for n, i in enumerate(ids)}, len(ids)
USR, n_usr = build_map('users', 'usr')
FAM, n_fam = build_map('family_groups', 'fam')
extra = {'usr': len(USR), 'fam': len(FAM)}
OTHER = {}
def mask(kind, v):
    if v is None: return None
    try: v = int(str(v).strip())
    except Exception:
        return v if re.fullmatch(r'[A-Za-z_ -]{1,30}', str(v)) else f'{kind}_unparseable'
    m = USR if kind == 'usr' else FAM if kind == 'fam' else OTHER.setdefault(kind, {})
    extra.setdefault(kind, 0)
    if v not in m:   # dangling id (row deleted) — still stable within export
        extra[kind] += 1; m[v] = f'{kind}_{extra[kind]:05d}'
    return m[v]

PII_COL = re.compile(r'(e_?mail|phone|mobile|^tel$|_tel$|whatsapp_(number|phone)|password|passwd|pass_hash|pwd|token|secret|api_?key|private_key|^otp|_otp|address|street|^ip$|ip_addr|_ip$|user_agent|device_id|push_sub|card_|iban|bank_|id_number|teudat|national_id)', re.I)
NAME_COL = re.compile(r'^(nickname|display_name|full_name|first_name|last_name|author_name|child_name|customer_name|user_name|username|name_he|parent_name|participant_name|updated_by|created_by_sa|picked_by_name|reporter_name|requested_by_name)$', re.I)
USR_COL = re.compile(r'^(user_id|child_user_id|child_id|kid_id|author_user_id|editor_user_id|created_by|created_by_user_id|assigned_by|approved_by|reviewed_by|reviewer_id|moderator_id|reporter_id|reporter_user_id|voter_id|voter_user_id|owner_user_id|requested_by_user_id|submitted_by_user_id|deletion_requested_by|hidden_by|resolved_by|parent_user_id|manager_user_id|picked_by)$', re.I)
FAM_COL = re.compile(r'^(family_group_id|group_id|business_group_id|family_id|business_id|owner_group_id)$', re.I)

EMAIL_RE = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
PHONE_RE = re.compile(r'(?<![\d/=#._-])(?:\+?972[-\s]?|0)(?:[2-9]\d?)[-\s]?\d{3}[-\s]?\d{4}(?![\d])')
redactions = {'email': 0, 'phone': 0}
def redact(s):
    s2, n1 = EMAIL_RE.subn('[email removed]', s)
    s3, n2 = PHONE_RE.subn('[phone removed]', s2)
    redactions['email'] += n1; redactions['phone'] += n2
    return s3

# ───────────────────────── media ─────────────────────────
DATA_URI = re.compile(r'data:(image/[a-zA-Z0-9.+-]+);base64,([A-Za-z0-9+/=\s]+)')
EXT = {'image/png': 'png', 'image/jpeg': 'jpg', 'image/jpg': 'jpg', 'image/gif': 'gif', 'image/webp': 'webp', 'image/svg+xml': 'svg', 'image/avif': 'avif', 'image/bmp': 'bmp'}
MAGIC = [(b'\x89PNG', 'png'), (b'\xff\xd8\xff', 'jpg'), (b'GIF8', 'gif'), (b'RIFF', 'webp'), (b'<svg', 'svg'), (b'<?xml', 'svg')]
URL_RE = re.compile(r'''(https?://[^\s"'<>)]+|(?<=["'(\s])/uploads/[^\s"'<>)]+|^/uploads/[^\s"'<>)]+|(?<=["'(\s])/kol-haam-assets/[^\s"'<>)]+|^/kol-haam-assets/[^\s"'<>)]+|(?<=["'(\s])/games/assets/[^\s"'<>)]+|^/games/assets/[^\s"'<>)]+)''')
IMG_URL = re.compile(r'(res\.cloudinary\.com|images\.unsplash\.com|plus\.unsplash\.com|\.(png|jpe?g|gif|webp|svg|avif)(\?|$)|/uploads/|/games/assets/|/kol-haam-assets/)', re.I)
remote_refs = []   # {url, table, column, row_id}
media_count = {}

def save_media(table, rid, col, n, raw, ext):
    d = os.path.join(MEDIA, table); os.makedirs(d, exist_ok=True)
    suffix = '' if (col, n) == ('__only__', 0) else (f'_{col}' + (f'_{n}' if n else ''))
    fn = f'{rid}{suffix}.{ext}'
    open(os.path.join(d, fn), 'wb').write(raw)
    media_count[table] = media_count.get(table, 0) + 1
    return f'media/{table}/{fn}'

def raw_b64_image(s):
    if len(s) < 200 or not re.fullmatch(r'[A-Za-z0-9+/=\s]+', s[:4000]): return None
    try: raw = base64.b64decode(re.sub(r'\s', '', s), validate=False)
    except Exception: return None
    for m, e in MAGIC:
        if raw[:len(m)] == m or (e == 'svg' and m in raw[:200]): return raw, e
    return None

class Ctx:
    def __init__(s, table, rid, col, single_img_col): s.table, s.rid, s.col, s.single, s.n = table, rid, col, single_img_col, 0

def proc_str(s, ctx, allow_redact=True):
    # whole-value data URI
    m = DATA_URI.fullmatch(s.strip())
    if m:
        raw = base64.b64decode(re.sub(r'\s', '', m.group(2)))
        return save_media(ctx.table, ctx.rid, '__only__' if ctx.single else ctx.col, 0, raw, EXT.get(m.group(1).lower(), 'bin'))
    rb = raw_b64_image(s.strip())
    if rb:
        return save_media(ctx.table, ctx.rid, '__only__' if ctx.single else ctx.col, 0, rb[0], rb[1])
    # embedded data URIs (HTML bodies, JSON)
    if 'data:image/' in s:
        def rep(mm):
            ctx.n += 1
            raw = base64.b64decode(re.sub(r'\s', '', mm.group(2)))
            return save_media(ctx.table, ctx.rid, ctx.col, ctx.n, raw, EXT.get(mm.group(1).lower(), 'bin'))
        s = DATA_URI.sub(rep, s)
    for u in URL_RE.findall(s):
        if IMG_URL.search(u): remote_refs.append({'url': u, 'table': ctx.table, 'column': ctx.col, 'row_id': ctx.rid})
    return redact(s) if allow_redact else s

def proc_val(v, ctx, allow_redact=True):
    if isinstance(v, str): return proc_str(v, ctx, allow_redact)
    if isinstance(v, list): return [proc_val(x, ctx, allow_redact) for x in v]
    if isinstance(v, dict): return {k: proc_val(x, ctx, allow_redact) for k, x in v.items()}
    if isinstance(v, (bytes, memoryview)):
        b = bytes(v)
        for m, e in MAGIC:
            if b[:len(m)] == m: return save_media(ctx.table, ctx.rid, ctx.col, 0, b, e)
        return {'_binary_base64': base64.b64encode(b).decode()}
    return v

def js(o):
    if isinstance(o, decimal.Decimal): return float(o) if o % 1 else int(o)
    if isinstance(o, (datetime.datetime, datetime.date, datetime.time)): return o.isoformat()
    if isinstance(o, datetime.timedelta): return o.total_seconds()
    if isinstance(o, uuid.UUID): return str(o)
    if isinstance(o, (bytes, memoryview)): return base64.b64encode(bytes(o)).decode()
    return str(o)

schema_out, counts, treatments, notes = {}, {}, {}, {}

def write(name, rows):
    json.dump(rows, open(os.path.join(DB, f'{name}.json'), 'w'), ensure_ascii=False, indent=1, default=js)
    counts[name] = len(rows)

def export_table(t, where=None, drop=(), keep_only=None, rename=None, mask_extra=None, out_name=None, order=None, no_redact_cols=(), keep_cols=()):
    out_name = out_name or t
    if t not in tables:
        notes[out_name] = f'table {t} does not exist in DB'; return
    cols = cols_of(t)
    plan = {}
    for c in cols:
        n = c['column_name']; ref = fks.get((t, n))
        if keep_only is not None and n not in keep_only: plan[n] = 'dropped:not-requested'; continue
        if n in drop: plan[n] = 'dropped:not-requested'; continue
        if n in keep_cols: plan[n] = 'kept'; continue
        if PII_COL.search(n): plan[n] = 'dropped:pii'; continue
        if rename and n in rename: plan[n] = f'renamed:{rename[n]}'; continue
        if NAME_COL.match(n): plan[n] = 'dropped:personal-name'; continue
        if mask_extra and n in mask_extra: plan[n] = f'masked:{mask_extra[n]}'; continue
        if ref == 'users' or (ref is None and USR_COL.match(n) and c['data_type'] in ('integer', 'bigint', 'smallint')): plan[n] = 'masked:usr'; continue
        if ref == 'family_groups' or (ref is None and FAM_COL.match(n) and c['data_type'] in ('integer', 'bigint', 'smallint')): plan[n] = 'masked:fam'; continue
        if ref is None and (USR_COL.match(n) or FAM_COL.match(n)): plan[n] = 'dropped:id-unknown-type'; continue
        plan[n] = 'kept'
    keep = [n for n, p in plan.items() if not p.startswith('dropped')]
    if not keep:
        notes[out_name] = 'no columns kept'; return
    pk = 'id' if any(c['column_name'] == 'id' for c in cols) else None
    sel = ', '.join(f'"{n}"' for n in keep)
    if pk and pk not in keep: sel += f', "{pk}" AS "__pk"'
    sql = f'SELECT {sel} FROM "{t}"' + (f' WHERE {where}' if where else '') + f' ORDER BY {order or (pk or "1")}'
    rows = q(sql)
    img_cols = [n for n in keep if re.search(r'(image|img|logo|avatar|photo|cover|banner|character|thumbnail|icon|picture)', n, re.I)]
    out = []
    for i, r in enumerate(rows):
        rid = r.get('__pk', r.get('id', i + 1))
        o = {}
        for n in keep:
            p = plan[n]; v = r[n]
            if p.startswith('masked:'): o[n] = mask(p.split(':')[1], v)
            elif p.startswith('renamed:'): o[p.split(':')[1]] = v
            else: o[n] = proc_val(v, Ctx(t, rid, n, len(img_cols) <= 1 and n in img_cols), allow_redact=n not in no_redact_cols)
        out.append(o)
    write(out_name, out)
    schema_out[out_name] = {'source_table': t, 'filter': where, 'columns': [
        {'name': c['column_name'], 'type': c['data_type'] if c['data_type'] != 'USER-DEFINED' else c['udt_name'],
         'nullable': c['is_nullable'] == 'YES', 'default': c['column_default'], 'fk_to': fks.get((t, c['column_name'])),
         'export': plan[c['column_name']]} for c in cols]}

def export_sql(name, sql, source, desc):
    rows = q(sql)
    rows = [{k: (proc_val(v, Ctx(name, i + 1, k, False)) if isinstance(v, str) else v) for k, v in r.items()} for i, r in enumerate(rows)]
    write(name, rows)
    schema_out[name] = {'source_table': source, 'aggregate': True, 'description': desc,
                        'columns': [{'name': d.name, 'type_oid': d.type_code} for d in cur.description]}

def has(t, *cs):
    if t not in tables: return False
    names = {c['column_name'] for c in cols_of(t)}
    return all(c in names for c in cs)

exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'export_specs.py')).read())

# ───────────────────────── finalize ─────────────────────────
json.dump(schema_out, open(os.path.join(DB, '_schema.json'), 'w'), ensure_ascii=False, indent=1, default=js)
json.dump(counts, open(os.path.join(DB, '_counts.json'), 'w'), ensure_ascii=False, indent=1)
# unique remote refs
seen = {}
for r in remote_refs: seen.setdefault(r['url'], []).append({k: r[k] for k in ('table', 'column', 'row_id')})
json.dump([{'url': u, 'refs': refs} for u, refs in seen.items()], open(os.path.join(MEDIA, '_remote_urls.json'), 'w'), ensure_ascii=False, indent=1, default=js)
json.dump({'notes': notes, 'redactions': redactions, 'media_files_from_base64': media_count,
           'mask_sizes': {'usr_from_users_table': n_usr, 'fam_from_family_groups_table': n_fam, 'usr_total': extra['usr'], 'fam_total': extra['fam']}},
          open(os.path.join(DB, '_export_log.json'), 'w'), ensure_ascii=False, indent=1)
# PRIVATE mapping — outside export dir, never shipped
json.dump({'usr': {str(k): v for k, v in USR.items()}, 'fam': {str(k): v for k, v in FAM.items()}, **{k: {str(a): b for a, b in d.items()} for k, d in OTHER.items()}}, open(PRIVATE_MAP, 'w'))
conn.rollback(); conn.close()
print(json.dumps({'counts': counts, 'notes': notes, 'redactions': redactions, 'media': media_count, 'remote_urls': len(seen)}, ensure_ascii=False, indent=1))
