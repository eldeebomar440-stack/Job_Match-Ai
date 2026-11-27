"""
JobMatch AI v3 — CV Parsing Module
Extracts structured text and sections from PDF and DOCX resume files.
Supports PyMuPDF and python-docx with fallbacks.
Extracts contact details, sections (profile, experience, projects, skills, education),
and infers candidate's target career role.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".pdf", ".docx"}


def validate_upload(filename: str, content: bytes) -> Optional[str]:
    """Return an error string if the upload is invalid, else None."""
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return f"Unsupported file type '{ext}'. Upload a PDF or DOCX file."
    if len(content) > MAX_UPLOAD_BYTES:
        return f"File too large ({len(content) // 1024} KB). Maximum is 10 MB."
    return None


def extract_text_from_pdf(content: bytes) -> str:
    """Extract plain text from a PDF file using PyMuPDF (or pdfminer fallback)."""
    try:
        try:
            import pymupdf as fitz
        except ImportError:
            import fitz
        doc = fitz.open(stream=content, filetype="pdf")
        pages = []
        for page in doc:
            pages.append(page.get_text("text"))
        doc.close()
        text = "\n".join(pages).strip()
        if text:
            return text
    except Exception as exc:
        logger.warning("PyMuPDF extraction failed (%s), trying pdfminer…", exc)

    return _extract_pdf_pdfminer(content)


def _extract_pdf_pdfminer(content: bytes) -> str:
    """Fallback PDF text extraction using pdfminer.six."""
    try:
        import io
        from pdfminer.high_level import extract_text as pdfminer_extract
        return pdfminer_extract(io.BytesIO(content)) or ""
    except Exception as exc:
        logger.error("pdfminer extraction error: %s", exc)
        return ""


def extract_text_from_docx(content: bytes) -> str:
    """Extract plain text from a DOCX file using python-docx."""
    try:
        import io
        from docx import Document
        doc = Document(io.BytesIO(content))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        paragraphs.append(cell.text)
        return "\n".join(paragraphs).strip()
    except Exception as exc:
        logger.error("DOCX extraction error: %s", exc)
        return ""


def extract_text(filename: str, content: bytes) -> str:
    """Dispatch text extraction based on file extension."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(content)
    elif ext == ".docx":
        return extract_text_from_docx(content)
    return ""


def extract_contact_info(raw_text: str) -> Dict[str, str]:
    """Extract basic contact information and candidate location from CV text."""
    email_match = re.search(
        r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Z|a-z]{2,}\b", raw_text
    )
    phone_match = re.search(
        r"(?:\+20|002|0)[\s\-]?(?:10|11|12|15)[\s\-]?\d{4}[\s\-]?\d{4}|"
        r"\+?[\d\s\-\(\)]{10,18}", raw_text
    )
    linkedin_match = re.search(
        r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9\-_%]+", raw_text, re.IGNORECASE
    )
    github_match = re.search(
        r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9\-_%]+", raw_text, re.IGNORECASE
    )
    location_match = re.search(
        r"\b([A-Z][a-zA-Z\s\-]+,\s*(?:Egypt|Cairo|Giza|Alexandria|Kafr El-Sheikh|Mansoura|USA|UK|UAE|Saudi Arabia|Germany))\b",
        raw_text, re.IGNORECASE
    )

    return {
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0).strip() if phone_match else "",
        "linkedin": linkedin_match.group(0) if linkedin_match else "",
        "github": github_match.group(0) if github_match else "",
        "location": location_match.group(0).strip() if location_match else "",
    }


def parse_cv_sections(raw_text: str) -> Dict[str, str]:
    """
    Parse a CV into logical structural sections:
    - profile / summary
    - experience / work history
    - projects
    - skills
    - education
    - certifications
    """
    section_patterns = {
        "profile": r"(?:profile|summary|professional summary|about me|objective|career objective)",
        "education": r"(?:education|academic background|qualifications|academic history)",
        "experience": r"(?:experience|work experience|employment history|professional experience|work history)",
        "projects": r"(?:projects|key projects|personal projects|technical projects)",
        "skills": r"(?:skills|technical skills|core competencies|technologies|skillset|tools & technologies)",
        "certifications": r"(?:certifications|certificates|courses|licenses)",
    }

    headers: List[Tuple[int, int, str]] = []
    for sec_name, pattern in section_patterns.items():
        for m in re.finditer(rf"(?im)^\s*{pattern}\s*$", raw_text):
            headers.append((m.start(), m.end(), sec_name))

    headers.sort(key=lambda x: x[0])

    sections: Dict[str, str] = {}
    if not headers:
        # Fallback: single general section
        sections["general"] = raw_text
        return sections

    for i, (start, end, name) in enumerate(headers):
        next_start = headers[i + 1][0] if (i + 1) < len(headers) else len(raw_text)
        chunk = raw_text[end:next_start].strip()
        if name in sections:
            sections[name] += "\n" + chunk
        else:
            sections[name] = chunk

    # Header section (text preceding first explicit section title)
    first_start = headers[0][0]
    if first_start > 0:
        sections["header"] = raw_text[:first_start].strip()

    return sections


def extract_candidate_role(raw_text: str, sections: Optional[Dict[str, str]] = None) -> str:
    """
    Detect the candidate's preferred or current job role from header or summary lines.
    Returns clean role string, e.g. 'Machine Learning Engineer', or empty string if not found.
    """
    role_pattern = re.compile(
        r"\b((?:Senior|Junior|Lead|Principal|Associate|Staff)?\s*"
        r"[A-Za-z\s/]{2,30}\s*"
        r"(?:Engineer|Developer|Scientist|Analyst|Architect|Manager|Designer|Specialist|Consultant|Programmer|Administrator))\b",
        re.IGNORECASE
    )

    # 1. Check header text if available
    header_text = ""
    if sections and "header" in sections:
        header_text = sections["header"]
    else:
        # First 8 lines of CV
        lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
        header_text = "\n".join(lines[:8])

    for line in header_text.splitlines():
        clean_l = line.strip(" |·-•*")
        if 4 < len(clean_l) < 55 and role_pattern.search(clean_l):
            m = role_pattern.search(clean_l)
            if m:
                found = m.group(1).strip()
                # Exclude company names or educational terms
                if not any(k in found.lower() for k in ["university", "institute", "faculty", "bachelor", "degree"]):
                    return found.title()

    # 2. Check profile section
    if sections and "profile" in sections:
        m = role_pattern.search(sections["profile"][:300])
        if m:
            found = m.group(1).strip()
            if not any(k in found.lower() for k in ["university", "faculty", "bachelor"]):
                return found.title()

    return ""
