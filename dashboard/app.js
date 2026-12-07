/* Nexus dashboard — frontend.
   Translated from dashboard/design/Nexus.dc.html; data comes from serve.py,
   which reads and writes the real markdown files in the workspace. */

'use strict';

var S = {
  data: null,
  route: 'dashboard',
  kind: 'project',
  slug: null,
  tab: 'brief',
  raw: false,
  journalDay: null,
  filter: 'all',
  appFilter: 'all',
  appOpen: null,
  appRaw: false,
  paletteOpen: false,
  q: '',
  checkpoint: null,
  toast: null,
  toastErr: false,
  busy: false,
  drafts: { journal: '', newTodo: '', brief: {}, docs: {} },
  focusId: null,
  caret: null,
  toastTimer: null
};

var TABS = [
  { id: 'brief', label: 'Brief', file: 'CLAUDE.md' },
  { id: 'plan', label: 'Plan', file: 'PLAN.md' },
  { id: 'todo', label: 'Tasks', file: 'TODO.md' },
  { id: 'trajectory', label: 'Trajectory', file: 'TRAJECTORY.md' }
];

/* ------------------------------------------------------------------ utils */

function esc(v) {
  return String(v === null || v === undefined ? '' : v)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}
function attr(v) { return esc(v); }
function D() { return S.data; }
function projects() { return (D() && D().projects) || []; }
function tracks() { return (D() && D().tracks) || []; }
function everything() { return projects().concat(tracks()); }
function listFor(kind) { return kind === 'learning' ? tracks() : projects(); }
function rootName() {
  var r = (D() && D().root) || '~/nexus';
  var parts = r.split('/');
  return '~/' + parts[parts.length - 1];
}
function slugify(t) {
  return String(t || '').toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}
function activeEntity() {
  var list = listFor(S.kind);
  var hit = null;
  list.forEach(function (p) { if (p.slug === S.slug) hit = p; });
  return hit || list[0] || null;
}
function briefKey(p, field) { return p.kind + '/' + p.slug + '/' + field; }
function docValue(name) {
  if (Object.prototype.hasOwnProperty.call(S.drafts.docs, name)) return S.drafts.docs[name];
  return (D() && D()[name] && D()[name].raw) || '';
}
function briefValue(p, field) {
  var k = briefKey(p, field);
  if (Object.prototype.hasOwnProperty.call(S.drafts.brief, k)) return S.drafts.brief[k];
  return p.brief[field] || '';
}

function toast(msg, isErr) {
  S.toast = msg;
  S.toastErr = !!isErr;
  render();
  clearTimeout(S.toastTimer);
  S.toastTimer = setTimeout(function () { S.toast = null; render(); }, 4200);
}

/* -------------------------------------------------------------------- api */

function api(path, body) {
  var opts = { headers: { 'Content-Type': 'application/json' } };
  if (body !== undefined) { opts.method = 'POST'; opts.body = JSON.stringify(body); }
  return fetch(path, opts).then(function (r) { return r.json().catch(function () { return { ok: false, error: 'bad response' }; }); });
}

function loadState() {
  return api('/api/state').then(function (res) {
    if (!res.ok) { toast(res.error || 'could not read the workspace', true); return; }
    S.data = res.state;
    normalize();
    render();
  }).catch(function (e) {
    S.data = null;
    document.getElementById('app').innerHTML =
      '<div style="padding:40px;font-family:ui-monospace,Menlo,monospace;color:#e9e9ed">' +
      'serve.py is not responding — ' + esc(e.message) + '</div>';
  });
}

function mutate(action, body) {
  if (S.busy) return Promise.resolve({ ok: false });
  S.busy = true;
  return api('/api/' + action, body || {}).then(function (res) {
    S.busy = false;
    if (res.state) { S.data = res.state; normalize(); }
    if (!res.ok) { toast(res.error || 'failed', true); render(); return res; }
    if (res.focus) {
      if (res.focus.route) S.route = res.focus.route;
      if (res.focus.kind) S.kind = res.focus.kind;
      if (res.focus.slug) S.slug = res.focus.slug;
      if (res.focus.tab) { S.tab = res.focus.tab; S.raw = false; }
    }
    toast(res.warning ? res.toast + ' (' + res.warning + ')' : res.toast);
    return res;
  }).catch(function (e) {
    S.busy = false;
    toast('request failed: ' + e.message, true);
    return { ok: false };
  });
}

function normalize() {
  var d = S.data;
  if (!d) return;
  var list = listFor(S.kind);
  var found = false;
  list.forEach(function (p) { if (p.slug === S.slug) found = true; });
  if (!found) S.slug = list.length ? list[0].slug : null;
  var days = d.journal || [];
  var haveDay = false;
  days.forEach(function (x) { if (x.date === S.journalDay) haveDay = true; });
  if (!haveDay) {
    var todayDay = null;
    days.forEach(function (x) { if (x.date === d.today) todayDay = x; });
    S.journalDay = todayDay ? todayDay.date : (days[0] ? days[0].date : d.today);
  }
  if (S.filter !== 'all') {
    var ok = false;
    everything().forEach(function (p) { if (p.slug === S.filter) ok = true; });
    if (!ok) S.filter = 'all';
  }
}

/* ------------------------------------------------------------ derived data */

function openCount(p) { return p.counts.open; }

function allCheckpoints() {
  var out = [];
  everything().forEach(function (x) {
    (x.trajectory.entries || []).forEach(function (e) {
      var first = (e.blocks && e.blocks.length && e.blocks[0].lines.length) ? e.blocks[0].lines[0] : '';
      out.push({
        kind: x.kind, slug: x.slug, date: e.date, time: e.time || '', goal: e.goal,
        summary: first,
        commit: 'checkpoint: ' + x.slug + ' — ' + String(e.goal || '').toLowerCase()
      });
    });
  });
  out.sort(function (a, b) { return (b.date + ' ' + b.time).localeCompare(a.date + ' ' + a.time); });
  return out;
}

function journalDay() {
  var days = (D() && D().journal) || [];
  var hit = null;
  days.forEach(function (x) { if (x.date === S.journalDay) hit = x; });
  return hit || { date: S.journalDay || D().today, long: '', notes: [], raw: '' };
}

function trackProgress(t) {
  var doneTasks = t.counts.done;
  var total = doneTasks + t.counts.open;
  if (t.counts.milestones) {
    return {
      pct: Math.round(t.counts.milestonesDone / t.counts.milestones * 100),
      label: t.counts.milestonesDone + ' / ' + t.counts.milestones + ' milestones'
    };
  }
  if (total) return { pct: Math.round(doneTasks / total * 100), label: doneTasks + ' / ' + total + ' tasks' };
  return { pct: 0, label: t.counts.entries + ' sessions' };
}

/* ---------------------------------------------------------------- rendering */

function render() {
  var app = document.getElementById('app');
  if (!S.data) { app.innerHTML = '<div class="page"><p class="lede">Loading the workspace…</p></div>'; return; }
  app.innerHTML = sidebar() + main() + palette() + checkpointModal() + toastEl();
  restoreFocus();
}

function restoreFocus() {
  if (!S.focusId) return;
  var el = document.getElementById(S.focusId);
  if (!el || document.activeElement === el) return;
  el.focus();
  if (S.caret !== null && el.setSelectionRange) {
    try { el.setSelectionRange(S.caret, S.caret); } catch (e) { /* ignore */ }
  }
}

function navItem(route, icon, label, badge) {
  return '<button class="nav-item' + (S.route === route ? ' active' : '') + '" data-act="go" data-route="' + route + '">' +
    '<i class="' + icon + '"></i><span class="label">' + esc(label) + '</span>' +
    '<span class="badge">' + esc(badge || '') + '</span></button>';
}

function sidebar() {
  var d = D();
  var actives = projects().filter(function (p) { return p.stage === 'active'; }).length;
  var git = d.git || {};
  var gitLine = rootName() + ' · ' + (git.clean ? 'clean' : 'uncommitted changes') + ' · ' + (git.commits || 0) + ' commits';
  var plist = projects().map(function (p) {
    var on = S.route === 'project' && S.kind === 'project' && S.slug === p.slug;
    return '<button class="nav-item proj-item' + (on ? ' active' : '') + '" data-act="open" data-kind="project" data-slug="' + attr(p.slug) + '">' +
      '<span class="dot' + (p.stage === 'active' ? '' : ' paused') + '"></span>' +
      '<span class="slug">' + esc(p.slug) + '</span>' +
      '<span class="badge">' + openCount(p) + '</span></button>';
  }).join('');
  if (!plist) plist = '<div class="side-empty">nothing yet — ⌘K → new</div>';

  return '<aside class="sidebar">' +
    '<div class="brand">' +
      '<div class="brand-mark"><i class="ph ph-circles-three-plus"></i></div>' +
      '<div class="brand-name">Nexus</div>' +
      '<button class="kbd-btn" title="Command palette" data-act="palette-open">⌘K</button>' +
    '</div>' +
    '<nav class="nav">' +
      navItem('dashboard', 'ph ph-squares-four', 'Dashboard', 'NEXUS.md') +
      navItem('timeline', 'ph ph-git-branch', 'Timeline', String(allCheckpoints().length)) +
      navItem('journal', 'ph ph-notebook', 'Journal', String((d.journal || []).length)) +
      navItem('applications', 'ph ph-briefcase', 'Applications',
        (d.applications && d.applications.present) ? String(d.applications.active) + ' active' : '') +
    '</nav>' +
    '<div class="side-head"><div class="cap">Projects</div><div class="count">' + actives + ' active</div></div>' +
    '<div class="proj-list">' + plist + '</div>' +
    '<nav class="nav bottom">' +
      navItem('learning', 'ph ph-graduation-cap', 'Learning', String(tracks().length)) +
      navItem('archive', 'ph ph-archive', 'Archive', String((d.archived || []).length)) +
      navItem('settings', 'ph ph-sliders-horizontal', 'Setup', '') +
    '</nav>' +
    '<div class="git-foot">' +
      '<div class="line"><i class="ph ph-git-commit"></i><span>' + esc(gitLine) + '</span></div>' +
      '<div class="last">' + esc(git.last || 'no commits yet') + '</div>' +
    '</div>' +
  '</aside>';
}

function crumb() {
  var d = D();
  if (S.route === 'project') {
    var p = activeEntity();
    if (!p) return rootName() + ' / projects';
    var file = 'CLAUDE.md';
    TABS.forEach(function (t) { if (t.id === S.tab) file = t.file; });
    return rootName() + ' / ' + (p.kind === 'learning' ? 'learning' : 'projects') + ' / ' + p.slug + ' / ' + file;
  }
  if (S.route === 'dashboard') return rootName() + ' / NEXUS.md';
  if (S.route === 'applications') {
    var A = d.applications || {};
    return rootName() + ' / ' + (A.file || 'APPLICATIONS.md');
  }
  if (S.route === 'journal') return rootName() + ' / journal / ' + (S.journalDay || d.today) + '.md';
  if (S.route === 'settings') return rootName() + ' / USER.md · RULES.md · ~/.claude';
  return rootName() + ' / ' + S.route;
}

function main() {
  var body =
    S.route === 'dashboard' ? viewDashboard() :
    S.route === 'project' ? viewProject() :
    S.route === 'timeline' ? viewTimeline() :
    S.route === 'applications' ? viewApplications() :
    S.route === 'journal' ? viewJournal() :
    S.route === 'learning' ? viewLearning() :
    S.route === 'archive' ? viewArchive() :
    S.route === 'settings' ? viewSettings() : viewDashboard();

  var canCheckpoint = !!activeEntity();
  return '<main class="main">' +
    '<header class="topbar">' +
      '<div class="crumb">' + esc(crumb()) + '</div>' +
      '<button class="btn accent" data-act="checkpoint-open"' + (canCheckpoint ? '' : ' disabled') + '>' +
        '<i class="ph ph-bookmark-simple"></i>Checkpoint</button>' +
      '<button class="btn" data-act="palette-open"><i class="ph ph-terminal-window"></i>/nexus</button>' +
    '</header>' +
    '<div class="view">' + body + '</div>' +
  '</main>';
}

/* ------------------------------------------------------------- dashboard */

function viewDashboard() {
  var d = D();
  var rows = projects().map(function (p) {
    return '<tr class="row click" data-act="open" data-kind="project" data-slug="' + attr(p.slug) + '">' +
      '<td class="slug"><div class="wrap"><span class="dot' + (p.stage === 'active' ? '' : ' paused') + '"></span>' + esc(p.slug) + '</div></td>' +
      '<td class="status">' + esc(p.status) + '</td>' +
      '<td class="mono">' + openCount(p) + ' open</td>' +
      '<td class="mono">' + esc(p.last) + '</td></tr>';
  }).join('');

  var table = '<table class="tbl"><thead><tr>' +
    '<th>Project</th><th>Status</th><th style="width:78px">Open</th><th style="width:116px">Last touched</th>' +
    '</tr></thead><tbody>' + rows + '</tbody></table>';
  if (!rows) {
    table = '<table class="tbl"><thead><tr><th>Project</th><th>Status</th><th style="width:78px">Open</th>' +
      '<th style="width:116px">Last touched</th></tr></thead></table>' +
      '<div class="empty">No projects yet — press <code>⌘K</code> and run <code>new &lt;name&gt;</code> to scaffold one from <code>templates/</code>.</div>';
  }

  var recent = allCheckpoints().slice(0, 4).map(function (c) {
    return '<div class="recent-row" data-act="open" data-kind="' + attr(c.kind) + '" data-slug="' + attr(c.slug) + '" data-tab="trajectory">' +
      '<div class="date">' + esc(c.date) + '</div>' +
      '<div><div class="goal">' + esc(c.goal) + '</div><div class="slug">' + esc(c.slug) + '</div></div></div>';
  }).join('');
  if (!recent) recent = '<div class="empty" style="padding:2px 0">No checkpoints yet. Finish a session with <code>/nexus:checkpoint</code>.</div>';

  var days = d.journal || [];
  var todayDay = null;
  days.forEach(function (x) { if (x.date === d.today) todayDay = x; });
  var preview = todayDay && todayDay.notes.length
    ? todayDay.notes[todayDay.notes.length - 1].text
    : 'No entry yet today.';

  var stats = '<div class="stats">' +
    stat(d.context.routerPath, String(d.context.routerLines), 'lines · startup hook', d.context.routerLines > 0) +
    stat('NEXUS.md', String(d.nexus.lines), 'lines · index · cap ' + d.caps.nexus, true) +
    stat('project files', 'on demand', 'read when engaged', false) +
    '</div>';

  var tools = [];
  everything().forEach(function (p) {
    (p.links || []).forEach(function (l) { tools.push({ slug: p.slug, label: l.label, url: l.url }); });
  });
  var toolRows = tools.map(function (t) {
    return '<a class="tool" href="' + attr(t.url) + '" target="_blank" rel="noopener">' +
      '<i class="ph ph-arrow-square-out"></i>' +
      '<span class="l">' + esc(t.label) + '</span>' +
      '<span class="u">' + esc(t.url.replace(/^https?:\/\//, '')) + '</span>' +
      '<span class="pill">' + esc(t.slug) + '</span></a>';
  }).join('');
  if (!toolRows) {
    toolRows = '<div class="empty" style="padding:2px 0">No links yet — put a URL in a project\'s ' +
      '<code>Key paths / links</code> section (CLAUDE.md) and it shows up here.</div>';
  }

  return '<div class="page">' +
    '<div class="eyebrow">Dashboard · NEXUS.md</div>' +
    '<h1 class="title">Workspace</h1>' +
    '<p class="lede">The always-loaded index. Every session opens with this table in context; a project\'s own files are read only when that project is engaged.</p>' +
    stats +
    '<div class="rule"></div>' +
    table +
    '<div class="grid-dash">' +
      '<div class="card"><div class="card-head">Recent checkpoints</div><div class="recent">' + recent + '</div></div>' +
      '<div class="card col-flex"><div class="card-head">Today\'s journal</div>' +
        '<div class="card-sub">journal/' + esc(d.today) + '.md</div>' +
        '<p class="today-text">' + esc(preview) + '</p>' +
        '<button class="link-btn" data-act="go" data-route="journal">Open journal <i class="ph ph-arrow-right"></i></button>' +
      '</div>' +
      '<div class="card"><div class="card-head">Tools &amp; links</div><div class="tools">' + toolRows + '</div></div>' +
    '</div>' +
  '</div>';
}

function stat(label, value, unit, accent) {
  return '<div class="stat' + (accent ? '' : ' mute') + '">' +
    '<div class="k">' + esc(label) + '</div>' +
    '<div class="v"><b>' + esc(value) + '</b><span>' + esc(unit) + '</span></div></div>';
}

/* --------------------------------------------------------------- project */

function viewProject() {
  var p = activeEntity();
  if (!p) {
    return '<div class="page">' +
      '<div class="eyebrow">projects /</div><h1 class="title">Nothing open</h1>' +
      '<p class="lede">There are no ' + (S.kind === 'learning' ? 'learning tracks' : 'projects') + ' in the workspace yet.</p>' +
      '<div class="empty card">Press <code>⌘K</code> and run <code>new &lt;name&gt;</code> — it copies <code>templates/</code> into ' +
      '<code>projects/&lt;slug&gt;/</code>, adds the NEXUS.md row and commits.</div></div>';
  }

  var tabsHtml = TABS.map(function (t) {
    return '<button class="tab' + (S.tab === t.id ? ' active' : '') + '" data-act="tab" data-tab="' + t.id + '">' +
      '<span class="t">' + t.label + '</span><span class="f">' + t.file + '</span></button>';
  }).join('');

  var body;
  if (S.raw) {
    var raw = p.raw[S.tab] || '';
    body = '<pre class="raw">' + esc(raw || '(file missing or empty)') + '</pre>';
  } else if (S.tab === 'brief') body = tabBrief(p);
  else if (S.tab === 'plan') body = tabPlan(p);
  else if (S.tab === 'todo') body = tabTodo(p);
  else body = tabTrajectory(p);

  return '<div class="page">' +
    '<div class="eyebrow">' + (p.kind === 'learning' ? 'learning' : 'projects') + ' / ' + esc(p.slug) + '</div>' +
    '<div class="proj-head"><div class="grow">' +
      '<h1 class="title">' + esc(p.title) + '</h1>' +
      '<p class="proj-status">' + esc(p.status) + '</p>' +
      '<div class="meta-row">' +
        '<span class="tag' + (p.stage === 'active' ? '' : ' paused') + '">' + esc(p.stage) + '</span>' +
        '<span class="chip"><i class="ph ph-folder-open"></i>' + esc(p.codePath) + '</span>' +
        (p.links || []).map(function (l) {
          return '<a class="chip link" href="' + attr(l.url) + '" target="_blank" rel="noopener" title="' + attr(l.url) + '">' +
            '<i class="ph ph-arrow-square-out"></i>' + esc(l.label) + '</a>';
        }).join('') +
        '<span class="stamp"><i class="ph ph-clock-counter-clockwise"></i>' + esc(p.last || 'no date') + '</span>' +
      '</div></div>' +
      '<div class="proj-side">' +
        (p.kind === 'learning' ? '' :
          '<button class="btn" data-act="archive"><i class="ph ph-archive"></i>Archive</button>') +
        sessCard(p) +
      '</div>' +
    '</div>' +
    '<div class="tabbar"><div class="tabs">' + tabsHtml + '</div>' +
      '<div class="seg">' +
        '<button class="' + (S.raw ? '' : 'on') + '" data-act="structured">Structured</button>' +
        '<button class="' + (S.raw ? 'on' : '') + '" data-act="raw">Markdown</button>' +
      '</div></div>' +
    '<div class="rule tight"></div>' +
    body +
  '</div>';
}

function sessCard(p) {
  var s = p.sessions;
  if (!s || !s.count) {
    return '<div class="sess dim"><div class="sess-label">Claude session</div>' +
      '<div class="sess-sub">none recorded yet</div></div>';
  }
  var more = s.count > 1 ? '<span class="sess-more">+' + (s.count - 1) + ' more</span>' : '';
  return '<div class="sess">' +
    '<div class="sess-label">Claude session</div>' +
    '<button class="sess-id" data-act="copy-session" data-sid="' + esc(s.lastId) + '" ' +
      'title="' + esc((s.ids || []).join('\n')) + '&#10;&#10;Click to copy the full id">' +
      '<i class="ph ph-identification-badge"></i>' + esc(s.lastId.slice(0, 8)) + more + '</button>' +
    '<div class="sess-sub">last active ' + esc(s.lastSeen || '—') + '</div></div>';
}

function field(p, key, label, rows, span, hint) {
  return '<div class="field' + (span === 2 ? ' span2' : '') + '">' +
    '<label for="f-' + key + '">' + esc(label) + '</label>' +
    '<textarea id="f-' + key + '" class="ta" rows="' + rows + '" data-model="brief" data-field="' + key + '" ' +
      'data-save="brief">' + esc(briefValue(p, key)) + '</textarea>' +
    '<div class="hint">' + esc(hint) + '</div></div>';
}

function tabBrief(p) {
  return '<div class="fields">' +
    field(p, 'what', 'What & why', 4, 2, 'The paragraph a cold-start reader gets first') +
    field(p, 'stack', 'Stack', 2, 1, 'Tools actually in use') +
    field(p, 'code', 'Code path', 2, 1, 'Absolute path — code lives outside Nexus') +
    field(p, 'paths', 'Key paths / links', 2, 2, 'One per line — becomes a bullet list') +
    field(p, 'constraints', 'Constraints & conventions', 3, 2, 'Standing limits and working agreements') +
    '<div class="field span2"><div class="save-note">Edits save to CLAUDE.md when a box loses focus (or ⌘S) and commit as ' +
    '<code>edit: ' + esc(p.slug) + ' — CLAUDE.md brief updated</code>.</div></div>' +
  '</div>';
}

function tabPlan(p) {
  var items = p.plan.items || [];
  if (!items.length) {
    return '<div class="plan"><div class="empty card">No milestones in PLAN.md yet' +
      (p.hasPlan ? '' : ' — this track has no PLAN.md') +
      '. Add them as <code>- [ ] M1 — …</code> lines under <code>## Milestones</code>; ' +
      'the Markdown tab shows the file as it stands.</div></div>';
  }
  var done = p.counts.milestonesDone;
  var pct = Math.round(done / items.length * 100);
  var rows = items.map(function (m) {
    return '<div class="milestone' + (m.done ? ' done' : '') + '" data-act="plan-toggle" data-line="' + m.line +
      '" data-title="' + attr(m.title) + '">' +
      '<i class="ph ' + (m.done ? 'ph-check-circle' : 'ph-circle-dashed') + '"></i>' +
      '<div><div class="t">' + esc(m.title || '(untitled milestone)') + '</div>' +
      (m.note ? '<div class="n">' + esc(m.note) + '</div>' : '') + '</div>' +
      '<div class="p">' + esc(m.phase) + '</div></div>';
  }).join('');
  return '<div class="plan">' +
    '<div class="bar-row"><div class="bar"><i style="width:' + pct + '%"></i></div>' +
    '<div class="bar-label">' + done + ' / ' + items.length + ' milestones</div></div>' +
    '<div class="milestones">' + rows + '</div></div>';
}

function todoCard(p, key, label, isNow) {
  var items = p.todo[key] || [];
  var rows = items.map(function (t) {
    return '<div class="todo-item" data-act="todo-toggle" data-line="' + t.line + '" data-text="' + attr(t.text) + '">' +
      '<span class="box"></span><span class="txt">' + esc(t.text) + '</span></div>';
  }).join('');
  if (!rows) rows = '<div class="todo-empty">' + (isNow ? 'nothing queued' : 'empty') + '</div>';
  var input = isNow ? '<input id="todo-input" class="todo-input" placeholder="Add a task, then Enter" ' +
    'data-model="newTodo" data-key="add-todo" value="' + attr(S.drafts.newTodo) + '">' : '';
  return '<div class="card pad-sm">' +
    '<div class="todo-head"><div class="k">' + label + '</div><div class="c">' + items.length + '</div></div>' +
    '<div class="todo-items">' + rows + '</div>' + input + '</div>';
}

function tabTodo(p) {
  var doneItems = (p.todo.done || []).map(function (t) {
    return '<div class="todo-item" data-act="todo-toggle" data-line="' + t.line + '" data-text="' + attr(t.text) + '">' +
      '<span class="box on"><i class="ph ph-check"></i></span>' +
      '<span class="txt done">' + esc(t.text) + '</span></div>';
  }).join('');
  if (!doneItems) doneItems = '<div class="todo-empty">nothing finished yet</div>';
  return '<div class="todo-grid">' +
    todoCard(p, 'now', 'Now', true) +
    todoCard(p, 'next', 'Next', false) +
    todoCard(p, 'later', 'Later', false) +
    '<div class="card dark">' +
      '<div class="todo-head"><div class="k mute">Done</div><div class="c">' + (p.todo.done || []).length + '</div></div>' +
      '<div class="todo-items">' + doneItems + '</div></div>' +
  '</div>';
}

function blockClass(label) {
  var l = String(label || '').toLowerCase();
  if (l.indexOf('open') === 0 || l.indexOf('question') >= 0) return 'block q';
  if (l.indexOf('next') === 0) return 'block n';
  return 'block';
}

function tabTrajectory(p) {
  var current = (p.trajectory.current || []).map(function (l) {
    return '<div class="l">' + esc(l) + '</div>';
  }).join('') || '<div class="l">Nothing recorded yet — the next checkpoint writes this section.</div>';

  var cap = p.trajectory.lines;
  var capMax = D().caps.trajectory;
  var over = cap > capMax;

  var entries = (p.trajectory.entries || []).map(function (e) {
    var blocks = (e.blocks || []).map(function (b) {
      if (!b.lines.length) return '';
      return '<div class="' + blockClass(b.label) + '"><div class="k">' + esc(b.label) + '</div><div class="lines">' +
        b.lines.map(function (ln) { return '<div class="l"><span class="m">·</span><span>' + esc(ln) + '</span></div>'; }).join('') +
        '</div></div>';
    }).join('');
    return '<div class="entry"><div><div class="date">' + esc(e.date) + '</div>' +
      '<div class="time">' + esc(e.time || '') + '</div></div>' +
      '<div><div class="goal">' + esc(e.goal || '(no session goal)') + '</div>' + blocks + '</div></div>';
  }).join('');
  if (!entries) {
    entries = '<div class="empty">No session entries yet. The Checkpoint button writes one in the skill\'s format.</div>';
  }

  return '<div class="traj">' +
    '<div class="current"><div class="k">Current state · rewritten each checkpoint</div>' +
    '<div class="col-flex" style="gap:3px">' + current + '</div></div>' +
    '<div class="sec-head"><div class="k">Session entries</div><div class="fill"></div>' +
    '<div class="cap' + (over ? ' over' : '') + '">TRAJECTORY.md · ' + cap + ' / ' + capMax + ' lines' +
    (over ? ' · compact older entries' : '') + '</div></div>' +
    '<div class="col-flex">' + entries + '</div></div>';
}

/* -------------------------------------------------------------- timeline */

function viewTimeline() {
  var all = allCheckpoints();
  var filters = [{ id: 'all', label: 'all' }].concat(everything().map(function (p) {
    return { id: p.slug, label: p.slug };
  })).map(function (f) {
    return '<button class="' + (S.filter === f.id ? 'on' : '') + '" data-act="filter" data-filter="' + attr(f.id) + '">' +
      esc(f.label) + '</button>';
  }).join('');

  var rows = all.filter(function (c) { return S.filter === 'all' || c.slug === S.filter; }).map(function (c) {
    return '<div class="tl-row" data-act="open" data-kind="' + attr(c.kind) + '" data-slug="' + attr(c.slug) + '" data-tab="trajectory">' +
      '<div><div class="date">' + esc(c.date) + '</div><div class="time">' + esc(c.time) + '</div></div>' +
      '<div><div class="goal">' + esc(c.goal) + '</div>' +
      (c.summary ? '<div class="sum">' + esc(c.summary) + '</div>' : '') +
      '<div class="commit">' + esc(c.commit) + '</div></div>' +
      '<span class="pill">' + esc(c.slug) + '</span></div>';
  }).join('');
  if (!rows) {
    rows = '<div class="empty">No checkpoints recorded yet. Every checkpoint appends a TRAJECTORY.md entry and a git commit.</div>';
  }

  return '<div class="page narrow">' +
    '<div class="eyebrow">Timeline · all TRAJECTORY.md</div>' +
    '<h1 class="title">Checkpoint history</h1>' +
    '<p class="lede">Every checkpoint across the workspace, newest first. Each one is also a git commit.</p>' +
    '<div class="filters">' + filters + '</div>' +
    '<div class="col-flex">' + rows + '</div></div>';
}

/* ---------------------------------------------------------- applications */

function appKey(a) { return a.company + '::' + a.role; }

function appDetail(a, A) {
  function row(label, val, mono) {
    if (!val) return '';
    return '<div class="ad-row"><div class="k">' + esc(label) + '</div>' +
      '<div class="v' + (mono ? ' mono' : '') + '">' + esc(val) + '</div></div>';
  }
  var tl = (a.timeline || []).map(function (t) { return '<div class="ad-tl">' + esc(t) + '</div>'; }).join('');
  var html = '<div class="app-detail">' +
    row('Resume', a.resume, true) +
    row('Location', a.location) +
    row('Comp', a.comp) +
    row('JD coverage', a.jd) +
    row('Contacts', a.contacts) +
    row('Notes', a.notes) +
    (tl ? '<div class="ad-row"><div class="k">Timeline</div><div class="v">' + tl + '</div></div>' : '') +
    (a.link ? '<div class="ad-row"><div class="k">Posting</div><div class="v">' +
      '<a class="ad-link" href="' + attr(a.link) + '" target="_blank" rel="noopener">' + esc(a.link) +
      ' <i class="ph ph-arrow-square-out"></i></a></div></div>' : '');
  if (!a.detail) {
    html += '<div class="ad-row"><div class="k">Detail</div><div class="v" style="color:var(--fg-5)">' +
      'Status-board row only — no detail block in ' + esc(A.file) + ' yet.</div></div>';
  }
  return html + '</div>';
}

function viewApplications() {
  var A = D().applications || {};
  if (!A.present) {
    return '<div class="page narrow">' +
      '<div class="eyebrow">applications</div>' +
      '<h1 class="title">Application tracker</h1>' +
      '<p class="lede">No tracker found. Create <code>projects/&lt;slug&gt;/APPLICATIONS.md</code> ' +
      '(the resume project owns it) with a <code>## Status board</code> table and it renders here.</p></div>';
  }
  var apps = A.apps || [];
  var counts = A.counts || {};

  var filters = [{ id: 'all', label: 'all · ' + apps.length }]
    .concat((A.statuses || []).filter(function (s) { return counts[s]; })
      .map(function (s) { return { id: s, label: s + ' · ' + counts[s] }; }))
    .map(function (f) {
      return '<button class="' + (S.appFilter === f.id ? 'on' : '') + '" data-act="app-filter" ' +
        'data-filter="' + attr(f.id) + '">' + esc(f.label) + '</button>';
    }).join('');

  var shown = apps.filter(function (a) { return S.appFilter === 'all' || a.status === S.appFilter; });
  var rows = shown.map(function (a) {
    var k = appKey(a);
    var open = S.appOpen === k;
    var sel = '<span data-act="stop"><select class="sel" data-app-status ' +
      'data-company="' + attr(a.company) + '" data-role="' + attr(a.role) + '">' +
      (A.statuses || []).map(function (s) {
        return '<option value="' + attr(s) + '"' + (s === a.status ? ' selected' : '') + '>' + esc(s) + '</option>';
      }).join('') + '</select></span>';
    var linkBtn = a.link
      ? '<button class="btn ghost" data-act="link" data-url="' + attr(a.link) + '" title="' + attr(a.link) + '">' +
        '<i class="ph ph-arrow-square-out"></i></button>'
      : '';
    var tr = '<tr class="row click" data-act="app-open" data-app="' + attr(k) + '">' +
      '<td class="slug"><div class="wrap"><i class="ph ' + (open ? 'ph-caret-down' : 'ph-caret-right') +
        '" style="font-size:11px;color:var(--fg-6)"></i>' + esc(a.company) + '</div></td>' +
      '<td class="status">' + esc(a.role) + '</td>' +
      '<td class="mono">' + esc(a.applied || '—') + '</td>' +
      '<td style="padding-top:6px">' + sel + '</td>' +
      '<td class="status" style="font-size:12.5px">' + esc(a.next || '') + '</td>' +
      '<td class="right">' + linkBtn + '</td></tr>';
    if (open) tr += '<tr class="app-detail-row"><td colspan="6">' + appDetail(a, A) + '</td></tr>';
    return tr;
  }).join('');

  var table = '<table class="tbl"><thead><tr>' +
    '<th>Company</th><th>Role</th><th style="width:104px">Applied</th>' +
    '<th style="width:132px">Status</th><th>Next action</th><th style="width:44px"></th>' +
    '</tr></thead><tbody>' + rows + '</tbody></table>';
  if (!rows) {
    table += '<div class="empty">Nothing matches this filter.</div>';
  }

  var body = S.appRaw
    ? '<pre class="raw">' + esc(A.raw || '(empty)') + '</pre>'
    : '<div class="filters" style="margin:17px 0 8px">' + filters + '</div>' + table;

  return '<div class="page">' +
    '<div class="proj-head" style="margin:0"><div class="grow">' +
      '<div class="eyebrow">' + esc(A.file) + '</div>' +
      '<h1 class="title">Applications</h1>' +
      '<p class="lede">' + A.active + ' active of ' + apps.length + ' tracked. ' +
      'Status changes write back to the markdown and commit; rows expand for the full detail block.</p>' +
    '</div>' +
      '<div class="proj-side">' +
        '<div class="seg">' +
          '<button class="' + (S.appRaw ? '' : 'on') + '" data-act="app-structured">Structured</button>' +
          '<button class="' + (S.appRaw ? 'on' : '') + '" data-act="app-raw">Markdown</button>' +
        '</div>' +
      '</div>' +
    '</div>' +
    body +
  '</div>';
}

/* --------------------------------------------------------------- journal */

function viewJournal() {
  var d = D();
  var days = d.journal || [];
  var dayList = days.map(function (x) {
    var excerpt = x.notes.length ? x.notes[0].text.slice(0, 42) : 'empty';
    return '<button class="day' + (S.journalDay === x.date ? ' active' : '') + '" data-act="journal-day" data-date="' + attr(x.date) + '">' +
      '<div class="d">' + esc(x.date) + '</div><div class="x">' + esc(excerpt) + '</div></button>';
  }).join('');
  if (!dayList) dayList = '<div class="side-empty" style="padding:0 6px">no entries yet</div>';

  var day = journalDay();
  var notes = day.notes.map(function (n) {
    return '<div class="note"><div class="t">' + esc(n.time) + '</div><div class="b">' + esc(n.text) + '</div></div>';
  }).join('');
  if (!notes) {
    notes = '<div class="empty">Nothing written for ' + esc(day.date) + ' yet — the box below creates ' +
      '<code>journal/' + esc(day.date) + '.md</code> and commits it.</div>';
  }

  return '<div class="journal">' +
    '<div class="days"><div class="k">Entries</div><div class="day-list">' + dayList + '</div></div>' +
    '<div class="journal-main">' +
      '<div class="eyebrow">journal / ' + esc(day.date) + '.md</div>' +
      '<h1 class="title sm">' + esc(day.long || day.date) + '</h1>' +
      '<div class="notes">' + notes + '</div>' +
      '<div class="appender">' +
        '<textarea id="journal-draft" class="ta" rows="3" placeholder="Append to ' +
          (day.date === d.today ? 'today\'s' : day.date) + ' entry…" data-model="journal">' + esc(S.drafts.journal) + '</textarea>' +
        '<div class="row"><button class="btn accent" data-act="journal-append"><i class="ph ph-plus"></i>Append</button>' +
        '<div class="hint">/nexus:journal &lt;text&gt; · timestamps at ' + esc(d.now) + '</div></div>' +
      '</div>' +
    '</div></div>';
}

/* -------------------------------------------------------------- learning */

function viewLearning() {
  var cards = tracks().map(function (t) {
    var pr = trackProgress(t);
    var body = t.brief.what || t.status || 'No brief written yet.';
    return '<button class="track" data-act="open" data-kind="learning" data-slug="' + attr(t.slug) + '">' +
      '<div class="topic">learning/' + esc(t.slug) + '</div>' +
      '<div class="name">' + esc(t.title) + '</div>' +
      '<p class="body">' + esc(body.length > 220 ? body.slice(0, 220) + '…' : body) + '</p>' +
      '<div class="bar-row"><div class="bar"><i style="width:' + pr.pct + '%"></i></div>' +
      '<div class="pct">' + esc(pr.label) + '</div></div>' +
      '<div class="files"><i class="ph ph-file-text"></i>' + esc(t.files.join(' · ') || 'no files') + '</div>' +
      '</button>';
  }).join('');
  if (!cards) {
    cards = '<div class="empty card">No learning tracks yet — press <code>⌘K</code> and run <code>learn &lt;topic&gt;</code>. ' +
      'A track gets the same file set as a project, minus PLAN.md.</div>';
  }
  return '<div class="page">' +
    '<div class="eyebrow">learning /</div>' +
    '<h1 class="title">Learning tracks</h1>' +
    '<p class="lede gap">Same file set as a project. On these, you type the commands and Claude guides — RULES.md enforces it.</p>' +
    '<div class="tracks">' + cards + '</div></div>';
}

/* --------------------------------------------------------------- archive */

function viewArchive() {
  var rows = (D().archived || []).map(function (a) {
    return '<tr class="row"><td class="slug">' + esc(a.slug) + '</td>' +
      '<td class="status">' + esc(a.status) + '</td>' +
      '<td class="mono">' + esc(a.date) + '</td>' +
      '<td class="right">' + (a.present
        ? '<button class="btn ghost" data-act="restore" data-slug="' + attr(a.slug) + '">Restore</button>'
        : '<span class="mono" style="font-size:11px;color:rgba(233,233,237,0.35)">row only</span>') +
      '</td></tr>';
  }).join('');
  var table = '<table class="tbl"><thead><tr><th>Project</th><th>Closed out</th>' +
    '<th style="width:116px">Archived</th><th style="width:96px"></th></tr></thead><tbody>' + rows + '</tbody></table>';
  if (!rows) table += '<div class="empty">Nothing archived. Archiving moves <code>projects/&lt;slug&gt;/</code> into ' +
    '<code>archive/</code> and moves its NEXUS.md row to “Recently archived”.</div>';
  return '<div class="page narrow">' +
    '<div class="eyebrow">archive /</div>' +
    '<h1 class="title">Archive</h1>' +
    '<p class="lede gap">Finished or stale projects. Files stay intact; they just drop out of the active table so NEXUS.md stays short.</p>' +
    table + '</div>';
}

/* -------------------------------------------------------------- settings */

function viewSettings() {
  var d = D();
  var userLines = docValue('user').split('\n').length;
  var rulesLines = docValue('rules').split('\n').length;

  var wiring = (d.wiring || []).map(function (w) {
    var cls = w.ok ? '' : (w.partial ? ' partial' : ' off');
    var icon = w.ok ? 'ph ph-check-circle' : (w.partial ? 'ph ph-warning-circle' : 'ph ph-circle-dashed');
    return '<div class="wire' + cls + '"><i class="' + icon + '"></i>' +
      '<div><div class="p">' + esc(w.path) + '</div><div class="n">' + esc(w.note) + '</div></div>' +
      '<span class="s">' + esc(w.state) + '</span></div>';
  }).join('');

  var git = d.git || {};
  var log = (git.log || []).slice(0, 6).map(function (c) {
    return '<div class="c"><b>' + esc(c.hash) + '</b> ' + esc(c.subject) + '</div>';
  }).join('');

  return '<div class="page">' +
    '<div class="eyebrow">' + rootName() + ' · ~/.claude</div>' +
    '<h1 class="title" style="margin-bottom:22px">Workspace setup</h1>' +
    '<div class="grid-2">' +
      '<div><div class="doc-head"><div class="t">USER.md</div>' +
        '<div class="c' + (userLines > d.caps.user ? ' over' : '') + '">' + userLines + ' / ' + d.caps.user + ' lines</div></div>' +
        '<textarea id="doc-user" class="ta mono" rows="14" data-model="doc" data-doc="user" data-save="doc">' +
        esc(docValue('user')) + '</textarea></div>' +
      '<div><div class="doc-head"><div class="t">RULES.md</div><div class="c">' + rulesLines + ' lines</div></div>' +
        '<textarea id="doc-rules" class="ta mono" rows="14" data-model="doc" data-doc="rules" data-save="doc">' +
        esc(docValue('rules')) + '</textarea></div>' +
    '</div>' +
    '<div class="save-note">Both files save on blur (or ⌘S) and commit as <code>edit: … — updated from the dashboard</code>.</div>' +
    '<div class="rule wide"></div>' +
    '<div class="grid-2">' +
      '<div><div class="card-head mute">Claude Code wiring</div><div class="wiring">' + wiring + '</div></div>' +
      '<div><div class="card-head mute">Git backup</div>' +
        '<div class="card git-card">' +
          '<div class="l1">' + esc(rootName() + ' · ' + (git.clean ? 'clean' : 'uncommitted changes') + ' · ' + (git.commits || 0) + ' commits') + '</div>' +
          '<div class="l2">' + esc(git.last || 'no commits yet') + '</div>' +
          '<div class="rule tight" style="margin:14px 0"></div>' +
          '<div class="note">' + (git.remote
            ? 'Remote <code>' + esc(git.remote) + '</code> configured. Checkpoints commit locally; push to sync.'
            : 'No remote configured. Checkpoints commit locally; add a private remote to sync across machines.') + '</div>' +
          '<button class="btn accent" style="margin-top:11px" data-act="add-remote">' +
            '<i class="ph ph-cloud-arrow-up"></i>Add private remote</button>' +
          '<div class="git-log">' + log + '</div>' +
        '</div></div>' +
    '</div></div>';
}

/* --------------------------------------------------------------- palette */

function paletteCommands() {
  var p = activeEntity();
  var d = D();
  var q = S.q.trim();
  var newMatch = /^new\s+(.+)$/i.exec(q);
  var learnMatch = /^learn\s+(.+)$/i.exec(q);
  var cmds = [];

  if (newMatch) {
    cmds.push({
      label: '/nexus:new ' + newMatch[1],
      hint: 'Scaffold projects/' + slugify(newMatch[1]) + '/ from templates/, add a NEXUS.md row, commit',
      icon: 'ph ph-folder-plus', run: function () { closePalette(); mutate('new', { name: newMatch[1] }); }
    });
  }
  if (learnMatch) {
    cmds.push({
      label: '/nexus:learn ' + learnMatch[1],
      hint: 'Scaffold learning/' + slugify(learnMatch[1]) + '/ with the project file set',
      icon: 'ph ph-graduation-cap', run: function () { closePalette(); mutate('learn', { topic: learnMatch[1] }); }
    });
  }

  cmds = cmds.concat([
    { label: '/nexus:checkpoint', hint: 'Append a trajectory entry, rewrite Current state, update NEXUS.md, commit',
      icon: 'ph ph-bookmark-simple', run: function () { closePalette(); openCheckpoint(); } },
    { label: '/nexus:status', hint: 'Render the NEXUS.md dashboard',
      icon: 'ph ph-squares-four', run: function () { go('dashboard'); } }
  ]);
  if (p) {
    cmds.push({ label: '/nexus:status ' + p.slug, hint: 'Current state + open tasks for the active project',
      icon: 'ph ph-file-text', run: function () { openEntity(p.kind, p.slug, 'trajectory'); } });
  }
  cmds.push({ label: '/nexus:journal', hint: 'Append to journal/' + d.today + '.md',
    icon: 'ph ph-notebook', run: function () { go('journal'); } });
  cmds.push({ label: '/nexus:new <name>', hint: 'Type a name after "new" to scaffold a project',
    icon: 'ph ph-folder-plus', run: function () { S.q = 'new '; render(); focusPalette(); } });
  cmds.push({ label: '/nexus:learn <topic>', hint: 'Scaffold a learning track',
    icon: 'ph ph-graduation-cap', run: function () { S.q = 'learn '; render(); focusPalette(); } });
  if (p && p.kind === 'project') {
    cmds.push({ label: '/nexus:archive ' + p.slug, hint: 'Move to archive/, drop from the active table',
      icon: 'ph ph-archive', run: function () { closePalette(); archiveActive(p); } });
  }
  everything().forEach(function (x) {
    cmds.push({ label: 'open ' + x.slug, hint: x.status, icon: 'ph ph-arrow-elbow-down-right',
      run: function () { openEntity(x.kind, x.slug); } });
  });
  cmds.push({ label: 'open timeline', hint: 'Every checkpoint across the workspace',
    icon: 'ph ph-git-branch', run: function () { go('timeline'); } });
  cmds.push({ label: 'open applications', hint: 'Job application tracker — APPLICATIONS.md',
    icon: 'ph ph-briefcase', run: function () { go('applications'); } });
  cmds.push({ label: 'open archive', hint: 'Archived projects, restore from here',
    icon: 'ph ph-archive', run: function () { go('archive'); } });
  cmds.push({ label: 'open setup', hint: 'USER.md, RULES.md and the Claude Code wiring',
    icon: 'ph ph-sliders-horizontal', run: function () { go('settings'); } });

  var ql = q.toLowerCase();
  if (newMatch || learnMatch) {
    var head = cmds.slice(0, 1);
    var word = ql.split(' ')[0];
    return head.concat(cmds.slice(1).filter(function (c) { return c.label.toLowerCase().indexOf(word) >= 0; }));
  }
  return cmds.filter(function (c) {
    return !ql || c.label.toLowerCase().indexOf(ql) >= 0 || String(c.hint).toLowerCase().indexOf(ql) >= 0;
  });
}

var PALETTE = [];

function palette() {
  if (!S.paletteOpen) { PALETTE = []; return ''; }
  PALETTE = paletteCommands();
  var items = PALETTE.map(function (c, i) {
    return '<button class="cmd' + (i === 0 ? ' first' : '') + '" data-act="palette-run" data-i="' + i + '">' +
      '<i class="' + c.icon + '"></i><span style="flex:1;min-width:0">' +
      '<span class="l">' + esc(c.label) + '</span><span class="h">' + esc(c.hint) + '</span></span></button>';
  }).join('');
  if (!items) items = '<div class="none">No matching subcommand.</div>';
  return '<div class="overlay" data-act="palette-close"><div class="palette" data-act="stop">' +
    '<div class="bar"><span class="pfx">/nexus</span>' +
    '<input id="palette-input" value="' + attr(S.q) + '" data-model="q" data-key="palette" ' +
    'placeholder="checkpoint · status · journal · new &lt;name&gt;" autocomplete="off">' +
    '<span class="esc">esc</span></div>' +
    '<div class="list">' + items + '</div></div></div>';
}

/* ------------------------------------------------------- checkpoint modal */

function checkpointModal() {
  var c = S.checkpoint;
  if (!c) return '';
  function box(key, label, rows, ph) {
    return '<div class="field"><label for="cp-' + key + '">' + esc(label) + '</label>' +
      '<textarea id="cp-' + key + '" class="ta" rows="' + rows + '" placeholder="' + attr(ph) + '" ' +
      'data-model="checkpoint" data-field="' + key + '">' + esc(c[key]) + '</textarea></div>';
  }
  return '<div class="overlay" data-act="checkpoint-close"><div class="palette modal" data-act="stop">' +
    '<div class="bar"><span class="pfx">/nexus:checkpoint</span>' +
    '<span style="flex:1;font-family:ui-monospace,Menlo,monospace;font-size:12px;color:rgba(233,233,237,0.5)">' +
    esc((c.kind === 'learning' ? 'learning/' : 'projects/') + c.slug) + '</span>' +
    '<span class="esc">esc</span></div>' +
    '<div class="body">' +
      '<div class="field"><label for="cp-goal">Session goal</label>' +
      '<input id="cp-goal" class="ta" data-model="checkpoint" data-field="goal" ' +
      'placeholder="what this session was for" value="' + attr(c.goal) + '"></div>' +
      box('done', 'Done — one per line', 3, 'what actually landed') +
      box('decisions', 'Decisions (and why) — one per line', 3, 'the reason matters more than the choice') +
      box('open', 'Open questions — one per line', 2, 'what is still unresolved') +
      box('next', 'Next steps — one per line', 2, 'what the next session picks up') +
      box('current', 'Current state — rewritten in full (≤15 lines)', 4, 'where the project stands now') +
      '<div class="field"><label for="cp-status">NEXUS.md status line</label>' +
      '<input id="cp-status" class="ta" data-model="checkpoint" data-field="status" value="' + attr(c.status) + '"></div>' +
    '</div>' +
    '<div class="foot"><div class="hint">writes TRAJECTORY.md + NEXUS.md, then commits · ⌘↵</div>' +
    '<button class="btn" data-act="checkpoint-close">Cancel</button>' +
    '<button class="btn accent" data-act="checkpoint-submit"><i class="ph ph-bookmark-simple"></i>Write checkpoint</button>' +
    '</div></div></div>';
}

function toastEl() {
  if (!S.toast) return '';
  return '<div class="toast' + (S.toastErr ? ' err' : '') + '">' +
    '<i class="ph ' + (S.toastErr ? 'ph-warning-circle' : 'ph-check-circle') + '"></i>' +
    '<span>' + esc(S.toast) + '</span></div>';
}

/* ---------------------------------------------------------------- actions */

function go(route) {
  S.route = route;
  S.paletteOpen = false;
  S.q = '';
  render();
}

function openEntity(kind, slug, tab) {
  S.route = 'project';
  S.kind = kind || 'project';
  S.slug = slug;
  S.tab = tab || 'brief';
  S.raw = false;
  S.paletteOpen = false;
  S.q = '';
  render();
}

function openPalette() {
  S.paletteOpen = true;
  S.q = '';
  render();
  focusPalette();
}
function focusPalette() {
  setTimeout(function () {
    var el = document.getElementById('palette-input');
    if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
  }, 10);
}
function closePalette() { S.paletteOpen = false; S.q = ''; render(); }

function openCheckpoint() {
  var p = activeEntity();
  if (!p) { toast('no project to checkpoint', true); return; }
  S.checkpoint = {
    kind: p.kind, slug: p.slug, goal: '', done: '', decisions: '', open: '',
    next: (p.todo.now || []).map(function (t) { return t.text; }).join('\n'),
    current: (p.trajectory.current || []).join('\n'),
    status: p.status
  };
  render();
  setTimeout(function () { var el = document.getElementById('cp-goal'); if (el) el.focus(); }, 10);
}

function submitCheckpoint() {
  var c = S.checkpoint;
  if (!c) return;
  function lines(v) {
    return String(v || '').split('\n').map(function (x) { return x.trim(); })
      .filter(function (x) { return x.length; });
  }
  var payload = {
    kind: c.kind, slug: c.slug,
    goal: c.goal.trim() || 'Checkpoint from the Nexus dashboard',
    done: lines(c.done), decisions: lines(c.decisions), open: lines(c.open),
    next: lines(c.next), current: lines(c.current), status: c.status.trim()
  };
  S.checkpoint = null;
  render();
  mutate('checkpoint', payload).then(function () { render(); });
}

function archiveActive(p) {
  var target = p || activeEntity();
  if (!target || target.kind === 'learning') { toast('only projects can be archived', true); return; }
  if (!window.confirm('Archive ' + target.slug + '?\n\nMoves projects/' + target.slug +
      '/ to archive/ and moves its NEXUS.md row to Recently archived.')) return;
  mutate('archive', { slug: target.slug, kind: 'project' }).then(render);
}

function saveBriefField(p, fieldName) {
  var key = briefKey(p, fieldName);
  if (!Object.prototype.hasOwnProperty.call(S.drafts.brief, key)) return;
  var value = S.drafts.brief[key];
  if (value === (p.brief[fieldName] || '')) { delete S.drafts.brief[key]; return; }
  var fields = {};
  fields[fieldName] = value;
  delete S.drafts.brief[key];
  mutate('brief', { kind: p.kind, slug: p.slug, fields: fields }).then(render);
}

function saveDocs() {
  var body = {};
  ['user', 'rules'].forEach(function (name) {
    if (!Object.prototype.hasOwnProperty.call(S.drafts.docs, name)) return;
    var value = S.drafts.docs[name];
    if (value === (D()[name].raw || '')) { delete S.drafts.docs[name]; return; }
    body[name] = value;
    delete S.drafts.docs[name];
  });
  if (!Object.keys(body).length) return;
  mutate('docs', body).then(render);
}

function appendJournal() {
  var text = S.drafts.journal.trim();
  if (!text) { toast('nothing to append', true); return; }
  var date = S.journalDay || D().today;
  S.drafts.journal = '';
  mutate('journal', { date: date, text: text }).then(function () {
    S.journalDay = date;
    render();
  });
}

function addTodo() {
  var p = activeEntity();
  var text = S.drafts.newTodo.trim();
  if (!p || !text) return;
  S.drafts.newTodo = '';
  mutate('todo/add', { kind: p.kind, slug: p.slug, group: 'now', text: text }).then(render);
}

/* --------------------------------------------------------------- wiring */

function handleClick(el) {
  var a = el.getAttribute('data-act');
  var ds = el.dataset;
  if (a === 'stop') return;
  if (a === 'go') return go(ds.route);
  if (a === 'open') return openEntity(ds.kind || 'project', ds.slug, ds.tab);
  if (a === 'tab') { S.tab = ds.tab; render(); return; }
  if (a === 'raw') { S.raw = true; render(); return; }
  if (a === 'structured') { S.raw = false; render(); return; }
  if (a === 'copy-session') {
    var sid = ds.sid || '';
    var done = function () { toast('copied session id ' + sid.slice(0, 8) + '…'); };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(sid).then(done, function () { window.prompt('Session id:', sid); });
    } else { window.prompt('Session id:', sid); }
    return;
  }
  if (a === 'link') { window.open(ds.url, '_blank', 'noopener'); return; }
  if (a === 'app-open') { S.appOpen = (S.appOpen === ds.app ? null : ds.app); render(); return; }
  if (a === 'app-filter') { S.appFilter = ds.filter; render(); return; }
  if (a === 'app-raw') { S.appRaw = true; render(); return; }
  if (a === 'app-structured') { S.appRaw = false; render(); return; }
  if (a === 'palette-open') return openPalette();
  if (a === 'palette-close') return closePalette();
  if (a === 'palette-run') {
    var cmd = PALETTE[Number(ds.i)];
    if (cmd) cmd.run();
    return;
  }
  if (a === 'checkpoint-open') return openCheckpoint();
  if (a === 'checkpoint-close') { S.checkpoint = null; render(); return; }
  if (a === 'checkpoint-submit') return submitCheckpoint();
  if (a === 'archive') return archiveActive(null);
  if (a === 'restore') return mutate('restore', { slug: ds.slug }).then(render);
  if (a === 'filter') { S.filter = ds.filter; render(); return; }
  if (a === 'journal-day') { S.journalDay = ds.date; render(); return; }
  if (a === 'journal-append') return appendJournal();
  if (a === 'add-remote') {
    return toast('run: git -C ' + D().root + ' remote add origin <url> — then push');
  }
  if (a === 'todo-toggle') {
    var p = activeEntity();
    if (!p) return;
    return mutate('todo/toggle', { kind: p.kind, slug: p.slug, line: Number(ds.line), text: ds.text }).then(render);
  }
  if (a === 'plan-toggle') {
    var pp = activeEntity();
    if (!pp) return;
    return mutate('plan/toggle', { kind: pp.kind, slug: pp.slug, line: Number(ds.line), title: ds.title }).then(render);
  }
}

document.addEventListener('click', function (e) {
  var el = e.target.closest('[data-act]');
  if (!el) return;
  e.preventDefault();
  e.stopPropagation();
  handleClick(el);
});

document.addEventListener('input', function (e) {
  var el = e.target.closest('[data-model]');
  if (!el) return;
  var model = el.getAttribute('data-model');
  var value = el.value;
  S.caret = el.selectionStart;
  if (model === 'q') { S.q = value; renderPaletteList(); return; }
  if (model === 'journal') { S.drafts.journal = value; return; }
  if (model === 'newTodo') { S.drafts.newTodo = value; return; }
  if (model === 'doc') { S.drafts.docs[el.getAttribute('data-doc')] = value; return; }
  if (model === 'brief') {
    var p = activeEntity();
    if (p) S.drafts.brief[briefKey(p, el.getAttribute('data-field'))] = value;
    return;
  }
  if (model === 'checkpoint' && S.checkpoint) {
    S.checkpoint[el.getAttribute('data-field')] = value;
  }
});

function renderPaletteList() {
  PALETTE = paletteCommands();
  var list = document.querySelector('.palette .list');
  if (!list) return;
  var items = PALETTE.map(function (c, i) {
    return '<button class="cmd' + (i === 0 ? ' first' : '') + '" data-act="palette-run" data-i="' + i + '">' +
      '<i class="' + c.icon + '"></i><span style="flex:1;min-width:0">' +
      '<span class="l">' + esc(c.label) + '</span><span class="h">' + esc(c.hint) + '</span></span></button>';
  }).join('');
  list.innerHTML = items || '<div class="none">No matching subcommand.</div>';
}

document.addEventListener('change', function (e) {
  var el = e.target;
  if (!el || !el.getAttribute || el.getAttribute('data-app-status') === null) return;
  mutate('application/status', {
    company: el.getAttribute('data-company'),
    role: el.getAttribute('data-role'),
    status: el.value
  }).then(render);
});

document.addEventListener('focusin', function (e) {
  var el = e.target;
  if (el && el.id && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA')) {
    S.focusId = el.id;
    S.caret = el.selectionStart;
  }
});

document.addEventListener('focusout', function (e) {
  var el = e.target;
  if (!el || !el.getAttribute) return;
  if (S.focusId === el.id) S.focusId = null;
  var save = el.getAttribute('data-save');
  if (save === 'brief') {
    var p = activeEntity();
    if (p) saveBriefField(p, el.getAttribute('data-field'));
  } else if (save === 'doc') {
    saveDocs();
  }
});

document.addEventListener('keydown', function (e) {
  var key = e.key;
  if ((e.metaKey || e.ctrlKey) && String(key).toLowerCase() === 'k') {
    e.preventDefault();
    if (S.paletteOpen) closePalette(); else openPalette();
    return;
  }
  if ((e.metaKey || e.ctrlKey) && String(key).toLowerCase() === 's') {
    e.preventDefault();
    var el = document.activeElement;
    if (el && el.getAttribute) {
      var save = el.getAttribute('data-save');
      if (save === 'brief') { var p = activeEntity(); if (p) saveBriefField(p, el.getAttribute('data-field')); }
      else if (save === 'doc') saveDocs();
      else { saveDocs(); }
    }
    return;
  }
  if (key === 'Escape') {
    if (S.checkpoint) { S.checkpoint = null; render(); return; }
    if (S.paletteOpen) { closePalette(); return; }
  }
  if ((e.metaKey || e.ctrlKey) && key === 'Enter' && S.checkpoint) {
    e.preventDefault();
    submitCheckpoint();
    return;
  }
  var target = e.target;
  if (!target || !target.getAttribute) return;
  var kind = target.getAttribute('data-key');
  if (kind === 'palette' && key === 'Enter') {
    e.preventDefault();
    if (PALETTE[0]) PALETTE[0].run();
    return;
  }
  if (kind === 'add-todo' && key === 'Enter') {
    e.preventDefault();
    addTodo();
  }
});

window.addEventListener('focus', function () {
  if (!S.paletteOpen && !S.checkpoint && !S.busy) {
    api('/api/state').then(function (res) {
      if (res && res.ok) { S.data = res.state; normalize(); render(); }
    }).catch(function () { /* offline; keep what we have */ });
  }
});

loadState();
