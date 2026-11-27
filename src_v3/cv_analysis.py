"""Existing rule-based CV extraction, using notebook domain inference."""
import re
from typing import Any, Dict
from .cv_parser import parse_cv_sections, extract_candidate_role
from .preprocessing import prioritize_candidate_skills
from .catalog import predict

def analyze_cv_text(
    raw_text: str,
    skills_vectorizer,
    model,
    mlb,
    skill_aliases: dict,
    top_k_skills: int = 7,
) -> Dict[str, Any]:
    """
    Candidate Profile & CV Analysis Pipeline (Requirement 5):
    1. Parse CV sections (profile, experience, projects, skills, education, certs).
    2. Extract contact info & location.
    3. Infer candidate target career role.
    4. Prioritize top 8-12 professional skills, filtering generic noise.
    5. Predict career domains via Logistic Regression ML model.
    6. Extract estimated experience years and education level.
    7. Generate smart career suggestions.
    """
    # 1. Parse sections
    sections = parse_cv_sections(raw_text)

    # 2. Infer candidate target role
    inferred_role = extract_candidate_role(raw_text, sections)

    # 3. Prioritize skills (Step A-D)
    top_skills, all_skills, skill_scores = prioritize_candidate_skills(
        sections=sections,
        raw_text=raw_text,
        skills_vectorizer=skills_vectorizer,
        skill_aliases=skill_aliases,
        inferred_role=inferred_role,
        top_k=top_k_skills,
    )

    # 4. Predict career domains from prioritized skills
    domain_preds = predict(top_skills) if top_skills else {"predictions": []}
    predicted_domains = domain_preds.get("predictions", [])
    top_domain = predicted_domains[0]["category"] if predicted_domains else ""

    # 5. Extract experience years from raw text
    exp_matches = re.findall(
        r"(\d+(?:\.\d+)?)\s*(?:\+\s*)?years?\s*(?:of\s+)?(?:experience|exp)",
        raw_text.lower(),
    )
    years_exp = max([float(x) for x in exp_matches], default=0.0) if exp_matches else 0.0

    # 6. Extract education level
    edu_level = ""
    lower_raw = raw_text.lower()
    for marker in ["phd", "ph.d", "doctorate"]:
        if marker in lower_raw:
            edu_level = "PhD"; break
    if not edu_level:
        for marker in ["master", "msc", "m.sc", "mba"]:
            if marker in lower_raw:
                edu_level = "Master's"; break
    if not edu_level:
        for marker in ["bachelor", "bsc", "b.sc", "b.eng", "degree", "university", "faculty of engineering"]:
            if marker in lower_raw:
                edu_level = "Bachelor's"; break

    return {
        "top_skills": top_skills,
        "all_extracted_skills": all_skills,
        "skill_count": len(all_skills),
        "inferred_role": inferred_role,
        "predicted_domains": predicted_domains,
        "top_domain": top_domain,
        "estimated_experience_years": years_exp,
        "education_level": edu_level,
        "sections_detected": list(sections.keys()),
    }


# ── Catalog-based recommendation (Lazy Fallback) ──────────────────────────────

