#!/usr/bin/env python3
"""
Usage report for an exported business (output folder of export_business.py). Reads only the local JSON files:
no database connection, nothing is sent anywhere.

  python analyze_business.py <export_dir>

Writes <export_dir>/usage_report.md and prints it. Customer personal data is NOT printed (only counts/aggregates);
business data (catalog, settings, statuses, dates, amounts) is printed. Secret-looking values are masked.
"""
import os, sys, json, re, collections, datetime

D = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else sys.exit('usage: analyze_business.py <export_dir>')
DB = os.path.join(D, 'db')
def load(t):
    p = os.path.join(DB, t + '.json')
    if not os.path.exists(p): return None
    with open(p, encoding='utf-8') as f: return json.load(f)

counts = json.load(open(os.path.join(DB, '_counts.json'), encoding='utf-8'))
schema = json.load(open(os.path.join(DB, '_schema.json'), encoding='utf-8'))
OUT = []; w = OUT.append

PII = re.compile(r'(name|phone|mobile|tel$|email|mail|address|street|house|apartment|floor|entrance|zip|lat$|lng$|lon$|latitude|longitude|'
                 r'birth|id_number|note|comment|body|message|content|text|reply|description|instructions|avatar|photo|image|signature|ip$|user_agent|device)', re.I)
SECRET = re.compile(r'(password|token|secret|api_?key|private|otp|salt|auth|terminal|merchant|cvv|card|join_code|invite_code|access_code|(^|_)pin(_|$)|hash)', re.I)
TS = re.compile(r'(_at$|_date$|^date$|_time$|^created|^updated|last_seen|_on$)', re.I)

def is_ts(v): return isinstance(v, str) and re.match(r'^\d{4}-\d{2}-\d{2}', v or '') is not None
def short(v, n=80):
    s = json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v
    return s if len(s) <= n else s[:n] + f'… ({len(s)} תווים)'
def present(v): return v not in (None, '', [], {}, False)

def ranges(rows, t):
    out = []
    if not rows: return out
    for c in rows[0].keys():
        vals = [r.get(c) for r in rows if is_ts(r.get(c))]
        if vals and TS.search(c):
            out.append(f'{c}: {min(vals)[:10]} → {max(vals)[:10]} ({len(vals)} ערכים)')
    return out

def cat_dists(rows, t, maxd=15):
    out = []
    if not rows: return out
    for c in rows[0].keys():
        if PII.search(c) or SECRET.search(c) or TS.search(c) or c in ('id',) or c.endswith('_id'): continue
        vals = [r.get(c) for r in rows]
        if any(isinstance(v, (dict, list)) for v in vals): continue
        cnt = collections.Counter(vals)
        if 1 < len(cnt) <= maxd and all(len(str(k)) <= 40 for k in cnt):
            out.append(f'{c}: ' + ', '.join(f'{k}={n}' for k, n in cnt.most_common()))
        elif len(cnt) == 1 and len(rows) > 1:
            k = next(iter(cnt));
            if len(str(k)) <= 40: out.append(f'{c}: כולם = {k}')
    return out

def fill(rows):
    if not rows: return []
    return [f'{c}: {sum(present(r.get(c)) for r in rows)}/{len(rows)} מלא' for c in rows[0].keys()]

def money(x):
    try: return float(x or 0)
    except Exception: return 0.0

# ───────────── header ─────────────
fg = (load('family_groups') or [{}])[0]
w(f"# דוח שימוש: {fg.get('name')} (id={fg.get('id')})")
w(f"\nמקור: תיקיית הייצוא `{D}`. נוצר {datetime.datetime.now().isoformat(timespec='seconds')}. לא בוצעה פנייה למסד.\n")
log = json.load(open(os.path.join(DB, '_export_log.json'), encoding='utf-8'))
w(f"תאריך הייצוא: {log.get('exported_at')}. בדיקת ספירה: {log.get('count_check')}\n")

w('## 1. פרטי העסק (family_groups)\n')
for k, v in fg.items():
    if SECRET.search(k): w(f'- {k}: [קיים, לא מוצג]' if present(v) else f'- {k}: ריק'); continue
    if re.search(r'(phone|email|address|id_number|vat|tax|license|osek|company)', k, re.I):
        w(f'- {k}: ' + (f'קיים ({len(str(v))} תווים)' if present(v) else 'ריק')); continue
    if isinstance(v, dict):
        w(f'- {k}: (JSON, {len(v)} מפתחות)')
        for kk, vv in v.items():
            w(f'  - {kk}: ' + ('[קיים, לא מוצג]' if SECRET.search(kk) and present(vv) else short(vv, 150)))
        continue
    w(f'- {k}: {short(v)}')

w('\n## 2. טבלאות עם נתונים\n')
w('| טבלה | שורות | טווח תאריכים |\n|---|---|---|')
for t, n in sorted(counts.items(), key=lambda x: -x[1]):
    if not n: continue
    rows = load(t) or []
    r = ranges(rows, t)
    first = next((x for x in r if x.startswith('created')), r[0] if r else '-')
    w(f'| `{t}` | {n} | {first} |')

# ───────────── catalog ─────────────
cat = load('store_catalog') or []
w(f'\n## 3. קטלוג (store_catalog): {len(cat)} מוצרים\n')
if cat:
    cols = list(cat[0].keys())
    w('עמודות ומידת מילוי: ' + '; '.join(fill(cat)))
    show = [c for c in cols if not re.search(r'(image|img|photo|^group_id$)', c, re.I)]
    w('\n| ' + ' | '.join(show) + ' |\n|' + '---|' * len(show))
    for r in cat:
        w('| ' + ' | '.join(short(r.get(c), 60).replace('|', '/').replace('\n', ' ') for c in show) + ' |')
    w('\nתמונות: ' + ', '.join(f"{c}: {sum(present(r.get(c)) for r in cat)}" for c in cols if re.search(r'(image|img|photo)', c, re.I)))
    for c in cols:
        if any(isinstance(r.get(c), (dict, list)) and r.get(c) for r in cat):
            ex = next(r.get(c) for r in cat if r.get(c))
            w(f'\nעמודת JSON `{c}` (דוגמה ראשונה): `{short(ex, 400)}`')

# ───────────── settings ─────────────
for t in ['store_settings', 'whatsapp_settings', 'calendar_settings', 'group_licenses', 'shift_templates', 'flow_wallets', 'flow_transactions', 'community_businesses',
          'community_campaign_businesses', 'community_campaign_products', 'community_campaign_requests', 'storefront_customers', 'sa_audit_log']:
    rows = load(t)
    if not rows: continue
    w(f'\n## {t} ({len(rows)})\n')
    for i, r in enumerate(rows[:12]):
        if len(rows) > 1: w(f'**שורה {i+1}**')
        for k, v in r.items():
            if SECRET.search(k): w(f'- {k}: ' + ('[קיים, לא מוצג]' if present(v) else 'ריק')); continue
            if t == 'storefront_customers' and PII.search(k): w(f'- {k}: ' + ('קיים' if present(v) else 'ריק')); continue
            if isinstance(v, dict):
                w(f'- {k}: (JSON, {len(v)} מפתחות)')
                for kk, vv in v.items():
                    w(f'  - {kk}: ' + ('[קיים, לא מוצג]' if SECRET.search(kk) and present(vv) else short(vv, 150)))
            else:
                w(f'- {k}: {short(v, 200)}')

# ───────────── orders ─────────────
orders = load('store_orders') or []
items = load('store_order_items') or []
w(f'\n## 4. הזמנות (store_orders): {len(orders)}\n')
if orders:
    tcol = next((c for c in ('created_at', 'order_date', 'date') if c in orders[0]), None)
    amt = next((c for c in ('total_amount', 'total', 'amount', 'final_amount') if c in orders[0]), None)
    w('עמודות ומידת מילוי: ' + '; '.join(fill(orders)))
    w('\nטווחי תאריכים: ' + '; '.join(ranges(orders, 'store_orders')))
    w('\nהתפלגויות: \n' + '\n'.join('- ' + x for x in cat_dists(orders, 'store_orders')))
    if tcol:
        bym = collections.OrderedDict()
        for o in sorted(orders, key=lambda o: o.get(tcol) or ''):
            m = (o.get(tcol) or '')[:7]; a = bym.setdefault(m, [0, 0.0]); a[0] += 1; a[1] += money(o.get(amt)) if amt else 0
        w('\n| חודש | הזמנות | סכום |\n|---|---|---|')
        for m, (n, s) in bym.items(): w(f'| {m} | {n} | {s:,.2f} |')
        days = collections.Counter(); hours = collections.Counter()
        for o in orders:
            try:
                dt = datetime.datetime.fromisoformat((o.get(tcol) or '').replace('Z', '+00:00'))
                days[['ב', 'ג', 'ד', 'ה', 'ו', 'ש', 'א'][dt.weekday()]] += 1; hours[dt.hour] += 1
            except Exception: pass
        w('\nלפי יום בשבוע (שעון השרת, כנראה UTC): ' + ', '.join(f'{d}={days[d]}' for d in ['א', 'ב', 'ג', 'ד', 'ה', 'ו', 'ש']))
        w('לפי שעה (UTC): ' + ', '.join(f'{h}:00={hours[h]}' for h in sorted(hours)))
        if amt:
            tot = [money(o.get(amt)) for o in orders]
            w(f'\nסכום כולל: {sum(tot):,.2f}; ממוצע להזמנה: {sum(tot)/len(tot):,.2f}; מינימום {min(tot):,.2f}; מקסימום {max(tot):,.2f}')
    cust_col = next((c for c in ('customer_id', 'store_customer_id', 'storefront_customer_id', 'family_group_id', 'customer_phone') if c in orders[0]), None)
    if cust_col:
        cc = collections.Counter(o.get(cust_col) for o in orders if o.get(cust_col))
        w(f'\nלקוחות חוזרים (לפי {cust_col}): {len(cc)} לקוחות שונים, {sum(1 for v in cc.values() if v > 1)} הזמינו יותר מפעם אחת, המקסימום ללקוח: {max(cc.values()) if cc else 0}')
if items:
    w(f'\n### שורות הזמנה (store_order_items): {len(items)}\n')
    name_c = next((c for c in ('item_name', 'name', 'product_name') if c in items[0]), None)
    q_c = next((c for c in ('quantity', 'qty') if c in items[0]), None)
    p_c = next((c for c in ('price_at_order', 'price', 'unit_price') if c in items[0]), None)
    w('עמודות ומידת מילוי: ' + '; '.join(fill(items)))
    if name_c:
        agg = collections.defaultdict(lambda: [0.0, 0.0, set()])
        for it in items:
            a = agg[it.get(name_c)]; q = money(it.get(q_c)) if q_c else 1; a[0] += q; a[1] += q * money(it.get(p_c)) if p_c else 0; a[2].add(str(it.get(p_c)))
        w('\n| מוצר | כמות | מחזור | מחירים שנמכר בהם |\n|---|---|---|---|')
        for k, (q, s, ps) in sorted(agg.items(), key=lambda x: -x[1][0]):
            w(f'| {k} | {q:g} | {s:,.2f} | {", ".join(sorted(ps))} |')
    for c in items[0]:
        if any(isinstance(it.get(c), (dict, list)) and it.get(c) for it in items):
            w(f'\nעמודת JSON `{c}` (דוגמה): `{short(next(it.get(c) for it in items if it.get(c)), 400)}`')

# ───────────── customers (aggregates only) ─────────────
for t in ['store_customers', 'member_business_links']:
    rows = load(t) or []
    if not rows: continue
    w(f'\n## {t}: {len(rows)} (בלי פרטים אישיים)\n')
    w('עמודות ומידת מילוי: ' + '; '.join(fill(rows)))
    w('\nטווחי תאריכים: ' + '; '.join(ranges(rows, t)))
    d = cat_dists(rows, t)
    if d: w('\nהתפלגויות:\n' + '\n'.join('- ' + x for x in d))

# ───────────── transactions ─────────────
tx = load('transactions') or []
if tx:
    w(f'\n## 5. תנועות כספיות (transactions): {len(tx)}\n')
    w('עמודות ומידת מילוי: ' + '; '.join(fill(tx)))
    w('\nטווחי תאריכים: ' + '; '.join(ranges(tx, 'transactions')))
    w('\nהתפלגויות:\n' + '\n'.join('- ' + x for x in cat_dists(tx, 'transactions', 25)))
    by = collections.defaultdict(lambda: [0, 0.0])
    for r in tx:
        k = (r.get('type'), r.get('category')); by[k][0] += 1; by[k][1] += money(r.get('amount'))
    w('\n| type | category | שורות | סכום |\n|---|---|---|---|')
    for (ty, ca), (n, s) in sorted(by.items(), key=lambda x: -x[1][1]): w(f'| {ty} | {ca} | {n} | {s:,.2f} |')
    desc = collections.Counter(re.sub(r'\d+', '#', str(r.get('description') or ''))[:50] for r in tx)
    w('\nתבניות תיאור (ספרות הוחלפו ב-#): ' + '; '.join(f'"{k}"×{n}' for k, n in desc.most_common(15)))

# ───────────── activity signals ─────────────
w('\n## 6. סימני שימוש (יומנים)\n')
for t, keys in [('biz_audit_log', ('action', 'action_type', 'event', 'entity_type', 'module', 'tab')),
                ('ai_usage_log', ('feature', 'action', 'type', 'endpoint', 'model')),
                ('alert_notifications', ('type', 'alert_type', 'severity', 'status', 'is_read')),
                ('inbox_messages', ('type', 'message_type', 'source', 'status', 'is_read', 'direction')),
                ('customer_chats', ('status', 'channel')),
                ('customer_chat_messages', ('sender_type',)),
                ('dashboard_metric_history', ('metric', 'metric_key', 'period')),
                ('group_snapshots', ('snapshot_type', 'type', 'reason', 'trigger', 'source'))]:
    rows = load(t) or []
    if not rows: continue
    tcol = next((c for c in ('created_at', 'timestamp', 'logged_at', 'date', 'snapshot_date', 'recorded_at') if c in rows[0]), None)
    w(f'\n### {t}: {len(rows)}')
    w('טווחי תאריכים: ' + '; '.join(ranges(rows, t)))
    for k in keys:
        if k in rows[0]:
            per = collections.defaultdict(lambda: [0, ''])
            for r in rows:
                p = per[str(r.get(k))]; p[0] += 1
                if tcol and (r.get(tcol) or '') > p[1]: p[1] = r.get(tcol) or ''
            w(f'- לפי {k}: ' + '; '.join(f'{v}={n} (אחרון {last[:10] or "?"})' for v, (n, last) in sorted(per.items(), key=lambda x: -x[1][0])[:40]))
    if t == 'group_snapshots':
        for c in rows[0]:
            if isinstance(rows[0].get(c), dict):
                w(f'- מפתחות ב-`{c}`: ' + ', '.join(list(rows[0][c].keys())[:60]))
    if t == 'dashboard_metric_history':
        w('- עמודות: ' + ', '.join(rows[0].keys()))

# ───────────── staff ─────────────
users = load('users') or []
if users:
    w(f'\n## 7. משתמשים (users): {len(users)} (בלי שמות ופרטי קשר)\n')
    for u in users:
        safe = {k: v for k, v in u.items() if not PII.search(k) and not SECRET.search(k)}
        w('- ' + '; '.join(f'{k}={short(v, 120)}' for k, v in safe.items()))
        w('  שדות אישיים קיימים: ' + ', '.join(k for k, v in u.items() if PII.search(k) and present(v)))

# ───────────── generic for anything else ─────────────
done = {'family_groups', 'store_catalog', 'store_settings', 'whatsapp_settings', 'calendar_settings', 'group_licenses', 'shift_templates', 'flow_wallets', 'flow_transactions',
        'community_businesses', 'community_campaign_businesses', 'community_campaign_products', 'community_campaign_requests', 'storefront_customers', 'sa_audit_log',
        'store_orders', 'store_order_items', 'store_customers', 'member_business_links', 'transactions', 'biz_audit_log', 'ai_usage_log', 'alert_notifications',
        'inbox_messages', 'customer_chats', 'customer_chat_messages', 'dashboard_metric_history', 'group_snapshots', 'users'}
rest = [t for t, n in counts.items() if n and t not in done]
if rest:
    w('\n## 8. טבלאות נוספות\n')
    for t in rest:
        rows = load(t) or []
        w(f'\n### {t}: {len(rows)}')
        w('טווחי תאריכים: ' + '; '.join(ranges(rows, t)))
        d = cat_dists(rows, t)
        if d: w('\n'.join('- ' + x for x in d))

w('\n## 9. טבלאות ריקות לעסק הזה (תכונות שלא בשימוש)\n')
w(', '.join(f'`{t}`' for t, n in sorted(counts.items()) if not n))

txt = '\n'.join(OUT) + '\n'
open(os.path.join(D, 'usage_report.md'), 'w', encoding='utf-8').write(txt)
print(txt)
print(f'\n-> {os.path.join(D, "usage_report.md")}')
