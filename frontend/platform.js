/* ============================================================
   JobMatch AI — User Accounts, Personalization & Job Tracking
   ============================================================ */
'use strict';

const platformState = {
  user: null,
  skills: [],
  resumes: [],
  regSkills: [],
  regSkillSource: 'manual',
  regCvFile: null,
  profileSkills: [],
  appStatusFilter: '',
};

const PROTECTED_VIEWS = new Set([
  'dashboard',
  'applications',
  'saved-jobs',
  'viewed-jobs',
  'profile',
]);

window.canAccessView = function (viewId) {
  if (PROTECTED_VIEWS.has(viewId) && !platformState.user) {
    showToast('Please sign in or create an account to access this section.');
    openAuthView('login');
    return false;
  }
  return true;
};

window.onViewActivated = function (viewId) {
  if (viewId === 'dashboard') loadDashboard();
  else if (viewId === 'applications') loadApplications(platformState.appStatusFilter);
  else if (viewId === 'saved-jobs') loadSavedJobs();
  else if (viewId === 'viewed-jobs') loadViewedJobs();
  else if (viewId === 'profile') loadProfileView();
  else if (viewId === 'search-jobs') {
    const res = document.getElementById('catSearchResults');
    if (res && !res.innerHTML.trim()) {
      document.getElementById('catalogSearchForm')?.requestSubmit();
    }
  }
};

window.addEventListener('load', () => {
  initPlatformSession();
  bindPlatformForms();
});

async function initPlatformSession() {
  try {
    const res = await fetch('/auth/session');
    if (res.ok) {
      const data = await res.json();
      if (data.authenticated && data.user) {
        setLoggedInUser(data.user, data.skills || [], data.resumes || []);
        return;
      }
    }
    setLoggedOutUser();
  } catch {
    setLoggedOutUser();
  }
}

function setLoggedInUser(user, skills = [], resumes = []) {
  platformState.user = user;
  platformState.skills = skills;
  platformState.resumes = resumes;
  platformState.profileSkills = skills.map(s => s.skill_name);

  document.getElementById('sidebarGuestActions').style.display = 'none';
  document.getElementById('sidebarUserCard').style.display = 'block';
  document.getElementById('topbarGuestBtns').style.display = 'none';
  document.getElementById('topbarUserBtns').style.display = 'flex';

  const initials = (user.full_name || 'U')
    .split(/\s+/)
    .slice(0, 2)
    .map(w => w[0]?.toUpperCase() || '')
    .join('') || 'U';
  document.getElementById('sidebarAvatar').textContent = initials;
  document.getElementById('sidebarUserName').textContent = user.full_name || 'User';
  document.getElementById('sidebarUserEmail').textContent = user.email || '';
  document.getElementById('topbarUserName').textContent = user.full_name?.split(' ')[0] || 'Profile';

  // Auto-populate Job Matches form with user's saved skills if currently empty
  if (typeof state !== 'undefined' && !state.selectedSkills.length && platformState.profileSkills.length) {
    state.selectedSkills = [...platformState.profileSkills];
    if (typeof renderSkillTags === 'function') renderSkillTags();
    const titleEl = document.getElementById('preferredTitle');
    const locEl = document.getElementById('locationFilter');
    if (titleEl && !titleEl.value && user.preferred_job_title) titleEl.value = user.preferred_job_title;
    if (locEl && !locEl.value && user.preferred_location) locEl.value = user.preferred_location;
  }
}

function setLoggedOutUser() {
  platformState.user = null;
  platformState.skills = [];
  platformState.resumes = [];
  platformState.profileSkills = [];

  document.getElementById('sidebarGuestActions').style.display = 'flex';
  document.getElementById('sidebarUserCard').style.display = 'none';
  document.getElementById('topbarGuestBtns').style.display = 'flex';
  document.getElementById('topbarUserBtns').style.display = 'none';
}

// ── Auth View & Forms ─────────────────────────────────────────
window.openAuthView = function (tab = 'login') {
  setAuthTab(tab);
  document.querySelectorAll('.nav-item').forEach(btn => btn.classList.remove('active'));
  document.querySelectorAll('.view').forEach(view => view.classList.toggle('active-view', view.id === 'auth'));
  document.getElementById('pageTitle').textContent = tab === 'register' ? 'Create Account' : 'Sign In';
  document.getElementById('breadcrumb').textContent = 'JobMatch AI Account';
  state.currentView = 'auth';
  window.scrollTo(0, 0);
};

window.setAuthTab = function (tab) {
  const isReg = tab === 'register';
  document.getElementById('tabLoginBtn').classList.toggle('active', !isReg);
  document.getElementById('tabRegisterBtn').classList.toggle('active', isReg);
  document.getElementById('loginForm').style.display = isReg ? 'none' : 'flex';
  document.getElementById('registerForm').style.display = isReg ? 'flex' : 'none';
};

function renderRegSkills() {
  const wrap = document.getElementById('regSkillsWrapper');
  if (!wrap) return;
  if (!platformState.regSkills.length) {
    wrap.innerHTML = '<span class="hint" style="font-style:italic;">No skills yet — upload a CV or add skills manually (optional).</span>';
    return;
  }
  wrap.replaceChildren();
  platformState.regSkills.forEach(skill => {
    const tag = document.createElement('span');
    tag.className = 'skill-tag';
    const label = document.createElement('span');
    label.textContent = skill;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'skill-tag-remove';
    btn.setAttribute('aria-label', 'Remove ' + skill);
    btn.textContent = '×';
    btn.addEventListener('click', () => {
      platformState.regSkills = platformState.regSkills.filter(s => s.toLowerCase() !== skill.toLowerCase());
      renderRegSkills();
    });
    tag.append(label, btn);
    wrap.append(tag);
  });
}

window.addRegSkill = function () {
  const input = document.getElementById('regSkillInput');
  if (!input) return;
  const parts = input.value.split(/[,;]/).map(s => s.trim()).filter(Boolean);
  parts.forEach(p => {
    if (!platformState.regSkills.some(s => s.toLowerCase() === p.toLowerCase())) {
      platformState.regSkills.push(p);
    }
  });
  input.value = '';
  renderRegSkills();
};

function bindPlatformForms() {
  renderRegSkills();

  const regCvInput = document.getElementById('regCvFile');
  if (regCvInput) {
    regCvInput.addEventListener('change', async e => {
      const file = e.target.files[0];
      if (!file) return;
      platformState.regCvFile = file;
      const statusEl = document.getElementById('regCvStatus');
      statusEl.textContent = `Analyzing ${file.name}…`;

      const fd = new FormData();
      fd.append('file', file);
      try {
        const resp = await fetch('/v3/analyze-cv', { method: 'POST', body: fd });
        if (!resp.ok) {
          const err = await resp.json().catch(() => ({}));
          statusEl.textContent = err.detail || 'Could not parse CV.';
          return;
        }
        const data = await resp.json();
        const a = data.analysis || {};
        if (a.top_skills?.length) {
          platformState.regSkills = [...a.top_skills];
          platformState.regSkillSource = 'cv';
          renderRegSkills();
        }
        if (a.inferred_role && !val('regTitle')) {
          document.getElementById('regTitle').value = a.inferred_role;
        }
        if (data.contact?.location && !val('regLocation')) {
          document.getElementById('regLocation').value = data.contact.location;
        }
        statusEl.textContent = `Extracted ${platformState.regSkills.length} core skills from ${file.name}. Review or edit below.`;
      } catch {
        statusEl.textContent = 'CV analysis failed; you can still add skills manually.';
      }
    });
  }

  document.getElementById('loginForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = document.getElementById('loginSubmitBtn');
    const saved = btn.innerHTML;
    setLoading(btn, true);
    try {
      const data = await apiRequest('/auth/login', {
        method: 'POST',
        body: JSON.stringify({
          email: val('loginEmail'),
          password: document.getElementById('loginPassword').value,
        }),
      });
      setLoggedInUser(data.user, data.skills || []);
      showToast(`Welcome back, ${data.user.full_name}!`, 'success');
      switchView('dashboard');
    } catch {
      // toast shown by apiRequest
    } finally {
      setLoading(btn, false, saved);
    }
  });

  document.getElementById('registerForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    addRegSkill();
    const btn = document.getElementById('regSubmitBtn');
    const saved = btn.innerHTML;
    setLoading(btn, true);
    try {
      const data = await apiRequest('/auth/register', {
        method: 'POST',
        body: JSON.stringify({
          full_name: val('regName'),
          email: val('regEmail'),
          password: document.getElementById('regPassword').value,
          preferred_job_title: val('regTitle'),
          preferred_location: val('regLocation'),
          experience_level: val('regExperience'),
          skills: platformState.regSkills,
          skill_source: platformState.regSkillSource,
        }),
      });
      setLoggedInUser(data.user, data.skills || []);

      if (platformState.regCvFile) {
        const fd = new FormData();
        fd.append('file', platformState.regCvFile);
        fd.append('apply_skills', 'false');
        const cvRes = await fetch('/api/profile/cv', { method: 'POST', body: fd });
        if (cvRes.ok) {
          const cvData = await cvRes.json();
          platformState.resumes = [cvData.resume];
          if (cvData.user) platformState.user = cvData.user;
        }
      }

      platformState.regCvFile = null;
      platformState.regSkills = [];
      platformState.regSkillSource = 'manual';
      document.getElementById('registerForm').reset();
      document.getElementById('regCvStatus').textContent = '';
      renderRegSkills();

      showToast('Account created! Welcome to JobMatch AI.', 'success');
      switchView('dashboard');
    } catch {
      // toast shown by apiRequest
    } finally {
      setLoading(btn, false, saved);
    }
  });

  document.getElementById('catalogSearchForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    await runCatalogSearch();
  });

  const catSearchInput = document.getElementById('catSearchQ');
  if (catSearchInput) {
    let suggestTimer = null;
    const fetchSuggestions = async (q = '') => {
      try {
        const res = await fetch('/api/suggestions?q=' + encodeURIComponent(q));
        if (!res.ok) return;
        const data = await res.json();
        const dl = document.getElementById('jobSuggestionsList');
        if (!dl) return;
        const items = [...(data.titles || []), ...(data.skills || [])];
        dl.innerHTML = items.map(item => `<option value="${escAttr(item)}"></option>`).join('');
      } catch {
        // ignore suggestion errors
      }
    };
    fetchSuggestions('');
    catSearchInput.addEventListener('input', () => {
      clearTimeout(suggestTimer);
      suggestTimer = setTimeout(() => fetchSuggestions(catSearchInput.value), 180);
    });
  }

  document.getElementById('profileForm')?.addEventListener('submit', async e => {
    e.preventDefault();
    const btn = document.getElementById('saveProfileBtn');
    const saved = btn.innerHTML;
    setLoading(btn, true);
    try {
      const data = await apiRequest('/api/profile', {
        method: 'PUT',
        body: JSON.stringify({
          full_name: val('profName'),
          preferred_job_title: val('profTitle'),
          preferred_location: val('profLocation'),
          education: val('profEducation'),
          experience_level: val('profExperience'),
          preferred_work_type: val('profWorkType'),
        }),
      });
      setLoggedInUser(data.user, platformState.skills, platformState.resumes);
      showToast('Profile updated.', 'success');
    } catch {
      // handled
    } finally {
      setLoading(btn, false, saved);
    }
  });
}

window.logoutUser = async function () {
  try {
    await fetch('/auth/logout', { method: 'POST' });
  } finally {
    setLoggedOutUser();
    showToast('Signed out.');
    switchView('recommend');
  }
};

// ── Dashboard & Personalized Recommendations ──────────────────
async function loadDashboard() {
  if (!platformState.user) return;
  document.getElementById('dashWelcome').textContent = `Welcome back, ${platformState.user.full_name}`;
  try {
    const stats = await apiRequest('/api/dashboard');
    document.getElementById('statCompletion').textContent = `${stats.profile_completion}%`;
    document.getElementById('statCompletionBar').style.width = `${stats.profile_completion}%`;
    document.getElementById('statSkills').textContent = stats.skills_count;
    document.getElementById('statApps').textContent = stats.applications_count;
    document.getElementById('statSaved').textContent = stats.saved_count;
    document.getElementById('statViewed').textContent = stats.viewed_count;

    const recentAppsEl = document.getElementById('dashRecentApps');
    recentAppsEl.innerHTML = stats.recent_applications?.length
      ? stats.recent_applications.map(a => `
          <div class="resume-item">
            <div>
              <strong>${escHtml(a.job_title || a.job_id)}</strong>
              <div class="hint">${escHtml(a.company || a.location || a.source || 'JobMatch')}</div>
            </div>
            <span class="status-badge status-${escAttr(a.status)}">${escHtml(a.status)}</span>
          </div>`).join('')
      : '<p class="hint">No applications tracked yet.</p>';

    const recentViewedEl = document.getElementById('dashRecentViewed');
    recentViewedEl.innerHTML = stats.recent_viewed?.length
      ? stats.recent_viewed.map(v => `
          <div class="resume-item">
            <div>
              <strong>${escHtml(v.job_title || v.job_id)}</strong>
              <div class="hint">${escHtml(v.location || v.country || v.source || '')}</div>
            </div>
            <span class="hint">${v.view_count}x viewed</span>
          </div>`).join('')
      : '<p class="hint">No viewed jobs yet.</p>';
  } catch {
    // ignore
  }
}

// ── Merged Search Jobs (Live Openings + Catalog Search) ───────
async function runCatalogSearch() {
  const btn = document.getElementById('catSearchBtn');
  const saved = btn.innerHTML;
  const target = document.getElementById('catSearchResults');
  const meta = document.getElementById('catSearchMeta');
  const queryText = val('catSearchQ');
  const liveCountry = val('catLiveCountry') || 'eg';

  setLoading(btn, true);
  target.innerHTML = '<div class="skeleton" role="status">Searching live &amp; indexed jobs…<div></div><div></div></div>';
  try {
    const params = new URLSearchParams({
      q: queryText,
      location: val('catSearchLocation'),
      country: val('catSearchCountry'),
      source: val('catSearchSource'),
      exclude_seen: String(Boolean(document.getElementById('catExcludeSeen')?.checked)),
      limit: '20',
    });

    const requests = [apiRequest('/api/search-jobs?' + params.toString())];
    if (queryText.length >= 2) {
      requests.push(
        fetch('/v3/live-search?' + new URLSearchParams({ query: queryText, country_code: liveCountry }).toString())
          .then(r => (r.ok ? r.json() : { jobs: [] }))
          .catch(() => ({ jobs: [] }))
      );
    }

    const [catData, liveData] = await Promise.all(requests);
    const catJobs = catData.jobs || [];
    const liveJobs = (liveData && liveData.jobs) ? liveData.jobs : [];

    // Attach live apply URLs to catalog jobs missing a direct URL
    const livePool = [...liveJobs];
    for (const j of catJobs) {
      if (!j.job_url && livePool.length) {
        const match = livePool.shift();
        j.job_url = safeURL(match.Apply_Link) || '';
        j.company = match.Company || '';
      }
    }

    const liveCards = liveJobs.slice(0, 6).map((j, idx) => {
      const applyUrl = safeURL(j.Apply_Link);
      const snap = {
        job_id: `live_${liveCountry}_${idx}_${(j.Title || '').slice(0, 24).replace(/\W+/g, '_')}`,
        job_title: j.Title || queryText,
        company: j.Company || '',
        location: j.Location || '',
        country: liveCountry.toUpperCase(),
        source: 'Live Opening',
        job_url: applyUrl || '',
      };
      return `
        <article class="job-card">
          <div class="job-card-header">
            <div>
              <span class="job-source-badge">Live Opening · ${escHtml(liveCountry.toUpperCase())}</span>
              <h2 class="job-title">${escHtml(j.Title)}</h2>
              <p class="job-meta">
                <span><i class="fas fa-building"></i> ${escHtml(j.Company || 'Company')}</span>
                <span>·</span>
                <span><i class="fas fa-map-marker-alt"></i> ${escHtml(j.Location || 'Location')}</span>
              </p>
            </div>
          </div>
          <footer class="job-footer">
            <span>Direct Vacancy</span>
            <div class="job-footer-actions">
              <button type="button" class="btn-ghost btn-sm" onclick="trackToggleSave(${escAttr(JSON.stringify(snap))}, this)">
                <i class="fas fa-bookmark"></i> Save
              </button>
              ${applyUrl
                ? `<a class="btn-primary btn-sm" href="${escAttr(applyUrl)}" target="_blank" rel="noopener noreferrer" onclick="trackApplyJob(${escAttr(JSON.stringify(snap))})"><i class="fas fa-paper-plane"></i> Apply Now</a>`
                : `<button type="button" class="btn-primary btn-sm" onclick="trackApplyJob(${escAttr(JSON.stringify(snap))}, this)"><i class="fas fa-paper-plane"></i> Apply Now</button>`}
            </div>
          </footer>
        </article>`;
    }).join('');

    const catCards = catJobs.map(j => {
      const snap = {
        job_id: j.job_id,
        job_title: j.title,
        company: j.company || '',
        location: j.location || '',
        country: j.country || '',
        source: j.source || '',
        job_url: j.job_url || '',
      };
      const applyHref = j.job_url || `https://www.google.com/search?q=${encodeURIComponent(j.title + ' ' + (j.location || '') + ' jobs')}`;
      return `
        <article class="job-card">
          <div class="job-card-header">
            <div>
              <span class="job-source-badge">${escHtml(j.source)}</span>
              <h2 class="job-title">${escHtml(j.title)}</h2>
              <p class="job-meta">
                <span><i class="fas fa-map-marker-alt"></i> ${escHtml(j.location || 'Remote')} · ${escHtml(j.country || '')}</span>
              </p>
            </div>
          </div>
          <div class="tag-list" style="margin:10px 0;">
            ${(j.skills || []).map(s => `<span class="tag">${escHtml(s)}</span>`).join('')}
          </div>
          <footer class="job-footer">
            <span>Catalog ID: ${escHtml(j.job_id)}</span>
            <div class="job-footer-actions">
              <button type="button" class="btn-ghost btn-sm ${j.is_saved ? 'btn-saved' : ''}" onclick="trackToggleSave(${escAttr(JSON.stringify(snap))}, this)">
                <i class="fas fa-bookmark"></i> ${j.is_saved ? 'Saved' : 'Save'}
              </button>
              <a class="btn-primary btn-sm" href="${escAttr(applyHref)}" target="_blank" rel="noopener noreferrer" onclick="trackApplyJob(${escAttr(JSON.stringify(snap))})">
                <i class="fas fa-paper-plane"></i> Apply Now
              </a>
            </div>
          </footer>
        </article>`;
    }).join('');

    meta.textContent = `${liveJobs.length} live openings · ${catData.total.toLocaleString()} indexed jobs found`;
    target.innerHTML = (liveCards || catCards)
      ? (liveCards + catCards)
      : '<div class="empty-state"><h3>No matching jobs</h3><p>Try broadening your keywords or unchecking the seen filter.</p></div>';
  } catch {
    target.innerHTML = '<p class="hint">Search failed. Please retry.</p>';
  } finally {
    setLoading(btn, false, saved);
  }
}

// ── Tracking Actions (Save, View, Apply) ──────────────────────
window.trackToggleSave = async function (jobSnap, btn) {
  if (!platformState.user) {
    showToast('Sign in to save jobs.');
    openAuthView('login');
    return;
  }
  const isSaved = btn.classList.contains('btn-saved');
  try {
    if (isSaved) {
      await apiRequest(`/api/jobs/${encodeURIComponent(jobSnap.job_id)}/save`, { method: 'DELETE' });
      btn.classList.remove('btn-saved');
      btn.innerHTML = '<i class="fas fa-bookmark"></i> Save';
      showToast('Removed from saved jobs.');
    } else {
      await apiRequest(`/api/jobs/${encodeURIComponent(jobSnap.job_id)}/save`, {
        method: 'POST',
        body: JSON.stringify(jobSnap),
      });
      btn.classList.add('btn-saved');
      btn.innerHTML = '<i class="fas fa-bookmark"></i> Saved';
      showToast('Job saved!', 'success');
    }
  } catch {
    // toast shown
  }
};

window.trackMarkViewed = async function (jobSnap, btn) {
  if (!platformState.user) {
    showToast('Sign in to track viewed jobs.');
    openAuthView('login');
    return;
  }
  try {
    await apiRequest(`/api/jobs/${encodeURIComponent(jobSnap.job_id)}/view`, {
      method: 'POST',
      body: JSON.stringify(jobSnap),
    });
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<i class="fas fa-check"></i> Viewed';
    }
    showToast('Marked as viewed — excluded from future recommendations.');
  } catch {
    // toast shown
  }
};

window.trackApplyJob = async function (jobSnap, btn) {
  if (!platformState.user) return;
  try {
    await apiRequest(`/api/jobs/${encodeURIComponent(jobSnap.job_id)}/apply`, {
      method: 'POST',
      body: JSON.stringify({ ...jobSnap, status: 'Applied' }),
    });
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = '<i class="fas fa-check"></i> Applied';
    }
    showToast('Application recorded in My Applications.', 'success');
  } catch {
    // toast shown
  }
};

// ── Applications, Saved, Viewed Views ─────────────────────────
window.loadApplications = async function (status = '', chipEl = null) {
  platformState.appStatusFilter = status;
  if (chipEl) {
    chipEl.closest('.toolbar-left')?.querySelectorAll('.filter-chip').forEach(el => el.classList.toggle('active', el === chipEl));
  }
  const container = document.getElementById('applicationsList');
  if (!container || !platformState.user) return;
  try {
    const q = status ? `?status=${encodeURIComponent(status)}` : '';
    const data = await apiRequest('/api/applications' + q);
    const apps = data.applications || [];
    container.innerHTML = apps.length
      ? apps.map(a => `
          <article class="job-card">
            <div class="job-card-header">
              <div>
                <span class="job-source-badge">${escHtml(a.source || 'Tracked')}</span>
                <h2 class="job-title">${escHtml(a.job_title || a.job_id)}</h2>
                <p class="job-meta">
                  ${a.company ? `<span>${escHtml(a.company)}</span><span>·</span>` : ''}
                  <span>${escHtml(a.location || a.country || '')}</span>
                  <span>·</span>
                  <span>Applied ${new Date(a.applied_at).toLocaleDateString()}</span>
                </p>
              </div>
              <span class="status-badge status-${escAttr(a.status)}">${escHtml(a.status)}</span>
            </div>
            <div class="app-controls">
              <select aria-label="Application status" onchange="updateAppStatus(${a.id}, this.value)">
                ${['Applied', 'Interviewing', 'Offer', 'Rejected', 'Withdrawn']
                  .map(st => `<option value="${st}" ${a.status === st ? 'selected' : ''}>${st}</option>`)
                  .join('')}
              </select>
              <input class="app-notes-input" id="appNote-${a.id}" value="${escAttr(a.notes || '')}" placeholder="Add interview notes…">
              <button type="button" class="btn-ghost btn-sm" onclick="saveAppNotes(${a.id})">Save Note</button>
              ${a.job_url ? `<a class="btn-ghost btn-sm" href="${escAttr(a.job_url)}" target="_blank" rel="noopener noreferrer">Open Job</a>` : ''}
              <button type="button" class="btn-ghost btn-sm" onclick="deleteApp(${a.id})"><i class="fas fa-trash"></i></button>
            </div>
          </article>`).join('')
      : '<div class="empty-state"><h3>No applications found</h3><p>Apply to jobs from Job Matches or Search Jobs to track them here.</p></div>';
  } catch {
    container.innerHTML = '<p class="hint">Could not load applications.</p>';
  }
};

window.updateAppStatus = async function (appId, status) {
  try {
    await apiRequest(`/api/applications/${appId}`, {
      method: 'PUT',
      body: JSON.stringify({ status }),
    });
    showToast(`Status updated to ${status}.`, 'success');
    loadApplications(platformState.appStatusFilter);
  } catch {
    // toast shown
  }
};

window.saveAppNotes = async function (appId) {
  const notes = document.getElementById(`appNote-${appId}`)?.value || '';
  try {
    await apiRequest(`/api/applications/${appId}`, {
      method: 'PUT',
      body: JSON.stringify({ notes }),
    });
    showToast('Notes saved.', 'success');
  } catch {
    // toast shown
  }
};

window.deleteApp = async function (appId) {
  try {
    await apiRequest(`/api/applications/${appId}`, { method: 'DELETE' });
    showToast('Application removed.');
    loadApplications(platformState.appStatusFilter);
  } catch {
    // toast shown
  }
};

async function loadSavedJobs() {
  const container = document.getElementById('savedJobsList');
  if (!container || !platformState.user) return;
  try {
    const data = await apiRequest('/api/saved-jobs');
    const items = data.saved_jobs || [];
    container.innerHTML = items.length
      ? items.map(j => `
          <article class="job-card">
            <div class="job-card-header">
              <div>
                <span class="job-source-badge">${escHtml(j.source || 'Saved')}</span>
                <h2 class="job-title">${escHtml(j.job_title || j.job_id)}</h2>
                <p class="job-meta"><span>${escHtml(j.location || j.country || '')}</span></p>
              </div>
              <div class="job-footer-actions">
                ${j.job_url ? `<a class="btn-primary btn-sm" href="${escAttr(j.job_url)}" target="_blank" rel="noopener noreferrer">Apply Now</a>` : ''}
                <button type="button" class="btn-ghost btn-sm" onclick="removeSavedJob('${escAttr(j.job_id)}')">Remove</button>
              </div>
            </div>
          </article>`).join('')
      : '<div class="empty-state"><h3>No saved jobs yet</h3><p>Bookmark any role from Job Matches or Search Jobs.</p></div>';
  } catch {
    container.innerHTML = '<p class="hint">Could not load saved jobs.</p>';
  }
}

window.removeSavedJob = async function (jobId) {
  try {
    await apiRequest(`/api/jobs/${encodeURIComponent(jobId)}/save`, { method: 'DELETE' });
    showToast('Removed from saved jobs.');
    loadSavedJobs();
  } catch {
    // toast shown
  }
};

async function loadViewedJobs() {
  const container = document.getElementById('viewedJobsList');
  if (!container || !platformState.user) return;
  try {
    const data = await apiRequest('/api/viewed-jobs');
    const items = data.viewed_jobs || [];
    container.innerHTML = items.length
      ? items.map(j => `
          <article class="job-card">
            <div class="job-card-header">
              <div>
                <span class="job-source-badge">${escHtml(j.source || 'Viewed')}</span>
                <h2 class="job-title">${escHtml(j.job_title || j.job_id)}</h2>
                <p class="job-meta">
                  <span>${escHtml(j.location || j.country || '')}</span>
                  <span>·</span>
                  <span>Viewed ${j.view_count}x · Last ${new Date(j.last_viewed_at).toLocaleDateString()}</span>
                </p>
              </div>
              ${j.job_url ? `<a class="btn-ghost btn-sm" href="${escAttr(j.job_url)}" target="_blank" rel="noopener noreferrer">Open Job</a>` : ''}
            </div>
          </article>`).join('')
      : '<div class="empty-state"><h3>No viewed jobs yet</h3><p>Jobs you open or mark viewed will appear here.</p></div>';
  } catch {
    container.innerHTML = '<p class="hint">Could not load viewed jobs.</p>';
  }
}

// ── Profile View ──────────────────────────────────────────────
async function loadProfileView() {
  if (!platformState.user) return;
  try {
    const data = await apiRequest('/api/profile');
    setLoggedInUser(data.user, data.skills || [], data.resumes || []);
    const u = data.user;
    document.getElementById('profName').value = u.full_name || '';
    document.getElementById('profEmail').value = u.email || '';
    document.getElementById('profTitle').value = u.preferred_job_title || '';
    document.getElementById('profLocation').value = u.preferred_location || '';
    document.getElementById('profEducation').value = u.education || '';
    document.getElementById('profExperience').value = u.experience_level || '';
    document.getElementById('profWorkType').value = u.preferred_work_type || '';
    renderProfileSkills();
    renderProfileResumes();
  } catch {
    // ignore
  }
}

function renderProfileSkills() {
  const wrap = document.getElementById('profileSkillsWrapper');
  if (!wrap) return;
  if (!platformState.profileSkills.length) {
    wrap.innerHTML = '<span class="hint" style="font-style:italic;">No skills saved yet. Add skills below or upload a CV.</span>';
    return;
  }
  wrap.replaceChildren();
  platformState.profileSkills.forEach(skill => {
    const tag = document.createElement('span');
    tag.className = 'skill-tag';
    const label = document.createElement('span');
    label.textContent = skill;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'skill-tag-remove';
    btn.textContent = '×';
    btn.addEventListener('click', () => {
      platformState.profileSkills = platformState.profileSkills.filter(s => s.toLowerCase() !== skill.toLowerCase());
      renderProfileSkills();
    });
    tag.append(label, btn);
    wrap.append(tag);
  });
}

window.addProfileSkill = function () {
  const input = document.getElementById('profileSkillInput');
  if (!input) return;
  const parts = input.value.split(/[,;]/).map(s => s.trim()).filter(Boolean);
  parts.forEach(p => {
    if (!platformState.profileSkills.some(s => s.toLowerCase() === p.toLowerCase())) {
      platformState.profileSkills.push(p);
    }
  });
  input.value = '';
  renderProfileSkills();
};

window.saveProfileSkills = async function () {
  addProfileSkill();
  try {
    const data = await apiRequest('/api/profile/skills', {
      method: 'PUT',
      body: JSON.stringify({ skills: platformState.profileSkills, source: 'manual' }),
    });
    platformState.skills = data.skills || [];
    platformState.profileSkills = platformState.skills.map(s => s.skill_name);
    if (typeof state !== 'undefined') {
      state.selectedSkills = [...platformState.profileSkills];
      if (typeof renderSkillTags === 'function') renderSkillTags();
    }
    showToast('Skills saved to your profile.', 'success');
  } catch {
    // toast shown
  }
};

function renderProfileResumes() {
  const el = document.getElementById('profileResumesList');
  if (!el) return;
  el.innerHTML = platformState.resumes.length
    ? platformState.resumes.map(r => `
        <div class="resume-item">
          <div>
            <strong><i class="fas fa-file-pdf"></i> ${escHtml(r.file_name)}</strong>
            <div class="hint">Uploaded ${new Date(r.uploaded_at).toLocaleString()} · Role: ${escHtml(r.extracted_info?.inferred_role || 'N/A')}</div>
          </div>
          <span class="status-badge">${(r.extracted_info?.top_skills || []).length} skills</span>
        </div>`).join('')
    : '<p class="hint">No CVs uploaded yet.</p>';
}

window.handleProfileCvUpload = async function (event) {
  const file = event.target.files[0];
  if (!file) return;
  showToast('Uploading and analyzing CV…');
  const fd = new FormData();
  fd.append('file', file);
  fd.append('apply_skills', 'true');
  try {
    const resp = await fetch('/api/profile/cv', { method: 'POST', body: fd });
    if (!resp.ok) {
      const err = await resp.json().catch(() => ({}));
      showToast(err.detail || 'CV upload failed', 'error');
      return;
    }
    const data = await resp.json();
    setLoggedInUser(data.user, data.skills || [], [data.resume, ...platformState.resumes]);
    loadProfileView();
    showToast(`CV uploaded and ${data.analysis?.top_skills?.length || 0} skills synced!`, 'success');
  } catch {
    showToast('Failed to upload CV.', 'error');
  }
};
