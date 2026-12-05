from datetime import datetime, timezone
from sqlalchemy import text
from app.database.connection import engine


class AnalyticsService:
    RETENTION_DAYS = 90

    @staticmethod
    def record(user_id, session_id, path, method, status_code, duration_ms):
        if not session_id or not path or path.startswith('/static/'):
            return
        try:
            with engine.begin() as connection:
                connection.execute(text('''
                    INSERT INTO saas_activity_events
                      (user_id, session_id, path, method, status_code, duration_ms)
                    VALUES (:user_id, :session_id, :path, :method, :status_code, :duration_ms)
                '''), {
                    'user_id': user_id,
                    'session_id': session_id[:64],
                    'path': path[:300],
                    'method': method[:10],
                    'status_code': int(status_code),
                    'duration_ms': max(0, int(duration_ms)),
                })
                connection.execute(text('''
                    DELETE FROM saas_activity_events
                    WHERE created_at < CURRENT_TIMESTAMP - INTERVAL '90 days'
                '''))
        except Exception:
            # Analytics must never break the product request.
            return

    @staticmethod
    def summary(days=14):
        days = min(max(int(days or 14), 1), 90)
        with engine.begin() as connection:
            totals = connection.execute(text('''
                SELECT
                  (SELECT COUNT(*) FROM saas_users) AS total_users,
                  (SELECT COUNT(*) FROM saas_users WHERE status = 'active') AS active_accounts,
                  (SELECT COUNT(*) FROM saas_users WHERE email_verified_at IS NOT NULL) AS verified_users,
                  (SELECT COUNT(DISTINCT user_id) FROM saas_activity_events
                   WHERE user_id IS NOT NULL AND created_at >= CURRENT_TIMESTAMP - INTERVAL '15 minutes') AS active_users_15m,
                  (SELECT COUNT(DISTINCT session_id) FROM saas_activity_events
                   WHERE created_at >= CURRENT_TIMESTAMP - INTERVAL '15 minutes') AS active_sessions_15m,
                  (SELECT COUNT(*) FROM saas_activity_events
                   WHERE created_at >= CURRENT_TIMESTAMP - (:days * INTERVAL '1 day')) AS events
            '''), {'days': days}).mappings().one()
            plans = connection.execute(text('''
                SELECT plan, COUNT(*) AS count FROM saas_users GROUP BY plan ORDER BY plan
            ''')).mappings().all()
            daily = connection.execute(text('''
                SELECT DATE(created_at) AS day,
                       COUNT(DISTINCT user_id) FILTER (WHERE user_id IS NOT NULL) AS users,
                       COUNT(DISTINCT session_id) AS sessions,
                       COUNT(*) AS events
                FROM saas_activity_events
                WHERE created_at >= CURRENT_TIMESTAMP - (:days * INTERVAL '1 day')
                GROUP BY DATE(created_at) ORDER BY day
            '''), {'days': days}).mappings().all()
            pages = connection.execute(text('''
                SELECT path, COUNT(*) AS views,
                       COUNT(DISTINCT user_id) FILTER (WHERE user_id IS NOT NULL) AS users
                FROM saas_activity_events
                WHERE (method = 'VIEW' OR (method = 'GET' AND path IN ('/', '/app')))
                  AND status_code < 400
                  AND created_at >= CURRENT_TIMESTAMP - (:days * INTERVAL '1 day')
                GROUP BY path ORDER BY views DESC LIMIT 60
            '''), {'days': days}).mappings().all()
            recent = connection.execute(text('''
                SELECT e.path, e.method, e.status_code, e.duration_ms, e.created_at,
                       u.email, u.display_name
                FROM saas_activity_events e LEFT JOIN saas_users u ON u.id = e.user_id
                ORDER BY e.created_at DESC LIMIT 20
            ''')).mappings().all()
        from app.services.site_access_service import PAGES, ADMIN_LABELS
        labels = {key: label for key, label, _ in PAGES} | ADMIN_LABELS | {"account-settings":"Impostazioni"}
        pages = [{**dict(row), "label": labels.get(row["path"].removeprefix("/view/"), row["path"])} for row in pages]
        def serialize(row):
            return {key: (value.isoformat() if hasattr(value, 'isoformat') else value) for key, value in dict(row).items()}
        return {
            'window_days': days,
            'totals': serialize(totals),
            'plans': [serialize(row) for row in plans],
            'daily': [serialize(row) for row in daily],
            'top_pages': [serialize(row) for row in pages],
            'recent': [serialize(row) for row in recent],
        }
