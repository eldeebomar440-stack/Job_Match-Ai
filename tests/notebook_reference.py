"""Frozen notebook oracle, extracted without executing training cells."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from src_v3.notebook_preprocessing import clean_text, parse_skills
import pandas as pd

def recommend_jobs(skills, preferred_title='', preferred_location='', preferred_country='', top_n=10, jobs=None):
    catalog = df if jobs is None else jobs
    user_skills = parse_skills(skills)
    if not user_skills:
        raise ValueError('Enter at least one skill.')
    user_vec = skill_vectorizer.transform([' ; '.join(user_skills)])
    job_vec = skill_vectorizer.transform(catalog.skills_text.fillna(''))
    skill_sim = cosine_similarity(user_vec, job_vec).ravel()
    user_set = set(user_skills)
    job_sets = catalog.skills_list.map(set)
    overlap = np.array([len(user_set & s) / max(len(user_set), 1) for s in job_sets])
    title_sim = np.zeros(len(catalog))
    title_query = clean_text(preferred_title)
    if title_query:
        title_vectorizer = TfidfVectorizer(ngram_range=(1, 2))
        title_matrix = title_vectorizer.fit_transform([title_query] + catalog.title_clean.fillna('').tolist())
        title_sim = cosine_similarity(title_matrix[:1], title_matrix[1:]).ravel()
    loc_query, country_query = clean_text(preferred_location), clean_text(preferred_country)
    location_match = catalog.location.fillna('').map(clean_text).eq(loc_query).to_numpy() if loc_query else np.zeros(len(catalog))
    country_match = catalog.country.fillna('').map(clean_text).eq(country_query).to_numpy() if country_query else np.zeros(len(catalog))
    score = .45 * skill_sim + .35 * overlap + .20 * title_sim
    if loc_query or country_query:
        score = .90 * score + .10 * np.maximum(location_match, country_match)
    ranking = np.argsort(-score)[:top_n]
    output = []
    for i in ranking:
        job = catalog.iloc[i]
        output.append({
            'title': job.title, 'source': job.source, 'location': job.location,
            'country': job.country, 'score': round(float(score[i]), 3),
            'matched_skills': sorted(user_set & job_sets.iloc[i]),
            'missing_skills': sorted(job_sets.iloc[i] - user_set),
            'job_url': job.job_url
        })
    return pd.DataFrame(output)
