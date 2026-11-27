"""Verbatim preprocessing from notebook cell 17; do not change without parity tests."""
import ast
import html
import re
import pandas as pd

aliases = {
    'pyhton':'python', 'python3':'python', 'ml':'machine learning',
    'machine-learning':'machine learning', 'deep-learning':'deep learning',
    'sklearn':'scikit-learn', 'scikit learn':'scikit-learn',
    'powerbi':'power bi', 'ms excel':'excel', 'microsoft excel':'excel',
    'js':'javascript', 'nodejs':'node.js', 'reactjs':'react',
    'postgresql':'postgresql', 'c sharp':'c#', 'cpp':'c++'
}

def clean_text(value):
    if value is None or (not isinstance(value, (list, dict)) and pd.isna(value)):
        return ''
    value = html.unescape(re.sub(r'<[^>]+>', ' ', str(value))).lower()
    value = re.sub(r'https?://\S+', ' ', value)
    return re.sub(r'\s+', ' ', value).strip()

def parse_skills(value):
    if isinstance(value, (list, tuple, set)):
        parts = list(value)
    elif value is None or (not isinstance(value, (list, tuple, set)) and pd.isna(value)):
        parts = []
    else:
        raw = str(value).strip()
        if raw.startswith('['):
            try:
                parsed = ast.literal_eval(raw)
                parts = parsed if isinstance(parsed, (list, tuple)) else [raw]
            except (ValueError, SyntaxError):
                parts = re.split(r'[,;|·]', raw.strip('[]'))
        else:
            parts = re.split(r'[,;|·]', raw)
    output = []
    for item in parts:
        skill = clean_text(item).strip(' \"\'')
        skill = aliases.get(skill, skill)
        if skill and skill not in {'nan','none','null','unknown','n/a'} and skill not in output:
            output.append(skill)
    return output

