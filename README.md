# 🎯 JobMatch AI — Production Career Intelligence & Recommendation Platform

> **DEPI Graduation Project (Digital Egypt Pioneers Initiative)**  
> **Final Production Version:** 3.1.0  
> **Primary Machine Learning Source of Truth:** `job_recommendation_v3_updated_test.ipynb`  
> **Historical Catalog:** 305,721 Verified Cleaned Jobs across 5 Global & Regional Platforms  

---

## 📋 Table of Contents
1. [Project Overview & DEPI Context](#1-project-overview--depi-context)
2. [Datasets & Data Engineering Pipeline](#2-datasets--data-engineering-pipeline)
3. [Machine Learning Pipeline & Source of Truth](#3-machine-learning-pipeline--source-of-truth)
4. [Recommendation Engine & Mathematical Formulation](#4-recommendation-engine--mathematical-formulation)
5. [Model Evaluation & Verified Benchmark Results](#5-model-evaluation--verified-benchmark-results)
6. [Web Application Architecture & Features](#6-web-application-architecture--features)
7. [GitHub Agent Skills & UI/UX Standards](#7-github-agent-skills--uiux-standards)
8. [Project Structure](#8-project-structure)
9. [Installation & Execution Guide](#9-installation--execution-guide)
10. [API Reference & Contracts](#10-api-reference--contracts)
11. [Integrity, Reproducibility & Ethical Disclosures](#11-integrity-reproducibility--ethical-disclosures)

---

## 1. Project Overview & DEPI Context

**JobMatch AI** is an enterprise-grade career intelligence and job recommendation platform developed as a graduation capstone for the **Digital Egypt Pioneers Initiative (DEPI)**. 

The platform bridges the gap between candidate qualifications and market demand by analyzing candidate skill sets, extracting structured information from resumes (PDF/DOCX), predicting aligned career tracks using supervised machine learning, and matching candidates against a comprehensive historical catalog of **305,721 real job vacancies** with transparent ranking breakdowns and actionable skill gap analysis.

### Core Philosophy: Evidence Over Hype
- **No Fabricated Data:** The platform serves real historical records from authoritative employment sources.
- **Explainable Ranking:** Match scores are mathematically decomposed into skill semantic similarity, exact skill overlap, title alignment, and geographic preference.
- **Clear Ethical Disclosures:** Match scores represent catalog ranking similarity, not hiring guarantees. Historical listings are explicitly demarcated from live vacancies.

---

## 2. Datasets & Data Engineering Pipeline

The system consolidates and standardizes data from 5 major employment datasets:

| Dataset / Source | Coverage | Original Records |
| :--- | :--- | :--- |
| **WUZZUF Egypt** | Egyptian & Middle Eastern tech and non-tech job markets | 8,550+ |
| **Indeed USA (Data Science)** | US Data Science, Machine Learning, and Analytics market | 5,000+ |
| **LinkedIn Job Postings** | Global cross-industry positions | 130,000+ |
| **LinkedIn Tech** | Software engineering, infrastructure, and tech roles | 76,000+ |
| **LukeBarousse Data Jobs** | Large-scale international data science and AI roles | 230,000+ |
| **Total Merged Pool** | Multi-source consolidated job postings | **466,032 rows** |

### Data Cleaning & Preprocessing (`job_recommendation_v3_updated_test.ipynb`, Cells 4–19)
1. **Filtering & Deduplication:**
   - Raw records: `jobs_raw.csv` (358,501 rows with required non-empty titles and skills).
   - Removed duplicate records based on `title_clean + skills_text + location + country + source`.
   - Final clean catalog: **305,721 unique job postings** saved in `cleaned_data/jobs_cleaned.xlsx` and serialized as `artifacts_v3/jobs_catalog.pkl`.
2. **Skill Normalization & Aliases:**
   - Unified technical skill aliases (e.g., `pyhton`, `python3` $\to$ `python`; `ml`, `machine-learning` $\to$ `machine learning`; `sklearn` $\to$ `scikit-learn`; `powerbi` $\to$ `power bi`; `c sharp` $\to$ `c#`; `cpp` $\to$ `c++`).
   - Cleaned HTML tags, escaped entities, URLs, and lowercased text.
3. **Preserved Schema:**
   - `job_id`, `title`, `title_clean`, `skills`, `skills_list`, `skills_text`, `location`, `country`, `source`, `job_url`.
   - Fields not reliably present in the consolidated dataset (such as salary and experience years) are preserved as missing rather than synthetically hallucinated.

---

## 3. Machine Learning Pipeline & Source of Truth

The authoritative machine learning pipeline is contained in **`job_recommendation_v3_updated_test.ipynb`**. The production application in `src_v3/` reuses the exact serialized artifacts without retraining on startup.

```
Candidate Skills / CV
        │
        ▼
[Skill Aliasing & Text Preprocessing] (notebook_preprocessing.py)
        │
        ├──────────────────────────────────────┐
        ▼                                      ▼
[TF-IDF Vectorization] (10k n-grams)   [Exact Set Matching]
        │                                      │
        ├──────────────────┐                   │
        ▼                  ▼                   │
[Career Classifier] [Cosine Similarity]        │
(LogisticRegression) (User vs 305k Catalog)    │
        │                  │                   │
        ▼                  ▼                   ▼
Domain Probabilities   [.45 * SkillSim] + [.35 * Overlap] + [.20 * TitleSim]
                               │
                               ▼
               [+ .10 Geographic Match Boost]
                               │
                               ▼
                 Top-N Ranked Recommendations
                               │
                               ▼
              Skill Gap Analysis (Matched / Missing)
```

### Preprocessing & Feature Extraction
- **TF-IDF Vectorizer:** Fitted on training skills text (`artifacts_v3/skills_vectorizer.pkl`) with unigrams and bigrams (`ngram_range=(1, 2)`).
- **Domain Labeling:** Inferred 19 career domains using standardized regex domain patterns over job titles (`MultiLabelBinarizer` saved in `artifacts_v3/label_encoder.pkl`).
- **Domain Classifier:** Multi-class Logistic Regression with `C=2.0`, `class_weight='balanced'`, and `max_iter=1000` (`artifacts_v3/model.pkl`).
- **Clustering:** MiniBatchKMeans / KMeans clustering model (`artifacts_v3/cluster_model.pkl`) for unsupervised skill grouping.

---

## 4. Recommendation Engine & Mathematical Formulation

The recommendation logic follows notebook **Cell 37** exactly:

### Hybrid Ranking Score
For a user query with normalized skill set $S_u$, preferred job title $T_u$, preferred location $L_u$, and preferred country $C_u$, and a candidate job $j$ with skill set $S_j$, title $T_j$, location $L_j$, and country $C_j$:

1. **TF-IDF Skill Cosine Similarity:**
   $$\text{SkillSim}(u, j) = \frac{\mathbf{v}(S_u) \cdot \mathbf{v}(S_j)}{\|\mathbf{v}(S_u)\| \|\mathbf{v}(S_j)\|}$$

2. **Normalized Skill Overlap (Jaccard / Recall Proxy):**
   $$\text{Overlap}(u, j) = \frac{|S_u \cap S_j|}{\max(|S_u|, 1)}$$

3. **Title Similarity:**
   $$\text{TitleSim}(u, j) = \frac{\mathbf{v}(T_u) \cdot \mathbf{v}(T_j)}{\|\mathbf{v}(T_u)\| \|\mathbf{v}(T_j)\|}$$
   *(Evaluated dynamically with cached query IDF participation, exactly as in Cell 37)*

4. **Base Score Combination:**
   $$\text{BaseScore}(u, j) = 0.45 \cdot \text{SkillSim}(u, j) + 0.35 \cdot \text{Overlap}(u, j) + 0.20 \cdot \text{TitleSim}(u, j)$$

5. **Geographic Preference Scaling (if location or country specified):**
   $$\text{GeoMatch}(u, j) = \max\left(\mathbb{I}[L_u = L_j], \mathbb{I}[C_u = C_j]\right)$$
   $$\text{FinalScore}(u, j) = 0.90 \cdot \text{BaseScore}(u, j) + 0.10 \cdot \text{GeoMatch}(u, j)$$

6. **Skill Gap Analysis:**
   - $\text{Matched Skills} = S_u \cap S_j$
   - $\text{Missing Skills} = S_j \setminus S_u$ (high-priority learning roadmap)

---

## 5. Model Evaluation & Verified Benchmark Results

All metrics reflect genuine notebook executions on held-out test splits (**no fabricated or inflated scores**):

### 1. Career Domain Classification (Test Set: 45,594 Jobs)
- **Validation Micro F1:** `0.7283`
- **Held-Out Test Micro F1:** `0.7316` (73.16%)
- **Held-Out Test Macro F1:** `0.5356` (53.56%)
- **Career-Domain Subset Accuracy:** `68.45%`

### 2. Retrieval Proxy Benchmark (200 Held-Out Queries vs. Training Catalog)
Evaluated in notebook Cell 33 using held-out job skills as query inputs to retrieve matching domain jobs:

| Metric | Score (%) | Definition |
| :--- | :--- | :--- |
| **Hit@1** | **70.50%** | Relevant career domain returned at rank 1 |
| **Hit@5** | **91.00%** | Relevant career domain present in top 5 results |
| **Hit@10** | **93.50%** | Relevant career domain present in top 10 results |
| **Precision@5** | **64.10%** | Average precision of relevant domains in top 5 |
| **MRR@10** | **79.39%** | Mean Reciprocal Rank across top 10 positions |

*Note: As disclosed in the application and notebook, evaluation labels are weak title-derived labels rather than manual human relevance judgments.*

---

## 6. Web Application Architecture & Features

The production web application runs a high-performance **FastAPI** backend with an editorial-grade, accessible frontend.

```
┌────────────────────────────────────────────────────────┐
│                   JobMatch AI Frontend                 │
│   (Semantic HTML5, Instrument Sans/Serif, CSS Tokens)  │
├───────────────┬────────────────────────┬───────────────┤
│  Job Matches  │  Model & Evidence View │  CV Analyzer  │
│  & Tag Editor │  (Benchmark Metrics)   │  & CV Builder │
└───────┬───────┴───────────┬────────────┴───────┬───────┘
        │                   │                    │
        ▼                   ▼                    ▼
┌────────────────────────────────────────────────────────┐
│                 FastAPI REST Backend                   │
│   (main.py: /v3/recommend, /v3/predict-domain, etc.)   │
├────────────────────────────────────────────────────────┤
│                 src_v3 Production Core                 │
│  catalog.py | config.py | cv_parser.py | job_search.py │
├────────────────────────────────────────────────────────┤
│             Cached Serialization Artifacts             │
│    artifacts_v3/ (model.pkl, vectorizer, catalog.pkl)  │
└────────────────────────────────────────────────────────┘
```

### Key User Features
1. **Interactive Skills Tag Editor:**
   - Multi-word skill retention (e.g., `Machine Learning`, `Power BI`).
   - Comma-delimited fast entry, backspace removal, duplicate prevention, and live skill counter.
2. **Job Match Cards with Transparent Breakdown:**
   - Prominent match score display (e.g., `0.658`).
   - Direct skill gap visualization (matched skills in green, missing skills in neutral tags).
   - Expandable score breakdown displaying exact component values (`Skill Match`, `Overlap`, `Title Match`, `Location`).
3. **CV Analyzer & Skill Extractor:**
   - Accepts `.pdf` (PyMuPDF with pdfminer fallback) and `.docx` files up to 10 MB.
   - Extracts contact details (email, phone, location), inferred career title, and prioritized top skills.
   - One-click transfer to populate the recommendation profile.
4. **ATS-Compliant CV Builder:**
   - Interactive sections for Personal Info, Professional Summary, Work Experience, Education, Projects, and Certifications.
   - Live side-by-side print-ready preview with one-click PDF generation.
5. **Model Evidence & Transparency View:**
   - Dedicated tab presenting all verified training and evaluation metrics from the notebook.
6. **Accessibility & Responsive Craft:**
   - Fully responsive on desktop (1440px), tablet (768px), and mobile (390px).
   - WCAG AA contrast compliance, semantic landmarks, skip link, visible focus rings, and light/dark theme switching.

---

## 7. GitHub Agent Skills & UI/UX Standards

The application’s interface and testing pipelines were developed adhering strictly to curated Agent Skills from the official and community catalogs:

1. **`playwright`** (`https://github.com/openai/skills/tree/main/skills/.curated/playwright`):
   - **Role:** Browser automation and end-to-end headless testing.
   - **Contribution:** Automated multi-viewport validation (1440px, 768px, 390px), zero horizontal overflow verification, navigation state transitions, and screenshot capture for evidence verification.
2. **`impeccable`** (`https://github.com/openai/skills`):
   - **Role:** Design systems, accessibility auditing, and component hardening.
   - **Contribution:** Established semantic design tokens (`--bg`, `--surface`, `--accent: #1b6e66`, `--border`), accessible form labelling, skip-to-content links, error handling, and robust loading skeletons.
3. **`design-taste-frontend`** (`https://github.com/openai/skills`):
   - **Role:** Anti-slop frontend art direction.
   - **Contribution:** Steered the interface away from generic AI templates toward a clean editorial workbench style with disciplined typography (`Instrument Sans` and `Instrument Serif`) and restrained 12px/6px radii.

---

## 8. Project Structure

```
new project/
├── Dataset/                            # Original uncompressed raw datasets (PRESERVED)
│   ├── data_science_jobs_indeed_usa.csv
│   ├── job_postings.csv
│   ├── linkedin_tech_jobs_github.csv
│   ├── lukebarousse_data_jobs.csv
│   ├── wuzzuf.csv
│   └── Wuzzuf_Jobs.csv
├── cleaned_data/                       # Cleaned dataset exports from Notebook v3
│   ├── jobs_raw.csv                    # 358,501 rows with non-empty skills
│   ├── jobs_cleaned.xlsx               # 305,721 deduplicated records
│   └── cleaning_summary.xlsx
├── artifacts_v3/                       # Production ML artifacts (Primary v3)
│   ├── model.pkl                       # Logistic Regression domain classifier
│   ├── skills_vectorizer.pkl           # TF-IDF vectorizer (ngram_range=(1,2))
│   ├── label_encoder.pkl               # MultiLabelBinarizer (19 career domains)
│   ├── cluster_model.pkl               # MiniBatchKMeans cluster model
│   ├── experience_scaler.pkl           # StandardScaler artifact
│   ├── skill_aliases.pkl               # Normalized skill mapping dictionary
│   ├── jobs_catalog.pkl                # Serialized 305,721 job catalog
│   └── metadata.json                   # Verified metrics and hyperparameter schema
├── frontend/                           # Production web application assets
│   ├── index.html                      # Semantic HTML5 accessible UI
│   ├── styles.css                      # Editorial workbench tokenized CSS
│   └── app.js                          # Client-side reactivity & API integration
├── src_v3/                             # Reusable production Python modules
│   ├── __init__.py
│   ├── config.py                       # Thread-safe artifact caching & settings
│   ├── catalog.py                      # Production recommendation & ranking logic
│   ├── notebook_preprocessing.py       # Exact preprocessing parity with notebook
│   ├── preprocessing.py                # Text normalization & skill prioritization
│   ├── cv_parser.py                    # PDF/DOCX parser (PyMuPDF & pdfminer)
│   ├── cv_analysis.py                  # Resume intelligence & section analysis
│   ├── job_search.py                   # Optional external JSearch API provider
│   └── inference.py                    # Clean public entrypoints
├── tests/                              # Automated test suites
│   ├── notebook_reference.py           # Frozen notebook oracle for parity check
│   └── test_application.py             # 10 unit & integration tests
├── scripts/                            # Operational & browser automation scripts
│   ├── test.py                         # Test runner script
│   ├── browser-checks.js               # Playwright automated UI verification
│   └── browser-layout.js               # Responsive layout audit script
├── skills/                             # Configured agent skills
│   └── playwright/                     # Playwright CLI wrapper & skill definition
├── docs/                               # Architecture & design documentation
│   ├── AUDIT_AND_PLAN.md               # Audit findings & migration plan
│   ├── UI_DIRECTION.md                 # Editorial visual direction guidelines
│   ├── MODEL_ARCHITECTURE.md           # Mathematical formulation & ML pipeline
│   └── inventory.json                  # Complete SHA-256 file manifest
├── output/                             # Generated EDA plots & test screenshots
│   ├── eda_merged_overview.png
│   ├── top_skills_merged.png
│   └── playwright/                     # Captured responsive screenshots
├── .recovery/                          # Safe recovery checkpoint & original backups
├── main.py                             # FastAPI production application entrypoint
├── JobSearchAPI.py                     # Backward-compatible search stub
├── job_recommendation_v3_updated_test.ipynb # PRIMARY SOURCE OF TRUTH NOTEBOOK
├── requirements.txt                    # Production Python dependencies
├── .env.example                        # Environment variable configuration template
└── README.md                           # Comprehensive project documentation
```

---

## 9. Installation & Execution Guide

### Prerequisites
- Python 3.10+
- Node.js 18+ (optional, for browser automation with Playwright)

### Step 1: Clone or Navigate to Directory
```bash
cd "E:\Ahmed\programming\DEPI\Depi project\JobMatch-AI-main\new project"
```

### Step 2: Set Up Virtual Environment
```bash
python -m venv .venv
# On Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# On Linux/macOS:
source .venv/bin/activate
```

### Step 3: Install Production Dependencies
```bash
pip install -r requirements.txt
```

### Step 4: Run the Test Suite
Verify that all unit tests, notebook parity checks, and API contracts pass:
```bash
python scripts/test.py
```
*Expected result: `Ran 10 tests in ~18s. OK`.*

### Step 5: Launch the Web Application
```bash
python main.py
# Or directly via uvicorn:
uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Open your browser at:  
👉 **`http://127.0.0.1:8000`**

Interactive OpenAPI Swagger documentation:  
👉 **`http://127.0.0.1:8000/docs`**

---

## 10. API Reference & Contracts

| Endpoint | Method | Description | Request Body / Parameters |
| :--- | :--- | :--- | :--- |
| `/` | `GET` | Serves the main web application UI | — |
| `/health` | `GET` | Health check, model status, auth flag | — |
| `/v3/metadata` | `GET` | Model hyperparameters and verified metrics | — |
| `/v3/domains` | `GET` | List of 19 supported career domains | — |
| `/v3/filters` | `GET` | Available countries and dataset sources | — |
| `/v3/recommend` | `POST` | Core job recommendation and ranking | `{"skills": ["python", "sql"], "preferred_title": "Data Scientist", "top_n": 10}` |
| `/v3/predict-domain`| `POST` | Career domain classification probabilities | `{"skills": ["python", "machine learning"]}` |
| `/v3/analyze-cv` | `POST` | Resume text/file parsing and extraction | `file` (multipart PDF/DOCX) or `raw_text` |
| `/v3/live-search` | `GET` | Optional live web jobs via JSearch | `query=python&country_code=eg` |
| `/auth/register`, `/auth/login`, `/auth/logout`, `/auth/session` | `POST`/`GET` | User account registration (with optional CV onboarding), login & HTTP-only cookie sessions | JSON credentials & optional profile/skills |
| `/api/profile`, `/api/profile/skills`, `/api/profile/cv` | `GET`/`PUT`/`POST`/`DELETE` | User profile, editable skill set & CV upload storage | Profile fields, skill list, or PDF/DOCX file |
| `/api/recommendations` | `GET` | Personalized ML recommendations excluding viewed/applied jobs | `top_n=10&exclude_seen=true` |
| `/api/search-jobs` | `GET` | Independent catalog search (305,721 jobs) | `q`, `country`, `source`, `location`, `exclude_seen` |
| `/api/jobs/{job_id}/view`, `/save`, `/apply` | `POST`/`DELETE` | Per-user job view, bookmark, and application tracking | Job snapshot & status |
| `/api/applications`, `/api/saved-jobs`, `/api/viewed-jobs`, `/api/dashboard` | `GET`/`PUT`/`DELETE` | Application status tracking, saved/viewed history, and dashboard stats | Status & notes |

### SQLite Database (`data/jobmatch.db`)
- **`users`**: `id`, `full_name`, `email` (unique), `password_hash` (bcrypt), `education`, `experience_level`, `preferred_job_title`, `preferred_location`, `preferred_work_type`, `created_at`, `updated_at`
- **`user_skills`**: `id`, `user_id` (FK), `skill_name`, `skill_level`, `source` (`cv`/`manual`), `created_at`
- **`resumes`**: `id`, `user_id` (FK), `file_name`, `secure_file_path`, `extracted_info` (JSON), `uploaded_at`
- **`viewed_jobs`**: `id`, `user_id` (FK), `job_id`, job snapshot fields, `first_viewed_at`, `last_viewed_at`, `view_count`
- **`applications`**: `id`, `user_id` (FK), `job_id`, job snapshot fields, `applied_at`, `updated_at`, `status`, `notes`
- **`saved_jobs`**: `user_id` (FK), `job_id`, job snapshot fields, `saved_at`

---

## 11. Integrity, Reproducibility & Ethical Disclosures

1. **Data Preservation:** All original raw datasets in `Dataset/` and intermediate cleaning steps in `cleaned_data/` are strictly preserved without modification or deletion.
2. **Notebook Parity:** Every production inference call is mathematically identical to notebook Cell 37. Unit test `test_full_catalog_notebook_ranking_parity` verifies rank-for-rank, score-for-score equality across all 305,721 catalog items.
3. **No Retraining on Startup:** Artifacts are loaded as singletons via `config.get_artifacts()` using thread-safe caching.
4. **Ethical AI & Limitations:**
   - Career domain labels are derived from structured title patterns, not human-annotated ground truth.
   - Historical job records reflect market snapshots; availability of external links is subject to provider retention.
   - Match scores measure syntactic and semantic feature alignment with historical job postings, not candidate employability.

---

*Developed with pride for the **Digital Egypt Pioneers Initiative (DEPI)** graduation showcase.*
