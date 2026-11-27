# 🧠 Machine Learning Architecture & Technical Specification

> **Project:** JobMatch AI (DEPI Graduation Project)  
> **Source of Truth:** `job_recommendation_v3_updated_test.ipynb`  
> **Production Core:** `src_v3/`  
> **Serialized Artifacts Directory:** `artifacts_v3/`  

---

## 1. Overview & Problem Definition

The system solves two distinct but complementary machine learning tasks:
1. **Multi-Class Career Domain Classification:** Predicting the candidate's primary professional specializations from an unconstrained list of skills.
2. **Hybrid Content-Based Recommendation & Ranking:** Scoring and ranking hundreds of thousands of historical vacancies to present candidates with the most relevant roles, matched skills, and high-impact skills to acquire.

---

## 2. Text Preprocessing & Skill Normalization

All inputs—whether provided interactively in the web app, extracted from resume files, or parsed from job listings—pass through the exact preprocessing functions defined in notebook **Cell 17**:

### `clean_text(value)`
1. Converts missing/NaN values to empty strings.
2. Unescapes HTML entities (e.g., `&amp;` $\to$ `&`).
3. Strips HTML markup (`<[^>]+>`) with spaces.
4. Removes URLs (`https?://\S+`).
5. Converts all characters to lowercase.
6. Collapses contiguous whitespace to single spaces.

### `parse_skills(value)`
1. Handles Python lists, tuples, sets, string representations of lists (`"['python', 'sql']"`), and delimited strings (split by `,`, `;`, `|`, or `·`).
2. Cleans text for each item.
3. Applies canonical technical alias mapping:
   ```python
   aliases = {
       'pyhton': 'python',
       'python3': 'python',
       'ml': 'machine learning',
       'machine-learning': 'machine learning',
       'deep-learning': 'deep learning',
       'sklearn': 'scikit-learn',
       'scikit learn': 'scikit-learn',
       'powerbi': 'power bi',
       'ms excel': 'excel',
       'microsoft excel': 'excel',
       'js': 'javascript',
       'nodejs': 'node.js',
       'reactjs': 'react',
       'postgresql': 'postgresql',
       'c sharp': 'c#',
       'cpp': 'c++'
   }
   ```
4. Filters out invalid entries (`nan`, `none`, `null`, `unknown`, `n/a`).
5. Deduplicates while preserving discovery order.

---

## 3. Supervised Career Domain Classifier

### Multi-Label Career Domains
The taxonomy defines 19 career domains using title-derived regular expressions:
1. `Machine Learning / AI`
2. `Data Engineering`
3. `Data Science & Analytics`
4. `Software Engineering`
5. `Cloud & DevOps`
6. `Cybersecurity`
7. `UI/UX Design`
8. `Quality Assurance / Testing`
9. `Mobile Development`
10. `Web Development`
11. `Product / Technical Program Management`
12. `Database Administration`
13. `Systems & Network Engineering`
14. `IT Support & Helpdesk`
15. `Game Development`
16. `Embedded Systems & IoT`
17. `Blockchain / Web3`
18. `Technical Writing`
19. `Enterprise Systems`

### Feature Representation
- **Vectorizer:** `TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=10000)`
- **Input text:** `' ; '.join(skills_list)`
- **Artifact:** `artifacts_v3/skills_vectorizer.pkl` (feature dimension: 10,000)

### Model Specification
- **Algorithm:** Multi-Class Logistic Regression (`LogisticRegression`)
- **Hyperparameters:** `C=2.0`, `class_weight='balanced'`, `max_iter=1000`, `solver='lbfgs'`
- **Target Encoding:** `MultiLabelBinarizer` / `LabelEncoder` (`artifacts_v3/label_encoder.pkl`)
- **Artifact:** `artifacts_v3/model.pkl`

### Evaluation Results (Held-Out Test Set: 45,594 records)
- **Validation Micro F1:** `0.7283`
- **Held-Out Test Micro F1:** `0.7316` (73.16%)
- **Held-Out Test Macro F1:** `0.5356` (53.56%)
- **Domain Accuracy on Held-Out Test Jobs:** `68.45%`

---

## 4. Hybrid Recommendation Engine

The ranking algorithm is defined in notebook **Cell 37** and implemented in `src_v3/catalog.py`:

```
Query Inputs:
  user_skills: list[str]
  preferred_title: str
  preferred_location: str
  preferred_country: str
```

### Mathematical Scoring Function
$$\text{BaseScore} = 0.45 \cdot S_{\text{skill}} + 0.35 \cdot S_{\text{overlap}} + 0.20 \cdot S_{\text{title}}$$

Where:
- **$S_{\text{skill}}$ (TF-IDF Cosine Similarity):**
  $$S_{\text{skill}} = \frac{\mathbf{u}_{\text{skill}} \cdot \mathbf{j}_{\text{skill}}}{\|\mathbf{u}_{\text{skill}}\| \|\mathbf{j}_{\text{skill}}\|}$$
- **$S_{\text{overlap}}$ (Skill Overlap Ratio):**
  $$S_{\text{overlap}} = \frac{|\text{UserSkills} \cap \text{JobSkills}|}{\max(|\text{UserSkills}|, 1)}$$
- **$S_{\text{title}}$ (Title Semantic Similarity):**
  $$S_{\text{title}} = \text{CosineSimilarity}(\mathbf{u}_{\text{title}}, \mathbf{j}_{\text{title}})$$
  computed using a dynamically fitted character/word TF-IDF model including the query.

### Geographic Adjustment
If `preferred_location` or `preferred_country` is specified:
$$S_{\text{geo}} = \max\left(\mathbb{I}[\text{loc}_{\text{user}} = \text{loc}_{\text{job}}], \mathbb{I}[\text{country}_{\text{user}} = \text{country}_{\text{job}}]\right)$$
$$\text{FinalScore} = 0.90 \cdot \text{BaseScore} + 0.10 \cdot S_{\text{geo}}$$

### Tie-Breaking & Filtering
Ranking ties are preserved according to candidate order in the catalog. Optional strict filters (title search, country filter, data source) are applied to filter results while retaining relative order.

---

## 5. Performance Optimizations in Production (`src_v3/`)

1. **Precomputed Sparse Skill Matrix:**
   - Instead of recomputing TF-IDF transformations for 305,721 catalog rows on every request, `src_v3/config.py` computes and caches `_matrix` once at application startup.
   - User query vector transformation takes $< 2\text{ms}$.
   - Matrix multiplication across all 305,721 jobs takes $\sim 15\text{ms}$.
2. **LRU Cache for Title Scores:**
   - Frequent title queries (e.g., `"Machine Learning Engineer"`, `"Data Analyst"`) are cached via `@lru_cache(maxsize=8)` in `src_v3/catalog.py`.
3. **Thread Safety:**
   - Global singleton references to model artifacts and the catalog DataFrame are guarded by `threading.Lock`.

---

## 6. End-to-End Parity Verification

The module `tests/test_application.py` verifies strict parity between notebook outputs and production code:
- `test_notebook_preprocessing_parity`: Ensures AST-extracted code from notebook Cell 17 matches `notebook_preprocessing.py`.
- `test_saved_example`: Compares the top 10 recommended jobs for `['python', 'sql', 'pandas', 'machine learning']` with preferred title `"Machine Learning Engineer"` against the exact scores in notebook Cell 37:
  `[0.658, 0.649, 0.627, 0.627, 0.627, 0.627, 0.627, 0.612, 0.611, 0.608]`
- `test_full_catalog_notebook_ranking_parity`: Validates candidate order, scores, matched skills, and missing skills against the frozen notebook oracle across all 305,721 rows.
