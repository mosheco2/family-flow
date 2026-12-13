#!/usr/bin/env python3
import json, os, sys, datetime
OUT = sys.argv[1] if len(sys.argv) > 1 else '/home/user/family-flow/export'
DB = os.path.join(OUT, 'db')
def j(p, d=None):
    try: return json.load(open(os.path.join(OUT, p)))
    except Exception: return d
counts = j('db/_counts.json'); log = j('db/_export_log.json', {}); remote = j('media/_remote_urls.json', [])
gc = {r['file_path']: r for r in (j('db/games_catalog.json', []) or [])}
db_done = counts is not None
L = []; w = L.append
w('# ייצוא WEFLOWZ ← OneFlow Pro: משחקים, קווסטים/אקדמיה, משחקים חיים, קול העם, שוקה')
w(f'\nנוצר: {datetime.date.today().isoformat()} · קריאה בלבד (SELECT בלבד, חיבור במצב READ ONLY) · שום דבר לא שונה בקוד, במסד הנתונים או בשרת.\n')
if not db_done:
    w('> **⚠️ מצב: ייצוא מסד הנתונים עדיין לא רץ, ולכן אין עדיין `db/*.json` ו-`media/`.** יש שתי חסימות:')
    w('> 1. **ה-host ב-`EXPORT_DATABASE_URL` שגוי:** הדומיין מופיע פעמיים (`dpg-…-a.dpg-…-a.oregon-postgres.render.com-postgres.render.com`). ה-host הנכון הוא כנראה `dpg-d4o45jali9vc73c7nkbg-a.oregon-postgres.render.com`.')
    w('> 2. **סביבת הענן של הסשן הזה לא מאפשרת חיבור Postgres:** כל תעבורה יוצאת עוברת ב-proxy של HTTPS בלבד, וחיבור TCP ישיר לפורט 5432 נדחה (Connection refused), גם עם ה-host המתוקן.')
    w('> כל מה שלא תלוי במסד (קבצים, קבועים, תוכן מובנה, מסמכים) כבר נמצא כאן. סקריפט הייצוא מוכן ב-`_tools/` ונבדק על מסד בדיקה מקומי. הרצה ממחשב שיכול להגיע ל-Render: ראו סעיף 9.\n')
w('## 1. מבנה התיקייה\n')
w('| נתיב | תוכן |\n|---|---|')
w('| `files/public/games/**` | 8 משחקי HTML, `trivia-questions.json`, נכסים (תמונות, README). זהים ל-git ולשרת החי (נבדק byte-by-byte מול weflowz.co.il) |')
w('| `files/public/game.html` | לקוח המשחק החי (Live Game). זהה לשרת |')
w('| `files/public/kol-haam-assets/**` | תמונות שער ותמונות תוכן סטטיות של קול העם (64 קבצים) |')
w('| `files/public/docs/*`, `files/docs/*`, `files/docs/system-spec/**` | מסמכי אפיון רלוונטיים (סעיף 7) |')
w('| `files/seed_quizzes.js`, `files/services/seed_quizzes.js`, `files/old/seed_quizzes130326.js`, `files/seedqabook.js`, `files/scripts/seed-quest-library.js` | קובצי seed המקוריים |')
w('| `content/BUILTIN_QUESTS_DATA.json` | 16 קווסטים / 160 שאלות. הוצא מ-server.js:338-531 (זהה לעותק ב-system-spec) |')
w('| `content/quest_library_seed_script_QUESTS.json` | 17 קווסטים / 170 שאלות מ-scripts/seed-quest-library.js (כולל "עולם המוזיקה") |')
w('| `content/GAME_LEVELS_BY_PATH.json` | טבלת הרמות (public/app.js:16494) |')
w('| `content/academy_seed_quizzes_root.json` | 8 חבילות / 35 שאלות (seed_quizzes.js, ילדים + הכשרת עובדים) |')
w('| `content/academy_seed_quizzes_services.json` | 8 חבילות / 40 שאלות (services/seed_quizzes.js, ילדים בלבד) |')
w('| `constants.json` | כל הקבועים: משחקים, תגמולים, ספים, תבניות הודעות, פרומפטים, קטגוריות ברירת מחדל. לכל ערך מצוין file:line |')
w('| `db/*.json` | טבלה = קובץ (מערך שורות). `stats_*.json` = סטטיסטיקה מצטברת |')
w('| `db/_schema.json` | עמודות, טיפוסים, ברירות מחדל, FK, ולכל עמודה איך טופלה (kept / masked / dropped) |')
w('| `db/_counts.json` | מספר השורות שיוצאו לכל קובץ |')
w('| `db/_inventory_all_tables.json` | רשימת כל הטבלאות במסד עם הערכת גודל (מ-pg_class, בלי לקרוא שורות) |')
w('| `db/_export_log.json` | הערות, מספר השחרות (מייל/טלפון) וקבצי מדיה שנוצרו |')
w('| `media/<table>/<id>.<ext>` | תמונות שהיו שמורות במסד כ-base64. אם יש לשורה כמה עמודות תמונה: `<id>_<column>.<ext>`. תמונה בתוך HTML: `<id>_<column>_<n>.<ext>` |')
w('| `media/_remote_urls.json`, `media/remote/<host>/<path>` | כל כתובת תמונה (Cloudinary, Unsplash, `/uploads`, `/kol-haam-assets`) עם השורות שמפנות אליה, הקובץ שהורד ומצב ההורדה |')
w('\n## 2. קבצים ומספר שורות\n')
if db_done:
    w('| קובץ | שורות |\n|---|---|')
    for k, v in counts.items(): w(f'| `db/{k}.json` | {v} |')
    if log.get('notes'):
        w('\nטבלאות שלא נמצאו או לא יוצאו:')
        for k, v in log['notes'].items(): w(f'- `{k}`: {v}')
    w(f"\nהשחרות בטקסט חופשי: {log.get('redactions')}. קבצי מדיה מ-base64: {log.get('media_files_from_base64')}.")
    ok = sum(1 for r in remote if r.get('download', {}).get('status') == 'ok')
    w(f'\nכתובות תמונה חיצוניות: {len(remote)}, מתוכן הורדו {ok}. הכשלונות מפורטים ב-`media/_remote_urls.json` (שדה `download`).')
else:
    w('_יתמלא אוטומטית אחרי ריצת ייצוא המסד._')
w('\n## 3. משחקים שנמצאו (א.1)\n')
w('חיפשתי בכל ה-branches (main, claude/great-bell-kboaa6, feature/auth-bcrypt-jwt, mosheco2-patch-1..7), בהיסטוריית git (כולל קבצים שנמחקו), בכל תיקיות `public/`, ובשרת החי. בשום מקום אחר אין משחקים. אין endpoint שמעלה קובץ משחק: בסופר אדמין, "הוספת משחק" רק יוצרת שורה ב-`games_catalog` עם `file_path` לקובץ שכבר קיים בדיסק. משחקי Live נשמרים במסד (`live_games`).\n')
games = [('english-alphabet-1.html', 'אנגלית — מהאלף-בית למילים', 'מערכים בתוך ה-HTML (LETTERS, WORDS)'),
         ('hebrew-letters-1.html', 'עברית — מהאלף-בית למילים', 'מערכים בתוך ה-HTML (LETTERS, WORDS4, GRAMMAR_QUESTIONS)'),
         ('math-1.html', 'מתמטיקה — ספירה עד כפל', 'נוצרות אקראית בקוד (אין קובץ נתונים)'),
         ('finance-city-1.html', 'העיר שלי — כלכלה חכמה', 'מערכים בתוך ה-HTML (SCENARIOS, EVENTS, INCOME, AGE_TIPS)'),
         ('time-manager-1.html', 'היום של OF — ניהול זמן', 'מערכים בתוך ה-HTML (LEARN_STEPS, TASKS, ROBOT_SAYS)'),
         ('israel-geo-1.html', 'OF מגלה ישראל', 'מערכים בתוך ה-HTML (CITIES, LANDMARKS); השאלות נבנות בזמן ריצה'),
         ('logic-puzzle-1.html', 'OF לוג׳יק', 'אובייקט QUESTIONS בתוך ה-HTML'),
         ('trivia-1.html', 'OF חושב — טריוויה', '`fetch /games/trivia-questions.json` (מפתחות גיל "6", "10", "13", ולכל גיל נושאים)')]
w('| משחק | נתיב | פעיל? | מקור השאלות |\n|---|---|---|---|')
for f, t, src in games:
    r = gc.get('games/' + f)
    act = ('כן' if r and r.get('is_active') else 'לא') + ' (games_catalog)' if r else ('לא נמצא ב-games_catalog' if db_done else 'לפי seed: כן; ערך אמיתי: ממתין למסד')
    w(f'| {t} | `public/games/{f}` | {act} | {src} |')
w('| מנחה משחק חי (Live Game) | `public/game.html` | פעיל (דף ציבורי `/game/<code>`) | טבלאות `live_games` / `live_game_questions`. השאלות מוזנות ידנית ע"י SA, ואין ייבוא מבנק הטריוויה |')
if db_done:
    extra = [r for p, r in gc.items() if p.replace('games/', '') not in {g[0] for g in games}]
    for r in extra: w(f"| {r.get('title')} | `{r.get('file_path')}` | {'כן' if r.get('is_active') else 'לא'} | שורה ב-games_catalog בלי קובץ מוכר ב-repo |")
w('\n**בנק הטריוויה:** `trivia-questions.json` בשרת זהה לגרסה ב-git (3,208,585 bytes, נבדק byte-by-byte). ה-endpoint `POST /api/sa/trivia-questions` דורס את אותו קובץ ולא שומר קבצים נוספים, ולכן אין "קובצי שאלות נוספים". שאלות שה-SA העלה בדרכים אחרות נמצאות במסד: `quest_library*`, `quiz_*` ו-`live_game_questions`. שימו לב: ב-Render, אם לא מחובר persistent disk, קובץ שה-SA דרס נמחק ב-deploy הבא. הקובץ בשרת כרגע זהה ל-git.')
w('\n**רמות:** `GAME_LEVELS_BY_PATH` מגדיר רמות רק ל-3 משחקים (אנגלית, עברית, מתמטיקה). שאר הקבועים נמצאים ב-`constants.json` → `games`.')
w('\n## 4. מה זה "אתגרים" (ב.4)\n')
w('אין במערכת ישות אחת בשם "אתגר". המילה משמשת ב-UI לשתי מערכות שונות, ולידן יש עוד מערכות דומות:\n')
w('| שם | מה זה | למי | מקור התוכן | יוצא אל |\n|---|---|---|---|---|')
w('| **אקדמיה** ("אתגרי אקדמיה" במשפחה, "הכשרות/חפיפות" בעסק) | חבילות חידון רב-ברירה עם סף מעבר ותגמול FLW. נוצרות ידנית או ב-AI (Gemini), מוקצות למשתמש או מוגרלות ("הגרל לי אתגר מהיר") | משפחה: ילדים. עסק: עובדים | טבלאות `quiz_bundles`, `quiz_questions`, `user_assignments`. routes: `/api/academy/*` | `db/quiz_bundles.json`, `db/quiz_questions.json`, `db/quiz_bundles_audience.json` (סוג הקבוצה הבעלים: FAMILY/BUSINESS/SYSTEM), `db/stats_academy_assignments.json` |')
w('| **קווסטים** ("אתגרים פעילים/שהושלמו" במודל הילד אצל ההורה) | סט שאלות שהורה מקצה לילד, עם FLW וציון מעבר | משפחה: ילד | `kid_quests`, `kid_quest_questions`, `kid_quest_results`. מועתק מ-`quest_library` | `db/kid_quests.json` (מבנה בלבד, בלי שיוך לילד), `db/kid_quest_questions.json`, `db/stats_kid_quests.json` |')
w('| **ספריית קווסטים** | תבניות קווסט: מובנות (builtin), ציבוריות, קהילתיות, פרטיות | הורים (משפחה), SA | `quest_library*` + `BUILTIN_QUESTS_DATA` | `db/quest_library*.json`, `content/BUILTIN_QUESTS_DATA.json` |')
w('| **seed_quizzes.js** (שורש) | 8 חבילות אקדמיה (4 לילדים, 4 להכשרת עובדים 18+) | ילד + עסק | קובץ בלבד. **לא נטען בשום מקום בקוד**, ולכן לא נכתב לשום טבלה | `content/academy_seed_quizzes_root.json` |')
w('| **services/seed_quizzes.js** (= old/seed_quizzes130326.js, זהים) | 8 חבילות ילדים | ילד | קובץ בלבד, **לא בשימוש** | `content/academy_seed_quizzes_services.json` |')
w('| **seedqabook.js** | לא תוכן למשתמשים: סורק את `tests/*.spec.js` ומעלה ~392 מקרי בדיקה ל-"ספר QA" של ה-SA (DELETE+POST ב-HTTP) | צוות פנימי (SA) | `sa_product_book` | `db/sa_product_book.json` |')
w('| משחקי ילדים / טריוויה / משחק חי | ראו סעיפים 3 ו-5 | ילד / משפחה / קהילה | | |')
w('\nלא נמצאו: "אתגר חיסכון" או "אתגר משפחתי" (חיסכון = `goals`, ולא נקרא אתגר), וגם לא טבלאות mission / lesson / course. ב-Zone Manager אין אתגרים או אקדמיה. הערה: הטבלה `quiz_bundles` נוצרת רק ב-`GET /setup-db` ולא ב-CREATE IF NOT EXISTS.')
w('\n## 5. פירוט לפי סעיף\n')
w('**א. משחקים:** `db/games_catalog.json` (כל השורות, כולל לא פעילות; ' + ('דמויות base64 נשמרו ב-`media/games_catalog/`' if os.path.isdir(os.path.join(OUT, 'media', 'games_catalog')) else 'אין דמויות base64 במסד: `character_url` נשאר כמו שהוא (ריק או כתובת/נתיב), וכתובות תמונה מופיעות ב-`media/_remote_urls.json`') + '), `db/games_global_config.json`. מ-`game_sessions`, `game_assignments` ו-`kid_free_play_log` יוצאה רק סטטיסטיקה: `stats_games_by_game.json` (סבבים, שחקנים ייחודיים, FLW, הקצאות וימי משחק חופשי לכל משחק), `stats_games_by_subject.json`, ו-`stats_game_sessions_orphans.json` (סשנים של משחק שנמחק).')
w('\n**ב. ארנק FLW לילד:** `db/flw_kid_config_defaults.json` (ברירות מחדל של העמודות) ו-`constants.json` → `flw_kid` (חוקים). לא יצאה אף שורת משתמש. `flw_kid_config_global_rows` יוצא רק אם קיימות שורות בלי משפחה וילד. דירוגים ודיווחים של קווסטים: `stats_quest_library_ratings_reports.json`.')
w('\n**ג. משחקים חיים:** `db/live_games.json` (כולל חסות, פרס וטקסט WhatsApp; הלוגו והדמות נשמרו ב-`media/live_games/<id>_sponsor_logo|character_image.<ext>`), `db/live_game_questions.json`, `db/stats_live_games.json` (משתתפים, מאושרים, תשובות, % נכונות, זמן תגובה ממוצע, מספר קבוצות ששויכו). הטקסטים הקבועים ב-`constants.json` → `live_games`: הזמנת WhatsApp, WhatsApp אישי, התראת שיוך + תיבת דואר, "המשחק עומד להתחיל", תוויות העורך ומקורות הצטרפות. אין תבניות push, SMS או email למשחק חי.')
w('\n**ד. קול העם:** כל הטבלאות שביקשת. `author_profiles.json` כולל מזהה מוסווה, `author_display_name`, תג, מונים, ומספר פריטים ופרסומים. bio, אווטאר ושער לא יוצאו. `content_comments.json` כולל טקסט, היררכיה (`parent_comment_id`), `is_hidden`, `is_solution`, וכותב מוסווה. לתגובות, שמירות והצבעות יש רק מונים: `stats_content_reactions|saves|solution_votes.json`. `content_reports.json` כולל רק סטטוס PENDING, ורק סיבה, פריט/תגובה ותאריך. האוספים: רק ציבוריים. הקבועים, ספי המודרציה, מכסת ה-AI, ההודעות, הפרומפטים והקטגוריות נמצאים ב-`constants.json` → `kol_haam`.')
w('\n**ה. שוקה:** 4 טבלאות הקמפיינים במלואן (`community_campaigns`, `community_campaign_businesses`, `community_campaign_products`, `community_campaign_requests`; `business_group_id` מוסווה ל-`fam_`). מ-`store_orders` יצאו רק `stats_store_orders_by_campaign.json` (הזמנות, מחזור, מספר עסקים, תאריכים) ו-`..._by_campaign_status.json`. `docs/test-checklist-shuka.md` נמצא ב-`files/docs/`.')
w('\n## 6. מה לא נמצא, לא יוצא, או דורש תשומת לב\n')
w('- **`author_display_name` לא קיים כעמודה.** מה שהאפליקציה מציגה הוא `author_profiles.display_name` אם קיים (נוסף רק ב-endpoint של seed לדוגמה), ואחרת שם הקבוצה (`family_groups.name`). כך נבנה השדה. זה השם היחיד שיוצא בכל הייצוא.')
w('- **אין התראות בקול העם.** לא נמצאו push, WhatsApp, email או התראה פנימית לאף אירוע (תגובה, תגובת אימוג׳י, דיווח, בחירת עורך, הישג). הישג רק נרשם ומשלם FLOW.')
w('- **אין system prompt** לעוזר הכתיבה. יש 3 פרומפטי user (עריכה, בטיחות, תמונת שער). המודל הוא `claude-sonnet-4-6`. המפתח לא יוצא.')
w('- **מכסת AI:** בקוד 20 ביום למשפחה (ניתן לשינוי ב-`system_settings.kh_ai_copilot_daily_limit`), אבל ה-UI כותב "עד 10 קריאות ביום". אין מכסה חודשית. הערך שבמסד לא יוצא, כי `system_settings` לא בתחום הבקשה.')
w('- **"5 דיווחים"** מכניס פריט להסגר (`is_quarantined`) ומסתיר תגובה. **50/250** הם ספי ציון הטרנד בשבוע הראשון, לרצף מקומי/ארצי. אחרי 3 ברצף מקבלים את התג. **60 יום** בלי פרסום = הורדה ל-LEGACY. ספריית הקווסטים מוסתרת אחרי **3** דיווחים, או אחרי ממוצע מתחת ל-2.5 עם 5 דירוגים לפחות.')
w('- **הודעות `content_reports` מסוג SAFETY_AI_FLAG לא נשמרות** (באג בקוד: עמודה לא קיימת), ולכן הן לא מופיעות בייצוא.')
w('- **לא יוצאו בכוונה:** `content_version_history`, `draft_collaborators`, `kh_html_backup`, `content_views_log`, `content_shares_log`, `comment_reactions`, `comment_mentions`, `author_achievements`, `author_followers`, `content_flow_rewards`, `ai_copilot_usage_log`, `kh_ai_copilot_usage`, `kid_quest_results` (רק סטטיסטיקה), `live_game_participants`/`answers` (רק סטטיסטיקה), `live_game_assignments` (רק מספר), `flw_kid_wallets`, `flw_kid_redeem_requests`, `sa_qa_*`. כולם מכילים נתוני משתמשים ולא נכללו בבקשה. אפשר להוסיף לפי בקשה.')
w('- **פרטיות בטקסט חופשי:** כתובות מייל ומספרי טלפון ישראליים בתוך טקסט חופשי (גוף כתבות, תגובות, הודעות בקשה בשוקה וכו׳) הוחלפו ב-`[email removed]` / `[phone removed]`. שמות פרטיים שמופיעים בטקסט חופשי (למשל בכותרת קווסט שהורה כתב) **לא** זוהו ולא הוסרו אוטומטית.')
w('- **עמודות שהוסרו אוטומטית:** כל עמודה ששמה מעיד על מייל, טלפון, סיסמה, טוקן, מפתח, כתובת, IP או שם אישי (nickname, display_name, customer_name, updated_by, created_by_sa). הפירוט לכל עמודה נמצא ב-`_schema.json` בשדה `export`.')
w('- **תמונות:** בקול העם, תמונות השער עולות ישירות ל-Cloudinary (URL), וה-sanitizer מוחק תמונות base64 מתוך HTML. תמונות המשחק החי שמורות ב-base64 ולכן חולצו לקבצים. תמונות דמו של קול העם מגיעות מ-`/kol-haam-assets` (מועתקות) ומ-Unsplash (`/api/kol-haam/fix-covers`).')
w('- **מסמכים:** תאריכי git לא אמינים (כל הקבצים יובאו ב-2026-10-06), ולכן התאריכים נלקחו מתוך המסמכים עצמם.')
w('\n## 7. מסמכים, ומה עדכני יותר מ-spec-games.md ו-spec-kol-haam.md\n')
w('`public/docs/spec-games.md` ו-`public/docs/spec-kol-haam.md` נושאים תאריך **24.08.2026**, והם קצרים (~4.5KB ו-~7KB): אין בהם ספים, מכסות, פרומפטים או טקסטים.\n')
w('**עדכניים יותר:**')
w('- `docs/system-spec/` (15–16.10.2026, ראו `HANDOFF.md`): מפרט as-built ו-to-be מלא. לקול העם: `spec/out/rules-kolhaam.html` (חוקים עסקיים), `tobe-kolhaam.html` (אפיון יעד), `api-kolhaam.html`, `spec/dec-kolhaam.json` / `appr-KH.json` (החלטות). למשחקים, קווסטים ואקדמיה: `rules-family.html`, `tobe-family.html`, `api-family.html`. לשוקה ולמשחק החי בקהילה: `rules-community.html`, `tobe-community.html`, `api-community.html`. חוצי-מערכת: `s1-erd.html`, `s1-messages.html`, `s1-prompts.html`, `s1-seed.html`, `s1-glossary.html`, `db.html`, `system-doc.html`, `content/inline-data/*`.')
w('- `public/docs/spec-community-security-audit.md` (25.08.2026, יום אחד אחרי).')
w('- לשוקה אין תאריך במסמכים (`docs/spec-shuka-feature.md`, `WEFLOWZ-shuka-customer-doc.md`, `test-checklist-shuka.md`). לאקדמיה ולקווסטים: `public/docs/spec-kids-batch-*.md`.')
w('\n## 8. מיפוי ההסוואה\n')
w('- `usr_NNNNN` = משתמש (`users.id`), `fam_NNNNN` = משפחה/עסק (`family_groups.id`, כולל `business_group_id`, `owner_group_id`, ו-`quest_library.community_id` שמצביע על family_groups), `mgr_NNNNN` = מנהל אזור (`community_campaigns.created_by_manager_id`).')
w('- כל המזהים מ-`users` ומ-`family_groups` נקראו, עורבבו בסדר אקראי (`secrets.SystemRandom`, CSPRNG) ומוספרו ברצף. לכן המספר המוסווה לא חושף את המזהה האמיתי ולא את הסדר. מזהה שמופיע בטבלה אך כבר לא קיים (שורה שנמחקה) מקבל מספר המשך.')
w('- המיפוי **זהה בכל הקבצים** של הריצה הזו. טבלת המיפוי (`PRIVATE_mask_map.json`) נשמרה רק בתיקיית המשתמש של מי שהריץ, מחוץ לפרויקט ול-`export/`, ולא נשלחת. ריצה חוזרת תייצר מיפוי חדש.')
w('- **עמודות שמוסוו:** כל עמודה עם FK ל-`users` או ל-`family_groups`, וגם עמודות בלי FK ששמן מעיד על משתמש או קבוצה (user_id, author_user_id, created_by, group_id, owner_group_id וכו׳). `quiz_bundles.created_by` שומר מחרוזת: מספר → `fam_`, ערך מילולי (SYSTEM/SEED) נשמר כמו שהוא. לכל עמודה רשום ב-`_schema.json` אם היא `masked:usr|fam|mgr`.')
w('- **לא מוסווים:** מזהי קהילה (`communities.id`), מזהי תוכן, קטגוריות, משחקים וקמפיינים. אלה מזהים של ישויות ולא של אנשים, ונשמרו כדי שהקשרים בין הקבצים יישמרו.')
w('\n## 9. איך הופק\n')
w('**הרצה:** `pip install psycopg2-binary`, ואז מתוך `export/_tools/`: `EXPORT_DATABASE_URL=... python3 export_db.py <export-dir> <private-map-path-outside-export>`, אחריו `python3 fetch_media.py <export-dir>` ו-`python3 build_readme.py <export-dir>`. אם ה-host ב-URL עדיין שגוי, אפשר להגדיר `EXPORT_DB_HOST_OVERRIDE=<host>`.\n')
w('סקריפט Python (psycopg2) עם `set_session(readonly=True)`. בנוסף יש שומר בקוד שמאפשר רק `SELECT` / `WITH`, ו-`rollback` בסוף. התמונות החיצוניות מורדות ב-HTTP GET ציבורי (fetch_media.py). הסקריפטים נבדקו קודם על מסד בדיקה מקומי עם נתונים מדומים.')
open(os.path.join(OUT, 'README.md'), 'w').write('\n'.join(L) + '\n')
print('README written, db_done=', db_done)
