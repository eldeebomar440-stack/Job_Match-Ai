"""User authentication, profile, CV onboarding, personalized recommendations, search, and job tracking routes."""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import auth, config, database as db
from .catalog import recommend, safe_url
from .cv_analysis import analyze_cv_text
from .cv_parser import MAX_UPLOAD_BYTES, extract_contact_info, extract_text, validate_upload

router = APIRouter()

EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
ALLOWED_APP_STATUSES = {'Applied', 'Interviewing', 'Offer', 'Rejected', 'Withdrawn'}


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=6, max_length=128)
    education: str = Field(default='', max_length=120)
    experience_level: str = Field(default='', max_length=80)
    preferred_job_title: str = Field(default='', max_length=200)
    preferred_location: str = Field(default='', max_length=150)
    preferred_work_type: str = Field(default='', max_length=60)
    skills: list[str] = Field(default_factory=list, max_length=100)
    skill_source: str = Field(default='manual', max_length=20)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    education: str | None = Field(default=None, max_length=120)
    experience_level: str | None = Field(default=None, max_length=80)
    preferred_job_title: str | None = Field(default=None, max_length=200)
    preferred_location: str | None = Field(default=None, max_length=150)
    preferred_work_type: str | None = Field(default=None, max_length=60)


class SkillsUpdateRequest(BaseModel):
    skills: list[str] = Field(default_factory=list, max_length=100)
    source: str = Field(default='manual', max_length=20)


class JobSnapshot(BaseModel):
    job_title: str = Field(default='', max_length=250)
    company: str = Field(default='', max_length=200)
    location: str = Field(default='', max_length=200)
    country: str = Field(default='', max_length=100)
    source: str = Field(default='', max_length=150)
    job_url: str = Field(default='', max_length=1000)


class ApplyJobRequest(JobSnapshot):
    status: str = Field(default='Applied', max_length=40)
    notes: str = Field(default='', max_length=2000)


class ApplicationUpdateRequest(BaseModel):
    status: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=2000)


def _validate_email(email: str) -> str:
    cleaned = email.strip().lower()
    if not EMAIL_RE.match(cleaned):
        raise HTTPException(status_code=422, detail='Please enter a valid email address.')
    return cleaned


@router.post('/auth/register')
def register(payload: RegisterRequest, response: Response):
    email = _validate_email(payload.email)
    if db.get_user_auth_by_email(email):
        raise HTTPException(status_code=409, detail='An account with this email already exists.')
    pw_hash = auth.hash_password(payload.password)
    user = db.create_user(
        full_name=payload.full_name,
        email=email,
        password_hash=pw_hash,
        education=payload.education,
        experience_level=payload.experience_level,
        preferred_job_title=payload.preferred_job_title,
        preferred_location=payload.preferred_location,
        preferred_work_type=payload.preferred_work_type,
    )
    source = 'cv' if payload.skill_source == 'cv' else 'manual'
    skills = db.replace_user_skills(user['user_id'], payload.skills, source=source) if payload.skills else []
    auth.set_session_cookie(response, user['user_id'])
    return {'user': user, 'skills': skills}


@router.post('/auth/login')
def login(payload: LoginRequest, response: Response):
    email = payload.email.strip().lower()
    row = db.get_user_auth_by_email(email)
    if not row or not auth.verify_password(payload.password, row['password_hash']):
        raise HTTPException(status_code=401, detail='Invalid email or password.')
    user = db.get_user_by_id(row['id'])
    skills = db.get_user_skills(row['id'])
    auth.set_session_cookie(response, row['id'])
    return {'user': user, 'skills': skills}


@router.post('/auth/logout')
def logout(response: Response):
    auth.clear_session_cookie(response)
    return {'ok': True}


@router.get('/auth/me')
def me(user: dict[str, Any] = Depends(auth.get_current_user)):
    uid = user['user_id']
    return {
        'user': user,
        'skills': db.get_user_skills(uid),
        'resumes': db.get_user_resumes(uid),
    }


@router.get('/auth/session')
def session_status(user: dict[str, Any] | None = Depends(auth.get_optional_user)):
    if not user:
        return {'authenticated': False, 'user': None, 'skills': [], 'resumes': []}
    uid = user['user_id']
    return {
        'authenticated': True,
        'user': user,
        'skills': db.get_user_skills(uid),
        'resumes': db.get_user_resumes(uid),
    }


@router.get('/api/profile')
def get_profile(user: dict[str, Any] = Depends(auth.get_current_user)):
    uid = user['user_id']
    return {
        'user': user,
        'skills': db.get_user_skills(uid),
        'resumes': db.get_user_resumes(uid),
    }


@router.put('/api/profile')
def update_profile(payload: ProfileUpdateRequest, user: dict[str, Any] = Depends(auth.get_current_user)):
    updated = db.update_user_profile(user['user_id'], payload.model_dump(exclude_none=True))
    return {'user': updated}


@router.get('/api/profile/skills')
def list_skills(user: dict[str, Any] = Depends(auth.get_current_user)):
    return {'skills': db.get_user_skills(user['user_id'])}


@router.put('/api/profile/skills')
def set_skills(payload: SkillsUpdateRequest, user: dict[str, Any] = Depends(auth.get_current_user)):
    source = 'cv' if payload.source == 'cv' else 'manual'
    skills = db.replace_user_skills(user['user_id'], payload.skills, source=source)
    return {'skills': skills}


@router.post('/api/profile/skills')
def add_skills(payload: SkillsUpdateRequest, user: dict[str, Any] = Depends(auth.get_current_user)):
    source = 'cv' if payload.source == 'cv' else 'manual'
    skills = db.add_user_skills(user['user_id'], payload.skills, source=source)
    return {'skills': skills}


@router.delete('/api/profile/skills/{skill_name}')
def delete_skill(skill_name: str, user: dict[str, Any] = Depends(auth.get_current_user)):
    skills = db.remove_user_skill(user['user_id'], skill_name)
    return {'skills': skills}


@router.post('/api/profile/cv')
async def upload_profile_cv(
    file: UploadFile = File(...),
    apply_skills: bool = Form(default=True),
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    filename = file.filename or 'resume.pdf'
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    await file.close()
    error = validate_upload(filename, content)
    if error:
        raise HTTPException(status_code=400, detail=error)

    text = await run_in_threadpool(extract_text, filename, content)
    if len(text) > 100000:
        raise HTTPException(status_code=413, detail='Resume text is too long. Limit it to 100,000 characters.')
    if len(text.strip()) < 30:
        raise HTTPException(status_code=422, detail='No readable resume text found in uploaded CV.')

    model, vectorizer, labels, aliases, _ = config.get_artifacts()
    analysis = await run_in_threadpool(analyze_cv_text, text, vectorizer, model, labels, aliases)
    contact = extract_contact_info(text)

    uid = user['user_id']
    ext = Path(filename).suffix.lower() or '.pdf'
    uploads_dir = db._uploads_dir()
    uploads_dir.mkdir(parents=True, exist_ok=True)
    disk_name = f'{uid}_{uuid.uuid4().hex[:12]}{ext}'
    disk_path = uploads_dir / disk_name
    disk_path.write_bytes(content)

    extracted_summary = {
        'top_skills': analysis.get('top_skills', []),
        'inferred_role': analysis.get('inferred_role', ''),
        'education_level': analysis.get('education_level', ''),
        'estimated_experience_years': analysis.get('estimated_experience_years', 0.0),
        'top_domain': analysis.get('top_domain', ''),
        'contact': contact,
    }
    resume_record = db.save_resume_record(uid, Path(filename).name, str(disk_path), extracted_summary)

    if apply_skills and analysis.get('top_skills'):
        db.add_user_skills(uid, analysis['top_skills'], source='cv')

    profile_patch: dict[str, Any] = {}
    if not user.get('preferred_job_title') and analysis.get('inferred_role'):
        profile_patch['preferred_job_title'] = analysis['inferred_role']
    if not user.get('education') and analysis.get('education_level'):
        profile_patch['education'] = analysis['education_level']
    if not user.get('preferred_location') and contact.get('location'):
        profile_patch['preferred_location'] = contact['location']
    updated_user = db.update_user_profile(uid, profile_patch) if profile_patch else user

    return {
        'resume': resume_record,
        'analysis': analysis,
        'contact': contact,
        'skills': db.get_user_skills(uid),
        'user': updated_user,
    }


@router.get('/api/recommendations')
def personalized_recommendations(
    top_n: int = Query(default=10, ge=1, le=50),
    exclude_seen: bool = Query(default=True),
    search: str = Query(default='', max_length=200),
    source: str = Query(default='', max_length=150),
    country_filter: str = Query(default='', max_length=100),
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    uid = user['user_id']
    skill_rows = db.get_user_skills(uid)
    user_skills = [r['skill_name'] for r in skill_rows]
    if not user_skills:
        return {
            'jobs': [],
            'needs_skills': True,
            'message': 'Add skills or upload a CV in your profile to get personalized recommendations.',
            'excluded_seen_count': 0,
        }

    seen_ids = db.get_seen_job_ids(uid) if exclude_seen else set()
    saved_ids = db.get_saved_job_ids(uid)
    applied_ids = db.get_applied_job_ids(uid)

    fetch_n = min(300, top_n + len(seen_ids) + 25)
    try:
        result = recommend(
            skills=user_skills,
            preferred_title=user.get('preferred_job_title', ''),
            preferred_location=user.get('preferred_location', ''),
            preferred_country='',
            top_n=fetch_n,
            search=search,
            source=source,
            country_filter=country_filter,
            prioritize_title=True,
        )
    except ValueError as exc:
        return {
            'jobs': [],
            'needs_skills': True,
            'message': str(exc),
            'excluded_seen_count': 0,
        }

    raw_jobs = result.get('jobs', [])
    filtered_jobs = []
    excluded_count = 0
    for job in raw_jobs:
        jid = str(job['job_id'])
        if exclude_seen and jid in seen_ids:
            excluded_count += 1
            continue
        job['is_saved'] = jid in saved_ids
        job['is_applied'] = jid in applied_ids
        filtered_jobs.append(job)
        if len(filtered_jobs) >= top_n:
            break

    result['jobs'] = filtered_jobs
    result['needs_skills'] = False
    result['excluded_seen_count'] = excluded_count
    return result


@router.get('/api/search-jobs')
def search_catalog_jobs(
    q: str = Query(default='', max_length=200),
    country: str = Query(default='', max_length=100),
    source: str = Query(default='', max_length=150),
    location: str = Query(default='', max_length=150),
    exclude_seen: bool = Query(default=True),
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=5000),
    user: dict[str, Any] | None = Depends(auth.get_optional_user),
):
    catalog, _ = config.get_catalog_data()
    mask = catalog.index >= 0

    if q.strip():
        needle = q.strip().lower()
        title_hit = catalog.title_clean.fillna('').str.contains(needle, regex=False, na=False)
        skills_hit = catalog.skills_text.fillna('').str.lower().str.contains(needle, regex=False, na=False)
        mask &= title_hit | skills_hit
    if country.strip():
        mask &= catalog.country.fillna('').eq(country.strip())
    if source.strip():
        mask &= catalog.source.fillna('').eq(source.strip())
    if location.strip():
        mask &= catalog.location.fillna('').str.lower().str.contains(location.strip().lower(), regex=False, na=False)

    seen_ids: set[str] = set()
    saved_ids: set[str] = set()
    applied_ids: set[str] = set()
    if user:
        uid = user['user_id']
        if exclude_seen:
            seen_ids = db.get_seen_job_ids(uid)
            if seen_ids:
                mask &= ~catalog.job_id.astype(str).isin(seen_ids)
        saved_ids = db.get_saved_job_ids(uid)
        applied_ids = db.get_applied_job_ids(uid)

    matched_df = catalog.loc[mask]
    total = int(len(matched_df))
    page_df = matched_df.iloc[offset: offset + limit]

    jobs = []
    for _, row in page_df.iterrows():
        jid = str(row.job_id)
        jobs.append({
            'job_id': jid,
            'title': row.title,
            'source': row.source,
            'location': row.location,
            'country': row.country,
            'skills': list(row.skills_list)[:10] if hasattr(row, 'skills_list') else [],
            'job_url': safe_url(row.job_url),
            'is_saved': jid in saved_ids,
            'is_applied': jid in applied_ids,
        })

    return {'jobs': jobs, 'total': total, 'limit': limit, 'offset': offset}


@router.post('/api/jobs/{job_id}/view')
def mark_job_viewed(
    job_id: str,
    snapshot: JobSnapshot,
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    record = db.record_viewed_job(
        user['user_id'],
        {'job_id': job_id, **snapshot.model_dump()},
    )
    return {'viewed': record}


@router.post('/api/jobs/{job_id}/save')
def save_user_job(
    job_id: str,
    snapshot: JobSnapshot,
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    record = db.save_job(
        user['user_id'],
        {'job_id': job_id, **snapshot.model_dump()},
    )
    return {'saved': record}


@router.delete('/api/jobs/{job_id}/save')
def unsave_user_job(job_id: str, user: dict[str, Any] = Depends(auth.get_current_user)):
    db.unsave_job(user['user_id'], job_id)
    return {'ok': True}


@router.post('/api/jobs/{job_id}/apply')
def apply_to_job(
    job_id: str,
    payload: ApplyJobRequest,
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    status = payload.status if payload.status in ALLOWED_APP_STATUSES else 'Applied'
    uid = user['user_id']
    job_data = {'job_id': job_id, **payload.model_dump()}
    db.record_viewed_job(uid, job_data)
    app_record = db.record_application(uid, job_data, status=status, notes=payload.notes)
    return {'application': app_record}


@router.get('/api/applications')
def list_applications(
    status: str = Query(default='', max_length=40),
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    return {'applications': db.get_applications(user['user_id'], status_filter=status)}


@router.put('/api/applications/{app_id}')
def update_user_application(
    app_id: int,
    payload: ApplicationUpdateRequest,
    user: dict[str, Any] = Depends(auth.get_current_user),
):
    if payload.status is not None and payload.status not in ALLOWED_APP_STATUSES:
        raise HTTPException(status_code=422, detail=f'Invalid status. Choose from: {", ".join(sorted(ALLOWED_APP_STATUSES))}')
    updated = db.update_application(user['user_id'], app_id, status=payload.status, notes=payload.notes)
    if not updated:
        raise HTTPException(status_code=404, detail='Application not found.')
    return {'application': updated}


@router.delete('/api/applications/{app_id}')
def remove_user_application(app_id: int, user: dict[str, Any] = Depends(auth.get_current_user)):
    deleted = db.delete_application(user['user_id'], app_id)
    if not deleted:
        raise HTTPException(status_code=404, detail='Application not found.')
    return {'ok': True}


@router.get('/api/saved-jobs')
def list_saved_jobs(user: dict[str, Any] = Depends(auth.get_current_user)):
    return {'saved_jobs': db.get_saved_jobs(user['user_id'])}


@router.get('/api/viewed-jobs')
def list_viewed_jobs(user: dict[str, Any] = Depends(auth.get_current_user)):
    return {'viewed_jobs': db.get_viewed_jobs(user['user_id'])}


@router.get('/api/dashboard')
def dashboard(user: dict[str, Any] = Depends(auth.get_current_user)):
    return db.get_dashboard_stats(user['user_id'])


_SUGGESTION_CACHE: dict[str, list[str]] = {}


def _get_suggestion_pool() -> dict[str, list[str]]:
    if _SUGGESTION_CACHE:
        return _SUGGESTION_CACHE
    catalog, _ = config.get_catalog_data()
    top_titles = catalog['title'].dropna().astype(str).value_counts().head(600).index.tolist()
    top_skills = list(config.get_artifacts()[1].get_feature_names_out()[:500])
    _SUGGESTION_CACHE['titles'] = top_titles
    _SUGGESTION_CACHE['skills'] = [s.title() if len(s) > 3 else s.upper() for s in top_skills]
    return _SUGGESTION_CACHE


@router.get('/api/suggestions')
def search_suggestions(q: str = Query(default='', max_length=100)):
    pool = _get_suggestion_pool()
    needle = q.strip().lower()
    if not needle:
        return {
            'titles': pool['titles'][:10],
            'skills': pool['skills'][:8],
        }
    titles = [t for t in pool['titles'] if needle in t.lower()][:10]
    skills = [s for s in pool['skills'] if needle in s.lower()][:8]
    return {'titles': titles, 'skills': skills}
