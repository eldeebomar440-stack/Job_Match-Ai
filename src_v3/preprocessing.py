"""
JobMatch AI v3 — Preprocessing Module
Handles text cleaning, skill extraction/normalization using v3 skill_aliases,
career domain mapping, experience parsing, and level standardization.
Exact reproduction of the notebook's preprocessing pipeline.
"""

import re
import html
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd

# ── Multi-word skills that must be preserved as single tokens ──────────────────
MULTI_WORD_SKILLS = [
    "machine learning", "deep learning", "computer vision",
    "data analysis", "data science", "data engineering",
    "natural language processing", "artificial intelligence",
    "power bi", "business intelligence", "project management",
    "customer service", "customer support", "software engineering",
    "cloud computing", "supply chain", "human resources",
    "social media", "digital marketing", "content marketing",
    "public relations", "graphic design", "web development",
    "full stack", "front end", "back end", "ui ux",
    "scikit learn", "node js", "spring boot", "react native",
    "large language models", "generative ai",
]

# Compile protected multi-word pattern replacers (order matters — longer first)
_MW_SORTED = sorted(MULTI_WORD_SKILLS, key=len, reverse=True)
_MW_PLACEHOLDER = {skill: "__" + skill.replace(" ", "_") + "__" for skill in _MW_SORTED}
_MW_RESTORE = {v: k for k, v in _MW_PLACEHOLDER.items()}

# ── Career domain patterns ─────────────────────────────────────────────────────
DOMAIN_PATTERNS: Dict[str, List[str]] = {
    "Data Science & Analytics": [
        r"\bdata\s+analyst\b", r"\bdata\s+scien\w*\b", r"\bstatistic\w*\b",
        r"\banalytics\b", r"\bdata\s+mining\b", r"\bbi\s+developer\b",
        r"\bbusiness\s+intelligence\b", r"\btableau\b", r"\bpower\s*bi\b",
        r"\bpandas\b", r"\bnumpy\b", r"\bquantitative\b",
    ],
    "Data Engineering": [
        r"\bdata\s+engineer\w*\b", r"\betl\b", r"\bdata\s+pipeline\b",
        r"\bbig\s+data\b", r"\bspark\b", r"\bpyspark\b", r"\bhadoop\b",
        r"\bdata\s+warehouse\b", r"\bsnowflake\b", r"\bdatabricks\b",
        r"\bairflow\b", r"\bkafka\b", r"\bdbt\b",
    ],
    "Machine Learning / AI": [
        r"\bmachine\s+learning\b", r"\bml\b", r"\bai\b", r"\bdeep\s+learning\b",
        r"\bnlp\b", r"\bcomputer\s+vision\b", r"\bartificial\s+intelligence\b",
        r"\btensorflow\b", r"\bpytorch\b", r"\bkeras\b", r"\bllm\b",
        r"\bhuggingface\b", r"\bopencv\b", r"\bgenerative\s+ai\b",
    ],
    "Software Engineering": [
        r"\bsoftware\b", r"\bdeveloper\b", r"\bprogrammer\b", r"\bbackend\b",
        r"\bfrontend\b", r"\bfull\s*stack\b", r"\bweb\s+developer\b",
        r"\bjava\b", r"\bpython\b", r"\bc\+\+\b", r"\bc#\b", r"\b\.net\b",
        r"\bjavascript\b", r"\btypescript\b", r"\breact\b", r"\bangular\b",
        r"\bnode\.?js\b", r"\bdjango\b", r"\bflask\b", r"\bspring\s*boot\b",
    ],
    "Cloud & DevOps": [
        r"\bcloud\b", r"\bdevops\b", r"\bsre\b", r"\bsite\s+reliability\b",
        r"\bkubernetes\b", r"\bk8s\b", r"\bdocker\b", r"\baws\b",
        r"\bazure\b", r"\bgcp\b", r"\bterraform\b", r"\bci\/cd\b",
        r"\bjenkins\b", r"\blinux\b", r"\binfrastructure\b",
    ],
    "Accounting & Finance": [
        r"\baccount\w*\b", r"\bfinance\b", r"\bfinancial\b", r"\baudit\w*\b",
        r"\btax\b", r"\bpayroll\b", r"\bbookkeep\w*\b", r"\btreasury\b",
    ],
    "Human Resources": [
        r"\bhuman\s+resources\b", r"\bhr\b", r"\brecruit\w*\b", r"\btalent\b",
        r"\bonboarding\b", r"\bcompensation\b", r"\bemployee\s+relations\b",
    ],
    "Marketing & PR": [
        r"\bmarketing\b", r"\bdigital\s+marketing\b", r"\bseo\b", r"\bsem\b",
        r"\bsocial\s+media\b", r"\bpublic\s+relations\b", r"\bbrand\w*\b",
        r"\bcopywriting\b", r"\bcontent\s+marketing\b", r"\bcampaign\b",
    ],
    "Sales & Retail": [
        r"\bsales\b", r"\bretail\b", r"\bstore\w*\b", r"\bmerchandis\w*\b",
        r"\btelesales\b", r"\bb2b\b", r"\bb2c\b", r"\bbusiness\s+development\b",
    ],
    "Customer Service": [
        r"\bcustomer\s+service\b", r"\bcustomer\s+support\b", r"\bcall\s+center\b",
        r"\bclient\s+support\b", r"\bhelpdesk\b", r"\btechnical\s+support\b",
        r"\bcustomer\s+care\b",
    ],
    "Project Management": [
        r"\bproject\s+manager\b", r"\bprogram\s+manager\b", r"\bscrum\s+master\b",
        r"\bagile\s+coach\b", r"\bpmp\b", r"\bprince2\b", r"\bjira\b",
    ],
    "Creative & Design": [
        r"\bdesign\w*\b", r"\bgraphic\b", r"\bui\/ux\b", r"\billustrat\w*\b",
        r"\banimat\w*\b", r"\bphotoshop\b", r"\bfigma\b", r"\bvideo\s+edit\w*\b",
    ],
    "Engineering (General)": [
        r"\bmechanical\b", r"\belectrical\b", r"\bcivil\b", r"\barchitect\w*\b",
        r"\bmaintenance\s+engineer\b", r"\bconstruction\b", r"\bautocad\b",
    ],
    "Operations & Logistics": [
        r"\boperations\b", r"\blogistics\b", r"\bsupply\s+chain\b",
        r"\bwarehouse\b", r"\bprocurement\b", r"\binventory\b",
        r"\bshipping\b", r"\bfreight\b",
    ],
    "Healthcare & Medical": [
        r"\bmedical\b", r"\bpharm\w*\b", r"\bhealth\w*\b", r"\bclinical\b",
        r"\bnurse\b", r"\bdoctor\b", r"\bhospital\b", r"\bbiology\b",
    ],
    "Education & Training": [
        r"\beducation\b", r"\bteacher\b", r"\btraining\b", r"\binstructor\b",
        r"\btutor\b", r"\bacademic\b", r"\bschool\b", r"\buniversity\b",
    ],
    "Writing & Content": [
        r"\bwriter\b", r"\bwriting\b", r"\beditor\b", r"\bcontent\s+creator\b",
        r"\bjournalis\w*\b", r"\bproofread\w*\b",
    ],
    "Legal": [
        r"\blegal\b", r"\blawyer\b", r"\battorney\b", r"\bcompliance\b",
        r"\bcontract\s+manager\b", r"\bparalegal\b",
    ],
    "Cybersecurity": [
        r"\bcybersecurity\b", r"\bsecurity\s+analyst\b", r"\bpenetration\b",
        r"\bethical\s+hack\w*\b", r"\bsoc\b", r"\bfirewall\b", r"\bsiem\b",
    ],
}

_COMPILED_DOMAIN_PATTERNS = {
    dom: re.compile("|".join(pats), re.IGNORECASE)
    for dom, pats in DOMAIN_PATTERNS.items()
}

NON_SKILLS: Set[str] = {
    "experience", "skills", "computer", "office", "business",
    "digital", "technical", "development", "analysis", "science",
    "nan", "none", "null", "unknown", "years", "year", "etc", "other",
    "males_only", "females_only", "males_preferred", "females_preferred",
}

LEVELS_CANONICAL = ["Student", "Entry Level", "Experienced", "Manager", "Senior Management"]


# ── Text cleaning ──────────────────────────────────────────────────────────────

def clean_html(text: Any) -> str:
    """Strip HTML tags and decode entities."""
    if not isinstance(text, str) or not text.strip():
        return ""
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"https?://\S+|www\.\S+", " ", text)
    return text


def clean_text(text: Any, preserve_technical: bool = True) -> str:
    """
    Standardize text for TF-IDF: strip HTML, lowercase, normalize spaces.
    Preserves multi-word skills and technical tokens (c++, c#, .net, etc.)
    """
    if not isinstance(text, str) or not text.strip():
        return ""

    text = clean_html(text)
    text = text.lower()

    if preserve_technical:
        text = text.replace("c++", "__cpp__")
        text = text.replace("c#", "__csharp__")
        text = text.replace(".net", "__dotnet__")
        text = text.replace("node.js", "__nodejs__")
        text = text.replace("ui/ux", "__uiux__")
        text = text.replace("ci/cd", "__cicd__")
        # Protect multi-word skills
        for skill, placeholder in _MW_PLACEHOLDER.items():
            text = text.replace(skill, placeholder)

    text = re.sub(r"[^\w\s\u0600-\u06FF]", " ", text)

    if preserve_technical:
        text = text.replace("__cpp__", " c++ ")
        text = text.replace("__csharp__", " c# ")
        text = text.replace("__dotnet__", " .net ")
        text = text.replace("__nodejs__", " node.js ")
        text = text.replace("__uiux__", " ui/ux ")
        text = text.replace("__cicd__", " ci/cd ")
        for placeholder, skill in _MW_RESTORE.items():
            text = text.replace(placeholder, " " + skill + " ")

    return re.sub(r"\s+", " ", text).strip()


# ── Skill extraction ───────────────────────────────────────────────────────────

def normalize_skill(raw: str, skill_aliases: dict) -> str:
    """Apply alias mapping to a single skill token."""
    s = raw.strip().lower()
    return skill_aliases.get(s, s)


def extract_skills(raw: Any, skill_aliases: dict) -> List[str]:
    """
    Parse skills from pipe/semicolon/comma/list formats,
    apply alias normalization, deduplicate.
    """
    if raw is None or (isinstance(raw, float) and np.isnan(raw)):
        return []

    if isinstance(raw, (list, set, tuple)):
        items = [str(x).strip() for x in raw]
    else:
        s = str(raw).strip()
        if s.startswith("[") and s.endswith("]"):
            found = re.findall(r"['\"]([^'\"]+)['\"]", s)
            items = found if found else s[1:-1].split(",")
        elif " ; " in s:
            items = s.split(" ; ")
        elif "|" in s:
            items = s.split("|")
        elif "·" in s:
            items = s.split("·")
        elif ";" in s:
            items = s.split(";")
        elif "," in s and len(s.split(",")) > 1:
            items = s.split(",")
        else:
            items = [s]

    out: List[str] = []
    for item in items:
        cleaned = clean_text(item, preserve_technical=True).strip()
        mapped = normalize_skill(cleaned, skill_aliases)
        if mapped and mapped not in NON_SKILLS and len(mapped) > 1:
            if mapped not in out:
                out.append(mapped)
    return out


def extract_skills_from_text(
    text: Any,
    vocab: Set[str],
    skill_aliases: dict,
) -> List[str]:
    """
    Extract recognized technical skills from free-form text (job description or CV paragraph),
    preserving multi-word technical skills, applying aliases, and filtering out non-skill stopwords.
    """
    if not isinstance(text, str) or not text.strip():
        return []

    text_lower = text.lower()
    found: List[str] = []

    # Check multi-word targets first
    mw_targets = sorted(
        list(set(MULTI_WORD_SKILLS + list(skill_aliases.keys()) + list(CANONICAL_SKILL_CASING.keys()))),
        key=len,
        reverse=True,
    )
    for mw in mw_targets:
        if len(mw.split()) < 2:
            continue
        norm = skill_aliases.get(mw.lower(), mw.lower())
        if norm in GENERIC_SKILLS_SET or norm in NON_SKILLS:
            continue
        pat = rf"\b{re.escape(mw.lower())}\b"
        if re.search(pat, text_lower):
            if norm not in found:
                found.append(norm)
            text_lower = re.sub(pat, " ", text_lower)

    # Recognized single technical tokens whitelist
    known_tech = set(CANONICAL_SKILL_CASING.keys()) | {
        "python", "sql", "java", "scala", "c++", "c#", "r", "go", "rust", "php", "ruby",
        "perl", "bash", "linux", "git", "docker", "kubernetes", "aws", "gcp", "azure",
        "fastapi", "django", "flask", "react", "angular", "vue", "node", "nodejs", "pytorch",
        "tensorflow", "keras", "pandas", "numpy", "scipy", "scikit-learn", "sklearn", "opencv",
        "tableau", "powerbi", "excel", "spark", "hadoop", "kafka", "dbt", "airflow",
        "snowflake", "mongodb", "mysql", "postgresql", "redis", "elasticsearch", "graphql",
        "rest", "ci/cd", "devops", "jira", "figma", "html", "css", "xml", "json", "nosql",
        "etl", "eda", "mlops", "nlp", "llm", "llms", "bert", "gpt", "huggingface", "xgboost",
        "lightgbm", "catboost", "matlab", "sas", "spss", "stata", "selenium", "pytest",
        "jenkins", "ansible", "terraform", "prometheus", "grafana", "splunk"
    }

    # Check single tokens
    tokens = re.findall(r"\b[a-zA-Z0-9+#.\-]{2,}\b", text_lower)
    for tok in set(tokens):
        norm = skill_aliases.get(tok, tok)
        if norm in GENERIC_SKILLS_SET or norm in NON_SKILLS or len(norm) < 2:
            continue
        if norm in known_tech:
            if norm not in found:
                found.append(norm)

    return found


def build_skills_text(skills: Any, skill_aliases: dict) -> str:
    """Build a space-separated skills string for TF-IDF, preserving multi-word tokens."""
    if isinstance(skills, str):
        skill_list = extract_skills(skills, skill_aliases)
    elif isinstance(skills, (list, set, tuple)):
        skill_list = []
        for s in skills:
            skill_list.extend(extract_skills(s, skill_aliases))
    else:
        skill_list = []
    dedup = list(dict.fromkeys(skill_list))
    return " ".join(dedup)


# ── Experience & level ─────────────────────────────────────────────────────────

def normalize_level(level_raw: Any) -> Optional[str]:
    """Map arbitrary career level strings to canonical levels."""
    if level_raw is None or (isinstance(level_raw, float) and np.isnan(level_raw)):
        return None
    s = str(level_raw).strip().lower()
    if any(k in s for k in ["student", "intern", "trainee"]):
        return "Student"
    if any(k in s for k in ["entry", "junior", "fresh", "graduate", "associate"]):
        return "Entry Level"
    if any(k in s for k in ["senior management", "director", "vp", "executive", "c-level", "head of"]):
        return "Senior Management"
    if any(k in s for k in ["manager", "lead", "principal", "supervisor"]):
        return "Manager"
    if any(k in s for k in ["experienced", "mid", "senior", "intermediate"]):
        return "Experienced"
    return "Experienced"


def parse_min_experience(val: Any) -> Optional[float]:
    """Extract numeric minimum years from text or numeric value."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return None
    if isinstance(val, (int, float)):
        return float(val) if not np.isnan(float(val)) else None
    s = str(val).lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to|\+)?\s*(?:\d+)?\s*(?:yr|year|yrs)", s)
    if m:
        return float(m.group(1))
    m2 = re.search(r"\b(\d+(?:\.\d+)?)\b", s)
    if m2:
        v = float(m2.group(1))
        return v if v <= 30 else None
    return None


# ── Domain mapping ─────────────────────────────────────────────────────────────

def map_domains(title: Any, skills: Any, description: Any = None) -> List[str]:
    """Rule-based multi-label domain mapping from title + skills + description snippet."""
    text = f"{str(title or '')} {str(skills or '')} {str(description or '')[:300]}"
    return [dom for dom, pat in _COMPILED_DOMAIN_PATTERNS.items() if pat.search(text)]


# ── Scoring helpers ────────────────────────────────────────────────────────────

def experience_score(job_min_exp: Optional[float], user_exp: float) -> float:
    """0→1 experience compatibility. 1.0 if user meets/exceeds requirement."""
    if job_min_exp is None or (isinstance(job_min_exp, float) and np.isnan(job_min_exp)):
        return 0.5
    try:
        diff = float(job_min_exp) - float(user_exp)
        return float(max(0.0, min(1.0, 1.0 - diff * 0.2)))
    except (TypeError, ValueError):
        return 0.5


def level_score(job_level: Optional[str], user_level: str) -> float:
    """0→1 career-level compatibility based on ordinal distance."""
    _order = ["student", "entry level", "experienced", "manager", "senior management"]
    if not job_level or (isinstance(job_level, float) and np.isnan(job_level)):
        return 0.5
    jl = str(job_level).strip().lower()
    ul = str(user_level).strip().lower()
    if jl == ul:
        return 1.0
    if jl in _order and ul in _order:
        dist = abs(_order.index(jl) - _order.index(ul))
        return {0: 1.0, 1: 0.6, 2: 0.3}.get(dist, 0.1)
    return 0.4


def skill_gap(
    job_skills_raw: Any,
    user_skills_set: Set[str],
    skill_aliases: dict,
) -> Tuple[List[str], List[str]]:
    """Return (matched_skills, missing_skills) comparing job vs user."""
    job_skills = extract_skills(job_skills_raw, skill_aliases)
    j_set = set(job_skills)
    return (
        sorted(j_set & user_skills_set),
        sorted(j_set - user_skills_set),
    )


# ── Canonical skill casing for UI display ──────────────────────────────────────
CANONICAL_SKILL_CASING: Dict[str, str] = {
    "python": "Python",
    "machine learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "scikit-learn": "Scikit-Learn",
    "pytorch": "PyTorch",
    "tensorflow": "TensorFlow",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "sql": "SQL",
    "computer vision": "Computer Vision",
    "natural language processing": "Natural Language Processing",
    "nlp": "NLP",
    "power bi": "Power BI",
    "excel": "Excel",
    "matplotlib": "Matplotlib",
    "seaborn": "Seaborn",
    "neural networks": "Neural Networks",
    "data analysis": "Data Analysis",
    "data science": "Data Science",
    "data engineering": "Data Engineering",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "django": "Django",
    "react": "React",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "c++": "C++",
    "c#": "C#",
    "git": "Git",
    "aws": "AWS",
    "azure": "Azure",
    "gcp": "GCP",
    "tableau": "Tableau",
    "linux": "Linux",
    "opencv": "OpenCV",
    "transformers": "Transformers",
    "keras": "Keras",
    "xgboost": "XGBoost",
    "lightgbm": "LightGBM",
    "spark": "Apache Spark",
    "pyspark": "PySpark",
    "kafka": "Kafka",
    "dbt": "dbt",
    "snowflake": "Snowflake",
    "airflow": "Airflow",
    "databricks": "Databricks",
    "html": "HTML",
    "css": "CSS",
    "node.js": "Node.js",
    "postgresql": "PostgreSQL",
    "mongodb": "MongoDB",
    "mysql": "MySQL",
    "redis": "Redis",
    "graphql": "GraphQL",
    "rest api": "REST API",
    "ci/cd": "CI/CD",
    "terraform": "Terraform",
    "feature engineering": "Feature Engineering",
    "transfer learning": "Transfer Learning",
    "eda": "EDA",
}

GENERIC_SKILLS_SET: Set[str] = {
    "and", "or", "for", "with", "the", "in", "at", "to", "of", "by", "on", "an", "as",
    "data", "learning", "engineering", "training", "applied", "performing", "worked",
    "basics", "platform", "skills", "experience", "computer", "science", "development",
    "analysis", "technical", "years", "year", "smart", "practical", "solutions",
    "models", "model", "projects", "project", "work", "based", "focused", "building",
    "communication", "teamwork", "problem solving", "leadership", "time management",
    "creativity", "microsoft office", "office", "microsoft word", "word", "powerpoint",
    "general computer skills", "internet", "email", "presentation", "analytical skills",
    "critical thinking", "interpersonal skills", "flexibility", "multitasking"
}


def canonicalize_skill(skill: str) -> str:
    """Format a skill with proper capitalization (e.g. pytorch -> PyTorch)."""
    clean_s = skill.strip().lower()
    if clean_s in CANONICAL_SKILL_CASING:
        return CANONICAL_SKILL_CASING[clean_s]
    # Handle acronyms or title case
    if len(clean_s) <= 3:
        return clean_s.upper()
    return skill.strip().title()


def prioritize_candidate_skills(
    sections: Dict[str, str],
    raw_text: str,
    skills_vectorizer,
    skill_aliases: dict,
    inferred_role: str = "",
    top_k: int = 10,
) -> Tuple[List[str], List[str], Dict[str, float]]:
    """
    Skill Prioritization Pipeline (Requirement 5):
    Identifies candidate's most relevant professional skills, down-weighting noise.
    
    Steps:
    1. Scan sections (skills, experience, projects, summary, certs, education)
    2. Extract multi-word technical skills & single technical tokens
    3. Normalize aliases (sklearn -> scikit-learn, pytorch -> PyTorch)
    4. Calculate importance score based on section weight, frequency, projects, role alignment
    5. Filter out generic terms (office, word, communication, etc.)
    6. Select top 8-12 skills (configurable via top_k, default 10)
    
    Returns:
    - top_skills: List of top prioritized skills (canonical cased)
    - all_skills: Complete list of recognized technical skills
    - skill_scores: Dict of normalized skill names to scores
    """
    vocab = set(skills_vectorizer.vocabulary_.keys()) if hasattr(skills_vectorizer, "vocabulary_") else set()
    candidate_scores: Dict[str, float] = {}

    section_weights = {
        "skills": 4.5,
        "projects": 3.2,
        "experience": 2.8,
        "profile": 2.0,
        "certifications": 1.8,
        "education": 1.0,
        "general": 2.0,
    }

    # Prepare multi-word skill targets sorted longest first
    mw_targets = sorted(
        list(set(MULTI_WORD_SKILLS + list(skill_aliases.keys()) + list(CANONICAL_SKILL_CASING.keys()))),
        key=len,
        reverse=True,
    )

    all_recognized = set()

    # Process each section
    for sec_name, sec_text in sections.items():
        if sec_name == "header":
            continue
        weight = section_weights.get(sec_name, 1.5)
        text_lower = sec_text.lower()

        # Step A & B: Multi-word technical skills
        for mw in mw_targets:
            if len(mw.split()) < 2:
                continue
            norm = skill_aliases.get(mw.lower(), mw.lower())
            if norm in GENERIC_SKILLS_SET or norm in NON_SKILLS:
                continue
            pat = rf"\b{re.escape(mw.lower())}\b"
            matches = len(re.findall(pat, text_lower))
            if matches > 0:
                all_recognized.add(norm)
                candidate_scores[norm] = candidate_scores.get(norm, 0.0) + weight + 0.4 * (matches - 1)
                # Mask to avoid fragmented single token extraction
                text_lower = re.sub(pat, " ", text_lower)

        # Step A & B: Single technical tokens
        tokens = re.findall(r"\b[a-zA-Z0-9+#.\-]{2,}\b", text_lower)
        for tok in set(tokens):
            norm = skill_aliases.get(tok, tok)
            if norm in GENERIC_SKILLS_SET or norm in NON_SKILLS or len(norm) < 2:
                continue
            if norm in vocab or norm in CANONICAL_SKILL_CASING:
                matches = tokens.count(tok)
                all_recognized.add(norm)
                candidate_scores[norm] = candidate_scores.get(norm, 0.0) + (weight * 0.8) + 0.3 * (matches - 1)

    # Step C: Calculate skill importance adjustments
    high_value_tools = {
        "python", "pytorch", "scikit-learn", "tensorflow", "pandas", "numpy",
        "sql", "opencv", "docker", "kubernetes", "aws", "fastapi", "react",
        "power bi", "tableau", "c++", "c#", "git", "linux", "spark", "kafka",
    }

    role_words = set(w.lower() for w in inferred_role.split() if len(w) > 3)

    for skill, score in list(candidate_scores.items()):
        # Penalty for generic words
        if skill in GENERIC_SKILLS_SET:
            candidate_scores[skill] = score - 8.0
            continue

        # Technical specificity bonus
        if skill in high_value_tools:
            candidate_scores[skill] += 3.0

        # Role alignment bonus (e.g. role is "Machine Learning Engineer" -> ML / DL skills get boost)
        if any(rw in skill for rw in role_words):
            candidate_scores[skill] += 2.5

    # Step D: Select Top Skills (filter negative/zero scores)
    valid_skills = [
        (s, score) for s, score in candidate_scores.items()
        if score > 0.8 and s not in GENERIC_SKILLS_SET
    ]
    valid_skills.sort(key=lambda x: x[1], reverse=True)

    top_n = max(4, min(8, top_k))
    top_skills_cased = [canonicalize_skill(s) for s, _ in valid_skills[:top_n]]

    # All unique recognized skills in clean casing
    all_skills_cased = [
        canonicalize_skill(s) for s in sorted(all_recognized)
        if s not in GENERIC_SKILLS_SET
    ]

    return top_skills_cased, all_skills_cased, candidate_scores

