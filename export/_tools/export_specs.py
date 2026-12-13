# ═══════════════ A. GAMES ═══════════════
export_table('games_catalog')
export_table('games_global_config')
gs_ok = has('game_sessions', 'game_id'); ga_ok = has('game_assignments', 'game_id'); fp_ok = has('kid_free_play_log', 'game_id')
if 'games_catalog' in tables:
    export_sql('stats_games_by_game', f"""
      SELECT g.id AS game_id, g.title, g.subject, g.file_path, g.is_active,
        {'(SELECT COUNT(*) FROM game_sessions s WHERE s.game_id=g.id)' if gs_ok else 'NULL'} AS sessions_rounds,
        {'(SELECT COUNT(DISTINCT s.child_user_id) FROM game_sessions s WHERE s.game_id=g.id)' if gs_ok else 'NULL'} AS sessions_unique_players,
        {'(SELECT COALESCE(SUM(s.flw_earned),0) FROM game_sessions s WHERE s.game_id=g.id)' if gs_ok else 'NULL'} AS sessions_flw_total,
        {'(SELECT ROUND(AVG(s.score),1) FROM game_sessions s WHERE s.game_id=g.id)' if gs_ok else 'NULL'} AS sessions_avg_score,
        {'(SELECT MAX(s.played_at) FROM game_sessions s WHERE s.game_id=g.id)' if gs_ok else 'NULL'} AS sessions_last_played,
        {'(SELECT COUNT(*) FROM game_assignments a WHERE a.game_id=g.id)' if ga_ok else 'NULL'} AS assignments_count,
        {'(SELECT COALESCE(SUM(a.rounds_used),0) FROM game_assignments a WHERE a.game_id=g.id)' if ga_ok else 'NULL'} AS assignments_rounds_used,
        {'(SELECT COUNT(DISTINCT a.child_user_id) FROM game_assignments a WHERE a.game_id=g.id)' if ga_ok else 'NULL'} AS assignments_unique_kids,
        {'(SELECT COUNT(*) FROM kid_free_play_log f WHERE f.game_id=g.id)' if fp_ok else 'NULL'} AS free_play_days,
        {'(SELECT COUNT(DISTINCT f.child_user_id) FROM kid_free_play_log f WHERE f.game_id=g.id)' if fp_ok else 'NULL'} AS free_play_unique_kids
      FROM games_catalog g ORDER BY g.id""", 'games_catalog+game_sessions+game_assignments+kid_free_play_log', 'aggregate per game')
    if gs_ok:
        export_sql('stats_games_by_subject', """
          SELECT g.subject, COUNT(s.id) AS sessions_rounds, COUNT(DISTINCT s.child_user_id) AS unique_players,
                 COALESCE(SUM(s.flw_earned),0) AS flw_total, ROUND(AVG(s.score),1) AS avg_score
          FROM games_catalog g LEFT JOIN game_sessions s ON s.game_id=g.id GROUP BY g.subject ORDER BY 2 DESC""",
          'games_catalog+game_sessions', 'aggregate per subject')
        export_sql('stats_game_sessions_orphans', """SELECT COUNT(*) AS sessions_without_catalog_game, COALESCE(SUM(flw_earned),0) AS flw
          FROM game_sessions s WHERE s.game_id IS NULL OR NOT EXISTS (SELECT 1 FROM games_catalog g WHERE g.id=s.game_id)""",
          'game_sessions', 'sessions whose game was deleted / null')

# ═══════════════ B. QUESTS / ACADEMY ═══════════════
export_table('quest_library')
export_table('quest_library_questions')
if 'quest_library' in tables:
    export_sql('stats_quest_library_ratings_reports', f"""
      SELECT ql.id AS quest_id, ql.title,
        {'(SELECT ROUND(AVG(r.rating)::numeric,2) FROM quest_library_ratings r WHERE r.quest_id=ql.id)' if 'quest_library_ratings' in tables else 'NULL'} AS rating_avg,
        {'(SELECT COUNT(*) FROM quest_library_ratings r WHERE r.quest_id=ql.id)' if 'quest_library_ratings' in tables else 'NULL'} AS rating_count,
        {'(SELECT COUNT(*) FROM quest_library_reports r WHERE r.quest_id=ql.id)' if 'quest_library_reports' in tables else 'NULL'} AS report_count
      FROM quest_library ql ORDER BY ql.id""", 'quest_library_ratings+quest_library_reports', 'per-quest aggregate')
export_table('kid_quests', keep_only=['id', 'title', 'subject', 'description', 'flw_reward', 'pass_score', 'status', 'created_at', 'shared_to_library', 'library_source_id'])
export_table('kid_quest_questions')
if 'kid_quest_results' in tables:
    export_sql('stats_kid_quests', """SELECT quest_id, COUNT(*) AS attempts, ROUND(AVG(score),1) AS avg_score, COALESCE(SUM(flw_earned),0) AS flw_total
       FROM kid_quest_results GROUP BY quest_id ORDER BY quest_id""", 'kid_quest_results', 'aggregate per kid quest')
# Academy (quiz bundles) — created_by holds a groupId string or literal SYSTEM/SEED
export_table('quiz_bundles', mask_extra={'created_by': 'fam'})
export_table('quiz_questions')
if has('quiz_bundles', 'created_by') and has('family_groups', 'type'):
    export_sql('quiz_bundles_audience', """SELECT qb.id AS bundle_id, qb.type AS bundle_type, qb.age_group,
         CASE WHEN qb.created_by ~ '^[0-9]+$' THEN (SELECT fg.type FROM family_groups fg WHERE fg.id=qb.created_by::int) ELSE qb.created_by END AS owner_group_type
       FROM quiz_bundles qb ORDER BY qb.id""", 'quiz_bundles+family_groups.type', 'audience of each bundle (owner group type: FAMILY/BUSINESS/...)')
if has('user_assignments', 'bundle_id'):
    export_sql('stats_academy_assignments', """SELECT bundle_id, COUNT(*) AS assignments, COUNT(DISTINCT user_id) AS unique_users,
         COUNT(*) FILTER (WHERE status='completed') AS completed, COUNT(*) FILTER (WHERE status='failed') AS failed, ROUND(AVG(score),1) AS avg_score
       FROM user_assignments GROUP BY bundle_id ORDER BY bundle_id""", 'user_assignments', 'aggregate per bundle')
export_table('sa_product_book')   # QA-book test registry written by seedqabook.js
# flw_kid_config: defaults only (no rows)
if 'flw_kid_config' in tables:
    write('flw_kid_config_defaults', [{'column': c['column_name'], 'type': c['data_type'], 'default': c['column_default']} for c in cols_of('flw_kid_config')])
    schema_out['flw_kid_config_defaults'] = {'source_table': 'flw_kid_config', 'description': 'column defaults only; no user rows exported'}
    if has('flw_kid_config', 'child_user_id', 'family_group_id'):
        export_table('flw_kid_config', where='child_user_id IS NULL AND family_group_id IS NULL', out_name='flw_kid_config_global_rows')

# ═══════════════ C. LIVE GAMES ═══════════════
export_table('live_games')
export_table('live_game_questions')
if 'live_games' in tables:
    p_ok = has('live_game_participants', 'game_id'); a_ok = has('live_game_answers', 'game_id')
    appr = has('live_game_participants', 'approved')
    export_sql('stats_live_games', f"""
      SELECT g.id AS game_id, g.title, g.status,
        {'(SELECT COUNT(*) FROM live_game_participants p WHERE p.game_id=g.id)' if p_ok else 'NULL'} AS participants,
        {'(SELECT COUNT(*) FROM live_game_participants p WHERE p.game_id=g.id AND p.approved)' if appr else 'NULL'} AS approved_participants,
        {'(SELECT COUNT(*) FROM live_game_answers a WHERE a.game_id=g.id)' if a_ok else 'NULL'} AS answers,
        {'(SELECT ROUND(100.0*AVG(CASE WHEN a.is_correct THEN 1 ELSE 0 END),1) FROM live_game_answers a WHERE a.game_id=g.id)' if a_ok else 'NULL'} AS correct_rate_pct,
        {'(SELECT ROUND(AVG(a.response_time_ms)) FROM live_game_answers a WHERE a.game_id=g.id)' if a_ok else 'NULL'} AS avg_response_ms,
        {'(SELECT COUNT(*) FROM live_game_assignments x WHERE x.game_id=g.id)' if 'live_game_assignments' in tables else 'NULL'} AS assigned_groups
      FROM live_games g ORDER BY g.id""", 'live_game_participants+live_game_answers+live_game_assignments', 'aggregate per live game')

# ═══════════════ D. KOL HAAM ═══════════════
export_table('content_items')
for t in ['content_categories', 'content_tags', 'content_items_tags', 'content_series', 'achievement_types', 'editor_picks',
          'content_engagement_metrics', 'kh_scan_whitelist']:
    export_table(t)
if 'author_profiles' in tables:
    apc = {c['column_name'] for c in cols_of('author_profiles')}
    want = [c for c in ['id', 'home_community_id', 'badge_level', 'badge_label', 'badge_achieved_at', 'local_streak_count', 'global_streak_count',
                        'reputation_score', 'total_earned_flow', 'front_page_count', 'is_revoked', 'revoked_until', 'last_published_at', 'created_at'] if c in apc]
    dn = 'COALESCE(NULLIF(ap.display_name,\'\'), fg.name)' if 'display_name' in apc else 'fg.name'
    rows = q(f"""SELECT ap.family_group_id AS _fam, {dn} AS author_display_name, {', '.join('ap.' + c for c in want)},
                 (SELECT COUNT(*) FROM content_items ci WHERE ci.author_profile_id=ap.id) AS items_count,
                 (SELECT COUNT(*) FROM content_items ci WHERE ci.author_profile_id=ap.id AND ci.status LIKE 'PUBLISHED%%') AS published_count
                 FROM author_profiles ap LEFT JOIN family_groups fg ON fg.id=ap.family_group_id ORDER BY ap.id""")
    out = []
    for r in rows:
        o = {'id': r['id'], 'author_family_masked': mask('fam', r['_fam']), 'author_display_name': r['author_display_name']}
        o.update({c: r[c] for c in want if c != 'id'}); o['items_count'] = r['items_count']; o['published_count'] = r['published_count']
        out.append(o)
    write('author_profiles', out)
    schema_out['author_profiles'] = {'source_table': 'author_profiles (+family_groups.name for display name)',
        'note': 'author_display_name = author_profiles.display_name if set, else family_groups.name (what the app shows). bio/avatar/cover not exported.',
        'columns': [{'name': c['column_name'], 'type': c['data_type'], 'export': ('masked:fam->author_family_masked' if c['column_name'] == 'family_group_id' else ('kept' if c['column_name'] in want else ('used:author_display_name' if c['column_name'] == 'display_name' else 'dropped:not-requested')))} for c in cols_of('author_profiles')]}
export_table('content_comments')
for t, col in [('content_reactions', 'content_item_id'), ('content_saves', 'content_item_id')]:
    if has(t, col):
        extra_g = ', reaction_type' if has(t, 'reaction_type') else ''
        export_sql(f'stats_{t}', f"SELECT {col}{extra_g}, COUNT(*) AS count FROM {t} GROUP BY {col}{extra_g} ORDER BY {col}", t, 'count per item')
if has('solution_votes', 'comment_id'):
    vt = ', vote_type' if has('solution_votes', 'vote_type') else ''
    export_sql('stats_solution_votes', f"""SELECT c.content_item_id, v.comment_id{(', v.vote_type' if vt else '')}, COUNT(*) AS votes
       FROM solution_votes v LEFT JOIN content_comments c ON c.id=v.comment_id GROUP BY 1,2{(',3' if vt else '')} ORDER BY 1,2""", 'solution_votes', 'votes per comment/item')
if 'content_reports' in tables:
    keep_r = [c for c in ['id', 'reason', 'content_item_id', 'comment_id', 'created_at'] if has('content_reports', c)]
    where_r = "status='PENDING'" if has('content_reports', 'status') else None
    export_table('content_reports', where=where_r, keep_only=keep_r)
if 'user_collections' in tables:
    ucc = {c['column_name'] for c in cols_of('user_collections')}
    pubcol = next((c for c in ['is_public', 'visibility', 'is_shared'] if c in ucc), None)
    if pubcol:
        w = f"{pubcol} = true" if pubcol != 'visibility' else "visibility = 'public'"
        export_table('user_collections', where=w)
        export_table('user_collection_items', where=f"collection_id IN (SELECT id FROM user_collections WHERE {w})")
    else:
        notes['user_collections'] = 'no public flag column found — not exported'

# ═══════════════ E. SHUKA ═══════════════
export_table('community_campaigns', mask_extra={'created_by_manager_id': 'mgr'})
for t in ['community_campaign_businesses', 'community_campaign_products', 'community_campaign_requests']:
    export_table(t)
if has('store_orders', 'campaign_id'):
    export_sql('stats_store_orders_by_campaign', """SELECT campaign_id, COUNT(*) AS orders, COALESCE(SUM(total_amount),0) AS revenue,
         COUNT(DISTINCT group_id) AS businesses, MIN(created_at) AS first_order, MAX(created_at) AS last_order
       FROM store_orders WHERE campaign_id IS NOT NULL GROUP BY campaign_id ORDER BY campaign_id""", 'store_orders', 'orders & revenue per campaign (no customer data)')
    export_sql('stats_store_orders_by_campaign_status', """SELECT campaign_id, status, COUNT(*) AS orders, COALESCE(SUM(total_amount),0) AS revenue
       FROM store_orders WHERE campaign_id IS NOT NULL GROUP BY 1,2 ORDER BY 1,2""", 'store_orders', 'per campaign and order status')
