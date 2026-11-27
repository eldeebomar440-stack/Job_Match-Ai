"""JobMatch AI: existing FastAPI routes, backed by the final notebook pipeline."""
from contextlib import asynccontextmanager
import logging
import secrets
from typing import Annotated
from fastapi import FastAPI, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, AliasChoices, ConfigDict
from starlette.concurrency import run_in_threadpool
from src_v3 import config
from src_v3.catalog import predict, recommend
from src_v3.cv_analysis import analyze_cv_text
from src_v3.cv_parser import validate_upload, extract_text, extract_contact_info, MAX_UPLOAD_BYTES
from src_v3.database import init_db
from src_v3.job_search import search_jobs, LiveSearchError
from src_v3.user_routes import router as user_router

logger = logging.getLogger('jobmatch')

@asynccontextmanager
async def lifespan(app):
    init_db()
    config.get_artifacts()
    yield

app = FastAPI(title=config.APP_NAME, version=config.VERSION, lifespan=lifespan)
App = app
app.mount('/static', StaticFiles(directory=config.BASE_DIR / 'frontend'), name='static')
app.include_router(user_router)
_header = APIKeyHeader(name='X-API-key', auto_error=False)

def authorize(key: str | None = Depends(_header)):
    if config.SECRET_KEY_TOKEN and not secrets.compare_digest(key or '', config.SECRET_KEY_TOKEN):
        raise HTTPException(403, 'Invalid or missing API key.')

Skill = Annotated[str, Field(min_length=1, max_length=100)]
class DomainRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    skills: list[Skill] = Field(min_length=1, max_length=100, validation_alias=AliasChoices('skills', 'Skills'))

class RecommendRequest(DomainRequest):
    preferred_title: str = Field(default='', max_length=200)
    preferred_location: str = Field(default='', max_length=150, validation_alias=AliasChoices('preferred_location', 'Location'))
    preferred_country: str = Field(default='', max_length=100)
    top_n: int = Field(default=10, ge=1, le=50)
    search: str = Field(default='', max_length=200)
    source: str = Field(default='', max_length=150)
    country_filter: str = Field(default='', max_length=100)
    prioritize_title: bool = Field(default=False)

def invoke(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        logger.exception('Inference request failed')
        raise HTTPException(503, 'The model could not process this request. Check the local server log and retry.') from exc

@app.get('/', include_in_schema=False)
@app.get('/app', include_in_schema=False)
def frontend():
    return FileResponse(config.BASE_DIR / 'frontend/index.html')

@app.get('/favicon.ico', include_in_schema=False)
def favicon():
    return Response(status_code=204)

@app.get('/health')
def health():
    metadata = config.get_artifacts()[4]
    return {'status': 'ok', 'version': config.VERSION, 'model': metadata['model'],
            'auth_required': bool(config.SECRET_KEY_TOKEN), 'live_search_enabled': bool(config.JSEARCH_API_KEY)}

@app.get('/v3/metadata', dependencies=[Depends(authorize)])
@app.get('/v3/model-info', dependencies=[Depends(authorize)])
def metadata():
    return {**config.get_artifacts()[4], 'retrieval_proxy_percent':
            {'Hit@1': 70.50, 'Hit@5': 91.00, 'Hit@10': 93.50, 'Precision@5': 64.10, 'MRR@10': 79.39},
            'retrieval_queries': 200, 'evaluation_source': 'job_recommendation_v3_updated_test.ipynb, cells 31 and 33',
            'limitations': 'Weak title-derived labels, not human relevance judgements. Historical jobs, not verified vacancies.'}

@app.get('/v3/domains', dependencies=[Depends(authorize)])
def domains():
    labels = list(config.get_artifacts()[2].classes_)
    return {'count': len(labels), 'domains': labels}

@app.get('/v3/filters', dependencies=[Depends(authorize)])
def filters():
    catalog, _ = config.get_catalog_data()
    return {'sources': sorted(catalog.source.unique().tolist()), 'countries': sorted(catalog.country.unique().tolist())}

@app.post('/v3/predict-domain', dependencies=[Depends(authorize)])
def predict_domain(data: DomainRequest):
    return invoke(predict, data.skills)

@app.post('/v3/recommend', dependencies=[Depends(authorize)])
def recommendations(data: RecommendRequest):
    return invoke(recommend, **data.model_dump())

@app.get('/v3/live-search', dependencies=[Depends(authorize)])
def live_search(query: str = Query(min_length=2, max_length=200), country_code: str = Query(default='eg', pattern='^[a-zA-Z]{2}$')):
    if not config.JSEARCH_API_KEY:
        raise HTTPException(503, 'Optional live search is not configured. Historical recommendations remain available.')
    try:
        jobs = search_jobs(query, config.JSEARCH_API_KEY, country_code=country_code.lower())
    except LiveSearchError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {'jobs': jobs, 'count': len(jobs), 'data_mode': 'live', 'query': query,
            'notice': 'Provider search results; these have not been scored by the notebook ranking algorithm.'}

@app.post('/v3/analyze-cv', dependencies=[Depends(authorize)])
async def analyze_cv(file: UploadFile | None = File(default=None), raw_text: str | None = Form(default=None)):
    filename = 'pasted_text.txt'
    if file is not None:
        filename = file.filename or ''
        content = await file.read(MAX_UPLOAD_BYTES + 1)
        await file.close()
        error = validate_upload(filename, content)
        if error:
            raise HTTPException(400, error)
        text = await run_in_threadpool(extract_text, filename, content)
    else:
        text = (raw_text or '').strip()
    if len(text) > 100000:
        raise HTTPException(413, 'Resume text is too long. Limit it to 100,000 characters.')
    if len(text.strip()) < 30:
        raise HTTPException(422, 'No readable resume text. Upload a text-based PDF or DOCX, or paste at least 30 characters.')
    model, vectorizer, labels, aliases, _ = config.get_artifacts()
    analysis = await run_in_threadpool(invoke, analyze_cv_text, text, vectorizer, model, labels, aliases)
    contact = extract_contact_info(text)
    return {'filename': filename, 'text_length': len(text), 'contact': contact, 'analysis': analysis,
            'suggested_skills_to_learn': [],
            'cv_improvement_suggestions': ['Review extracted skills before using them. CV extraction is rule-based, not an assessment of employability.']}

if __name__ == '__main__':
    import uvicorn
    uvicorn.run('main:app', host='127.0.0.1', port=8000)
