'use strict';
(() => {
  const root = document.documentElement;
  const forcedTheme = new URLSearchParams(location.search).get('theme');
  if (forcedTheme === 'light' || forcedTheme === 'dark') root.dataset.theme = forcedTheme;
  const $view = document.getElementById('view');
  const $settings = document.getElementById('settings');
  const $settingsBody = document.getElementById('settings-body');
  const $segmented = document.getElementById('segmented');
  const $menu = document.getElementById('menu');
  const $gear = document.getElementById('gear');
  const $back = document.getElementById('back');
  const ICON_COLORS = ['var(--blue)', 'var(--green)', 'var(--orange)', 'var(--purple)',
    'var(--pink)', 'var(--indigo)', 'var(--teal)', 'var(--red)'];
  const CHEV_LEFT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg>';
  const CHEV_RIGHT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 18l6-6-6-6"/></svg>';
  const CHEV_DOWN = '<svg class="select-chev" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>';
  const state = {
    ready: false,
    view: 'day',
    listKind: 'app',
    settingsOpen: false,
    today: localISO(),
    day: { date: null, data: null },
    week: { end: null, data: null },
    settings: null,
    about: null,
    updateMsg: '',
    updating: false,
    expanded: { day: false, week: false },
    weekAnimated: false,
    lastView: null,
    lastHTML: '',
    icons: new Map(),
    iconRequests: new Map()
  };
  let dayToken = 0;
  let weekToken = 0;

  // ---------- helpers ----------
  function esc(value) {
    return String(value).replace(/[&<>"']/g, ch => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[ch]));
  }
  function fmt(seconds) {
    const s = Math.max(0, Number(seconds) || 0);
    if (s <= 0) return '0m';
    if (s < 60) return Math.floor(s) + 's';
    const mins = Math.floor(s / 60);
    if (mins < 60) return mins + 'm';
    return Math.floor(mins / 60) + 'h ' + (mins % 60) + 'm';
  }
  function hourLabel(seconds) {
    const hours = seconds / 3600;
    return (Number.isInteger(hours) ? hours : hours.toFixed(1)) + 'h';
  }
  function truncate(name, max) {
    const text = String(name);
    return text.length > max ? text.slice(0, max) + '…' : text;
  }
  function colorFor(name) {
    let hash = 0;
    for (let i = 0; i < name.length; i++) hash = (hash * 31 + name.charCodeAt(i)) | 0;
    return ICON_COLORS[Math.abs(hash) % ICON_COLORS.length];
  }
  function pad2(n) {
    return String(n).padStart(2, '0');
  }
  function localISO() {
    const d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function addDays(iso, count) {
    const d = new Date(iso + 'T12:00:00');
    d.setDate(d.getDate() + count);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function longDate(iso) {
    const d = new Date(iso + 'T12:00:00');
    return d.toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric' });
  }
  function api() {
    return window.pywebview && window.pywebview.api;
  }
  function updateSegmented() {
    $segmented.dataset.view = state.view;
    $segmented.querySelectorAll('[data-seg]').forEach(btn => {
      btn.setAttribute('aria-selected', String(btn.dataset.seg === state.view));
    });
  }

  // ---------- data ----------

  async function loadDay(iso) {
    const bridge = api();
    if (!bridge || !state.ready) return;
    const token = ++dayToken;
    try {
      const data = await bridge.day(iso || null);
      if (token !== dayToken) return;
      state.day.data = data;
      state.day.date = data.day;
      if (data.today) state.today = data.today;
      if (state.view === 'day') renderView();
    } catch (err) {
      // Keep the last good page on a failed refresh.
    }
  }
  async function loadWeek(endIso) {
    const bridge = api();
    if (!bridge || !state.ready) return;
    const token = ++weekToken;
    try {
      const data = await bridge.week(7, endIso || null);
      if (token !== weekToken) return;
      state.week.data = data;
      state.week.end = data.end;
      if (state.view === 'week') renderView();
    } catch (err) {
      // Keep the last good page on a failed refresh.
    }
  }

  async function refresh() {
    if (!state.ready || state.settingsOpen || !api()) return;
    if (state.view === 'day') await loadDay(state.day.date);
    else await loadWeek(state.week.end);
  }
  async function switchView(view) {
    if (view === state.view) return;
    state.view = view;
    updateSegmented();
    const data = view === 'day' ? state.day.data : state.week.data;
    if (data) renderView(true);
    window.scrollTo(0, 0);
    if (view === 'day') await loadDay(state.day.date);
    else await loadWeek(state.week.end);
  }
  async function showDay(iso) {
    state.view = 'day';
    updateSegmented();
    window.scrollTo(0, 0);
    await loadDay(iso);
  }

  // ---------- icons ----------

  function requestIcon(name) {
    if (state.icons.has(name) || state.iconRequests.has(name)) return;
    const bridge = api();
    if (!bridge || !state.ready) return;
    const request = bridge.icon(name).then(url => {
      const icon = typeof url === 'string' ? url : '';
      state.icons.set(name, icon);
      if (icon) paintIcon(name, icon);
    }).catch(() => {
      state.icons.set(name, '');
    });
    state.iconRequests.set(name, request);
  }
  function paintIcon(name, url) {
    document.querySelectorAll('.icon-badge[data-app]').forEach(el => {
      if (el.dataset.app !== name) return;
      el.textContent = '';
      const img = document.createElement('img');
      img.src = url;
      img.alt = '';
      el.appendChild(img);
      el.style.background = 'transparent';
    });
  }
  function requestVisibleIcons() {
    if (state.listKind !== 'app') return;
    const data = state.view === 'day' ? state.day.data : state.week.data;
    if (!data) return;
    (data.apps || []).forEach(app => requestIcon(app.name));
  }
  function iconHTML(name, kind) {
    const letter = esc((name.trim().charAt(0) || '?').toUpperCase());
    if (kind === 'app') {
      const cached = state.icons.get(name);
      if (cached) {
        return '<span class="icon-badge" data-app="' + esc(name) + '" style="background:transparent"><img src="' + esc(cached) + '" alt=""></span>';
      }
      return '<span class="icon-badge" data-app="' + esc(name) + '" style="background:' + colorFor(name) + '">' + letter + '</span>';
    }
    return '<span class="icon-badge" style="background:' + colorFor(name) + '">' + letter + '</span>';
  }

  // ---------- lists ----------
  function segmentsFor(apps) {
    if (!apps.length) return [];
    const colors = ['var(--blue)', 'var(--teal)', 'var(--orange)'];
    const total = apps.reduce((sum, app) => sum + Math.max(0, Number(app.seconds) || 0), 0);
    if (total <= 0) return [];
    const out = apps.slice(0, 3).map((app, i) => ({
      name: app.name, seconds: Math.max(0, Number(app.seconds) || 0), color: colors[i]
    }));
    const rest = apps.slice(3).reduce((sum, app) => sum + Math.max(0, Number(app.seconds) || 0), 0);
    if (rest > 0) out.push({ name: 'Other', seconds: rest, color: 'var(--label3)' });
    return out;
  }
  function summaryHTML(day) {
    const segs = segmentsFor(day.apps || []);
    const paused = day.paused ? '<span class="pill">Paused</span>' : '';
    const browsers = Number(day.browsers) > 0
      ? '<div class="sum-sub">Browsers ' + fmt(day.browsers) + '</div>' : '';
    const stack = segs.length
      ? '<div class="stack">' + segs.map(seg =>
          '<span style="flex-grow:' + seg.seconds + ';background:' + seg.color + '"></span>'
        ).join('') + '</div>' : '';
    const legend = segs.length
      ? '<div class="legend">' + segs.map(seg =>
          '<span class="leg"><i style="background:' + seg.color + '"></i>' +
          '<span class="leg-name">' + esc(truncate(seg.name, 16)) + '</span>' +
          '<span>' + fmt(seg.seconds) + '</span></span>'
        ).join('') + '</div>' : '';
    return '<div class="card summary">' +
      '<div class="sum-total-row"><span class="total">' + fmt(day.total) + '</span>' + paused + '</div>' +
      browsers + stack + legend + '</div>';
  }
  function rowHTML(item, kind, largest) {
    const seconds = Math.max(0, Number(item.seconds) || 0);
    const width = largest > 0 ? Math.min(100, seconds / largest * 100) : 0;
    return '<div class="row" data-kind="' + kind + '" data-name="' + esc(item.name) + '">' +
      iconHTML(item.name, kind) +
      '<div class="row-main">' +
        '<div class="row-name">' + esc(item.name) + '</div>' +
        '<div class="row-meter">' +
          '<span class="bar-wrap"><span class="bar ' + kind + '" style="width:' + width.toFixed(2) + '%"></span></span>' +
          '<span class="row-time">' + fmt(seconds) + '</span>' +
        '</div>' +
      '</div>' +
    '</div>';
  }
  function listHTML(rows, kind, expanded) {
    if (!rows.length) {
      return '<div class="card empty"><div class="empty-title">No activity yet</div>' +
        '<div class="empty-sub">Use your PC and check back.</div></div>';
    }
    const largest = rows.reduce((max, row) => Math.max(max, Number(row.seconds) || 0), 0);
    const shown = expanded ? rows : rows.slice(0, 10);
    const more = rows.length > 10 && !expanded;
    return '<div class="card list">' +
      shown.map(row => rowHTML(row, kind, largest)).join('') +
      (more ? '<button class="show-more" type="button" data-act="show-more">Show More</button>' : '') +
      '</div>';
  }
  function sectionHTML(kind) {
    return '<div class="section-head"><span>Most Used</span>' +
      '<button class="text-btn" type="button" data-act="toggle-list">' +
      (kind === 'app' ? 'Show Websites' : 'Show Apps') + '</button></div>';
  }

  // ---------- pages ----------
  function dayHTML(day) {
    const kind = state.listKind;
    const rows = kind === 'app' ? (day.apps || []) : (day.sites || []);
    return '<div class="navrow">' +
      '<button class="nav-btn" type="button" data-act="prev-day" aria-label="Previous day"' +
        (day.has_prev ? '' : ' disabled') + '>' + CHEV_LEFT + '</button>' +
      '<div class="nav-mid"><div class="nav-label">' + esc(day.label) + '</div>' +
        '<div class="nav-sub">' + esc(longDate(day.day)) + '</div></div>' +
      '<button class="nav-btn" type="button" data-act="next-day" aria-label="Next day"' +
        (day.has_next ? '' : ' disabled') + '>' + CHEV_RIGHT + '</button>' +
      '</div>' +
      summaryHTML(day) +
      sectionHTML(kind) +
      listHTML(rows, kind, state.expanded.day);
  }
  function weekHTML(week) {
    const scale = Math.max(1, Math.ceil(Math.max(Number(week.max) || 0, 3600) / 3600)) * 3600;
    const avgPct = Math.max(0, Math.min(100, (Number(week.average) || 0) / scale * 100));
    const grow = !state.weekAnimated;
    const columns = (week.days || []).map(day => {
      const seconds = Math.max(0, Number(day.seconds) || 0);
      const height = Math.min(100, seconds / scale * 100);
      const bar = seconds > 0
        ? '<div class="wtip">' + esc(day.label) + ' · ' + fmt(seconds) + '</div>' +
          '<button class="wbar' + (grow ? ' grow' : '') + '" type="button" data-day="' + esc(day.day) + '"' +
          ' style="--h:' + height.toFixed(2) + '%;' + (grow ? 'height:0%;' : '') + '"' +
          ' aria-label="' + esc(day.label + ', ' + fmt(seconds)) + '"></button>'
        : '';
      return '<div class="wcol" style="--h:' + height.toFixed(2) + '%">' + bar + '</div>';
    }).join('');
    const avg = Number(week.average) > 0
      ? '<span class="avgline" style="bottom:' + avgPct + '%"></span>' +
        '<span class="avglabel" style="bottom:' + avgPct + '%">avg</span>'
      : '';
    const letters = (week.days || []).map(day =>
      '<span class="' + (day.day === state.today ? 'today' : '') + '">' + esc(day.letter) + '</span>'
    ).join('');
    const thisWeek = week.end === state.today ? 'This Week' : '';
    const kind = state.listKind;
    const rows = kind === 'app' ? (week.apps || []) : (week.sites || []);
    return '<div class="navrow">' +
      '<button class="nav-btn" type="button" data-act="prev-week" aria-label="Previous week"' +
        (week.has_prev ? '' : ' disabled') + '>' + CHEV_LEFT + '</button>' +
      '<div class="nav-mid"><div class="nav-label">' + esc(week.range_label) + '</div>' +
        '<div class="nav-sub">' + thisWeek + '</div></div>' +
      '<button class="nav-btn" type="button" data-act="next-week" aria-label="Next week"' +
        (week.has_next ? '' : ' disabled') + '>' + CHEV_RIGHT + '</button>' +
      '</div>' +
      '<div class="card summary">' +
        '<div class="sum-caption">Daily Average</div>' +
        '<div class="total">' + fmt(week.average) + '</div>' +
        '<div class="sum-sub">Total ' + fmt(week.total) + '</div>' +
        '<div class="chart"><div class="chart-plot">' +
          '<span class="gridline" style="bottom:0"></span>' +
          '<span class="gridline" style="bottom:50%"></span>' +
          '<span class="gridline" style="bottom:100%"></span>' +
          '<span class="hour" style="bottom:100%">' + hourLabel(scale) + '</span>' +
          '<span class="hour" style="bottom:50%">' + hourLabel(scale / 2) + '</span>' +
          avg + columns +
        '</div><div class="weekdays">' + letters + '</div></div>' +
      '</div>' +
      sectionHTML(kind) +
      listHTML(rows, kind, state.expanded.week);
  }

  function renderView(force) {
    const isDay = state.view === 'day';
    const data = isDay ? state.day.data : state.week.data;
    if (!data) return;
    const html = isDay ? dayHTML(data) : weekHTML(data);
    if (!force && state.lastView === state.view && state.lastHTML === html) return;
    const scrollY = window.scrollY;
    $view.innerHTML = html;
    state.lastView = state.view;
    state.lastHTML = html;
    if (!isDay && !state.weekAnimated) {
      state.weekAnimated = true;
      void $view.offsetHeight;
      $view.querySelectorAll('.wbar.grow').forEach(bar => {
        bar.style.height = bar.style.getPropertyValue('--h');
      });
    }
    if (window.scrollY !== scrollY) window.scrollTo(0, scrollY);
    requestVisibleIcons();
  }

  // ---------- context menu ----------
  function closeMenu() {
    $menu.hidden = true;
    $menu.innerHTML = '';
  }

  function openMenu(kind, name, x, y) {
    $menu.hidden = false;
    $menu.dataset.kind = kind;
    $menu.dataset.name = name;
    $menu.innerHTML = '<button class="menu-item" type="button" data-exclude>Exclude “' + esc(name) + '”</button>';
    const width = $menu.offsetWidth;
    const height = $menu.offsetHeight;
    const left = Math.min(Math.max(8, x), window.innerWidth - width - 8);
    const top = Math.min(Math.max(8, y), window.innerHeight - height - 8);
    $menu.style.left = left + 'px';
    $menu.style.top = top + 'px';
  }

  // ---------- settings ----------
  function switchHTML(setting, on) {
    return '<button class="switch' + (on ? ' on' : '') + '" type="button" role="switch" data-switch="' +
      setting + '" aria-checked="' + on + '"><span class="knob"></span></button>';
  }
  function exclusionRow(kind, value) {
    return '<div class="s-row">' +
      '<button class="minus" type="button" data-remove-kind="' + kind + '" data-remove-value="' +
        esc(value) + '" aria-label="Remove ' + esc(value) + '"></button>' +
      '<span class="s-value">' + esc(value) + '</span></div>';
  }
  function addRow(kind, placeholder) {
    return '<div class="s-row">' +
      '<input class="add-input" type="text" data-add-input="' + kind + '" placeholder="' +
        esc(placeholder) + '" autocomplete="off" spellcheck="false">' +
      '<button class="add-btn" type="button" data-add="' + kind + '" disabled>Add</button></div>';
  }

  function settingsHTML(settings) {
    const idleOptions = (settings.idle_choices || []).map(choice => {
      const label = choice[0];
      const seconds = Number(choice[1]);
      return '<option value="' + seconds + '"' +
        (seconds === Number(settings.idle_seconds) ? ' selected' : '') + '>' + esc(label) + '</option>';
    }).join('');
    return '<div class="s-head">Tracking</div>' +
      '<div class="s-card">' +
        '<div class="s-row"><span class="s-label">Pause Tracking</span>' + switchHTML('paused', !!settings.paused) + '</div>' +
        '<div class="s-row"><span class="s-label">Start with Windows</span>' + switchHTML('autostart', !!settings.autostart) + '</div>' +
        '<div class="s-row"><span class="s-label">Count Idle After</span>' +
          '<span class="select-wrap"><select data-setting="idle" aria-label="Count idle after">' + idleOptions + '</select>' + CHEV_DOWN + '</span></div>' +
      '</div>' +
      '<div class="s-foot">Time stops counting this long after your last click or keystroke, unless the app is playing sound.</div>' +
      '<div class="s-head">Excluded Apps</div>' +
      '<div class="s-card">' +
        (settings.excluded_apps || []).map(value => exclusionRow('app', value)).join('') +
        addRow('app', 'App name or .exe') +
      '</div>' +
      '<div class="s-foot">Matched by app name or .exe. Excluded apps are not tracked at all.</div>' +
      '<div class="s-head">Excluded Websites</div>' +
      '<div class="s-card">' +
        (settings.excluded_sites || []).map(value => exclusionRow('site', value)).join('') +
        addRow('site', 'example.com') +
      '</div>' +
      '<div class="s-foot">Includes subdomains. Excluded sites don\'t count toward browser time either.</div>' +
      aboutHTML(state.about) +
      '<div class="db-path">Data: ' + esc(settings.db_path) + '</div>';
  }
  function aboutHTML(about) {
    if (!about) return '';
    const modes = { installed: '', portable: ' (portable)', source: ' (source)' };
    let action;
    if (state.updating) action = '<span class="s-label">Updating…</span>';
    else if (about.available && about.mode !== 'source') {
      action = '<button class="add-btn update-btn" type="button" data-update="apply">Update to ' +
        esc(about.latest) + '</button>';
    } else {
      action = '<button class="add-btn update-btn" type="button" data-update="check">Check for Updates</button>';
    }
    let foot = state.updateMsg;
    if (!foot && about.available && about.mode === 'source') foot = 'Version ' + about.latest + ' is out. Update with git pull.';
    return '<div class="s-head">About</div>' +
      '<div class="s-card">' +
        '<div class="s-row"><span class="s-label">Version</span><span class="s-dim">' +
          esc(about.version + (modes[about.mode] || '')) + '</span></div>' +
        '<div class="s-row"><span class="s-label">Check for Updates Automatically</span>' + switchHTML('auto_update', !!about.auto_check) + '</div>' +
        '<div class="s-row">' + action + '</div>' +
      '</div>' +
      (foot ? '<div class="s-foot">' + esc(foot) + '</div>' : '');
  }
  async function updateAction(kind) {
    const bridge = api();
    if (!bridge || state.updating) return;
    if (kind === 'check') {
      state.updateMsg = 'Checking…';
      renderSettings();
      try {
        state.about = await bridge.check_update();
        if (state.about.error) state.updateMsg = 'Could not check for updates. Are you online?';
        else if (state.about.available) state.updateMsg = '';
        else state.updateMsg = 'Screentime is up to date.';
      } catch (err) {
        state.updateMsg = 'Could not check for updates.';
      }
      renderSettings();
      return;
    }
    state.updating = true;
    state.updateMsg = 'Downloading the update. Screentime will restart by itself.';
    renderSettings();
    try {
      const res = await bridge.apply_update();
      if (res && res.error) {
        state.updating = false;
        state.updateMsg = res.error;
      }
    } catch (err) {
      state.updating = false;
      state.updateMsg = 'The update failed.';
    }
    renderSettings();
  }
  function renderSettings() {
    $settingsBody.innerHTML = state.settings ? settingsHTML(state.settings) : '';
  }

  async function openSettings() {
    if (!state.ready || state.settingsOpen) return;
    state.settingsOpen = true;
    $settings.classList.add('open');
    $settings.setAttribute('aria-hidden', 'false');
    $settings.scrollTop = 0;
    renderSettings();
    const bridge = api();
    if (!bridge) return;
    try {
      const both = await Promise.all([bridge.settings(), bridge.about()]);
      state.settings = both[0];
      state.about = both[1];
      renderSettings();
    } catch (err) {
      // Leave the last shown settings in place.
    }
  }
  function closeSettings() {
    if (!state.settingsOpen) return;
    state.settingsOpen = false;
    $settings.classList.remove('open');
    $settings.setAttribute('aria-hidden', 'true');
    refresh();
  }

  async function addExclusion(kind) {
    const input = document.querySelector('.add-input[data-add-input="' + kind + '"]');
    if (!input) return;
    const value = input.value.trim();
    if (!value) return;
    const bridge = api();
    if (!bridge) return;
    try {
      state.settings = await bridge.exclude(kind, value);
      renderSettings();
    } catch (err) {
      // Keep the current settings on a failed add.
    }
  }

  // ---------- events ----------
  $gear.addEventListener('click', openSettings);
  $back.addEventListener('click', closeSettings);
  $segmented.addEventListener('click', event => {
    const button = event.target.closest('[data-seg]');
    if (button) switchView(button.dataset.seg);
  });
  $view.addEventListener('click', event => {
    const action = event.target.closest('[data-act]');
    if (action) {
      const name = action.dataset.act;
      const day = state.day.data;
      const week = state.week.data;
      if (name === 'prev-day' && day && day.has_prev) loadDay(addDays(day.day, -1));
      else if (name === 'next-day' && day && day.has_next) loadDay(addDays(day.day, 1));
      else if (name === 'prev-week' && week && week.has_prev) loadWeek(addDays(week.end, -7));
      else if (name === 'next-week' && week && week.has_next) loadWeek(addDays(week.end, 7));
      else if (name === 'toggle-list') {
        state.listKind = state.listKind === 'app' ? 'site' : 'app';
        renderView(true);
      } else if (name === 'show-more') {
        state.expanded[state.view] = true;
        renderView(true);
      }
      return;
    }
    const bar = event.target.closest('.wbar[data-day]');
    if (bar) showDay(bar.dataset.day);
  });
  $view.addEventListener('contextmenu', event => {
    const row = event.target.closest('.row[data-name]');
    if (!row) return;
    event.preventDefault();
    openMenu(row.dataset.kind, row.dataset.name, event.clientX, event.clientY);
  });
  document.addEventListener('contextmenu', event => event.preventDefault());
  document.addEventListener('click', event => {
    if ($menu.hidden || event.target.closest('#menu')) return;
    closeMenu();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !$menu.hidden) closeMenu();
  });
  $menu.addEventListener('click', async event => {
    if (!event.target.closest('[data-exclude]')) return;
    const kind = $menu.dataset.kind;
    const name = $menu.dataset.name;
    closeMenu();
    const bridge = api();
    if (!bridge) return;
    try {
      const settings = await bridge.exclude(kind, name);
      if (state.settings) state.settings = settings;
      await refresh();
    } catch (err) {
      // Keep the page as it was on a failed exclusion.
    }
  });
  $settingsBody.addEventListener('click', async event => {
    const toggle = event.target.closest('[data-switch]');
    if (toggle) {
      const bridge = api();
      if (!bridge) return;
      const setting = toggle.dataset.switch;
      const on = toggle.classList.contains('on');
      try {
        if (setting === 'auto_update') {
          state.about = await bridge.set_auto_update(!on);
          renderSettings();
          return;
        }
        state.settings = setting === 'paused'
          ? await bridge.set_paused(!on)
          : await bridge.set_autostart(!on);
        renderSettings();
      } catch (err) {
        // Leave the switch as it was.
      }
      return;
    }
    const upd = event.target.closest('[data-update]');
    if (upd) {
      await updateAction(upd.dataset.update);
      return;
    }
    const add = event.target.closest('[data-add]');
    if (add) {
      await addExclusion(add.dataset.add);
      return;
    }
    const remove = event.target.closest('[data-remove-kind]');
    if (remove) {
      const bridge = api();
      if (!bridge) return;
      try {
        state.settings = await bridge.unexclude(remove.dataset.removeKind, remove.dataset.removeValue);
        renderSettings();
      } catch (err) {
        // Leave the exclusion in place.
      }
    }
  });
  $settingsBody.addEventListener('input', event => {
    const input = event.target.closest('[data-add-input]');
    if (!input) return;
    const button = $settingsBody.querySelector('[data-add="' + input.dataset.addInput + '"]');
    if (button) button.disabled = !input.value.trim();
  });
  $settingsBody.addEventListener('keydown', event => {
    if (event.key !== 'Enter') return;
    const input = event.target.closest('[data-add-input]');
    if (!input) return;
    event.preventDefault();
    addExclusion(input.dataset.addInput);
  });
  $settingsBody.addEventListener('change', async event => {
    const select = event.target.closest('[data-setting="idle"]');
    if (!select) return;
    const bridge = api();
    if (!bridge) return;
    try {
      state.settings = await bridge.set_idle(Number(select.value));
      renderSettings();
    } catch (err) {
      // Leave the select on its previous value.
    }
  });

  // ---------- boot ----------

  async function init() {
    if (state.ready) return;
    state.ready = true;
    const start = (location.hash || '').replace(/^#/, '');
    if (start === 'week') {
      state.view = 'week';
      updateSegmented();
      await loadWeek(null);
    } else if (start === 'settings') {
      state.view = 'day';
      updateSegmented();
      await Promise.all([loadDay(null), openSettings()]);
    } else {
      state.view = 'day';
      updateSegmented();
      await loadDay(null);
    }
    setInterval(() => {
      if (document.visibilityState === 'visible') refresh();
    }, 5000);
  }

  window.onShown = () => refresh();
  window.addEventListener('pywebviewready', init);
})();
