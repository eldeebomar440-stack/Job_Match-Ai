"""Central configuration. Only trusted, local notebook artifacts are loaded."""
import json
import os
from functools import lru_cache
from pathlib import Path
from threading import Lock
import joblib
import pandas as pd
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env', override=False)
APP_NAME = 'JobMatch AI'
VERSION = '3.1.0'
SECRET_KEY_TOKEN = os.getenv('API_SECRET_KEY', '')
JSEARCH_API_KEY = os.getenv('JSEARCH_API_KEY', '')
ARTIFACTS_V3 = Path(os.getenv('JOBMATCH_ARTIFACTS_DIR', 'artifacts_v3'))
if not ARTIFACTS_V3.is_absolute():
    ARTIFACTS_V3 = BASE_DIR / ARTIFACTS_V3
_lock = Lock()

@lru_cache(maxsize=1)
def get_artifacts():
    model = joblib.load(ARTIFACTS_V3 / 'model.pkl')
    vectorizer = joblib.load(ARTIFACTS_V3 / 'skills_vectorizer.pkl')
    labels = joblib.load(ARTIFACTS_V3 / 'label_encoder.pkl')
    aliases = joblib.load(ARTIFACTS_V3 / 'skill_aliases.pkl')
    from .notebook_preprocessing import aliases as notebook_aliases
    if aliases != notebook_aliases:
        raise ValueError('Exported aliases differ from notebook preprocessing.')
    metadata = json.loads((ARTIFACTS_V3 / 'metadata.json').read_text(encoding='utf-8'))
    if model.n_features_in_ != len(vectorizer.get_feature_names_out()):
        raise ValueError('Model/vectorizer feature counts differ.')
    if list(labels.classes_) != metadata['domains']:
        raise ValueError('Label order differs from model metadata.')
    return model, vectorizer, labels, aliases, metadata

_catalog = None
_matrix = None

def get_catalog_data():
    global _catalog, _matrix
    with _lock:
        if _catalog is None:
            catalog = pd.read_pickle(ARTIFACTS_V3 / 'jobs_catalog.pkl').reset_index(drop=True)
            required = {'skills_text', 'skills_list', 'title_clean', 'location', 'country', 'title', 'source'}
            if not required.issubset(catalog.columns):
                raise ValueError('Catalog is missing notebook columns.')
            matrix = get_artifacts()[1].transform(catalog.skills_text.fillna(''))
            _catalog, _matrix = catalog, matrix
    return _catalog, _matrix
