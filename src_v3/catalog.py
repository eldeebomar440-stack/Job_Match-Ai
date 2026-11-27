"""Notebook cell 37 ranking, with reusable skill matrix and bounded title cache."""
from functools import lru_cache
from threading import Lock
from urllib.parse import urlsplit

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .config import get_artifacts, get_catalog_data
from .notebook_preprocessing import aliases, clean_text, parse_skills

_ranking_lock = Lock()


def safe_url(value):
    value = str(value or '')
    try:
        parts = urlsplit(value)
        return value if parts.scheme in {'http', 'https'} and parts.netloc else ''
    except ValueError:
        return ''


def predict(skills):
    model, vectorizer, labels, saved_aliases, _ = get_artifacts()
    if saved_aliases != aliases:
        raise ValueError('Notebook aliases differ from exported artifact.')
    normalized = parse_skills(skills)
    if not normalized:
        raise ValueError('Enter at least one skill.')
    features = vectorizer.transform([' ; '.join(normalized)])
    if not features.nnz:
        raise ValueError('No recognized skills. Try specific skills such as Python or SQL.')
    probabilities = model.predict_proba(features)[0]
    order = np.argsort(-probabilities)[:5]
    return {'predictions': [{'category': str(labels.classes_[i]),
                             'probability': round(float(probabilities[i]), 4)} for i in order],
            'normalized_skills': normalized}


@lru_cache(maxsize=8)
def _title_scores(query):
    catalog, _ = get_catalog_data()
    # The query participates in IDF exactly as in cell 37. Reusing a title-only
    # fitted vectorizer would change scores, so cache complete per-query results.
    vectorizer = TfidfVectorizer(ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([query] + catalog.title_clean.fillna('').tolist())
    return cosine_similarity(matrix[:1], matrix[1:]).ravel()


def recommend(skills, preferred_title='', preferred_location='', preferred_country='',
              top_n=10, search='', source='', country_filter='', prioritize_title=False):
    normalized = parse_skills(skills)
    if not normalized:
        raise ValueError('Enter at least one skill.')
    catalog, matrix = get_catalog_data()
    vectorizer = get_artifacts()[1]
    user_vector = vectorizer.transform([' ; '.join(normalized)])
    user_set = set(normalized)
    skill_sim = cosine_similarity(user_vector, matrix).ravel()
    overlap = np.fromiter((len(user_set.intersection(s)) / len(user_set)
                           for s in catalog.skills_list), dtype=float, count=len(catalog))
    title_query = clean_text(preferred_title)
    with _ranking_lock:
        title_sim = _title_scores(title_query) if title_query else np.zeros(len(catalog))
    location, country = clean_text(preferred_location), clean_text(preferred_country)
    location_match = catalog.location.fillna('').map(clean_text).eq(location).to_numpy() if location else np.zeros(len(catalog))
    country_match = catalog.country.fillna('').map(clean_text).eq(country).to_numpy() if country else np.zeros(len(catalog))
    geo = np.maximum(location_match, country_match)
    if prioritize_title and title_query:
        score = .50 * title_sim + .30 * skill_sim + .20 * overlap
    else:
        score = .45 * skill_sim + .35 * overlap + .20 * title_sim
    if location or country:
        score = .90 * score + .10 * geo
    eligible = np.ones(len(catalog), dtype=bool)
    if search.strip():
        eligible &= catalog.title_clean.str.contains(clean_text(search), regex=False, na=False).to_numpy()
    if source:
        eligible &= catalog.source.eq(source).to_numpy()
    if country_filter:
        eligible &= catalog.country.eq(country_filter).to_numpy()
    # Keep notebook tie ordering; apply optional strict filters after full ranking.
    ranking = np.argsort(-score)
    ranking = ranking[eligible[ranking]][:top_n]
    jobs = []
    for i in ranking:
        row = catalog.iloc[i]
        matched = sorted(user_set.intersection(row.skills_list))
        missing = sorted(set(row.skills_list) - user_set)
        jobs.append({
            'job_id': str(row.job_id), 'title': row.title, 'source': row.source,
            'location': row.location, 'country': row.country,
            'score': round(float(score[i]), 3), 'match_score': round(float(score[i]), 3),
            'matched_skills': matched, 'missing_skills': missing,
            'job_url': safe_url(row.job_url), 'apply_link': safe_url(row.job_url),
            'score_breakdown': {'skills_match': float(skill_sim[i]), 'overlap': float(overlap[i]),
                                'title_match': float(title_sim[i]), 'location_match': float(geo[i])},
            'why_recommended': f'{len(matched)} of your {len(user_set)} skills appear in this record.',
        })
    return {'jobs': jobs, 'total_candidates_analyzed': len(catalog),
            'filtered_candidates': int(eligible.sum()), 'data_mode': 'historical',
            'normalized_skills': normalized, 'location_preference_used': bool(location or country),
            'warning': 'Historical dataset records. Availability is not verified; ranking scores are not hiring probabilities.'}
