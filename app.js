/* ============================================================
   JobMatch AI — Frontend Application
   ============================================================ */

'use strict';

// ── State ──────────────────────────────────────────────────────
const state = {
  currentView:    'recommend',
  theme:          localStorage.getItem('jobmatch_theme') || 'light',
  cvFile:         null,
  selectedSkills: [],
  rawJobs:        [],
  geoUsed:        false,
  cvEntries:      { experience: [], education: [], projects: [] },
};

const toast = document.getElementById('toast');

// ── Init ──────────────────────────────────────────────────────
window.addEventListener('load', () => {
  initTheme();
  renderSkillTags();
  checkHealth();
  switchView('recommend');
  addExperience();
  addEducation();

  document.querySelectorAll('#cv-builder input, #cv-builder textarea, #cv-builder select')
    .forEach(el => el.addEventListener('input', updatePreview));

  associateLabels();
  syncNavigation();
});

// ── Theme System ──────────────────────────────────────────────
function initTheme() {
  document.documentElement.setAttribute('data-theme', state.theme);
  updateThemeButtonUI();
}

window.toggleTheme = function () {
  state.theme = state.theme === 'dark' ? 'light' : 'dark';
  localStorage.setItem('jobmatch_theme', state.theme);
  document.documentElement.setAttribute('data-theme', state.theme);
  updateThemeButtonUI();
};

function updateThemeButtonUI() {
  const icon = document.getElementById('themeIcon');
  const label = document.getElementById('themeLabel');
  if (state.theme === 'light') {
    if (icon) icon.className = 'fas fa-moon';
    if (label) label.textContent = 'Dark';
  } else {
    if (icon) icon.className = 'fas fa-sun';
    if (label) label.textContent = 'Light';
  }
}

// ── Health & Filters ──────────────────────────────────────────
async function checkHealth() {
  try {
    const res = await fetch('/health');
    if (res.ok) {
      const data = await res.json();
      const notice = document.getElementById('liveNotice');
      if (notice) {
        notice.textContent = data.live_search_enabled
          ? 'Search active job openings directly by title and country — no skill profile required.'
          : 'Live job search provider is currently unavailable. Historical catalog matching remains active.';
      }
      loadFilters();
    }
  } catch {
    // Silent fallback; UI remains functional for offline check
  }
}

async function loadFilters() {
  try {
    const data = await apiRequest('/v3/filters');
    for (const [id, values] of [
      ['sourceFilter', data.sources],
      ['countryFilter', data.countries],
      ['catSearchSource', data.sources],
      ['catSearchCountry', data.countries],
    ]) {
      const el = document.getElementById(id);
      if (!el) continue;
      el.options.length = 1;
      values.forEach(v => el.add(new Option(v, v)));
    }
  } catch {
    // Filters stay on default "All"
  }
}

// ── Navigation ────────────────────────────────────────────────
window.toggleSidebar = function () {
  const open = document.getElementById('sidebar').classList.toggle('open');
  document.getElementById('menuToggle').setAttribute('aria-expanded', String(open));
};

document.querySelectorAll('.nav-item').forEach(btn => {
  btn.addEventListener('click', () => {
    switchView(btn.dataset.view);
    if (window.innerWidth <= 1024) {
      document.getElementById('sidebar').classList.remove('open');
    }
    syncNavigation();
  });
});

const PAGE_META = {
  recommend:     { title: 'Job Matches',     breadcrumb: 'AI-ranked roles & instant live apply' },
  'live-search': { title: 'Live Job Search', breadcrumb: 'Search active openings & apply directly' },
  'cv-analyzer': { title: 'CV Analyzer',     breadcrumb: 'Extract core skills & target role' },
  'cv-builder':  { title: 'CV Builder',      breadcrumb: 'ATS-friendly resume studio' },
  auth:          { title: 'Account',         breadcrumb: 'Sign in or create your JobMatch AI profile' },
  dashboard:     { title: 'Dashboard',       breadcrumb: 'Your personalized career overview' },
  'search-jobs': { title: 'Search Jobs',     breadcrumb: 'Explore 305,721 indexed roles' },
  applications:  { title: 'My Applications', breadcrumb: 'Track application status & notes' },
  'saved-jobs':  { title: 'Saved Jobs',      breadcrumb: 'Bookmarked roles for later' },
  'viewed-jobs': { title: 'Viewed Jobs',     breadcrumb: 'Recently inspected roles' },
  profile:       { title: 'My Profile',      breadcrumb: 'Skills, preferences & uploaded CVs' },
};

function switchView(viewId) {
  if (typeof window.canAccessView === 'function' && !window.canAccessView(viewId)) {
    return;
  }
  document.querySelectorAll('.nav-item').forEach(btn =>
    btn.classList.toggle('active', btn.dataset.view === viewId)
  );
  document.querySelectorAll('.view').forEach(view =>
    view.classList.toggle('active-view', view.id === viewId)
  );
  const meta = PAGE_META[viewId] || { title: 'JobMatch AI', breadcrumb: '' };
  document.getElementById('pageTitle').textContent = meta.title;
  document.getElementById('breadcrumb').textContent = meta.breadcrumb;
  state.currentView = viewId;
  window.scrollTo(0, 0);
  syncNavigation();
  if (typeof window.onViewActivated === 'function') {
    window.onViewActivated(viewId);
  }
}
window.switchView = switchView;

// ── API Request Helper ────────────────────────────────────────
async function apiRequest(path, options = {}) {
  const resp = await fetch(path, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  });
  if (!resp.ok) {
    let detail = `Error ${resp.status}`;
    try {
      const err = await resp.json();
      detail = typeof err.detail === 'string' ? err.detail : 'Please check your inputs and try again.';
    } catch {}
    showToast(detail, 'error');
    throw new Error(detail);
  }
  return resp.json();
}

// ── Interactive Skills Tag Editor ─────────────────────────────
function renderSkillTags() {
  const wrapper = document.getElementById('skillsTagWrapper');
  const countBadge = document.getElementById('skillBadgeCount');
  const syncText = document.getElementById('recommendSkills');
  if (!wrapper) return;

  if (countBadge) countBadge.textContent = state.selectedSkills.length;
  if (syncText) syncText.value = state.selectedSkills.join(', ');

  if (!state.selectedSkills.length) {
    wrapper.innerHTML = '<span class="hint" style="font-style:italic;">No skills added yet. Type below or import from your CV.</span>';
    return;
  }

  wrapper.replaceChildren();
  state.selectedSkills.forEach(skill => {
    const tag = document.createElement('span');
    tag.className = 'skill-tag';
    const label = document.createElement('span');
    label.textContent = skill;
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'skill-tag-remove';
    button.setAttribute('aria-label', 'Remove ' + skill);
    button.innerHTML = '<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="m2 2 8 8m0-8-8 8" stroke="currentColor" fill="none" stroke-width="1.5"/></svg>';
    button.addEventListener('click', () => removeSkillTag(skill));
    tag.append(label, button);
    wrapper.append(tag);
  });
}

window.removeSkillTag = function (skill) {
  state.selectedSkills = state.selectedSkills.filter(s => s.toLowerCase() !== skill.toLowerCase());
  renderSkillTags();
};

window.addSkillFromInput = function () {
  const input = document.getElementById('newSkillInput');
  if (!input) return;
  const valText = input.value.trim();
  if (!valText) return;

  if (state.selectedSkills.length >= 100) {
    showToast('Maximum 100 skills allowed.', 'error');
    return;
  }
  const parts = valText.split(/[,;]/).map(p => p.trim()).filter(Boolean);
  for (const part of parts) {
    if (!state.selectedSkills.some(s => s.toLowerCase() === part.toLowerCase())) {
      if (part.length <= 100 && state.selectedSkills.length < 100) {
        state.selectedSkills.push(part);
      }
    }
  }
  input.value = '';
  renderSkillTags();
};

window.handleSkillInputKey = function (event) {
  if (event.key === 'Enter') {
    event.preventDefault();
    addSkillFromInput();
  }
};

// ── Quick CV Upload to Auto-Fill Matching Profile ─────────────
window.handleQuickCvUpload = async function (event) {
  const file = event.target.files[0];
  if (!file) return;

  showToast('Extracting top core skills from your CV…');
  const formData = new FormData();
  formData.append('file', file);

  try {
    const resp = await fetch('/v3/analyze-cv', { method: 'POST', body: formData });
    if (!resp.ok) {
      const err = await resp.json();
      showToast(err.detail || 'CV parsing failed', 'error');
      return;
    }
    const data = await resp.json();
    const a = data.analysis || {};

    if (a.inferred_role) {
      const roleInput = document.getElementById('preferredTitle');
      if (roleInput) roleInput.value = a.inferred_role;
    }
    if (a.top_skills && a.top_skills.length) {
      state.selectedSkills = [...a.top_skills];
      renderSkillTags();
    }
    if (data.contact && data.contact.location) {
      const locInput = document.getElementById('locationFilter');
      if (locInput) locInput.value = data.contact.location;
    }

    showToast(`Loaded ${state.selectedSkills.length} core skills from CV.`, 'success');
  } catch {
    showToast('Failed to analyze CV file. Please try again.', 'error');
  }
};

// ── Job Recommendation Form Handler ───────────────────────────
document.getElementById('recommendForm').addEventListener('submit', async e => {
  e.preventDefault();
  addSkillFromInput();
  const btn = document.getElementById('recommendBtn');
  const saved = btn.innerHTML;
  const results = document.getElementById('recommendResults');

  if (!state.selectedSkills.length) {
    showToast('Add at least one skill before matching.', 'error');
    document.getElementById('newSkillInput').focus();
    return;
  }

  setLoading(btn, true);
  results.setAttribute('aria-busy', 'true');
  results.innerHTML = '<div class="skeleton" role="status">Ranking matching roles…<div></div><div></div><div></div></div>';
  document.getElementById('recommendMeta').textContent = '';
  document.getElementById('recommendFilterToolbar').style.display = 'none';

  const payload = {
    skills: state.selectedSkills,
    preferred_title: val('preferredTitle'),
    preferred_location: val('locationFilter'),
    preferred_country: val('preferredCountry'),
    top_n: Number(val('topN')) || 10,
    search: val('jobSearch'),
    source: val('sourceFilter'),
    country_filter: val('countryFilter'),
    prioritize_title: true,
  };

  try {
    const data = await apiRequest('/v3/recommend', { method: 'POST', body: JSON.stringify(payload) });
    state.rawJobs = data.jobs || [];
    state.geoUsed = data.location_preference_used;

    // Automatically enrich recommended jobs with direct live Apply Now links
    if (state.rawJobs.length && configLiveEnabled()) {
      await attachLiveApplyLinks(state.rawJobs, val('preferredCountry'));
    }

    document.getElementById('recommendMeta').textContent = `${data.filtered_candidates?.toLocaleString() || state.rawJobs.length} matching records analyzed`;
    document.getElementById('recommendFilterToolbar').style.display = state.rawJobs.length ? 'flex' : 'none';
    document.querySelectorAll('.filter-chip').forEach((el, i) => el.classList.toggle('active', i === 0));
    renderRecommendationCards(state.rawJobs);
  } catch (err) {
    results.innerHTML = `<div class="empty-state error-state"><h2>Could not load matches</h2><p>${escHtml(err.message)}</p><button class="btn-ghost" id="retryMatch">Retry matching</button></div>`;
    document.getElementById('retryMatch').addEventListener('click', () => document.getElementById('recommendForm').requestSubmit());
  } finally {
    setLoading(btn, false, saved);
    results.removeAttribute('aria-busy');
  }
});

window.setFilterSort = function (mode, button) {
  document.querySelectorAll('.filter-chip').forEach(el => el.classList.toggle('active', el === button));
  const jobs = [...state.rawJobs].sort((a, b) =>
    mode === 'title' ? b.score_breakdown.title_match - a.score_breakdown.title_match : b.score - a.score
  );
  renderRecommendationCards(jobs);
};

function renderRecommendationCards(jobs) {
  document.getElementById('resultsCountBadge').textContent = `${jobs.length} results`;
  document.getElementById('recommendResults').innerHTML = jobs.length
    ? jobs.map(renderUnifiedJobCard).join('')
    : '<div class="empty-state"><div class="empty-icon"><i class="fas fa-filter"></i></div><h2>No jobs match these filters</h2><p>Try removing a country, source, or title filter and search again.</p></div>';
}

function safeURL(value) {
  try {
    const u = new URL(value);
    return ['http:', 'https:'].includes(u.protocol) ? u.href : '';
  } catch {
    return '';
  }
}

function mapCountryToCode(countryName) {
  const c = (countryName || '').trim().toLowerCase();
  const map = {
    egypt: 'eg', 'united states': 'us', usa: 'us', 'united kingdom': 'gb', uk: 'gb',
    'united arab emirates': 'ae', uae: 'ae', 'saudi arabia': 'sa', ksa: 'sa',
    germany: 'de', canada: 'ca', france: 'fr',
  };
  if (map[c]) return map[c];
  if (/^[a-z]{2}$/.test(c)) return c;
  return 'eg';
}

function configLiveEnabled() {
  return true;
}

async function attachLiveApplyLinks(jobs, preferredCountry) {
  const uniqueTitles = [];
  for (const j of jobs) {
    if (j.title && !uniqueTitles.includes(j.title)) {
      uniqueTitles.push(j.title);
    }
    if (uniqueTitles.length >= 3) break;
  }

  const code = mapCountryToCode(preferredCountry || jobs[0]?.country || 'eg');
  const poolByTitle = {};

  await Promise.allSettled(
    uniqueTitles.map(async title => {
      try {
        const params = new URLSearchParams({ query: title, country_code: code });
        const res = await fetch('/v3/live-search?' + params.toString());
        if (res.ok) {
          const d = await res.json();
          poolByTitle[title] = [...(d.jobs || [])];
        }
      } catch {
        // Ignore live search errors; fallback to catalog URL if present
      }
    })
  );

  // Fallback pool if a specific title had no live results
  const fallbackPool = Object.values(poolByTitle).flat();

  for (const job of jobs) {
    const pool = poolByTitle[job.title];
    const liveMatch = (pool && pool.length) ? pool.shift() : (fallbackPool.length ? fallbackPool.shift() : null);
    if (liveMatch) {
      const url = safeURL(liveMatch.Apply_Link);
      if (url) {
        job.direct_apply_url = url;
        job.live_company = liveMatch.Company || '';
        job.live_title = liveMatch.Title || '';
        job.live_location = liveMatch.Location || '';
      }
    }
    if (!job.direct_apply_url) {
      job.direct_apply_url = safeURL(job.job_url);
    }
  }
}

window.showLiveForSkills = async function (button) {
  document.querySelectorAll('.filter-chip').forEach(el => el.classList.toggle('active', el === button));
  const results = document.getElementById('recommendResults');
  const badge = document.getElementById('resultsCountBadge');
  const queryText = val('preferredTitle') || state.selectedSkills.slice(0, 3).join(' ');
  const code = mapCountryToCode(val('preferredCountry') || 'eg');

  if (!queryText || queryText.length < 2) {
    showToast('Add skills or a target job title first.', 'error');
    return;
  }

  results.innerHTML = '<div class="skeleton" role="status">Fetching live openings matching your skills…<div></div><div></div><div></div></div>';
  try {
    const params = new URLSearchParams({ query: queryText, country_code: code });
    const data = await apiRequest('/v3/live-search?' + params.toString());
    const jobs = data.jobs || [];
    badge.textContent = `${jobs.length} live openings`;
    results.innerHTML = jobs.length
      ? jobs.map(j => {
          const applyUrl = safeURL(j.Apply_Link);
          const desc = (j.Description || '').replace(/\s+/g, ' ').trim();
          return `
            <article class="job-card">
              <div class="job-card-header">
                <div>
                  <span class="job-source-badge">Live Opening · ${escHtml(code.toUpperCase())}</span>
                  <h2 class="job-title">${escHtml(j.Title)}</h2>
                  <p class="job-meta">
                    <span><i class="fas fa-building"></i> ${escHtml(j.Company || 'Company')}</span>
                    <span>·</span>
                    <span><i class="fas fa-map-marker-alt"></i> ${escHtml(j.Location || 'Location')}</span>
                  </p>
                </div>
                ${applyUrl ? `<a class="btn-primary btn-sm" href="${escAttr(applyUrl)}" target="_blank" rel="noopener noreferrer"><i class="fas fa-paper-plane"></i> Apply Now</a>` : ''}
              </div>
              ${desc ? `<p class="live-desc">${escHtml(desc.slice(0, 260))}${desc.length > 260 ? '…' : ''}</p>` : ''}
            </article>`;
        }).join('')
      : '<div class="empty-state"><div class="empty-icon"><i class="fas fa-search"></i></div><h2>No live openings found</h2><p>Try broadening your target role or switching the preferred country.</p></div>';
  } catch (err) {
    results.innerHTML = `<div class="empty-state error-state"><h2>Could not load live openings</h2><p>${escHtml(err.message)}</p></div>`;
  }
};

window.searchLiveForJob = function (jobTitle, countryName) {
  const queryInput = document.getElementById('liveQuery');
  const countrySelect = document.getElementById('liveCountry');
  const prefCountry = val('preferredCountry') || countryName;
  const code = mapCountryToCode(prefCountry);

  if (queryInput) queryInput.value = jobTitle;
  if (countrySelect && Array.from(countrySelect.options).some(o => o.value === code)) {
    countrySelect.value = code;
  }

  switchView('live-search');
  document.getElementById('liveForm').requestSubmit();
};

function renderUnifiedJobCard(job) {
  const b = job.score_breakdown;
  const applyLink = job.direct_apply_url || safeURL(job.job_url);
  const signals = [
    ['Skill Similarity', b.skills_match],
    ['Skill Overlap', b.overlap],
    ['Title Alignment', b.title_match],
  ];
  if (state.geoUsed) signals.push(['Location Match', b.location_match]);

  return `
    <article class="job-card">
      <div class="job-card-header">
        <div>
          <span class="job-source-badge">${escHtml(job.source)}</span>
          <h2 class="job-title">${escHtml(job.title)}</h2>
          <p class="job-meta">
            ${job.live_company ? `<span><i class="fas fa-building"></i> ${escHtml(job.live_company)}</span><span>·</span>` : ''}
            <span><i class="fas fa-map-marker-alt"></i> ${escHtml(job.live_location || `${job.location} · ${job.country}`)}</span>
          </p>
        </div>
        <div class="score-summary">
          <strong>${toPercent(job.score)}%</strong>
          <span>${job.score.toFixed(3)} score</span>
        </div>
      </div>

      <p class="match-explanation">${escHtml(job.why_recommended)}</p>

      ${renderSkillTagsSection(job.matched_skills, job.missing_skills)}

      <details class="job-details">
        <summary>Match breakdown &amp; skill gap details</summary>
        <div class="breakdown-grid">
          ${signals.map(([name, value]) => `
            <div class="breakdown-item">
              <div class="breakdown-label"><span>${name}</span><strong>${(value * 100).toFixed(1)}%</strong></div>
              <div class="breakdown-track"><div class="breakdown-bar" style="width:${toPercent(value)}%"></div></div>
            </div>
          `).join('')}
        </div>
        <p class="hint"><strong>Skills to learn:</strong> ${escHtml(job.missing_skills.join(', ') || 'None — full skill coverage')}</p>
      </details>

      <footer class="job-footer">
        <span>Catalog ID: ${escHtml(job.job_id)}</span>
        <div class="job-footer-actions">
          <button type="button" class="btn-ghost btn-sm ${job.is_saved ? 'btn-saved' : ''}"
            onclick="trackToggleSave(${escAttr(JSON.stringify({
              job_id: job.job_id,
              job_title: job.title,
              company: job.live_company || '',
              location: job.live_location || job.location || '',
              country: job.country || '',
              source: job.source || '',
              job_url: applyLink || '',
            }))}, this)">
            <i class="fas fa-bookmark"></i> ${job.is_saved ? 'Saved' : 'Save'}
          </button>
          <button type="button" class="btn-ghost btn-sm"
            onclick="trackMarkViewed(${escAttr(JSON.stringify({
              job_id: job.job_id,
              job_title: job.title,
              company: job.live_company || '',
              location: job.live_location || job.location || '',
              country: job.country || '',
              source: job.source || '',
              job_url: applyLink || '',
            }))}, this)">
            <i class="fas fa-eye"></i> Mark Viewed
          </button>
          ${applyLink
            ? `<a class="btn-primary btn-sm" href="${escAttr(applyLink)}" target="_blank" rel="noopener noreferrer"
                onclick="trackApplyJob(${escAttr(JSON.stringify({
                  job_id: job.job_id,
                  job_title: job.title,
                  company: job.live_company || '',
                  location: job.live_location || job.location || '',
                  country: job.country || '',
                  source: job.source || '',
                  job_url: applyLink || '',
                }))})"><i class="fas fa-paper-plane"></i> Apply Now</a>`
            : `<button type="button" class="btn-primary btn-sm"
                onclick="trackApplyJob(${escAttr(JSON.stringify({
                  job_id: job.job_id,
                  job_title: job.title,
                  company: job.live_company || '',
                  location: job.live_location || job.location || '',
                  country: job.country || '',
                  source: job.source || '',
                  job_url: '',
                }))}, this)"><i class="fas fa-paper-plane"></i> Apply Now</button>`}
        </div>
      </footer>
    </article>
  `;
}

function renderSkillTagsSection(matched, missing) {
  return `
    <div class="skill-comparison">
      <div>
        <h3>Matched Skills</h3>
        <div class="tag-list">
          ${matched.length ? matched.map(x => `<span class="tag matched">${escHtml(x)}</span>`).join('') : '<span class="hint">No exact overlap</span>'}
        </div>
      </div>
      <div>
        <h3>Skills to Explore</h3>
        <div class="tag-list">
          ${missing.length ? missing.slice(0, 4).map(x => `<span class="tag missing">${escHtml(x)}</span>`).join('') : '<span class="hint">All listed skills covered</span>'}
          ${missing.length > 4 ? `<span class="hint">+${missing.length - 4} more</span>` : ''}
        </div>
      </div>
    </div>
  `;
}

// ── Live Job Search (Direct Apply Without Skills) ─────────────
document.getElementById('liveForm')?.addEventListener('submit', async event => {
  event.preventDefault();
  const btn = document.getElementById('liveBtn');
  const saved = btn.innerHTML;
  const target = document.getElementById('liveResults');

  setLoading(btn, true);
  target.innerHTML = '<div class="skeleton" role="status">Searching active job openings…<div></div><div></div><div></div></div>';

  try {
    const params = new URLSearchParams({
      query: val('liveQuery'),
      country_code: val('liveCountry') || 'eg',
    });
    const data = await apiRequest('/v3/live-search?' + params.toString());
    const jobs = data.jobs || [];

    target.innerHTML = jobs.length
      ? jobs.map(j => {
          const applyUrl = safeURL(j.Apply_Link);
          const desc = (j.Description || '').replace(/\s+/g, ' ').trim();
          return `
            <article class="job-card">
              <div class="job-card-header">
                <div>
                  <span class="job-source-badge">${escHtml(j.source || 'Live Opening')}</span>
                  <h2 class="job-title">${escHtml(j.Title)}</h2>
                  <p class="job-meta">
                    <span><i class="fas fa-building"></i> ${escHtml(j.Company || 'Company listed on source')}</span>
                    <span>·</span>
                    <span><i class="fas fa-map-marker-alt"></i> ${escHtml(j.Location || 'Location not specified')}</span>
                  </p>
                </div>
                ${applyUrl ? `<a class="btn-primary btn-sm" href="${escAttr(applyUrl)}" target="_blank" rel="noopener noreferrer"><i class="fas fa-paper-plane"></i> Apply Now</a>` : ''}
              </div>
              ${desc ? `<p class="live-desc">${escHtml(desc.slice(0, 320))}${desc.length > 320 ? '…' : ''}</p>` : ''}
              <footer class="job-footer">
                <span>${j.posted_at ? `Posted: ${escHtml(String(j.posted_at).slice(0, 10))}` : 'Active live vacancy'}</span>
                ${applyUrl ? `<a href="${escAttr(applyUrl)}" target="_blank" rel="noopener noreferrer">Open application page →</a>` : '<span>No direct apply link</span>'}
              </footer>
            </article>
          `;
        }).join('')
      : '<div class="empty-state"><div class="empty-icon"><i class="fas fa-search"></i></div><h2>No live openings found</h2><p>Try a broader job title or switch the target country.</p></div>';
  } catch (err) {
    target.innerHTML = `<div class="empty-state error-state"><h2>Live search failed</h2><p>${escHtml(err.message)}</p></div>`;
  } finally {
    setLoading(btn, false, saved);
  }
});

// ── CV Analyzer (Top Core Skills Focused) ─────────────────────
const uploadZone  = document.getElementById('uploadZone');
const cvFileInput = document.getElementById('cvFile');
const cvFileName  = document.getElementById('cvFileName');
const analyzeBtn  = document.getElementById('analyzeBtn');

if (uploadZone) {
  uploadZone.addEventListener('dragover', e => { e.preventDefault(); uploadZone.classList.add('dragover'); });
  uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('dragover'));
  uploadZone.addEventListener('drop', e => {
    e.preventDefault();
    uploadZone.classList.remove('dragover');
    const file = e.dataTransfer.files[0];
    if (file) handleFileSelect(file);
  });
}

if (cvFileInput) {
  cvFileInput.addEventListener('change', () => {
    if (cvFileInput.files[0]) handleFileSelect(cvFileInput.files[0]);
  });
}

function handleFileSelect(file) {
  const ext = file.name.split('.').pop().toLowerCase();
  if (!['pdf', 'docx'].includes(ext)) {
    showToast('Only PDF or DOCX files are supported.', 'error');
    return;
  }
  if (file.size > 10 * 1024 * 1024) {
    showToast('File too large. Maximum is 10 MB.', 'error');
    return;
  }
  state.cvFile = file;
  cvFileName.innerHTML = `<i class="fas fa-file-alt"></i> ${escHtml(file.name)} (${(file.size / 1024).toFixed(1)} KB)`;
  analyzeBtn.style.display = 'inline-flex';
  document.getElementById('cvResults').innerHTML = '';
}

analyzeBtn.addEventListener('click', async () => {
  if (!state.cvFile) return;
  const saved = analyzeBtn.innerHTML;
  setLoading(analyzeBtn, true);

  const progress = document.getElementById('uploadProgress');
  const progressBar = document.getElementById('uploadProgressBar');
  if (progress) progress.style.display = 'block';
  if (progressBar) progressBar.style.width = '40%';

  const formData = new FormData();
  formData.append('file', state.cvFile);

  try {
    if (progressBar) progressBar.style.width = '75%';
    const resp = await fetch('/v3/analyze-cv', { method: 'POST', body: formData });
    if (!resp.ok) {
      const err = await resp.json();
      showToast(err.detail || 'CV analysis failed.', 'error');
    } else {
      const data = await resp.json();
      if (progressBar) progressBar.style.width = '100%';
      setTimeout(() => {
        if (progress) progress.style.display = 'none';
        if (progressBar) progressBar.style.width = '0';
      }, 350);
      renderCVAnalysis(data);
    }
  } catch {
    showToast('Upload failed. Check your connection.', 'error');
  }
  if (progress) progress.style.display = 'none';
  setLoading(analyzeBtn, false, saved);
});

function renderCVAnalysis(data) {
  const container = document.getElementById('cvResults');
  if (!container) return;

  const a = data.analysis || {};
  const contact = data.contact || {};
  const topSkills = a.top_skills || [];

  container.innerHTML = `
    <div class="analysis-grid">
      <div class="analysis-card">
        <h5><i class="fas fa-briefcase"></i> Target Job Title</h5>
        <div class="analysis-label" style="color:var(--accent-text);">${escHtml(a.inferred_role || 'Not detected')}</div>
      </div>
      <div class="analysis-card">
        <h5><i class="fas fa-tools"></i> Top Core Skills</h5>
        <div class="analysis-value">${topSkills.length}</div>
      </div>
      <div class="analysis-card">
        <h5><i class="fas fa-clock"></i> Experience</h5>
        <div class="analysis-value">${a.estimated_experience_years ? `${a.estimated_experience_years}<span style="font-size:13px;font-weight:500;"> yrs</span>` : '<span style="font-size:14px;font-weight:500;">Not specified</span>'}</div>
      </div>
      <div class="analysis-card">
        <h5><i class="fas fa-graduation-cap"></i> Education</h5>
        <div class="analysis-label">${escHtml(a.education_level || 'Not detected')}</div>
      </div>
    </div>

    <div class="panel-container">
      <div class="panel-header" style="margin-bottom:12px;">
        <div>
          <h3>Most Prominent Core Skills</h3>
          <p>Filtered to your highest-impact technical skills based on your target role, projects, and education.</p>
        </div>
      </div>
      <div class="tag-list">
        ${topSkills.length
          ? topSkills.map(s => `<span class="tag matched"><i class="fas fa-check" style="font-size:10px;"></i> ${escHtml(s)}</span>`).join('')
          : '<span class="hint">No core technical skills detected.</span>'}
      </div>
    </div>

    ${(contact.email || contact.phone || contact.location || contact.linkedin || contact.github) ? `
      <div class="panel-container">
        <div class="panel-header" style="margin-bottom:12px;">
          <div><h3>Contact Details</h3></div>
        </div>
        <div class="analysis-grid">
          ${contact.email ? `<div class="analysis-card"><h5><i class="fas fa-envelope"></i> Email</h5><div class="analysis-label">${escHtml(contact.email)}</div></div>` : ''}
          ${contact.phone ? `<div class="analysis-card"><h5><i class="fas fa-phone"></i> Phone</h5><div class="analysis-label">${escHtml(contact.phone)}</div></div>` : ''}
          ${contact.location ? `<div class="analysis-card"><h5><i class="fas fa-map-marker-alt"></i> Location</h5><div class="analysis-label">${escHtml(contact.location)}</div></div>` : ''}
          ${contact.linkedin ? `<div class="analysis-card"><h5><i class="fab fa-linkedin"></i> LinkedIn</h5><div class="analysis-label">${escHtml(contact.linkedin)}</div></div>` : ''}
          ${contact.github ? `<div class="analysis-card"><h5><i class="fab fa-github"></i> GitHub</h5><div class="analysis-label">${escHtml(contact.github)}</div></div>` : ''}
        </div>
      </div>
    ` : ''}

    <div class="cv-cta-bar">
      <button class="btn-primary" id="useCvSkills">
        <i class="fas fa-bullseye"></i> Find Matching Jobs with Core Skills
      </button>
      ${a.inferred_role ? `
        <button class="btn-live" id="searchLiveCvRole" style="min-height:40px;padding:9px 16px;">
          <i class="fas fa-bolt"></i> Search Live "${escHtml(a.inferred_role)}" Jobs
        </button>
      ` : ''}
    </div>
  `;

  document.getElementById('useCvSkills').addEventListener('click', () => {
    state.selectedSkills = [...topSkills];
    renderSkillTags();
    if (a.inferred_role) {
      const roleInput = document.getElementById('preferredTitle');
      if (roleInput) roleInput.value = a.inferred_role;
    }
    if (contact.location) {
      const locInput = document.getElementById('locationFilter');
      if (locInput) locInput.value = contact.location;
    }
    switchView('recommend');
    showToast('Core skills loaded into your matching profile.', 'success');
  });

  const liveRoleBtn = document.getElementById('searchLiveCvRole');
  if (liveRoleBtn) {
    liveRoleBtn.addEventListener('click', () => {
      searchLiveForJob(a.inferred_role, contact.location || 'eg');
    });
  }
}

// ── CV Builder ────────────────────────────────────────────────
let expCount = 0, eduCount = 0, projCount = 0;

function addExperience() {
  const id = ++expCount;
  state.cvEntries.experience.push(id);
  const list = document.getElementById('cv-experience-list');
  if (!list) return;
  const div = document.createElement('div');
  div.className = 'cv-entry';
  div.id = `exp-${id}`;
  div.innerHTML = `
    <div class="cv-entry-header">
      <button type="button" class="cv-entry-remove" aria-label="Remove entry" onclick="removeEntry('exp-${id}')"><i class="fas fa-times"></i></button>
    </div>
    <div class="form-row">
      <div class="form-col"><label>Job Title</label><input type="text" id="exp-title-${id}" placeholder="Machine Learning Engineer" oninput="updatePreview()"></div>
      <div class="form-col"><label>Company</label><input type="text" id="exp-company-${id}" placeholder="AI Labs" oninput="updatePreview()"></div>
    </div>
    <div class="form-row">
      <div class="form-col"><label>Start Date</label><input type="text" id="exp-start-${id}" placeholder="Jan 2023" oninput="updatePreview()"></div>
      <div class="form-col"><label>End Date</label><input type="text" id="exp-end-${id}" placeholder="Present" oninput="updatePreview()"></div>
    </div>
    <div class="form-row">
      <div class="form-col full"><label>Description</label><textarea id="exp-desc-${id}" rows="2" placeholder="Trained deep learning models using PyTorch..." oninput="updatePreview()"></textarea></div>
    </div>
  `;
  list.appendChild(div);
  associateLabels();
}

function addEducation() {
  const id = ++eduCount;
  state.cvEntries.education.push(id);
  const list = document.getElementById('cv-education-list');
  if (!list) return;
  const div = document.createElement('div');
  div.className = 'cv-entry';
  div.id = `edu-${id}`;
  div.innerHTML = `
    <div class="cv-entry-header">
      <button type="button" class="cv-entry-remove" aria-label="Remove entry" onclick="removeEntry('edu-${id}')"><i class="fas fa-times"></i></button>
    </div>
    <div class="form-row">
      <div class="form-col"><label>Degree</label><input type="text" id="edu-degree-${id}" placeholder="B.Sc. in Computer Engineering" oninput="updatePreview()"></div>
      <div class="form-col"><label>Institution</label><input type="text" id="edu-inst-${id}" placeholder="Cairo University" oninput="updatePreview()"></div>
    </div>
    <div class="form-row">
      <div class="form-col"><label>Graduation Year</label><input type="text" id="edu-year-${id}" placeholder="2024" oninput="updatePreview()"></div>
      <div class="form-col"><label>GPA / Grade</label><input type="text" id="edu-gpa-${id}" placeholder="3.8/4.0" oninput="updatePreview()"></div>
    </div>
  `;
  list.appendChild(div);
  associateLabels();
}

function addProject() {
  const id = ++projCount;
  state.cvEntries.projects.push(id);
  const list = document.getElementById('cv-projects-list');
  if (!list) return;
  const div = document.createElement('div');
  div.className = 'cv-entry';
  div.id = `proj-${id}`;
  div.innerHTML = `
    <div class="cv-entry-header">
      <button type="button" class="cv-entry-remove" aria-label="Remove entry" onclick="removeEntry('proj-${id}')"><i class="fas fa-times"></i></button>
    </div>
    <div class="form-row">
      <div class="form-col"><label>Project Name</label><input type="text" id="proj-name-${id}" placeholder="Chest X-Ray Classification" oninput="updatePreview()"></div>
      <div class="form-col"><label>Technologies</label><input type="text" id="proj-tech-${id}" placeholder="Python, PyTorch, FastAPI" oninput="updatePreview()"></div>
    </div>
    <div class="form-row">
      <div class="form-col full"><label>Description</label><textarea id="proj-desc-${id}" rows="2" placeholder="Built transfer learning classifier using EfficientNet..." oninput="updatePreview()"></textarea></div>
    </div>
  `;
  list.appendChild(div);
  associateLabels();
}

window.addExperience = addExperience;
window.addEducation  = addEducation;
window.addProject    = addProject;

window.removeEntry = function (id) {
  const el = document.getElementById(id);
  if (el) { el.remove(); updatePreview(); }
};

window.updatePreview = function () {
  const name      = val('cv-name');
  const jobTitle  = val('cv-jobtitle');
  const email     = val('cv-email');
  const phone     = val('cv-phone');
  const location  = val('cv-location');
  const linkedin  = val('cv-linkedin');
  const github    = val('cv-github');
  const portfolio = val('cv-portfolio');
  const summary   = val('cv-summary');
  const skills    = val('cv-skills');
  const certs     = val('cv-certs');
  const langs     = val('cv-langs');

  const previewEl = document.getElementById('cvPreview');
  if (!previewEl) return;

  if (!name && !jobTitle) {
    previewEl.innerHTML = `
      <div class="cv-preview-empty">
        <i class="fas fa-file-alt"></i>
        <p>Fill in your details to see the print preview</p>
      </div>
    `;
    return;
  }

  const expItems = Array.from(document.querySelectorAll('[id^="exp-title-"]')).map(el => {
    const id = el.id.replace('exp-title-', '');
    return {
      title:   val(`exp-title-${id}`),
      company: val(`exp-company-${id}`),
      start:   val(`exp-start-${id}`),
      end:     val(`exp-end-${id}`),
      desc:    val(`exp-desc-${id}`),
    };
  }).filter(e => e.title || e.company);

  const eduItems = Array.from(document.querySelectorAll('[id^="edu-degree-"]')).map(el => {
    const id = el.id.replace('edu-degree-', '');
    return {
      degree: val(`edu-degree-${id}`),
      inst:   val(`edu-inst-${id}`),
      year:   val(`edu-year-${id}`),
      gpa:    val(`edu-gpa-${id}`),
    };
  }).filter(e => e.degree || e.inst);

  const projItems = Array.from(document.querySelectorAll('[id^="proj-name-"]')).map(el => {
    const id = el.id.replace('proj-name-', '');
    return {
      name: val(`proj-name-${id}`),
      tech: val(`proj-tech-${id}`),
      desc: val(`proj-desc-${id}`),
    };
  }).filter(p => p.name);

  const contactParts = [email, phone, location, linkedin, github, portfolio].filter(Boolean);

  previewEl.innerHTML = `
    <div class="cv-doc" id="cvDocument">
      ${name ? `<div class="cv-doc-name">${escHtml(name)}</div>` : ''}
      ${jobTitle ? `<div class="cv-doc-title">${escHtml(jobTitle)}</div>` : ''}
      ${contactParts.length ? `<div class="cv-doc-contact">${contactParts.map(c => `<span>${escHtml(c)}</span>`).join(' · ')}</div>` : ''}
      ${summary ? `<h3>Professional Summary</h3><p>${escHtml(summary)}</p>` : ''}
      ${expItems.length ? `<h3>Work Experience</h3>${expItems.map(e => `
        <div style="margin-bottom:8px;">
          <div class="cv-entry-title">${escHtml(e.title)}${e.company ? ` — ${escHtml(e.company)}` : ''}</div>
          ${(e.start || e.end) ? `<div class="cv-entry-sub">${escHtml(e.start)}${e.end ? ` – ${escHtml(e.end)}` : ''}</div>` : ''}
          ${e.desc ? `<p>${escHtml(e.desc)}</p>` : ''}
        </div>`).join('')}` : ''}
      ${eduItems.length ? `<h3>Education</h3>${eduItems.map(e => `
        <div style="margin-bottom:6px;">
          <div class="cv-entry-title">${escHtml(e.degree)}</div>
          ${e.inst ? `<div class="cv-entry-sub">${escHtml(e.inst)}${e.year ? ` · ${escHtml(e.year)}` : ''}${e.gpa ? ` · GPA: ${escHtml(e.gpa)}` : ''}</div>` : ''}
        </div>`).join('')}` : ''}
      ${skills ? `<h3>Technical Skills</h3><p>${escHtml(skills)}</p>` : ''}
      ${projItems.length ? `<h3>Projects</h3>${projItems.map(p => `
        <div style="margin-bottom:6px;">
          <div class="cv-entry-title">${escHtml(p.name)}${p.tech ? ` <span style="font-weight:400;font-size:11px;color:#64748b;">(${escHtml(p.tech)})</span>` : ''}</div>
          ${p.desc ? `<p>${escHtml(p.desc)}</p>` : ''}
        </div>`).join('')}` : ''}
      ${certs ? `<h3>Certifications</h3><p>${escHtml(certs)}</p>` : ''}
      ${langs ? `<h3>Languages</h3><p>${escHtml(langs)}</p>` : ''}
    </div>
  `;
};

window.exportPDF = function () {
  updatePreview();
  const docEl = document.getElementById('cvDocument');
  if (!docEl) { showToast('Fill in your CV details first.', 'error'); return; }

  const name = val('cv-name') || 'CV';
  const printWindow = window.open('', '_blank');
  if (!printWindow) { showToast('Allow pop-ups to print your CV.', 'error'); return; }
  printWindow.document.write(`
    <!DOCTYPE html><html>
    <head>
      <title>${escHtml(name)} — CV</title>
      <style>
        body { margin: 0; padding: 20mm; font-family: Georgia, 'Times New Roman', serif; font-size: 11pt; color: #0f172a; }
        h3 { font-size: 10.5pt; letter-spacing: 0.8px; text-transform: uppercase; color: #0d9488; border-bottom: 1px solid #cbd5e1; padding-bottom: 3px; margin: 12px 0 6px; }
        .cv-doc-name { font-size: 18pt; font-weight: 700; text-align: center; color: #0f172a; }
        .cv-doc-title { font-size: 11pt; color: #0d9488; text-align: center; margin-bottom: 4px; }
        .cv-doc-contact { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; font-size: 9pt; color: #475569; margin-bottom: 10px; border-bottom: 1.5px solid #0d9488; padding-bottom: 8px; }
        .cv-entry-title { font-weight: 700; }
        .cv-entry-sub { font-style: italic; color: #64748b; font-size: 9.5pt; }
        p { margin: 3px 0; font-size: 10pt; }
        @media print { @page { margin: 15mm; } }
      </style>
    </head>
    <body>${docEl.innerHTML}</body>
    </html>
  `);
  printWindow.document.close();
  printWindow.focus();
  setTimeout(() => { printWindow.print(); printWindow.close(); }, 500);
  showToast('Print dialog opened — save as PDF.', 'success');
};

// ── Helpers & Accessibility ───────────────────────────────────
function val(id) {
  const el = document.getElementById(id);
  return el ? el.value.trim() : '';
}

function toPercent(v) {
  return Math.max(0, Math.min(100, Math.round(Number(v || 0) * 100)));
}

function escHtml(v) {
  return String(v ?? '')
    .replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

function escAttr(v) {
  return escHtml(v).replaceAll('`', '&#096;');
}

function setLoading(btn, loading, defaultHtml) {
  if (!btn) return;
  if (loading) {
    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Processing…';
  } else {
    btn.disabled = false;
    btn.innerHTML = defaultHtml;
  }
}

function showToast(message, type = '') {
  if (!toast) return;
  toast.textContent = message;
  toast.className = 'toast show' + (type ? ' ' + type : '');
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => toast.classList.remove('show'), 4000);
}

document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    document.getElementById('sidebar').classList.remove('open');
    document.getElementById('menuToggle').setAttribute('aria-expanded', 'false');
  }
});

function associateLabels() {
  document.querySelectorAll('.form-col').forEach(col => {
    const input = col.querySelector('input,textarea,select');
    const label = col.querySelector('label');
    if (input && label && input.id) label.htmlFor = input.id;
  });
  document.querySelectorAll('i').forEach(i => i.setAttribute('aria-hidden', 'true'));
}

const mobileNavigation = window.matchMedia('(max-width: 1024px)');
function syncNavigation() {
  const sidebar = document.getElementById('sidebar');
  const open = sidebar.classList.contains('open');
  sidebar.inert = mobileNavigation.matches && !open;
  document.getElementById('menuToggle').setAttribute('aria-expanded', String(open));
  document.querySelectorAll('.nav-item').forEach(button => {
    if (button.dataset.view === state.currentView) button.setAttribute('aria-current', 'page');
    else button.removeAttribute('aria-current');
  });
}

new MutationObserver(syncNavigation).observe(document.getElementById('sidebar'), { attributes: true, attributeFilter: ['class'] });
mobileNavigation.addEventListener('change', syncNavigation);
