"""Dual-backend persistence (SQLite local fallback + Supabase PostgreSQL via DATABASE_URL)."""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from .config import BASE_DIR


def _database_url() -> str:
    return os.getenv('DATABASE_URL', '').strip()


def is_postgres() -> bool:
    url = _database_url().lower()
    return url.startswith('postgres://') or url.startswith('postgresql://')


def _db_path() -> Path:
    custom = os.getenv('JOBMATCH_DB_PATH', '').strip()
    if custom:
        p = Path(custom)
        return p if p.is_absolute() else BASE_DIR / p
    return BASE_DIR / 'data' / 'jobmatch.db'


def _uploads_dir() -> Path:
    custom = os.getenv('JOBMATCH_UPLOADS_DIR', '').strip()
    if custom:
        p = Path(custom)
        return p if p.is_absolute() else BASE_DIR / p
    return BASE_DIR / 'uploads'


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _CompatConn:
    """Thin wrapper normalizing SQLite '?' placeholders to PostgreSQL '%s'."""

    def __init__(self, raw_conn: Any, pg: bool):
        self._conn = raw_conn
        self._pg = pg

    def execute(self, sql: str, params: tuple | list = ()) -> Any:
        if self._pg:
            import psycopg2.extras
            cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(sql.replace('?', '%s'), params)
            return cur
        return self._conn.execute(sql, params)

    def executescript(self, script: str) -> None:
        if self._pg:
            cur = self._conn.cursor()
            cur.execute(script)
            cur.close()
        else:
            self._conn.executescript(script)


@contextmanager
def get_conn() -> Iterator[_CompatConn]:
    if is_postgres():
        import psycopg2
        raw = psycopg2.connect(_database_url())
        conn = _CompatConn(raw, pg=True)
        try:
            yield conn
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()
    else:
        path = _db_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(str(path), timeout=15.0, check_same_thread=False)
        raw.row_factory = sqlite3.Row
        raw.execute('PRAGMA foreign_keys = ON;')
        conn = _CompatConn(raw, pg=False)
        try:
            yield conn
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()


def init_db() -> None:
    _uploads_dir().mkdir(parents=True, exist_ok=True)
    if is_postgres():
        schema_file = BASE_DIR / 'supabase_schema.sql'
        ddl = schema_file.read_text(encoding='utf-8')
        with get_conn() as conn:
            conn.executescript(ddl)
        return

    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                education TEXT DEFAULT '',
                experience_level TEXT DEFAULT '',
                preferred_job_title TEXT DEFAULT '',
                preferred_location TEXT DEFAULT '',
                preferred_work_type TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS user_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                skill_name TEXT NOT NULL,
                skill_level TEXT DEFAULT 'Intermediate',
                source TEXT DEFAULT 'manual',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE (user_id, skill_name COLLATE NOCASE)
            );

            CREATE TABLE IF NOT EXISTS resumes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                file_name TEXT NOT NULL,
                secure_file_path TEXT NOT NULL,
                extracted_info TEXT DEFAULT '{}',
                uploaded_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS viewed_jobs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                job_id TEXT NOT NULL,
                job_title TEXT DEFAULT '',
                company TEXT DEFAULT '',
                location TEXT DEFAULT '',
                country TEXT DEFAULT '',
                source TEXT DEFAULT '',
                job_url TEXT DEFAULT '',
                first_viewed_at TEXT NOT NULL,
                last_viewed_at TEXT NOT NULL,
                view_count INTEGER DEFAULT 1,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE (user_id, job_id)
            );

            CREATE TABLE IF NOT EXISTS applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                job_id TEXT NOT NULL,
                job_title TEXT DEFAULT '',
                company TEXT DEFAULT '',
                location TEXT DEFAULT '',
                country TEXT DEFAULT '',
                source TEXT DEFAULT '',
                job_url TEXT DEFAULT '',
                applied_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                status TEXT DEFAULT 'Applied',
                notes TEXT DEFAULT '',
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                UNIQUE (user_id, job_id)
            );

            CREATE TABLE IF NOT EXISTS saved_jobs (
                user_id INTEGER NOT NULL,
                job_id TEXT NOT NULL,
                job_title TEXT DEFAULT '',
                company TEXT DEFAULT '',
                location TEXT DEFAULT '',
                country TEXT DEFAULT '',
                source TEXT DEFAULT '',
                job_url TEXT DEFAULT '',
                saved_at TEXT NOT NULL,
                PRIMARY KEY (user_id, job_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_user_skills_user ON user_skills(user_id);
            CREATE INDEX IF NOT EXISTS idx_viewed_jobs_user ON viewed_jobs(user_id);
            CREATE INDEX IF NOT EXISTS idx_applications_user ON applications(user_id);
            CREATE INDEX IF NOT EXISTS idx_saved_jobs_user ON saved_jobs(user_id);
            """
        )


def _row_to_user(row: Any) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        'user_id': row['id'],
        'full_name': row['full_name'],
        'email': row['email'],
        'education': row['education'] or '',
        'experience_level': row['experience_level'] or '',
        'preferred_job_title': row['preferred_job_title'] or '',
        'preferred_location': row['preferred_location'] or '',
        'preferred_work_type': row['preferred_work_type'] or '',
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def create_user(
    full_name: str,
    email: str,
    password_hash: str,
    education: str = '',
    experience_level: str = '',
    preferred_job_title: str = '',
    preferred_location: str = '',
    preferred_work_type: str = '',
) -> dict[str, Any]:
    now = utc_now()
    params = (
        full_name.strip(),
        email.strip().lower(),
        password_hash,
        education.strip(),
        experience_level.strip(),
        preferred_job_title.strip(),
        preferred_location.strip(),
        preferred_work_type.strip(),
        now,
        now,
    )
    with get_conn() as conn:
        if is_postgres():
            row = conn.execute(
                """
                INSERT INTO users (
                    full_name, email, password_hash, education, experience_level,
                    preferred_job_title, preferred_location, preferred_work_type,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING *
                """,
                params,
            ).fetchone()
        else:
            cur = conn.execute(
                """
                INSERT INTO users (
                    full_name, email, password_hash, education, experience_level,
                    preferred_job_title, preferred_location, preferred_work_type,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                params,
            )
            row = conn.execute('SELECT * FROM users WHERE id = ?', (cur.lastrowid,)).fetchone()
        return _row_to_user(row)  # type: ignore[return-value]


def get_user_auth_by_email(email: str) -> Any:
    with get_conn() as conn:
        return conn.execute(
            'SELECT * FROM users WHERE LOWER(email) = LOWER(?)',
            (email.strip().lower(),),
        ).fetchone()


def get_user_by_id(user_id: int) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
        return _row_to_user(row)


def update_user_profile(user_id: int, fields: dict[str, Any]) -> dict[str, Any] | None:
    allowed = {
        'full_name',
        'education',
        'experience_level',
        'preferred_job_title',
        'preferred_location',
        'preferred_work_type',
    }
    updates = {k: (v.strip() if isinstance(v, str) else v) for k, v in fields.items() if k in allowed and v is not None}
    if not updates:
        return get_user_by_id(user_id)
    updates['updated_at'] = utc_now()
    assignments = ', '.join(f'{col} = ?' for col in updates)
    values = list(updates.values()) + [user_id]
    with get_conn() as conn:
        conn.execute(f'UPDATE users SET {assignments} WHERE id = ?', values)
        row = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
        return _row_to_user(row)


def get_user_skills(user_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT id, skill_name, skill_level, source, created_at FROM user_skills WHERE user_id = ? ORDER BY id ASC',
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def replace_user_skills(user_id: int, skills: list[str], source: str = 'manual') -> list[dict[str, Any]]:
    now = utc_now()
    cleaned: list[str] = []
    seen: set[str] = set()
    for s in skills:
        val = str(s or '').strip()
        if val and val.lower() not in seen:
            seen.add(val.lower())
            cleaned.append(val[:100])
    with get_conn() as conn:
        conn.execute('DELETE FROM user_skills WHERE user_id = ?', (user_id,))
        for skill in cleaned:
            conn.execute(
                'INSERT INTO user_skills (user_id, skill_name, skill_level, source, created_at) VALUES (?, ?, ?, ?, ?)',
                (user_id, skill, 'Intermediate', source, now),
            )
    return get_user_skills(user_id)


def add_user_skills(user_id: int, skills: list[str], source: str = 'manual') -> list[dict[str, Any]]:
    now = utc_now()
    with get_conn() as conn:
        for s in skills:
            val = str(s or '').strip()[:100]
            if not val:
                continue
            if is_postgres():
                conn.execute(
                    """
                    INSERT INTO user_skills (user_id, skill_name, skill_level, source, created_at)
                    VALUES (?, ?, 'Intermediate', ?, ?)
                    ON CONFLICT (user_id, LOWER(skill_name)) DO NOTHING
                    """,
                    (user_id, val, source, now),
                )
            else:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO user_skills (user_id, skill_name, skill_level, source, created_at)
                    VALUES (?, ?, 'Intermediate', ?, ?)
                    """,
                    (user_id, val, source, now),
                )
    return get_user_skills(user_id)


def remove_user_skill(user_id: int, skill_name: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        conn.execute(
            'DELETE FROM user_skills WHERE user_id = ? AND LOWER(skill_name) = LOWER(?)',
            (user_id, skill_name.strip()),
        )
    return get_user_skills(user_id)


def save_resume_record(user_id: int, file_name: str, secure_file_path: str, extracted_info: dict[str, Any]) -> dict[str, Any]:
    now = utc_now()
    with get_conn() as conn:
        if is_postgres():
            row = conn.execute(
                'INSERT INTO resumes (user_id, file_name, secure_file_path, extracted_info, uploaded_at) VALUES (?, ?, ?, ?, ?) RETURNING *',
                (user_id, file_name, secure_file_path, json.dumps(extracted_info), now),
            ).fetchone()
        else:
            cur = conn.execute(
                'INSERT INTO resumes (user_id, file_name, secure_file_path, extracted_info, uploaded_at) VALUES (?, ?, ?, ?, ?)',
                (user_id, file_name, secure_file_path, json.dumps(extracted_info), now),
            )
            row = conn.execute('SELECT * FROM resumes WHERE id = ?', (cur.lastrowid,)).fetchone()
        data = dict(row)
        data['extracted_info'] = json.loads(data['extracted_info'] or '{}')
        return data


def get_user_resumes(user_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT id, file_name, uploaded_at, extracted_info FROM resumes WHERE user_id = ? ORDER BY id DESC',
            (user_id,),
        ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            try:
                d['extracted_info'] = json.loads(d['extracted_info'] or '{}')
            except Exception:
                d['extracted_info'] = {}
            out.append(d)
        return out


def record_viewed_job(user_id: int, job: dict[str, Any]) -> dict[str, Any]:
    now = utc_now()
    job_id = str(job['job_id'])
    with get_conn() as conn:
        existing = conn.execute(
            'SELECT id, view_count FROM viewed_jobs WHERE user_id = ? AND job_id = ?',
            (user_id, job_id),
        ).fetchone()
        if existing:
            conn.execute(
                'UPDATE viewed_jobs SET last_viewed_at = ?, view_count = ? WHERE id = ?',
                (now, existing['view_count'] + 1, existing['id']),
            )
        else:
            conn.execute(
                """
                INSERT INTO viewed_jobs (
                    user_id, job_id, job_title, company, location, country, source, job_url,
                    first_viewed_at, last_viewed_at, view_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    user_id,
                    job_id,
                    str(job.get('job_title', '')),
                    str(job.get('company', '')),
                    str(job.get('location', '')),
                    str(job.get('country', '')),
                    str(job.get('source', '')),
                    str(job.get('job_url', '')),
                    now,
                    now,
                ),
            )
        row = conn.execute(
            'SELECT * FROM viewed_jobs WHERE user_id = ? AND job_id = ?',
            (user_id, job_id),
        ).fetchone()
        return dict(row)


def get_viewed_jobs(user_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT * FROM viewed_jobs WHERE user_id = ? ORDER BY last_viewed_at DESC',
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def _col_values(rows: list[Any], key: str) -> set[str]:
    if not rows:
        return set()
    first = rows[0]
    if isinstance(first, dict) or hasattr(first, 'keys'):
        return {str(r[key]) for r in rows}
    return {str(r[0]) for r in rows}


def get_seen_job_ids(user_id: int) -> set[str]:
    with get_conn() as conn:
        v_rows = conn.execute('SELECT job_id FROM viewed_jobs WHERE user_id = ?', (user_id,)).fetchall()
        a_rows = conn.execute('SELECT job_id FROM applications WHERE user_id = ?', (user_id,)).fetchall()
        return _col_values(v_rows, 'job_id') | _col_values(a_rows, 'job_id')


def get_saved_job_ids(user_id: int) -> set[str]:
    with get_conn() as conn:
        rows = conn.execute('SELECT job_id FROM saved_jobs WHERE user_id = ?', (user_id,)).fetchall()
        return _col_values(rows, 'job_id')


def get_applied_job_ids(user_id: int) -> set[str]:
    with get_conn() as conn:
        rows = conn.execute('SELECT job_id FROM applications WHERE user_id = ?', (user_id,)).fetchall()
        return _col_values(rows, 'job_id')


def save_job(user_id: int, job: dict[str, Any]) -> dict[str, Any]:
    now = utc_now()
    job_id = str(job['job_id'])
    params = (
        user_id,
        job_id,
        str(job.get('job_title', '')),
        str(job.get('company', '')),
        str(job.get('location', '')),
        str(job.get('country', '')),
        str(job.get('source', '')),
        str(job.get('job_url', '')),
        now,
    )
    with get_conn() as conn:
        if is_postgres():
            conn.execute(
                """
                INSERT INTO saved_jobs (
                    user_id, job_id, job_title, company, location, country, source, job_url, saved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (user_id, job_id) DO UPDATE SET
                    job_title = EXCLUDED.job_title,
                    company = EXCLUDED.company,
                    location = EXCLUDED.location,
                    country = EXCLUDED.country,
                    source = EXCLUDED.source,
                    job_url = EXCLUDED.job_url,
                    saved_at = EXCLUDED.saved_at
                """,
                params,
            )
        else:
            conn.execute(
                """
                INSERT OR REPLACE INTO saved_jobs (
                    user_id, job_id, job_title, company, location, country, source, job_url, saved_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                params,
            )
        row = conn.execute(
            'SELECT * FROM saved_jobs WHERE user_id = ? AND job_id = ?',
            (user_id, job_id),
        ).fetchone()
        return dict(row)


def unsave_job(user_id: int, job_id: str) -> None:
    with get_conn() as conn:
        conn.execute('DELETE FROM saved_jobs WHERE user_id = ? AND job_id = ?', (user_id, str(job_id)))


def get_saved_jobs(user_id: int) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            'SELECT * FROM saved_jobs WHERE user_id = ? ORDER BY saved_at DESC',
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def record_application(user_id: int, job: dict[str, Any], status: str = 'Applied', notes: str = '') -> dict[str, Any]:
    now = utc_now()
    job_id = str(job['job_id'])
    with get_conn() as conn:
        existing = conn.execute(
            'SELECT id FROM applications WHERE user_id = ? AND job_id = ?',
            (user_id, job_id),
        ).fetchone()
        if existing:
            conn.execute(
                'UPDATE applications SET status = ?, notes = ?, updated_at = ? WHERE id = ?',
                (status, notes, now, existing['id']),
            )
        else:
            conn.execute(
                """
                INSERT INTO applications (
                    user_id, job_id, job_title, company, location, country, source, job_url,
                    applied_at, updated_at, status, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    job_id,
                    str(job.get('job_title', '')),
                    str(job.get('company', '')),
                    str(job.get('location', '')),
                    str(job.get('country', '')),
                    str(job.get('source', '')),
                    str(job.get('job_url', '')),
                    now,
                    now,
                    status,
                    notes,
                ),
            )
        row = conn.execute(
            'SELECT * FROM applications WHERE user_id = ? AND job_id = ?',
            (user_id, job_id),
        ).fetchone()
        return dict(row)


def get_applications(user_id: int, status_filter: str = '') -> list[dict[str, Any]]:
    with get_conn() as conn:
        if status_filter:
            rows = conn.execute(
                'SELECT * FROM applications WHERE user_id = ? AND status = ? ORDER BY updated_at DESC',
                (user_id, status_filter),
            ).fetchall()
        else:
            rows = conn.execute(
                'SELECT * FROM applications WHERE user_id = ? ORDER BY updated_at DESC',
                (user_id,),
            ).fetchall()
        return [dict(r) for r in rows]


def update_application(user_id: int, app_id: int, status: str | None = None, notes: str | None = None) -> dict[str, Any] | None:
    now = utc_now()
    with get_conn() as conn:
        row = conn.execute(
            'SELECT * FROM applications WHERE id = ? AND user_id = ?',
            (app_id, user_id),
        ).fetchone()
        if not row:
            return None
        new_status = status if status is not None else row['status']
        new_notes = notes if notes is not None else row['notes']
        conn.execute(
            'UPDATE applications SET status = ?, notes = ?, updated_at = ? WHERE id = ? AND user_id = ?',
            (new_status, new_notes, now, app_id, user_id),
        )
        updated = conn.execute('SELECT * FROM applications WHERE id = ?', (app_id,)).fetchone()
        return dict(updated)


def delete_application(user_id: int, app_id: int) -> bool:
    with get_conn() as conn:
        cur = conn.execute('DELETE FROM applications WHERE id = ? AND user_id = ?', (app_id, user_id))
        return cur.rowcount > 0


def get_dashboard_stats(user_id: int) -> dict[str, Any]:
    user = get_user_by_id(user_id)
    if not user:
        return {}
    skills = get_user_skills(user_id)
    resumes = get_user_resumes(user_id)
    viewed = get_viewed_jobs(user_id)
    saved = get_saved_jobs(user_id)
    apps = get_applications(user_id)

    checks = [
        bool(user['full_name']),
        bool(user['email']),
        bool(user['preferred_job_title']),
        bool(user['preferred_location']),
        bool(user['education']),
        bool(user['experience_level']),
        len(skills) >= 3,
        len(resumes) >= 1,
    ]
    completion = round((sum(checks) / len(checks)) * 100)

    by_status: dict[str, int] = {}
    for a in apps:
        st = a['status'] or 'Applied'
        by_status[st] = by_status.get(st, 0) + 1

    return {
        'profile_completion': completion,
        'skills_count': len(skills),
        'resumes_count': len(resumes),
        'viewed_count': len(viewed),
        'saved_count': len(saved),
        'applications_count': len(apps),
        'applications_by_status': by_status,
        'recent_applications': apps[:5],
        'recent_viewed': viewed[:5],
    }
