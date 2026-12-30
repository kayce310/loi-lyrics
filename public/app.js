(() => {
  'use strict';

  const $ = (id) => document.getElementById(id);

  const els = {
    bg: $('bg'),
    sourceSelect: $('sourceSelect'),
    searchBtn: $('searchBtn'),
    micBtn: $('micBtn'),
    settingsBtn: $('settingsBtn'),
    settingsOverlay: $('settingsOverlay'),
    settingsForm: $('settingsForm'),
    settingsClose: $('settingsClose'),
    settingsCancel: $('settingsCancel'),
    settingsSave: $('settingsSave'),
    settingsError: $('settingsError'),
    setAuddToken: $('setAuddToken'),
    setSpotifyId: $('setSpotifyId'),
    setLastfmKey: $('setLastfmKey'),
    setLastfmUser: $('setLastfmUser'),
    setNetease: $('setNetease'),
    customBtn: $('customBtn'),
    customOverlay: $('customOverlay'),
    customForm: $('customForm'),
    customClose: $('customClose'),
    customCancel: $('customCancel'),
    customSave: $('customSave'),
    customDelete: $('customDelete'),
    customText: $('customText'),
    customError: $('customError'),
    customTrack: $('customTrack'),
    customTitle: $('customTitle'),
    redirectUriHint: $('redirectUriHint'),
    spotifyStateHint: $('spotifyStateHint'),
    spotifyConnectedBox: $('spotifyConnectedBox'),
    spotifySteps: $('spotifySteps'),
    spotifyConnect: $('spotifyConnect'),
    spotifyReconnect: $('spotifyReconnect'),
    spotifyLogout: $('spotifyLogout'),
    copyRedirect: $('copyRedirect'),
    configPathHint: $('configPathHint'),
    androidListenPill: $('androidListenPill'),
    androidListenSub: $('androidListenSub'),
    androidListenBtn: $('androidListenBtn'),
    androidSupportedApps: $('androidSupportedApps'),
    micOverlay: $('micOverlay'),
    micBox: $('micBox'),
    micTitle: $('micTitle'),
    micText: $('micText'),
    micMeter: $('micMeter'),
    micWave: $('micWave'),
    micProgress: $('micProgress'),
    micCountdown: $('micCountdown'),
    micCancel: $('micCancel'),
    micRetry: $('micRetry'),
    micTest: $('micTest'),
    focusBtn: $('focusBtn'),
    nowCard: $('nowCard'),
    coverImg: $('coverImg'),
    coverFallback: $('coverFallback'),
    nowBadgeText: $('nowBadgeText'),
    trackTitle: $('trackTitle'),
    trackArtist: $('trackArtist'),
    progressWrap: $('progressWrap'),
    progressFill: $('progressFill'),
    posText: $('posText'),
    durText: $('durText'),
    recentPanel: $('recentPanel'),
    recentList: $('recentList'),
    sourcesPanel: $('sourcesPanel'),
    sourcesList: $('sourcesList'),
    sourcesNote: $('sourcesNote'),
    hintPanel: $('hintPanel'),
    hintList: $('hintList'),
    stageSub: $('stageSub'),
    stageTools: $('stageTools'),
    offsetDown: $('offsetDown'),
    offsetUp: $('offsetUp'),
    offsetLabel: $('offsetLabel'),
    copyBtn: $('copyBtn'),
    overlayBtn: $('overlayBtn'),
    lyrics: $('lyrics'),
    liveNotice: $('liveNotice'),
    liveNoticeText: $('liveNoticeText'),
    liveNoticeActions: $('liveNoticeActions'),
    providerText: $('providerText'),
    versionBtn: $('versionBtn'),
    versionOverlay: $('versionOverlay'),
    versionClose: $('versionClose'),
    versionList: $('versionList'),
    versionTrack: $('versionTrack'),
    unpinBtn: $('unpinBtn'),
    searchOverlay: $('searchOverlay'),
    searchForm: $('searchForm'),
    searchInput: $('searchInput'),
    searchResults: $('searchResults'),
    updateBanner: $('updateBanner'),
    updateBannerText: $('updateBannerText'),
    updateBannerInstall: $('updateBannerInstall'),
    updateBannerDismiss: $('updateBannerDismiss'),
    appVersionNote: $('appVersionNote'),
    updateStatusText: $('updateStatusText'),
    updateProgressWrap: $('updateProgressWrap'),
    updateProgressFill: $('updateProgressFill'),
    updateProgressLabel: $('updateProgressLabel'),
    updateCheckBtn: $('updateCheckBtn'),
    updateInstallBtn: $('updateInstallBtn'),
    toast: $('toast'),
  };

  const LS = {
    source: 'loi.source',
    recent: 'loi.recent',
    offsets: 'loi.offsets',
    versionPicks: 'loi.versionPicks',
    updateDismissed: 'loi.updateDismissed',
  };

  const state = {
    source: localStorage.getItem(LS.source) || 'auto',
    status: null,
    track: null,
    liveTrack: null,
    pinned: null,
    lyrics: null,
    lyricsKey: null,
    lines: [],
    activeIndex: -1,
    lastTrackKey: null,
    basePosition: null,
    baseAt: 0,
    playing: false,
    offset: 0,
    userScrolledAt: 0,
    idleRendered: false,
    syncMode: null,       // null = auto, 'sync' | 'plain' (chosen by the listener for a live version)
    clickSync: false,     // tap a line to re-align the lyrics from there
    available: [],        // sources that currently have something to show
    chosen: null,         // which source is being shown, and why
    sourceLabels: {},     // key -> human label (kept for sources that stopped)
    sourceSig: '',        // avoids rebuilding the <select> while it is open
    customKey: null,      // key of the listener's own lyrics entry used for this track
    editingCustomKey: null,
    customTarget: null,   // track the custom-lyrics dialog was opened for
    playlist: null,       // YouTube tracklist (playlist video) info incl. active segment
    segmentLoading: false,// true while the next playlist segment's lyrics are loading
    deleteArmed: false,   // two-step confirm for deleting own lyrics
    deleteTimer: null,
    update: { info: null, phase: 'idle', percent: 0, error: '', message: '', lastCheck: 0 },
  };

  // Android app (WebView + native bridge): the native layer exposes
  // window.LoiAndroid / window.LoiHooks / window.LoiOverlay, and /api/status
  // reports platform: "android". On desktop these stay undefined/false.
  const isAndroid = () => !!(state.status && state.status.platform === 'android');

  function overlayPayload() {
    if (!state.lyrics || !state.lyrics.found || state.lyrics.instrumental) return { lines: [], index: -1, key: '' };
    let lines = [];
    if (state.lines.length) lines = state.lines.map((el) => el.textContent || '');
    else if (state.lyrics.plain) lines = String(state.lyrics.plain).split(/\r?\n/);
    else if (state.lyrics.synced) lines = stripLrc(state.lyrics.synced).split(/\r?\n/);
    lines = lines.map((s) => s.trim()).filter(Boolean);
    if (!lines.length) return { lines: [], index: -1, key: '' };
    const key = `${state.lyricsKey || ''}|${lines.length}|${lines[0] || ''}|${lines[lines.length - 1] || ''}`;
    return { lines, index: state.activeIndex, key };
  }

  function updateOverlayButton() {
    const btn = els.overlayBtn;
    if (!btn) return;
    const ov = window.LoiOverlay;
    const ready = !!(ov && ov.available && overlayPayload().lines.length);
    btn.hidden = !ready;
    if (ready) btn.textContent = ov.visible ? 'Đang nổi ✓' : 'Nổi lời';
  }

  function syncOverlay() {
    try {
      if (window.LoiOverlay) window.LoiOverlay.sync(overlayPayload());
    } catch { /* overlay is optional */ }
    updateOverlayButton();
  }

  /* ------------------------------------------------------------- helpers */

  function fmtTime(sec) {
    if (!isFinite(sec) || sec < 0) sec = 0;
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  // The Lời mark (rendered from assets/logo.svg into public/icons/): used for
  // cover placeholders and recent-list fallbacks so every surface matches the
  // app icon, brand mark and favicon.
  const LOGO_URL = '/icons/icon-192.png';
  function logoTileHtml() {
    return `<img src="${LOGO_URL}" alt="" draggable="false">`;
  }

  function trackKey(t) {
    return [t.title || '', t.artist || '', t.album || ''].join('\u0000').toLowerCase();
  }

  // The listener's chosen lyric version is remembered per song (artist + title,
  // so the same recording picked from another app reuses it).
  function normPick(text) {
    return String(text || '').toLowerCase().replace(/đ/g, 'd')
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .replace(/[^a-z0-9]+/g, ' ').trim();
  }
  function versionPickKey(t) {
    if (!t) return '';
    return `${normPick(t.artist)}|${normPick(t.title)}`;
  }
  function loadVersionPicks() {
    try {
      const raw = JSON.parse(localStorage.getItem(LS.versionPicks) || '{}');
      return raw && typeof raw === 'object' && !Array.isArray(raw) ? raw : {};
    } catch { return {}; }
  }
  function savedVersionId(t) {
    if (!t || t.lyricsId) return '';
    const key = versionPickKey(t);
    return key ? String(loadVersionPicks()[key] || '') : '';
  }
  function rememberVersion(t, id) {
    const key = versionPickKey(t);
    if (!key) return;
    const picks = loadVersionPicks();
    if (id) picks[key] = String(id);
    else delete picks[key];
    try { localStorage.setItem(LS.versionPicks, JSON.stringify(picks)); } catch { /* ignore */ }
  }

  function stripLrc(text) {
    if (!text) return '';
    return text
      .split(/\r?\n/)
      .map((line) => line.replace(/\[[^\]]*\]/g, '').trim())
      .filter(Boolean)
      .join('\n');
  }

  function parseLrc(text) {
    const out = [];
    for (const raw of String(text).split(/\r?\n/)) {
      const stamps = [...raw.matchAll(/\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g)];
      const content = raw.replace(/\[[^\]]*\]/g, '').trim();
      if (!stamps.length || !content) continue;
      for (const m of stamps) {
        const frac = m[3] ? Number((m[3] + '00').slice(0, 3)) / 1000 : 0;
        out.push({ t: Number(m[1]) * 60 + Number(m[2]) + frac, text: content });
      }
    }
    out.sort((a, b) => a.t - b.t);
    return out;
  }

  function currentPosition() {
    if (state.pinned || state.basePosition == null) return null;
    return state.basePosition + (state.playing ? (performance.now() - state.baseAt) / 1000 : 0);
  }

  /* ---------------------------------------------------------------- toast */

  let toastTimer = null;

  function hideToast() {
    els.toast.hidden = true;
    els.toast.innerHTML = '';
  }

  function toast(message, actionLabel, action) {
    els.toast.innerHTML = '';
    const text = document.createElement('span');
    text.textContent = message;
    els.toast.append(text);
    if (actionLabel && action) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.textContent = actionLabel;
      btn.addEventListener('click', () => {
        hideToast();
        action();
      });
      els.toast.append(btn);
    }
    els.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, 6000);
  }

  /* --------------------------------------------------------------- status */

  // The idle screen is painted before /api/status arrives; when the platform
  // (or notification-access state) becomes known, redraw it so Android gets
  // its own copy and the "Nghe & đoán bài" button.
  function maybeRefreshIdle(prev) {
    const cur = state.status;
    if (!cur || state.track || state.pinned || !state.idleRendered) return;
    const platformChanged = cur.platform !== (prev && prev.platform);
    const accessChanged = !!cur.notificationAccess !== !!(prev && prev.notificationAccess);
    const connChanged = !!cur.mediaConnected !== !!(prev && prev.mediaConnected);
    if (platformChanged || accessChanged || connChanged) {
      resetView();
      renderIdle();
    }
  }

  async function loadStatus() {
    try {
      const prev = state.status || {};
      const res = await fetch('/api/status', { cache: 'no-store' });
      state.status = await res.json();
      document.body.classList.toggle('platform-android', state.status.platform === 'android');
      renderSourceHints();
      syncSourceOptions();
      if (!els.settingsOverlay.hidden) updateAndroidSettings(state.status);
      maybeRefreshIdle(prev);
      updateUI();
    } catch { /* server hiccup - keep going */ }
  }

  function sourceLabelFor(key, available) {
    const found = (available || []).find((a) => a.key === key || (a.kinds || []).includes(key));
    if (found) return found.label;
    if (state.sourceLabels[key]) return state.sourceLabels[key];
    return { auto: 'Tự động', local: 'Máy này', spotify: 'Spotify', lastfm: 'Last.fm' }[key] || key;
  }

  // The "Nguồn ưu tiên" dropdown: Tự động + every detected app/source (with
  // play/pause marks) + configured sources that are currently idle.
  function syncSourceOptions(available, chosen) {
    const s = state.status;
    if (!s) return;
    const avail = available !== undefined ? available : state.available;
    const opts = [];
    const seen = new Set();
    const add = (value, label) => {
      if (value && !seen.has(value)) {
        seen.add(value);
        opts.push({ value, label });
      }
    };
    add('auto', 'Tự động — ưu tiên nguồn đang phát');
    for (const a of avail) state.sourceLabels[a.key] = a.label;
    for (const a of avail) {
      if ((a.kinds || []).includes('local')) add(a.key, `${a.playing ? '▶' : '⏸'} ${a.label}`);
    }
    const hasLocalOpts = avail.some((a) => (a.kinds || []).includes('local'));
    if (state.source === 'local' && hasLocalOpts) {
      // legacy "Máy này" preference: local apps are listed one by one now, and
      // automatic mode already prefers whichever local app is playing
      state.source = 'auto';
      localStorage.setItem(LS.source, 'auto');
    }
    if (s.local && !hasLocalOpts) add('local', 'Máy này');
    if (s.spotifyConfigured) {
      const spot = avail.find((a) => a.key === 'spotify');
      add('spotify', spot ? `${spot.playing ? '▶' : '⏸'} ${spot.label}` : 'Spotify');
    } else if (!seen.has('spotify')) {
      seen.add('spotify');
      opts.push({ value: 'spotify', label: 'Spotify (chưa kết nối)', disabled: true });
    }
    if (s.lastfmConfigured) add('lastfm', 'Last.fm');
    // keep a saved preference selectable even when that source is stopped now
    if (!seen.has(state.source)) add(state.source, `${sourceLabelFor(state.source, avail)} (ưu tiên)`);
    // if the chosen option is unconfigured (e.g. Spotify was just disconnected) fall back to auto
    const selected = opts.find((o) => o.value === state.source);
    if (selected && selected.disabled) {
      state.source = 'auto';
      localStorage.setItem(LS.source, 'auto');
    }
    const sig = opts.map((o) => `${o.value}|${o.label}|${o.disabled ? 'd' : ''}`).join('~');
    if (sig !== state.sourceSig) {
      state.sourceSig = sig;
      els.sourceSelect.innerHTML = '';
      for (const o of opts) {
        const el = document.createElement('option');
        el.value = o.value;
        el.textContent = o.label;
        el.disabled = !!o.disabled;
        els.sourceSelect.append(el);
      }
    }
    els.sourceSelect.value = state.source;
  }

  function setPreferredSource(key) {
    state.source = key;
    localStorage.setItem(LS.source, key);
    state.lastTrackKey = null;
    renderSourcesPanel();
    syncSourceOptions();
    pollNow();
  }

  function renderSourcesPanel() {
    const avail = state.available || [];
    const chosen = state.chosen;
    const show = avail.length >= 2 || (avail.length >= 1 && state.source !== 'auto');
    els.sourcesPanel.hidden = !show;
    if (!show) return;
    els.sourcesList.innerHTML = '';
    for (const a of avail) {
      const isChosen = !!(chosen && a.key === chosen.key);
      const isPreferred = state.source !== 'auto' && ((a.kinds || []).includes(state.source) || a.key === state.source);
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'source-item' + (isChosen ? ' chosen' : '') + (isPreferred ? ' preferred' : '');
      const dot = document.createElement('span');
      dot.className = 'source-dot' + (a.playing ? ' playing' : '');
      const main = document.createElement('span');
      main.className = 'source-main';
      const top = document.createElement('span');
      top.className = 'source-top';
      const label = document.createElement('span');
      label.className = 'source-label';
      label.textContent = a.label;
      const pill = document.createElement('span');
      pill.className = 'source-pill' + (a.playing ? ' playing' : '');
      pill.textContent = a.playing ? 'đang phát' : 'tạm dừng';
      top.append(label, pill);
      const song = document.createElement('span');
      song.className = 'source-song';
      song.textContent = a.unidentified
        ? `Không lộ tên bài${a.site ? ` (${a.site})` : ''} — bấm để xem cách nhận diện`
        : ([a.title, a.artist].filter(Boolean).join(' — ') || '—');
      main.append(top, song);
      btn.append(dot, main);
      btn.title = isPreferred ? 'Nguồn ưu tiên — nguồn khác sẽ được dùng khi nguồn này dừng' : 'Bấm để ưu tiên nguồn này';
      btn.addEventListener('click', () => {
        if (state.source === a.key) setPreferredSource('auto');
        else setPreferredSource(a.key);
      });
      els.sourcesList.append(btn);
    }
    let note = '';
    if (chosen) {
      if (chosen.reason === 'fallback') {
        note = `Nguồn ưu tiên đang dừng — tự chuyển sang nguồn đang phát: ${chosen.label}.`;
      } else if (chosen.reason === 'preferred') {
        note = `Đang ưu tiên ${chosen.label}. Nguồn này dừng thì app tự dùng nguồn đang phát khác.`;
      } else if (chosen.reason === 'auto') {
        note = `Tự động: đang phát từ ${chosen.label}. Bấm một nguồn khác để ưu tiên nguồn đó.`;
      } else if (chosen.reason === 'paused') {
        note = 'Không có nguồn nào đang phát — đang hiện bài gần nhất.';
      }
      const current = avail.find((a) => a.key === chosen.key);
      if (current && current.unidentified) {
        note += ' Nguồn này không gửi tên bài cho Windows — bấm “Nghe & đoán bài” hoặc chọn nguồn khác.';
      }
    }
    els.sourcesNote.textContent = note;
    els.sourcesNote.hidden = !note;
  }

  function renderSourceHints() {
    const s = state.status;
    if (!s) return;
    if (s.platform === 'android') {
      const rows = [];
      rows.push(s.auddConfigured
        ? { icon: '🎙️', html: '<b>Nghe &amp; đoán bài</b> đã sẵn sàng — bấm nút micro, đưa máy lại gần loa khoảng 8 giây.' }
        : { icon: '🎙️', html: '<b>Nghe &amp; đoán bài</b> cần token AudD (miễn phí có bản dùng thử). <button type="button" class="link-inline" data-open-settings>Mở cài đặt</button>' });
      rows.push({ icon: '🔎', html: '<b>Tìm lời nhanh</b> để hát theo — gõ tên bài, ca sĩ hoặc một cụm trong lời bài hát, có lời đồng bộ là hát được ngay.' });
      const mediaOn = !!s.notificationAccess && s.mediaConnected !== false;
      if (mediaOn) {
        rows.push({ icon: '🎵', html: '<b>Tự nhận bài đang phát</b> đang bật — chỉ đọc app nhạc &amp; trình duyệt (Spotify, YouTube Music…), không đọc tin nhắn hay mạng xã hội.' });
      } else if (window.LoiHooks) {
        const stale = !!s.notificationAccess;
        rows.push({ icon: '🎵', html: stale
          ? '<b>Tự nhận bài đang phát</b> chưa kết nối lại sau cập nhật — bấm để cấp lại quyền. <button type="button" class="link-inline" data-media-access>Cấp lại quyền</button>'
          : '<b>Tự hiện lời khi phát nhạc</b> trên app nhạc &amp; trình duyệt — không đọc tin nhắn, mạng xã hội. <button type="button" class="link-inline" data-media-access>Bật quyền truy cập thông báo</button>' });
      }
      els.hintPanel.hidden = false;
      els.hintList.innerHTML = '';
      for (const row of rows) {
        const wrap = document.createElement('div');
        wrap.className = 'hint-row';
        const icon = document.createElement('span');
        icon.className = 'hint-icon';
        icon.textContent = row.icon;
        const body = document.createElement('div');
        body.innerHTML = row.html;
        const mediaBtn = body.querySelector('[data-media-access]');
        if (mediaBtn) mediaBtn.addEventListener('click', () => window.LoiHooks && window.LoiHooks.openNotificationAccess());
        wrap.append(icon, body);
        els.hintList.append(wrap);
      }
      return;
    }
    const rows = [];
    rows.push(s.local
      ? { icon: '🖥️', html: '<b>Máy này</b> tự nhận bài đang phát từ Spotify, YouTube hay bất kỳ app nhạc nào.' }
      : { icon: '🖥️', html: 'Tự nhận nhạc trên máy chỉ hỗ trợ Windows.' });
    rows.push(s.auddConfigured
      ? { icon: '🎙️', html: '<b>Nghe loa đoán bài</b> đã sẵn sàng — bấm nút micro hoặc phím M.' }
      : { icon: '🎙️', html: '<b>Nghe loa đoán bài</b> cần token AudD. <button type="button" class="link-inline" data-open-settings>Mở cài đặt</button>' });
    if (s.spotifyConfigured && s.spotifyConnected) {
      rows.push({ icon: '📱', html: '<b>Spotify</b> đã kết nối. <a href="/auth/spotify/logout">Ngắt kết nối</a>' });
    } else if (s.spotifyConfigured) {
      rows.push({ icon: '📱', html: '<b>Spotify</b> đã cấu hình. <a href="/auth/spotify">Kết nối Spotify</a>' });
    } else {
      rows.push({ icon: '📱', html: '<b>Spotify</b> chưa kết nối. <button type="button" class="link-inline" data-open-settings>Mở cài đặt</button>' });
    }
    rows.push(s.lastfmConfigured
      ? { icon: '🎧', html: '<b>Last.fm</b> đã cấu hình để lấy bài từ thiết bị khác.' }
      : { icon: '🎧', html: '<b>Last.fm</b> chưa cấu hình. <button type="button" class="link-inline" data-open-settings>Mở cài đặt</button>' });
    if (s.neteaseEnabled) {
      rows.push({ icon: '🎵', html: '<b>NetEase</b> đang bật làm nguồn lời phụ khi LRCLIB chưa có.' });
    }
    els.hintPanel.hidden = rows.length === 0;
    els.hintList.innerHTML = '';
    for (const row of rows) {
      const wrap = document.createElement('div');
      wrap.className = 'hint-row';
      const icon = document.createElement('span');
      icon.className = 'hint-icon';
      icon.textContent = row.icon;
      const body = document.createElement('div');
      body.innerHTML = row.html;
      wrap.append(icon, body);
      els.hintList.append(wrap);
    }
  }

  /* ---------------------------------------------------------------- settings */

  function showSettingsError(message) {
    els.settingsError.textContent = message;
    els.settingsError.hidden = !message;
  }

  // Android-only block in the settings dialog: explains and toggles the one
  // system permission ("Notification access") that the app uses to read media
  // sessions of music apps and browsers — never notifications themselves.
  function updateAndroidSettings(status) {
    if (!els.androidListenBtn) return;
    const on = !!(status && status.notificationAccess);
    const connected = !on || status.mediaConnected !== false;
    els.androidListenPill.textContent = on ? (connected ? '✓ Đã bật' : 'Chưa kết nối') : 'Chưa bật';
    els.androidListenPill.classList.toggle('ok', on && connected);
    els.androidListenBtn.textContent = on ? 'Mở cài đặt quyền' : 'Bật quyền truy cập thông báo';
    els.androidListenBtn.hidden = on && connected; // nothing more to do once granted & connected
    els.androidListenSub.textContent = !on
      ? 'Android chỉ có một công tắc “Truy cập thông báo” cho mọi ứng dụng — Lời bài hát chỉ dùng quyền này để đọc tên bài, ca sĩ và trạng thái phát (media session) của app nhạc & trình duyệt, tuyệt đối không đọc nội dung thông báo, tin nhắn hay mạng xã hội.'
      : (connected
        ? 'Đang bật & đã kết nối. Lời bài hát đọc media session của app nhạc & trình duyệt (kể cả Spotify, YouTube, YouTube Music, Zing MP3, trình phát nhạc, Chrome, Cốc Cốc…) — không bao giờ đọc tin nhắn hay mạng xã hội (Facebook, Zalo, Messenger, TikTok, Telegram…). Muốn tắt: Cài đặt điện thoại → Ứng dụng → Lời bài hát → Truy cập thông báo.'
        : 'Quyền đã được cấp nhưng dịch vụ đọc nhạc chưa kết nối (thường gặp sau khi cài đè bản mới). Bấm “Mở cài đặt quyền”, tắt rồi bật lại “Lời bài hát” trong danh sách Truy cập thông báo (hoặc khởi động lại ứng dụng) để kết nối lại.');
    if (!els.androidSupportedApps) return;
    if (!els.androidSupportedApps.dataset.filled && window.LoiHooks && typeof window.LoiHooks.supportedApps === 'function') {
      let apps = [];
      try { apps = window.LoiHooks.supportedApps() || []; } catch { apps = []; }
      els.androidSupportedApps.dataset.filled = '1';
      const music = apps.filter((a) => a && a.kind === 'music').map((a) => a.name).filter(Boolean);
      const browsers = apps.filter((a) => a && a.kind === 'browser').map((a) => a.name).filter(Boolean);
      const parts = [];
      if (music.length) parts.push(`App nhạc: ${music.slice(0, 14).join(', ')}${music.length > 14 ? '…' : ''}`);
      if (browsers.length) parts.push(`Trình duyệt: ${browsers.slice(0, 8).join(', ')}${browsers.length > 8 ? '…' : ''}`);
      if (parts.length) {
        els.androidSupportedApps.textContent = `App nhạc & trình duyệt đã thấy trên máy này — ${parts.join(' · ')}. Không bao giờ đọc: tin nhắn, mạng xã hội.`;
        els.androidSupportedApps.hidden = false;
      } else {
        els.androidSupportedApps.hidden = true;
      }
    }
  }

  function openSettings(focusId) {
    els.settingsOverlay.hidden = false;
    els.settingsError.hidden = true;
    els.settingsForm.reset();
    fetch('/api/config', { cache: 'no-store' })
      .then((r) => r.json().then((data) => ({ ok: r.ok, data })))
      .then(({ ok, data }) => {
        if (!ok || !data.config) {
          showSettingsError(data.error || 'Không tải được cài đặt hiện tại.');
          return;
        }
        const c = data.config;
        const st = data.status || {};
        state.status = Object.assign({}, state.status || {}, st);
        els.setAuddToken.value = (c.audd && c.audd.apiToken) || '';
        els.setSpotifyId.value = (c.spotify && c.spotify.clientId) || '';
        els.setLastfmKey.value = (c.lastfm && c.lastfm.apiKey) || '';
        els.setLastfmUser.value = (c.lastfm && c.lastfm.username) || '';
        els.setNetease.checked = !!(c.netease && c.netease.enabled);
        els.redirectUriHint.textContent = data.redirectUri || '';
        if (data.configPath && els.configPathHint) {
          els.configPathHint.textContent = data.configPath;
          els.configPathHint.title = data.configPath;
        }
        updateAndroidSettings(st);
        updateUI();
        checkForUpdates(false);
        const connected = !!st.spotifyConnected;
        els.spotifyConnectedBox.hidden = !connected;
        els.spotifySteps.hidden = connected;
        els.spotifyStateHint.textContent = (!connected && st.spotifyConfigured)
          ? 'Đã lưu Client ID. Bấm "Kết nối Spotify" ở trên để đăng nhập và đồng ý.'
          : '';
        if (focusId) $(focusId).focus();
      })
      .catch(() => showSettingsError('Không tải được cài đặt hiện tại.'));
  }

  function closeSettings() {
    els.settingsOverlay.hidden = true;
    for (const btn of els.settingsForm.querySelectorAll('.field-toggle')) {
      const input = $(btn.dataset.toggle);
      if (input) { input.type = 'password'; btn.textContent = 'Hiện'; }
    }
  }

  function buildSettingsPayload() {
    return {
      audd: { apiToken: els.setAuddToken.value },
      spotify: { clientId: els.setSpotifyId.value },
      lastfm: { apiKey: els.setLastfmKey.value, username: els.setLastfmUser.value },
      netease: { enabled: !!els.setNetease.checked },
    };
  }

  // Saves to /api/config; resolves with true on success, shows the error inline otherwise.
  function persistSettings() {
    return fetch('/api/config', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(buildSettingsPayload()),
    })
      .then((r) => r.json().then((data) => ({ ok: r.ok, data })))
      .then(({ ok, data }) => {
        if (!ok || !data.ok) {
          showSettingsError(data.error || 'Lưu không thành công.');
          return false;
        }
        state.status = data.status || state.status;
        renderSourceHints();
        syncSourceOptions();
        pollNow();
        return true;
      })
      .catch(() => {
        showSettingsError('Không lưu được. Kiểm tra app còn đang chạy không.');
        return false;
      });
  }

  function saveSettings(event) {
    event.preventDefault();
    showSettingsError('');
    els.settingsSave.disabled = true;
    els.settingsSave.textContent = 'Đang lưu…';
    persistSettings().then((ok) => {
      els.settingsSave.disabled = false;
      els.settingsSave.textContent = 'Lưu cài đặt';
      if (!ok) return;
      closeSettings();
      toast('Đã lưu cài đặt');
    });
  }

  function connectSpotify() {
    const clientId = els.setSpotifyId.value.trim();
    if (!clientId) {
      showSettingsError('Chưa có Client ID. Làm bước 1 và 2 ở trên, rồi dán Client ID vào ô ở bước 3.');
      els.setSpotifyId.focus();
      return;
    }
    showSettingsError('');
    els.spotifyConnect.disabled = true;
    els.spotifyConnect.textContent = 'Đang lưu Client ID…';
    persistSettings().then((ok) => {
      if (ok) {
        window.location.href = '/auth/spotify';
        return;
      }
      els.spotifyConnect.disabled = false;
      els.spotifyConnect.textContent = 'Kết nối Spotify →';
    });
  }

  function copyRedirectUri() {
    const text = els.redirectUriHint.textContent || '';
    const done = () => {
      els.copyRedirect.textContent = 'Đã chép ✓';
      setTimeout(() => { els.copyRedirect.textContent = 'Sao chép'; }, 1800);
    };
    const fallback = () => {
      const range = document.createRange();
      range.selectNodeContents(els.redirectUriHint);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      try {
        if (document.execCommand('copy')) done();
        else toast('Không chép được tự động — dòng đã được bôi đen, bấm Ctrl+C nhé');
      } catch {
        toast('Không chép được tự động — dòng đã được bôi đen, bấm Ctrl+C nhé');
      }
    };
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(fallback);
    } else {
      fallback();
    }
  }

  /* ---------------------------------------------------- the listener's lyrics */

  function showCustomError(message) {
    els.customError.textContent = message || '';
    els.customError.hidden = !message;
  }

  function armDeleteReset() {
    state.deleteArmed = false;
    clearTimeout(state.deleteTimer);
    els.customDelete.textContent = 'Xoá lời đã thêm';
  }

  function openCustomEditor() {
    const t = state.track;
    if (!t || t.unidentified) return;
    els.customOverlay.hidden = false;
    showCustomError('');
    armDeleteReset();
    els.customTitle.textContent = state.lyrics && state.lyrics.custom ? 'Sửa lời của bạn' : 'Thêm lời của bạn';
    els.customTrack.textContent = `${t.title || ''}${t.artist ? ' — ' + t.artist : ''}`;
    state.customTarget = { title: t.title || '', artist: t.artist || '' };
    els.customText.value = '';
    els.customDelete.hidden = true;
    state.editingCustomKey = null;
    const params = new URLSearchParams();
    if (state.lyrics && state.lyrics.customKey) params.set('key', state.lyrics.customKey);
    else {
      params.set('artist', t.artist || '');
      params.set('title', t.title || '');
    }
    fetch('/api/custom?' + params.toString(), { cache: 'no-store' })
      .then((r) => r.json())
      .then((data) => {
        const entry = data && data.entry;
        if (entry) {
          state.editingCustomKey = entry.key;
          els.customText.value = entry.text || '';
          els.customDelete.hidden = false;
          els.customTitle.textContent = 'Sửa lời của bạn';
        }
      })
      .catch(() => { /* adding new lyrics stays possible */ })
      .finally(() => setTimeout(() => els.customText.focus(), 40));
  }

  function closeCustomEditor() {
    els.customOverlay.hidden = true;
    armDeleteReset();
  }

  function saveCustomLyrics(event) {
    event.preventDefault();
    showCustomError('');
    const text = els.customText.value.trim();
    if (!text) {
      showCustomError('Chưa có lời để lưu. Dán lời bài hát vào ô trên đã nhé.');
      els.customText.focus();
      return;
    }
    const t = state.customTarget || state.track || {};
    const payload = state.editingCustomKey
      ? { key: state.editingCustomKey, text }
      : { title: t.title || '', artist: t.artist || '', text };
    els.customSave.disabled = true;
    els.customSave.textContent = 'Đang lưu…';
    fetch('/api/custom', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
      .then((r) => r.json())
      .then((data) => {
        if (!data || !data.ok) {
          showCustomError((data && data.error) || 'Không lưu được lời.');
          return;
        }
        closeCustomEditor();
        toast('Đã lưu lời của bạn');
        loadLyrics(true);
      })
      .catch(() => showCustomError('Không lưu được. Kiểm tra app còn đang chạy không.'))
      .finally(() => {
        els.customSave.disabled = false;
        els.customSave.textContent = 'Lưu lời';
      });
  }

  function deleteCustomLyrics() {
    if (!state.editingCustomKey) return;
    if (!state.deleteArmed) {
      state.deleteArmed = true;
      els.customDelete.textContent = 'Bấm lần nữa để xoá';
      clearTimeout(state.deleteTimer);
      state.deleteTimer = setTimeout(armDeleteReset, 3500);
      return;
    }
    const key = state.editingCustomKey;
    fetch('/api/custom/delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ key }),
    })
      .then((r) => r.json())
      .then((data) => {
        if (!data || !data.ok) {
          showCustomError('Không xoá được lời.');
          return;
        }
        closeCustomEditor();
        toast('Đã xoá lời của bạn');
        loadLyrics(true);
      })
      .catch(() => showCustomError('Không xoá được. Kiểm tra app còn đang chạy không.'));
  }

  /* ----------------------------------------------------------- now playing */

  async function pollNow() {
    if (document.hidden) return;
    try {
      const res = await fetch(`/api/now?source=${encodeURIComponent(state.source)}`, { cache: 'no-store' });
      if (!res.ok) throw new Error('http');
      const data = await res.json();
      const prevStatus = state.status || {};
      if (data.sources) {
        state.status = data.sources;
        document.body.classList.toggle('platform-android', state.status.platform === 'android');
        renderSourceHints();
        if (!els.settingsOverlay.hidden) updateAndroidSettings(state.status);
      }
      maybeRefreshIdle(prevStatus);
      state.available = data.available || [];
      state.chosen = data.chosen || null;
      syncSourceOptions(state.available, state.chosen);
      renderSourcesPanel();
      applyTrack(data.track || null);
    } catch {
      els.nowBadgeText.textContent = 'Không kết nối được máy chủ';
    }
  }

  function applyTrack(track) {
    if (!track) {
      state.liveTrack = null;
      if (state.pinned) return;
      if (!state.idleRendered) {
        resetView();
        renderIdle();
      }
      return;
    }

    const key = trackKey(track);
    state.liveTrack = track;

    if (state.pinned) {
      if (key !== state.lastTrackKey) {
        state.lastTrackKey = key;
        toast(`Đang phát: ${displayTitleFor(track)}`, 'Chuyển', unpin);
      }
      return;
    }

    const changed = key !== state.lastTrackKey;
    state.lastTrackKey = key;
    state.track = track;
    state.idleRendered = false;
    state.basePosition = typeof track.position === 'number' ? track.position : null;
    state.baseAt = performance.now();
    state.playing = !!track.isPlaying;

    if (changed) {
      // a new track: playlist info / offsets belong to the previous one
      state.playlist = null;
      state.segmentLoading = false;
      state.lyricsKey = null;
      if (track.unidentified) {
        // the player did not tell us which song this is: no lyrics lookup
        state.offset = 0;
        renderOffset();
        renderTrack();
        renderUnidentified();
      } else {
        addRecent(track);
        state.offset = loadOffset(track);
        renderOffset();
        renderTrack();
        loadLyrics();
      }
    } else {
      renderPlayState();
    }
  }

  function displayTitleFor(t) {
    if (!t) return 'Không rõ tên bài';
    if (t.unidentified) return `Nhạc từ ${t.site || 'trình duyệt'} (chưa rõ bài)`;
    return t.title || 'Không rõ tên bài';
  }

  function hueFor(text) {
    let h = 0;
    for (let i = 0; i < (text || '').length; i++) h = (h * 31 + (text || '').charCodeAt(i)) % 360;
    return h;
  }

  function updateCustomButton() {
    const t = state.track;
    const show = !!(t && !state.idleRendered && !t.unidentified);
    els.customBtn.hidden = !show;
    els.customBtn.textContent = state.lyrics && state.lyrics.custom ? 'Sửa lời của bạn' : 'Thêm lời của bạn';
  }

  function renderUnidentified() {
    const t = state.track;
    if (!t) return;
    state.lyrics = null;
    state.lines = [];
    state.activeIndex = -1;
    state.customKey = null;
    state.syncMode = null;
    state.clickSync = false;
    state.playlist = null;
    state.segmentLoading = false;
    state.lyricsKey = null;
    hideLiveNotice();
    els.providerText.textContent = '';
    if (els.versionBtn) els.versionBtn.hidden = true;
    els.stageTools.hidden = true;
    els.lyrics.className = 'lyrics';
    els.lyrics.innerHTML = '';
    updateCustomButton();
    if (isAndroid()) {
      renderLyricsEmpty({
        icon: '🎙️',
        title: `Không lấy được tên bài từ ${t.site || 'trình duyệt'}`,
        text: 'Trang này không gửi tên bài và ca sĩ cho điện thoại. Bấm “Nghe bằng micro” — đưa máy lại gần loa khoảng 8 giây để Lời bài hát đoán tên bài và tìm lời. Cần token AudD trong Cài đặt.',
        actions: [
          { label: 'Nghe bằng micro', run: () => openMic(), primary: true },
          { label: 'Tìm bài thủ công', run: () => openSearch('') },
        ],
      });
    } else {
      renderLyricsEmpty({
        icon: '🎙️',
        title: `Không lấy được tên bài từ ${t.site || 'trình duyệt'}`,
        text: 'Trang này không gửi tên bài và ca sĩ cho Windows. Bấm “Nghe trực tiếp từ máy” — app thu 8 giây âm thanh đang phát trên chính máy này (không dùng micro) rồi tự tìm lời. Nếu âm thanh phát từ thiết bị khác, hãy dùng “Nghe bằng micro”. Cần token AudD trong Cài đặt.',
        actions: [
          { label: 'Nghe trực tiếp từ máy', run: () => openSystemListen(), primary: true },
          { label: 'Nghe bằng micro', run: () => openMic() },
          { label: 'Tìm bài thủ công', run: () => openSearch('') },
        ],
      });
    }
    updateCustomButton();
  }

  function resetView() {
    closeVersionPicker();
    state.track = null;
    state.lyrics = null;
    state.lines = [];
    state.activeIndex = -1;
    state.customKey = null;
    state.lastTrackKey = null;
    state.lyricsKey = null;
    state.basePosition = null;
    state.playing = false;
    state.syncMode = null;
    state.clickSync = false;
    state.playlist = null;
    state.segmentLoading = false;
  }

  function renderIdle() {
    state.idleRendered = true;
    state.playlist = null;
    state.segmentLoading = false;
    closeVersionPicker();
    hideLiveNotice();
    els.lyrics.className = 'lyrics';
    els.nowCard.classList.remove('playing');
    const s = state.status || {};
    const android = s.platform === 'android';
    els.nowBadgeText.textContent = android ? 'Sẵn sàng cùng bạn' : 'Đang chờ nhạc…';
    els.trackTitle.textContent = android ? 'Nghe bài gì, hát bài đó' : 'Chưa có bài nào';
    els.trackArtist.textContent = android
      ? 'Bấm micro để biết tên bài đang phát quanh bạn, hoặc tìm bài hát để xem lời và hát theo.'
      : 'Mở một app nhạc trên máy này, hoặc kết nối Spotify để nghe từ thiết bị khác.';
    els.coverImg.hidden = true;
    els.coverImg.removeAttribute('src');
    els.coverFallback.hidden = false;
    els.coverFallback.style.background = '';
    els.coverFallback.innerHTML = logoTileHtml();
    els.progressWrap.hidden = true;
    els.bg.classList.remove('has-art');
    els.stageSub.textContent = '';
    els.providerText.textContent = '';
    if (els.versionBtn) els.versionBtn.hidden = true;
    els.stageTools.hidden = true;
    els.unpinBtn.hidden = true;
    updateCustomButton();
    document.title = 'Lời bài hát';

    els.lyrics.className = 'lyrics';
    els.lyrics.innerHTML = '';
    state.lines = [];
    syncOverlay();
    if (android) {
      const access = !!s.notificationAccess;
      const connected = !access || s.mediaConnected !== false;
      const actions = [
        { label: 'Nghe & đoán bài', run: () => openMic(), primary: true },
        { label: 'Tìm bài hát', run: () => openSearch('') },
      ];
      if ((!access || !connected) && window.LoiHooks) {
        actions.push({
          label: access ? 'Cấp lại quyền tự nhận nhạc' : 'Tự nhận nhạc đang phát',
          run: () => window.LoiHooks.openNotificationAccess(),
        });
      }
      renderLyricsEmpty({
        icon: '🎤',
        title: 'Nghe bài gì, hát bài đó',
        text: !access
          ? 'Bấm “Nghe & đoán bài” để Lời bài hát nhận ra bài đang phát quanh bạn (cần token AudD trong Cài đặt), hoặc “Tìm bài hát” để tra lời thật nhanh. Bật “Tự nhận nhạc đang phát” để Lời bài hát tự hiện lời khi bạn phát nhạc trên điện thoại — chỉ đọc app nhạc & trình duyệt, không đọc tin nhắn hay mạng xã hội.'
          : (connected
            ? 'Phát nhạc trên Spotify, YouTube Music… Lời bài hát sẽ tự hiện lời bài đang phát (chỉ đọc app nhạc & trình duyệt, không đọc tin nhắn hay mạng xã hội). Hoặc bấm micro để đoán bài đang phát quanh bạn, hay tìm bài hát để hát theo.'
            : 'Quyền truy cập thông báo đã cấp nhưng dịch vụ đọc nhạc chưa kết nối (thường gặp sau khi cài đè bản mới). Bấm “Cấp lại quyền tự nhận nhạc”, tắt rồi bật lại “Lời bài hát” trong danh sách Truy cập thông báo để tự hiện lời khi phát nhạc.'),
        actions,
      });
    } else {
      renderLyricsEmpty({
        icon: '♪',
        title: 'Chờ một bài hát…',
        text: 'Khi bạn phát nhạc, lời bài hát sẽ hiện ở đây. Hoặc tìm một bài bất kỳ bằng nút tìm kiếm.',
        action: { label: 'Tìm bài hát', run: () => openSearch('') },
      });
    }
  }

  function badgeText(t) {
    if (state.pinned) return 'Đang xem';
    const bits = [];
    if (t.source === 'spotify') bits.push('Spotify');
    else if (t.source === 'lastfm') bits.push('Last.fm');
    else bits.push(t.app || 'Máy này');
    if (t.device && t.source === 'spotify') bits.push(t.device);
    if (!t.isPlaying) bits.push(t.source === 'lastfm' ? 'vừa phát' : 'đã dừng');
    return bits.join(' • ') || 'Đang phát';
  }

  function renderTrack() {
    const t = state.track;
    if (!t) return;
    renderPlayState();
    if (t.unidentified) {
      els.trackTitle.textContent = `Đang phát từ ${t.site || 'trình duyệt'}`;
      els.trackArtist.textContent = isAndroid()
        ? 'Trang này không gửi tên bài và ca sĩ cho điện thoại. Bấm “Nghe bằng micro” hoặc tìm bài thủ công.'
        : 'Trang này không gửi tên bài và ca sĩ cho Windows. Bấm “Nghe trực tiếp từ máy” để nhận diện bằng âm thanh đang phát trên máy.';
    } else {
      els.trackTitle.textContent = t.title || 'Không rõ tên bài';
      els.trackArtist.textContent = [t.artist || 'Không rõ nghệ sĩ', t.album && t.album !== t.title ? t.album : '']
        .filter(Boolean)
        .join(' • ');
    }

    if (t.art && !t.unidentified) {
      els.coverImg.src = t.art;
      els.coverImg.hidden = false;
      els.coverFallback.hidden = true;
      els.bg.style.backgroundImage = `url("${t.art}")`;
      els.bg.classList.add('has-art');
    } else {
      els.coverImg.hidden = true;
      els.coverImg.removeAttribute('src');
      els.coverFallback.hidden = false;
      els.coverFallback.innerHTML = logoTileHtml();
      const hue = hueFor((t.title || '') + (t.artist || ''));
      els.coverFallback.style.background =
        `radial-gradient(120% 120% at 15% 0%, hsla(${hue}, 85%, 70%, .55), transparent 60%),` +
        `radial-gradient(120% 120% at 100% 100%, hsla(${(hue + 70) % 360}, 85%, 62%, .42), transparent 58%),` +
        `linear-gradient(150deg, hsl(${hue}, 30%, 17%), hsl(${(hue + 40) % 360}, 35%, 9%))`;
      els.bg.style.backgroundImage = '';
      els.bg.classList.remove('has-art');
    }

    document.title = displayTitleFor(t) + ' • Lời bài hát';
    els.stageSub.textContent = t.unidentified ? `${t.site || 'Trình duyệt'} · chưa rõ bài` : (t.title || '');
    els.unpinBtn.hidden = !state.pinned;
    updateCustomButton();
    updateProgressUI();
  }

  function renderPlayState() {
    const t = state.track;
    if (!t) return;
    const playing = !!t.isPlaying && !state.pinned;
    els.nowCard.classList.toggle('playing', playing);
    els.nowBadgeText.textContent = badgeText(t);
  }

  /* --------------------------------------------------------------- lyrics */

  function showLyricsSkeleton() {
    els.lyrics.className = 'lyrics';
    els.lyrics.innerHTML = '';
    const widths = [72, 54, 63, 80, 47, 68, 58, 75, 50];
    for (const w of widths) {
      const div = document.createElement('div');
      div.className = 'line skeleton';
      div.style.width = w + '%';
      els.lyrics.append(div);
    }
  }

  function renderLyricsEmpty({ icon, title, text, action, actions }) {
    const wrap = document.createElement('div');
    wrap.className = 'empty';
    const ic = document.createElement('div');
    ic.className = 'empty-icon';
    ic.textContent = icon;
    const h = document.createElement('h3');
    h.textContent = title;
    const p = document.createElement('p');
    p.textContent = text;
    wrap.append(ic, h, p);
    const all = actions || (action ? [action] : []);
    if (all.length) {
      const row = document.createElement('div');
      row.className = 'empty-actions';
      for (const act of all) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'chip-btn' + (act.primary ? ' chip-primary' : '');
        btn.textContent = act.label;
        btn.addEventListener('click', act.run);
        row.append(btn);
      }
      wrap.append(row);
    }
    els.lyrics.append(wrap);
  }

  async function loadLyrics(fresh = false) {
    const t = state.track;
    if (!t) return;
    const savedPick = savedVersionId(t);
    const key = trackKey(t) + (t.lyricsId ? `#${t.lyricsId}` : '') + (savedPick ? `@${savedPick}` : '');
    state.lyricsKey = key;
    state.lyrics = null;
    state.lines = [];
    state.activeIndex = -1;
    state.syncMode = null;
    state.clickSync = false;
    state.customKey = null;
    closeVersionPicker();
    hideLiveNotice();
    els.providerText.textContent = '';
    if (els.versionBtn) els.versionBtn.hidden = true;
    els.stageTools.hidden = true;
    updateCustomButton();
    showLyricsSkeleton();

    const params = new URLSearchParams();
    if (t.lyricsId) {
      params.set('id', String(t.lyricsId));
    } else if (t.neId) {
      // search result found through the NetEase lyric index (not on LRCLIB)
      params.set('ne', String(t.neId));
      params.set('artist', t.artist || '');
      params.set('title', t.title || '');
      if (t.album) params.set('album', t.album);
      if (t.duration) params.set('duration', String(Math.round(t.duration)));
      if (fresh) params.set('fresh', '1');
    } else {
      params.set('artist', t.artist || '');
      params.set('title', t.title || '');
      if (t.album) params.set('album', t.album);
      if (t.duration) params.set('duration', String(Math.round(t.duration)));
      if (fresh) params.set('fresh', '1');
      if (savedPick) params.set('prefer', savedPick);
      // the live playhead lets the server pick the right chapter of a YouTube
      // playlist/compilation video (and advance to the next song automatically)
      if (!state.pinned) {
        const pos = currentPosition();
        if (typeof pos === 'number' && isFinite(pos)) params.set('position', String(Math.max(0, Math.round(pos))));
      }
    }

    try {
      const res = await fetch('/api/lyrics?' + params.toString(), { cache: 'no-store' });
      const data = await res.json();
      if (state.lyricsKey !== key) return;
      const pl = data && data.playlist;
      state.playlist = pl ? { ...pl, trackKey: key } : null;
      if (state.playlist) {
        // lyric timestamps start at 0 for each song in a playlist video, while
        // the playhead runs on the video's timeline: shift by the chapter start
        state.offset = loadOffset(t) - playlistShift();
        renderOffset();
      }
      state.lyrics = data && data.found ? data : null;
      renderLyrics();
    } catch {
      if (state.lyricsKey !== key) return;
      state.lyrics = null;
      state.playlist = null;
      renderLyrics();
    } finally {
      if (state.lyricsKey === key) state.segmentLoading = false;
    }
  }

  function hideLiveNotice() {
    els.liveNotice.hidden = true;
    els.liveNotice.classList.remove('is-info');
    els.liveNoticeText.textContent = '';
    els.liveNoticeActions.innerHTML = '';
  }

  function addNoticeButton(label, onClick) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'chip-btn';
    btn.textContent = label;
    btn.addEventListener('click', onClick);
    els.liveNoticeActions.append(btn);
  }

  function showLiveNotice(mode) {
    const data = state.lyrics || {};
    const diffSec = Math.abs(Math.round(Number(data.durationDiff) || 0));
    els.liveNotice.hidden = false;
    els.liveNotice.classList.toggle('is-info', mode === 'live-ok' || mode === 'playlist');
    els.liveNoticeText.textContent = '';
    els.liveNoticeActions.innerHTML = '';
    const findOther = () => openSearch(state.track ? `${state.track.title} ${state.track.artist}`.trim() : '');
    const versions = Array.isArray(data.versions) ? data.versions : [];
    const hasVersions = versions.length >= 2;
    if (mode === 'plain') {
      els.liveNoticeText.textContent = data.live
        ? `🎤 Bản live khác bản thu${diffSec ? ` (~${diffSec}s)` : ''} nên lời không đồng bộ theo nhịp — đang hiện lời không tô sáng.`
        : `⏱️ Bản lời lệch thời lượng${diffSec ? ` ~${diffSec}s` : ''} so với bản đang phát nên có thể không khớp nhịp — đang hiện lời không tô sáng.`;
      addNoticeButton('Vẫn bật đồng bộ', () => { state.syncMode = 'sync'; renderLyrics(); });
      if (hasVersions) addNoticeButton('Đổi bản lời', openVersionPicker);
      addNoticeButton('Tìm bản khác', findOther);
    } else if (mode === 'sync') {
      els.liveNoticeText.textContent = data.live
        ? '🎤 Đang đồng bộ theo bản thu — bản live thường biến tấu nên có thể lệch nhịp. Bấm vào câu đang hát để khớp lại từ câu đó.'
        : `⏱️ Đang đồng bộ theo bản lời — thời lượng lệch${diffSec ? ` ~${diffSec}s` : ''} nên có thể lệch nhịp. Bấm vào câu đang hát để khớp lại từ câu đó.`;
      addNoticeButton('Tắt đồng bộ', () => { state.syncMode = 'plain'; renderLyrics(); });
      if (hasVersions) addNoticeButton('Đổi bản lời', openVersionPicker);
      addNoticeButton('Tìm bản khác', findOther);
    } else if (mode === 'live-ok') {
      els.liveNoticeText.textContent = '🎤 Đã khớp đúng bản live — lời đồng bộ theo chính bản thu live này.';
    } else if (mode === 'playlist') {
      const pl = state.playlist || {};
      const song = [pl.song, pl.artist].filter(Boolean).join(' — ');
      els.liveNoticeText.textContent = `📺 Video danh sách nhạc (${pl.total || 0} bài) — đang ở phân đoạn ${(pl.index || 0) + 1}/${pl.total || 0}: “${song || pl.label || ''}” · ${fmtTime(pl.start || 0)}–${fmtTime(pl.end || 0)}. Lời tự chuyển khi video sang bài kế tiếp.`;
    } else if (mode === 'low') {
      els.liveNoticeText.textContent = '⚠️ Bản lời này có vẻ thiếu hoặc lệch nhịp so với bài đang phát — nên chọn bản đầy đủ hơn nếu có.';
      if (hasVersions) addNoticeButton('Đổi bản lời', openVersionPicker);
      addNoticeButton('Tìm bản khác', findOther);
    }
  }

  // Tap-to-sync, for every synced track and for live versions: clicking a line
  // makes that line the one being sung right now, by shifting the saved offset
  // for this track (or for this playlist segment).
  function resyncFromLine(event) {
    if (!state.clickSync || state.pinned || !state.track) return;
    const el = event.target.closest('.line');
    if (!el || !el.dataset.time) return;
    if (window.getSelection && String(window.getSelection()).length > 0) return; // selecting text, not tapping
    const pos = currentPosition();
    if (pos == null) return;
    const lineTime = Number(el.dataset.time);
    // effective offset (playhead -> lyric clock) and the user's own nudge on
    // top of the chapter start (stored value)
    const eff = Math.round((lineTime - pos) * 10) / 10;
    state.offset = eff;
    saveOffset(offsetKey(state.track), Math.round((eff + playlistShift()) * 10) / 10);
    renderOffset();
    const idx = state.lines.indexOf(el);
    els.lyrics.querySelectorAll('.line.active').forEach((ln) => ln.classList.remove('active'));
    state.activeIndex = -1;
    state.userScrolledAt = 0;
    setActiveLine(idx);
    const text = el.textContent.trim();
    toast(`Đã khớp lời từ câu: “${text.slice(0, 36)}${text.length > 36 ? '…' : ''}”`);
  }

  function renderLyrics() {
    els.lyrics.className = 'lyrics';
    els.lyrics.innerHTML = '';
    state.lines = [];
    state.activeIndex = -1;
    state.clickSync = false;
    hideLiveNotice();
    if (els.versionBtn) els.versionBtn.hidden = true;
    const data = state.lyrics;
    const pl = state.playlist;

    if (!data) {
      els.stageTools.hidden = true;
      els.providerText.textContent = '';
      state.customKey = null;
      if (pl) {
        // playlist video, but the song playing right now has no lyrics yet
        showLiveNotice('playlist');
        const segSong = [pl.song, pl.artist].filter(Boolean).join(' — ');
        renderLyricsEmpty({
          icon: '🎵',
          title: 'Chưa có lời cho bài đang phát trong video',
          text: `Video là danh sách nhạc (${pl.total} bài). Đang ở phân đoạn ${pl.index + 1}: “${segSong || pl.label}” (${fmtTime(pl.start)}–${fmtTime(pl.end)}). Kho LRCLIB chưa có lời cho bài này — bạn có thể thử lại, tìm bài khác hoặc tra trên web.`,
          actions: [
            { label: 'Thử lại', run: () => loadLyrics(true), primary: true },
            { label: 'Tìm bài khác', run: () => openSearch(`${pl.song || ''} ${pl.artist || ''}`.trim()) },
            {
              label: 'Tra trên Google',
              run: () => window.open('https://www.google.com/search?q=' + encodeURIComponent(`${pl.song || ''} ${pl.artist || ''} lyrics`.trim()), '_blank', 'noopener'),
            },
          ],
        });
        updateCustomButton();
        syncOverlay();
        return;
      }
      const t = state.track || {};
      const webQuery = `${t.title || ''} ${t.artist || ''} lyrics`.trim();
      // A title can be wrong or not a song at all (a TikTok/Facebook video
      // caption, a page heading, a podcast...). Listening to the actual audio
      // is the reliable fallback, so offer it right here.
      const listenAction = isAndroid()
        ? { label: 'Nghe bằng micro', run: () => openMic() }
        : { label: 'Nghe trực tiếp từ máy', run: () => openSystemListen() };
      renderLyricsEmpty({
        icon: '🔎',
        title: 'Chưa tìm thấy lời cho bài này',
        text: 'Kho LRCLIB chưa có lời cho bài này (thường gặp ở bài mới phát hành), hoặc tên bài không đúng — ví dụ nhạc trong video TikTok, Facebook chỉ gửi mô tả video thay vì tên bài. Bạn có thể nghe trực tiếp để Lời bài hát đoán đúng bài đang phát, tự thêm lời, thử lại, tìm bản khác hoặc tra trên web.',
        actions: [
          { ...listenAction, primary: true },
          { label: 'Thêm lời của bạn', run: () => openCustomEditor() },
          { label: 'Thử lại', run: () => loadLyrics(true) },
          { label: 'Tìm bản khác', run: () => openSearch(`${t.title || ''} ${t.artist || ''}`.trim()) },
          {
            label: 'Tra trên Google',
            run: () => window.open('https://www.google.com/search?q=' + encodeURIComponent(webQuery), '_blank', 'noopener'),
          },
        ],
      });
      updateCustomButton();
      syncOverlay();
      return;
    }

    state.customKey = data.customKey || null;

    if (data.instrumental) {
      els.providerText.textContent = data.provider || '';
      els.stageTools.hidden = true;
      renderLyricsEmpty({
        icon: '♪',
        title: 'Nhạc không lời',
        text: 'Bài này là instrumental nên không có lời để hiện.',
        action: null,
      });
      updateCustomButton();
      syncOverlay();
      return;
    }

    const lines = data.synced ? parseLrc(data.synced) : [];
    // A live take, edited video or sped-up clip can differ noticeably in
    // duration from the lyrics entry: fixed timestamps would highlight the
    // wrong lines, so default to plain lyrics with a notice and let the
    // listener opt in to syncing / re-sync by tapping a line.
    const syncMismatch = !!(lines.length && data.syncReliable === false);
    const plainMode = lines.length && syncMismatch && state.syncMode !== 'sync';
    // Tap-to-sync: whenever the playhead is known, clicking any line re-aligns
    // the lyrics from that line (not only for live versions).
    const canTapSync = !state.pinned && currentPosition() != null;

    if (lines.length && !plainMode) {
      state.clickSync = canTapSync;
      const frag = document.createDocumentFragment();
      for (const line of lines) {
        const div = document.createElement('div');
        div.className = 'line';
        div.textContent = line.text;
        div.dataset.time = String(line.t);
        if (state.clickSync) div.title = 'Bấm để khớp lời từ câu này';
        frag.append(div);
      }
      els.lyrics.append(frag);
      state.lines = [...els.lyrics.children];
      els.stageTools.hidden = false;
      els.lyrics.classList.toggle('no-sync', state.pinned || state.basePosition == null);
      els.lyrics.classList.toggle('click-sync', state.clickSync);
      renderOffset();
      els.lyrics.scrollTop = 0;
      if (pl) showLiveNotice('playlist');
      else if (syncMismatch) showLiveNotice('sync');
      else if (data.live && data.liveVersion) showLiveNotice('live-ok');
      else if (data.lowQuality) showLiveNotice('low');
    } else {
      els.lyrics.classList.add('plain');
      els.lyrics.textContent = data.plain || stripLrc(data.synced) || 'Không có nội dung lời.';
      els.stageTools.hidden = true;
      if (pl) showLiveNotice('playlist');
      else if (plainMode) showLiveNotice('plain');
      else if (data.lowQuality) showLiveNotice('low');
    }

    let provider = data.provider ? `Lời từ ${data.provider}` : '';
    if (data.provider === 'NetEase') provider += ' · nguồn phụ';
    if (data.confidence === 'medium') provider += ' · khớp theo tên bài + thời lượng';
    const versions = Array.isArray(data.versions) ? data.versions : [];
    if (versions.length >= 2) {
      const selV = versions.find((v) => v.selected) || versions[0];
      if (selV) provider += ` · ${versionLabel(selV)}${selV.lines ? `, ${selV.lines} câu` : ''}`;
    }
    els.providerText.textContent = provider;
    if (els.versionBtn) {
      els.versionBtn.hidden = versions.length < 2;
      els.versionBtn.textContent = `Đổi bản lời (${versions.length})`;
    }
    els.unpinBtn.hidden = !state.pinned;
    updateCustomButton();
    syncOverlay();
  }

  function findActiveLine(time) {
    const lines = state.lines;
    let lo = 0;
    let hi = lines.length - 1;
    let ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      const t = Number(lines[mid].dataset.time);
      if (t <= time + 0.12) {
        ans = mid;
        lo = mid + 1;
      } else {
        hi = mid - 1;
      }
    }
    return ans;
  }

  function scrollLineIntoView(el) {
    const container = els.lyrics;
    const target = el.offsetTop - container.clientHeight * 0.38 + el.clientHeight / 2;
    container.scrollTo({ top: Math.max(0, target), behavior: 'smooth' });
  }

  function setActiveLine(idx) {
    const prev = state.activeIndex;
    if (prev >= 0 && state.lines[prev]) state.lines[prev].classList.remove('active');
    state.activeIndex = idx;
    if (idx < 0 || !state.lines[idx]) { syncOverlay(); return; }
    state.lines[idx].classList.add('active');
    els.lyrics.classList.remove('no-sync');
    for (let i = 0; i < state.lines.length; i++) {
      state.lines[i].classList.toggle('past', i < idx);
    }
    if (Date.now() - state.userScrolledAt > 4000) scrollLineIntoView(state.lines[idx]);
    syncOverlay();
  }

  /* ------------------------------------------------------------- progress */

  function updateProgressUI() {
    const t = state.track;
    if (!t || state.pinned || t.position == null || !t.duration) {
      els.progressWrap.hidden = true;
      return;
    }
    const pos = Math.min(Math.max(currentPosition() ?? 0, 0), t.duration);
    els.progressWrap.hidden = false;
    els.progressFill.style.width = ((pos / t.duration) * 100).toFixed(2) + '%';
    const ps = fmtTime(pos);
    if (els.posText.textContent !== ps) els.posText.textContent = ps;
    const ds = fmtTime(t.duration);
    if (els.durText.textContent !== ds) els.durText.textContent = ds;
  }

  function tick() {
    if (!state.pinned && state.lines.length) {
      const pos = currentPosition();
      if (pos != null) {
        const idx = findActiveLine(pos + state.offset);
        if (idx !== state.activeIndex) setActiveLine(idx);
      }
    }
    // A YouTube playlist/compilation is playing: when the video reaches the
    // next chapter, ask the server for that song's lyrics.
    if (!state.pinned && state.playlist && !state.segmentLoading && state.playlist.trackKey === state.lyricsKey) {
      const pos = currentPosition();
      if (pos != null && state.track && !state.track.unidentified) {
        const at = Math.round(pos);
        // forward to the next chapter, or back when the listener seeks/replays
        if (at >= state.playlist.end || at < state.playlist.start - 1) {
          state.segmentLoading = true;
          loadLyrics();
        }
      }
    }
    updateProgressUI();
    requestAnimationFrame(tick);
  }

  /* --------------------------------------------------------------- offset */

  function offsets() {
    try {
      return JSON.parse(localStorage.getItem(LS.offsets)) || {};
    } catch {
      return {};
    }
  }

  // Each song inside a YouTube playlist keeps its own offset. Stored offsets
  // are the listener's nudge relative to the start of the song (0.0s default);
  // state.offset is the effective value applied to the video's playhead.
  function playlistShift() {
    if (state.playlist && state.playlist.trackKey === state.lyricsKey && typeof state.playlist.start === 'number') {
      return state.playlist.start;
    }
    return 0;
  }

  function offsetKey(t) {
    const base = trackKey(t);
    if (state.playlist && state.playlist.trackKey === state.lyricsKey && typeof state.playlist.index === 'number') {
      // "p2-": versioned key so offsets saved by older builds (which were
      // relative to the video timeline) are not mixed up with segment nudges
      return `${base}#p2-${state.playlist.index}`;
    }
    return base;
  }

  function loadOffset(t) {
    const value = offsets()[offsetKey(t)];
    return typeof value === 'number' ? value : 0;
  }

  function saveOffset(key, value) {
    const map = offsets();
    map[key] = value;
    localStorage.setItem(LS.offsets, JSON.stringify(map));
  }

  function renderOffset() {
    const shown = state.offset + playlistShift();
    els.offsetLabel.textContent = `${shown > 0 ? '+' : ''}${shown.toFixed(1)}s`;
  }

  function setOffset(value) {
    if (!state.lines.length) return;
    state.offset = Math.round(value * 10) / 10;
    if (state.track) saveOffset(offsetKey(state.track), Math.round((state.offset + playlistShift()) * 10) / 10);
    renderOffset();
    state.activeIndex = -1;
    els.lyrics.querySelectorAll('.line.active').forEach((el) => el.classList.remove('active'));
  }

  /* --------------------------------------------------------------- recent */

  function getRecent() {
    try {
      return JSON.parse(localStorage.getItem(LS.recent)) || [];
    } catch {
      return [];
    }
  }

  function addRecent(track) {
    if (!track.title || track.unidentified) return;
    // album art is only kept when it is light (URL or small data URL) so the
    // recent list can show thumbnails without bloating localStorage
    const art = track.art && (track.art.startsWith('http') || track.art.length < 30000) ? track.art : null;
    const item = {
      title: track.title,
      artist: track.artist || '',
      album: track.album || '',
      duration: track.duration || null,
      art,
      lyricsId: track.lyricsId || null,
      neId: track.neId || null,
      at: Date.now(),
    };
    const list = [item, ...getRecent().filter((x) =>
      (x.title || '').toLowerCase() !== (item.title || '').toLowerCase() ||
      (x.artist || '').toLowerCase() !== (item.artist || '').toLowerCase()
    )].slice(0, 8);
    try {
      localStorage.setItem(LS.recent, JSON.stringify(list));
    } catch {
      for (const entry of list) entry.art = null;
      try { localStorage.setItem(LS.recent, JSON.stringify(list)); } catch { /* ignore */ }
    }
    renderRecent();
  }

  function renderRecent() {
    const list = getRecent();
    els.recentPanel.hidden = list.length === 0;
    els.recentList.innerHTML = '';
    for (const item of list) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'recent-item';
      const thumb = document.createElement('span');
      thumb.className = 'recent-thumb';
      if (item.art) {
        const img = document.createElement('img');
        img.alt = '';
        img.loading = 'lazy';
        img.src = item.art;
        img.addEventListener('error', () => { img.remove(); thumb.innerHTML = logoTileHtml(); });
        thumb.append(img);
      } else {
        thumb.innerHTML = logoTileHtml();
      }
      const main = document.createElement('span');
      main.className = 'recent-main';
      const title = document.createElement('strong');
      title.textContent = item.title;
      const sub = document.createElement('span');
      sub.className = 'recent-sub';
      sub.textContent = item.artist || 'Không rõ nghệ sĩ';
      main.append(title, sub);
      btn.append(thumb, main);
      btn.title = `${item.title} — ${item.artist || 'Không rõ nghệ sĩ'}`;
      btn.addEventListener('click', () => pinTrack({ ...item, source: 'manual' }));
      els.recentList.append(btn);
    }
  }

  /* ---------------------------------------------------------------- pinning */

  function pinTrack(track) {
    state.pinned = { ...track, isPlaying: false };
    state.track = state.pinned;
    state.idleRendered = false; // a pinned song is a real track: show "Thêm lời của bạn" etc.
    state.segmentLoading = false;
    state.basePosition = null;
    state.lines = [];
    state.activeIndex = -1;
    state.offset = loadOffset(track);
    renderOffset();
    addRecent(state.pinned);
    renderTrack();
    loadLyrics();
    closeSearch();
    els.unpinBtn.hidden = false;
    els.stageSub.textContent = track.title || '';
  }

  function unpin() {
    state.pinned = null;
    state.playlist = null;
    state.segmentLoading = false;
    els.unpinBtn.hidden = true;
    const live = state.liveTrack;
    if (live) {
      state.track = live;
      state.lastTrackKey = trackKey(live);
      state.basePosition = typeof live.position === 'number' ? live.position : null;
      state.baseAt = performance.now();
      state.playing = !!live.isPlaying;
      state.offset = loadOffset(live);
      renderOffset();
      renderTrack();
      loadLyrics();
    } else {
      state.track = null;
      state.lastTrackKey = null;
      resetView();
      renderIdle();
    }
  }

  /* --------------------------------------------------------------- search */

  let searchSeq = 0;

  function openSearch(prefill = '') {
    els.searchOverlay.hidden = false;
    els.searchInput.value = prefill;
    els.searchInput.focus();
    els.searchInput.select();
    if (prefill.trim()) runSearch(prefill);
  }

  function closeSearch() {
    els.searchOverlay.hidden = true;
    els.searchResults.innerHTML = '';
  }

  /* ------------------------------------------------------- app updates */

  function updateDismissedVersion() {
    try { return localStorage.getItem(LS.updateDismissed) || ''; } catch { return ''; }
  }
  function dismissUpdateBanner() {
    const st = state.update;
    const v = st.info && st.info.latest;
    if (v) { try { localStorage.setItem(LS.updateDismissed, v); } catch { /* ignore */ } }
    if (els.updateBanner) els.updateBanner.hidden = true;
  }

  function updateUI() {
    const st = state.update;
    const info = st.info;
    const status = state.status || {};
    const current = status.version || (info && info.current) || '';
    if (els.appVersionNote) els.appVersionNote.textContent = current ? `— phiên bản ${current}` : '';
    const busyDownload = st.phase === 'downloading' || st.phase === 'checking' || st.phase === 'restarting';
    const pct = st.phase === 'installing' || st.phase === 'restarting' ? 100 : Math.max(0, Math.min(100, Number(st.percent) || 0));
    let text = '';
    if (st.phase === 'checking') text = 'Đang kiểm tra bản cập nhật…';
    else if (st.phase === 'downloading') text = `Đang tải bản cập nhật${info && info.latest ? ` v${info.latest}` : ''}… ${pct}%`;
    else if (st.phase === 'installing') text = st.message || 'Đang cài đặt bản cập nhật…';
    else if (st.phase === 'permission') text = st.message || 'Cần bật quyền cài đặt ứng dụng không rõ nguồn gốc.';
    else if (st.phase === 'restarting') text = 'Đang khởi động lại để hoàn tất cập nhật…';
    else if (st.phase === 'error') text = st.error || 'Cập nhật thất bại.';
    else if (info && info.ok && info.available) text = `Có bản mới v${info.latest} sẵn sàng cài đặt. Dữ liệu, kho lời và quyền đã cấp được giữ nguyên.`;
    else if (info && info.ok) text = `Bạn đang dùng bản mới nhất (${info.current}).`;
    else if (info && !info.ok) text = info.error || 'Không kiểm tra được bản cập nhật.';
    else text = 'Kiểm tra bản mới trên GitHub Releases.';
    if (els.updateStatusText) els.updateStatusText.textContent = text;

    if (els.updateProgressWrap) {
      const showBar = st.phase === 'downloading' || st.phase === 'installing' || st.phase === 'restarting';
      els.updateProgressWrap.hidden = !showBar;
      if (els.updateProgressFill) els.updateProgressFill.style.width = `${pct}%`;
      if (els.updateProgressLabel) els.updateProgressLabel.textContent = `${pct}%`;
    }
    if (els.updateCheckBtn) {
      els.updateCheckBtn.disabled = busyDownload;
      els.updateCheckBtn.textContent = info && info.ok && info.available ? 'Kiểm tra lại' : 'Kiểm tra cập nhật';
    }
    if (els.updateInstallBtn) {
      const available = !!(info && info.ok && info.available);
      const showInstall = available && !busyDownload;
      els.updateInstallBtn.hidden = !showInstall;
      els.updateInstallBtn.disabled = busyDownload;
      els.updateInstallBtn.textContent = st.phase === 'installing' ? 'Cài lại'
        : (st.phase === 'permission' ? 'Tiếp tục cài đặt'
          : (st.phase === 'error' ? 'Thử lại' : 'Cập nhật ngay'));
    }
    if (!els.updateBanner) return;
    const available = !!(info && info.ok && info.available);
    const dismissed = updateDismissedVersion();
    const showBanner = available && info.latest !== dismissed &&
      st.phase !== 'installing' && st.phase !== 'permission' && st.phase !== 'restarting' && st.phase !== 'error';
    if (showBanner) {
      els.updateBanner.hidden = false;
      if (st.phase === 'downloading') els.updateBannerText.textContent = `Đang tải bản cập nhật v${info.latest}… ${pct}%`;
      else if (st.phase === 'checking') els.updateBannerText.textContent = 'Đang kiểm tra bản cập nhật…';
      else els.updateBannerText.textContent = `Đã có bản mới v${info.latest} — cập nhật ngay, giữ nguyên dữ liệu và quyền đã cấp.`;
      if (els.updateBannerInstall) {
        els.updateBannerInstall.hidden = st.phase === 'downloading' || st.phase === 'checking';
        els.updateBannerInstall.disabled = busyDownload;
        els.updateBannerInstall.textContent = 'Cập nhật ngay';
      }
      if (els.updateBannerDismiss) els.updateBannerDismiss.hidden = st.phase === 'downloading' || st.phase === 'checking';
    } else {
      els.updateBanner.hidden = true;
    }
  }

  async function checkForUpdates(force = false) {
    const st = state.update;
    if (st.phase === 'downloading' || st.phase === 'installing' || st.phase === 'restarting') return;
    if (!force && Date.now() - st.lastCheck < 60 * 1000) { updateUI(); return; }
    st.phase = 'checking';
    updateUI();
    try {
      const res = await fetch('/api/update/check' + (force ? '?force=1' : ''), { cache: 'no-store' });
      const data = await res.json();
      st.lastCheck = Date.now();
      st.info = data && typeof data === 'object' ? data : { ok: false, current: (state.status && state.status.version) || '', error: 'Không kiểm tra được bản cập nhật.' };
      st.phase = 'idle';
      st.error = '';
    } catch {
      st.lastCheck = Date.now();
      st.info = { ok: false, current: (state.status && state.status.version) || '', error: 'Không kiểm tra được bản cập nhật.' };
      st.phase = 'idle';
      if (force) st.error = 'Không kiểm tra được bản cập nhật.';
    }
    updateUI();
  }

  function stopUpdateWatchdog() {
    const st = state.update;
    if (st.watch) { clearInterval(st.watch); st.watch = null; }
  }

  function handleUpdateStatus(info) {
    const st = state.update;
    const name = String((info && info.state) || '');
    st.lastNativeAt = Date.now();
    if (name !== 'downloading') stopUpdateWatchdog();
    if (name === 'downloading') {
      st.phase = 'downloading';
      st.percent = Number(info.percent) || 0;
      st.message = info.message || '';
    } else if (name === 'installing') {
      st.phase = 'installing';
      st.percent = 100;
      st.message = info.message || '';
      toast(st.message || 'Đang cài đặt bản cập nhật…');
    } else if (name === 'permission') {
      st.phase = 'permission';
      st.message = info.message || '';
      toast(st.message || 'Cần bật quyền cài đặt ứng dụng không rõ nguồn gốc.');
    } else if (name === 'error') {
      st.phase = 'error';
      st.error = info.message || 'Cập nhật thất bại.';
      toast(st.error);
    } else {
      st.phase = 'idle';
    }
    updateUI();
  }

  async function startUpdate() {
    const st = state.update;
    const info = st.info;
    if (!info || !info.ok || !info.available) return;
    if (st.phase === 'downloading' || st.phase === 'checking' || st.phase === 'restarting') return;
    if (isAndroid()) {
      if (!(window.LoiHooks && typeof window.LoiHooks.startUpdate === 'function')) {
        window.open(info.pageUrl || 'https://github.com/kayce310/loi-lyrics/releases/latest', '_blank', 'noopener');
        return;
      }
      st.phase = 'downloading';
      st.percent = 0;
      st.message = '';
      st.error = '';
      st.lastNativeAt = Date.now();
      updateUI();
      window.LoiHooks.startUpdate(info);
      // Nếu tầng native không gọi lại trạng thái (lỗi bất thường), mở lại
      // nút thử lại thay vì treo mãi ở trạng thái "đang tải".
      stopUpdateWatchdog();
      const startedAt = Date.now();
      st.watch = setInterval(() => {
        if (st.phase !== 'downloading') { stopUpdateWatchdog(); return; }
        if (Date.now() - (st.lastNativeAt || startedAt) > 45000) {
          stopUpdateWatchdog();
          st.phase = 'error';
          st.error = 'Không nhận được phản hồi từ trình cập nhật — hãy thử lại.';
          updateUI();
          toast(st.error);
        }
      }, 3000);
      return;
    }
    stopUpdateWatchdog();
    st.phase = 'downloading';
    st.percent = 0;
    st.message = '';
    st.error = '';
    updateUI();
    try {
      const res = await fetch('/api/update/install', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      const data = await res.json();
      if (!data.ok) {
        if (data.error === 'dev-mode') {
          st.phase = 'idle';
          st.error = data.message || 'Bản chạy từ mã nguồn — mở trang Releases để tải bản mới.';
          updateUI();
          toast(st.error);
          if (data.pageUrl) window.open(data.pageUrl, '_blank', 'noopener');
          return;
        }
        st.phase = 'error';
        st.error = data.message || 'Không bắt đầu được cập nhật.';
        updateUI();
        return;
      }
      await pollWindowsUpdate(info);
    } catch {
      st.phase = 'error';
      st.error = 'Không kết nối được máy chủ để cập nhật.';
      updateUI();
    }
  }

  async function pollWindowsUpdate(info) {
    const st = state.update;
    const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
    for (let i = 0; i < 900; i++) {
      await wait(600);
      let p = null;
      try {
        const r = await fetch('/api/update/progress', { cache: 'no-store' });
        p = await r.json();
      } catch { continue; }
      if (!p || !p.ok) continue;
      if (p.state === 'downloading') {
        st.phase = 'downloading';
        st.percent = Number(p.percent) || 0;
        updateUI();
        continue;
      }
      if (p.state === 'error') {
        st.phase = 'error';
        st.error = p.error || 'Tải bản cập nhật thất bại.';
        updateUI();
        return;
      }
      if (p.state === 'ready') {
        st.phase = 'installing';
        st.percent = 100;
        st.message = 'Đang chuẩn bị cài đặt…';
        updateUI();
        try {
          const r2 = await fetch('/api/update/apply', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
          const d2 = await r2.json();
          if (!d2.ok) {
            st.phase = 'error';
            st.error = d2.message || 'Không cài đặt được bản cập nhật.';
            updateUI();
            return;
          }
        } catch {
          st.phase = 'error';
          st.error = 'Không cài đặt được bản cập nhật.';
          updateUI();
          return;
        }
        st.phase = 'restarting';
        updateUI();
        for (let j = 0; j < 60; j++) {
          await wait(800);
          try {
            const r3 = await fetch('/api/status', { cache: 'no-store' });
            const s3 = await r3.json();
            if (s3 && s3.version && s3.version === info.latest) {
              toast(`Đã cập nhật lên v${info.latest}`);
              setTimeout(() => window.location.reload(), 500);
              return;
            }
          } catch { /* server is restarting */ }
        }
        st.phase = 'error';
        st.error = 'Đã cài bản mới nhưng chưa kết nối lại được — hãy mở lại Lời bài hát.';
        updateUI();
        return;
      }
    }
    st.phase = 'error';
    st.error = 'Tải bản cập nhật quá lâu — thử lại sau.';
    updateUI();
  }

  /* ------------------------------------------------------- lyric versions */

  function versionLabel(v) {
    const tags = Array.isArray(v.variant) ? v.variant : [];
    let name = 'Bản gốc';
    if (tags.includes('live')) name = 'Bản live';
    else if (tags.includes('remix')) name = 'Bản remix';
    else if (tags.includes('cover')) name = 'Bản cover';
    else if (tags.includes('acoustic')) name = 'Bản acoustic';
    if (v.lowQuality) name += ' · thiếu lời';
    return name;
  }

  function renderVersionList() {
    if (!els.versionList) return;
    const data = state.lyrics || {};
    const versions = Array.isArray(data.versions) ? data.versions : [];
    const t = state.track || {};
    if (els.versionTrack) {
      els.versionTrack.textContent = [t.title || data.track, t.artist || data.artist].filter(Boolean).join(' · ');
    }
    els.versionList.innerHTML = '';
    for (const v of versions) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'version-item' + (v.selected ? ' selected' : '') + (v.lowQuality ? ' low' : '');
      btn.setAttribute('role', 'option');
      btn.setAttribute('aria-selected', v.selected ? 'true' : 'false');
      if (v.id != null) btn.dataset.id = String(v.id);
      if (v.track) btn.title = v.track;

      const check = document.createElement('span');
      check.className = 'version-check';
      check.textContent = '✓';
      check.setAttribute('aria-hidden', 'true');

      const main = document.createElement('span');
      main.className = 'version-main';

      const top = document.createElement('span');
      top.className = 'version-top';
      const name = document.createElement('span');
      name.className = 'version-name';
      name.textContent = versionLabel(v);
      top.append(name);
      if (v.selected) {
        const b = document.createElement('span');
        b.className = 'version-badge ok';
        b.textContent = 'Đang dùng';
        top.append(b);
      }
      if (v.lowQuality) {
        const b = document.createElement('span');
        b.className = 'version-badge warn';
        b.textContent = 'Chưa đầy đủ';
        top.append(b);
      } else if (!(v.variant || []).length && typeof v.coverage === 'number' && v.coverage >= 0.88) {
        const b = document.createElement('span');
        b.className = 'version-badge';
        b.textContent = 'Đầy đủ';
        top.append(b);
      }

      const sub = document.createElement('span');
      sub.className = 'version-sub';
      sub.textContent = [v.artist, v.album].filter(Boolean).join(' · ') || v.track || '';

      const meta = document.createElement('span');
      meta.className = 'version-meta';
      const bits = [];
      if (v.duration) bits.push(fmtTime(v.duration));
      if (v.lines) bits.push(`${v.lines} câu`);
      if (typeof v.coverage === 'number') bits.push(`phủ ${Math.round(v.coverage * 100)}% thời lượng`);
      meta.textContent = bits.join(' · ');

      main.append(top, sub, meta);
      btn.append(check, main);
      btn.addEventListener('click', () => pickVersion(v));
      els.versionList.append(btn);
    }
  }

  function openVersionPicker() {
    const data = state.lyrics;
    const versions = data && Array.isArray(data.versions) ? data.versions : [];
    if (versions.length < 2 || !els.versionOverlay) return;
    renderVersionList();
    els.versionOverlay.hidden = false;
    requestAnimationFrame(() => {
      const target = els.versionList.querySelector('.version-item.selected') || els.versionList.querySelector('.version-item');
      if (target) target.focus();
    });
  }

  function closeVersionPicker() {
    if (els.versionOverlay && !els.versionOverlay.hidden) {
      els.versionOverlay.hidden = true;
    }
  }

  function pickVersion(v) {
    if (!v || !state.track) return;
    if (v.selected) { closeVersionPicker(); return; }
    rememberVersion(state.track, v.id);
    closeVersionPicker();
    loadLyrics(false);
  }

  async function runSearch(query) {
    const q = (query || '').trim();
    if (!q) return;
    const seq = ++searchSeq;
    els.searchResults.innerHTML = '<div class="results-note">Đang tìm bài hát và lời…</div>';
    try {
      const res = await fetch('/api/search?q=' + encodeURIComponent(q));
      const data = await res.json();
      if (seq !== searchSeq) return;
      renderResults(data.results || []);
    } catch {
      if (seq !== searchSeq) return;
      els.searchResults.innerHTML = '<div class="results-note">Không tìm được. Kiểm tra kết nối mạng.</div>';
    }
  }

  function renderResults(results) {
    els.searchResults.innerHTML = '';
    if (!results.length) {
      els.searchResults.innerHTML = '<div class="results-note">Không có kết quả. Thử tên bài, ca sĩ hoặc một cụm trong lời bài hát.</div>';
      return;
    }
    for (const r of results) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'result';

      const main = document.createElement('div');
      main.className = 'result-main';
      const title = document.createElement('div');
      title.className = 'result-title';
      title.textContent = r.track || 'Không rõ tên';
      const sub = document.createElement('div');
      sub.className = 'result-sub';
      sub.textContent = [r.artist, r.album].filter(Boolean).join(' • ');
      main.append(title, sub);
      if (r.snippet) {
        const lyric = document.createElement('div');
        lyric.className = 'result-lyric';
        lyric.textContent = `“${r.snippet}”`;
        lyric.title = r.snippet;
        main.append(lyric);
      }

      const meta = document.createElement('div');
      meta.className = 'result-meta';
      if (r.custom) {
        const badge = document.createElement('span');
        badge.className = 'badge';
        badge.textContent = 'kho của bạn';
        meta.append(badge);
      } else if (r.snippet) {
        const badge = document.createElement('span');
        badge.className = 'badge';
        badge.textContent = 'khớp lời';
        meta.append(badge);
      }
      if (r.synced) {
        const badge = document.createElement('span');
        badge.className = 'badge';
        badge.textContent = 'có sync';
        meta.append(badge);
      }
      if (r.instrumental) {
        const badge = document.createElement('span');
        badge.className = 'badge';
        badge.textContent = 'instrumental';
        meta.append(badge);
      }
      if (r.duration) {
        const time = document.createElement('span');
        time.className = 'result-time';
        time.textContent = fmtTime(r.duration);
        meta.append(time);
      }

      btn.append(main, meta);
      btn.addEventListener('click', () =>
        pinTrack({
          title: r.track,
          artist: r.artist,
          album: r.album,
          duration: r.duration,
          lyricsId: r.id,
          neId: r.neId || null,
          source: 'manual',
        })
      );
      els.searchResults.append(btn);
    }
  }

  /* ------------------------------------------------------------------- mic */

  const RECORD_MS = 8000;
  const mic = {
    stream: null, ctx: null, source: null, processor: null, mute: null,
    chunks: [], timer: null, ticker: null, deadline: 0, levels: [], seq: 0,
  };
  let micState = '';
  let micMode = 'mic'; // 'mic' = microphone (audio from another device), 'system' = this PC's own output
  let nativeMicToken = '';
  let nativeMicPurpose = 'recognize';
  let nativeRecording = false;
  let nativeMicWatchdog = null;

  // Android records the microphone natively (AudioRecord -> WAV) and reports
  // back through window.__loiNative.micDone / micLevel. Much more reliable
  // than WebView getUserMedia, which fails on many Android builds even after
  // the microphone permission has been granted.
  function nativeMicAvailable() {
    return !!(window.LoiHooks && typeof window.LoiHooks.recordMic === 'function' && typeof window.LoiHooks.takeMicRecording === 'function');
  }

  function startNativeRecording(seconds, purpose) {
    clearTimeout(mic.timer);
    clearInterval(mic.ticker);
    nativeMicToken = `${purpose}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    nativeMicPurpose = purpose;
    nativeRecording = true;
    mic.levels = new Array(24).fill(0); // 24 bars; without this push/shift keeps length 1 (only 1 bar moved)
    if (purpose === 'test') setMicState('testing'); else setMicState('recording');
    mic.deadline = performance.now() + seconds * 1000;
    mic.durationMs = seconds * 1000;
    updateCountdown();
    mic.ticker = setInterval(updateCountdown, 100);
    const token = nativeMicToken;
    // Watchdog: never leave the dialog hanging silently if the native recorder
    // does not call back (system mic blocked, hardware error, ...).
    clearTimeout(nativeMicWatchdog);
    nativeMicWatchdog = setTimeout(() => {
      if (!nativeRecording || nativeMicToken !== token) return;
      nativeRecording = false;
      nativeMicToken = '';
      clearInterval(mic.ticker);
      mic.ticker = null;
      try { if (window.LoiHooks && window.LoiHooks.stopMic) window.LoiHooks.stopMic(); } catch { /* ignore */ }
      if (els.micOverlay.hidden) return;
      if (nativeMicPurpose === 'test') setMicState('error', 'Micro không phản hồi. Kiểm tra quyền Micro rồi thử lại nhé.');
      else setMicState('error', 'Micro không phản hồi. Thử lại nhé.');
    }, (seconds + 4) * 1000);
    try {
      window.LoiHooks.recordMic(seconds, token);
    } catch {
      clearTimeout(nativeMicWatchdog);
      nativeRecording = false;
      nativeMicToken = '';
      clearInterval(mic.ticker);
      setMicState('error', 'Không mở được micro trên thiết bị này.');
    }
  }

  async function handleNativeMicDone(info) {
    if (!info || !info.token || info.token !== nativeMicToken || !nativeRecording) return;
    clearTimeout(nativeMicWatchdog);
    nativeMicWatchdog = null;
    nativeRecording = false;
    nativeMicToken = '';
    clearInterval(mic.ticker);
    mic.ticker = null;
    const purpose = nativeMicPurpose;
    if (els.micOverlay.hidden) return;
    if (!info.ok) {
      if (info.error === 'cancelled') return;
      if (info.error === 'permission') {
        setMicState('error', 'Bạn chưa cho phép dùng micro. Vào Cài đặt điện thoại → Ứng dụng → Lời bài hát → Quyền → cho phép Micro rồi thử lại.');
      } else if (info.error === 'mic-no-audio') {
        setMicState('error', 'Không nhận được tín hiệu từ micro. Có thể ứng dụng khác đang dùng micro hoặc micro đang bị chặn — đóng bớt ứng dụng rồi thử lại nhé.');
      } else if (info.error === 'too-short') {
        setMicState('error', 'Không thu được âm thanh. Thử lại nhé.');
      } else {
        const raw = String(info.error || '');
        const detail = /^mic-error:\s*(.+)$/.test(raw) ? raw.replace(/^mic-error:\s*/, '').slice(0, 40) : '';
        setMicState('error', `Không mở được micro trên thiết bị này${detail ? ` (${detail})` : ''}. Có thể ứng dụng khác đang dùng micro — đóng bớt rồi thử lại nhé.`);
      }
      return;
    }
    if (purpose === 'test') {
      if ((info.rms || 0) < 0.0008) setMicState('error', 'Không nghe thấy âm thanh từ micro. Đưa máy lại gần nguồn phát hoặc kiểm tra quyền Micro rồi thử lại nhé.');
      else setMicState('mic-ok');
      return;
    }
    if ((info.rms || 0) < 0.0008) {
      setMicState('error', 'Không nghe thấy âm thanh nào. Đưa máy lại gần loa hoặc bật âm lượng lớn hơn rồi thử lại nhé.');
      return;
    }
    const seq = ++mic.seq;
    const mime = info.mime || 'audio/wav';
    setMicState('recognizing');
    try {
      const b64 = window.LoiHooks.takeMicRecording() || '';
      if (!b64) { setMicState('error', 'Không thu được âm thanh. Thử lại nhé.'); return; }
      const bin = atob(b64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      const res = await fetch('/api/recognize', {
        method: 'POST',
        headers: { 'Content-Type': mime },
        body: new Blob([bytes], { type: mime }),
      });
      const data = await res.json();
      if (seq !== mic.seq || els.micOverlay.hidden) return;
      if (data.error === 'not-configured') return setMicState('setup');
      if (!data.ok) return setMicState('error', data.message || 'Không nhận diện được. Thử lại nhé.');
      if (!data.match) return setMicState('nomatch');
      setMicState('match', `${data.match.title} — ${data.match.artist}`);
      pinTrack({ ...data.match, source: 'mic' });
      setTimeout(() => {
        if (seq === mic.seq) closeMic();
      }, 900);
    } catch {
      if (seq !== mic.seq || els.micOverlay.hidden) return;
      setMicState('error', 'Không gửi được đoạn ghi âm. Kiểm tra kết nối mạng rồi thử lại.');
    }
  }

  if (window.LoiHooks) {
    window.LoiHooks.onMicDone = handleNativeMicDone;
    window.LoiHooks.onMicLevel = (level) => {
      if (micState === 'recording' || micState === 'testing') updateLevels(level);
    };
    window.LoiHooks.onUpdateStatus = handleUpdateStatus;
  }

  function initWave() {
    els.micWave.innerHTML = '';
    for (let i = 0; i < 24; i++) els.micWave.append(document.createElement('i'));
  }

  function setMicState(mode, message) {
    micState = mode;
    els.micBox.dataset.state = mode;
    const titles = {
      setup: 'Cần cấu hình AudD',
      requesting: 'Xin quyền micro…',
      recording: 'Đang nghe micro…',
      'sys-listening': 'Đang nghe trực tiếp âm thanh máy…',
      recognizing: 'Đang đoán bài…',
      testing: 'Đang thử micro…',
      'mic-ok': 'Micro hoạt động tốt',
      match: 'Nghe ra rồi!',
      nomatch: 'Không nhận ra bài này',
      error: 'Có gì đó không ổn',
    };
    const texts = {
      setup: 'Chưa có token AudD. Bấm nút bánh răng (Cài đặt) để dán token, hoặc bấm Thử micro để cấp quyền và kiểm tra micro ngay.',
      requesting: 'Bấm “Cho phép” nếu hệ thống hỏi quyền micro.',
      recording: isAndroid()
        ? 'Đưa máy lại gần loa hoặc nguồn phát khoảng 8 giây — Lời bài hát sẽ nghe và đoán tên bài.'
        : 'Dùng khi âm thanh phát từ thiết bị khác (điện thoại, loa ngoài…). Để loa phát gần micro khoảng 8 giây.',
      'sys-listening': 'App đang thu 8 giây âm thanh đang phát trên chính máy này (không dùng micro). Giữ nguyên âm thanh đang phát nhé.',
      recognizing: 'Đang so khớp đoạn âm thanh với cơ sở dữ liệu…',
      testing: 'Nói gì đó hoặc bật nhạc gần máy để xem mức âm lượng.',
      'mic-ok': 'Micro đã hoạt động. Chỉ cần token AudD trong Cài đặt là có thể nghe và đoán bài.',
      match: '',
      nomatch: 'Thử lại khi âm thanh to, rõ hơn và để máy gần loa hơn nhé.',
      error: '',
    };
    els.micTitle.textContent = titles[mode] || '';
    els.micText.textContent = message || texts[mode] || '';
    els.micMeter.hidden = !['recording', 'recognizing', 'testing', 'sys-listening'].includes(mode);
    els.micRetry.hidden = !(mode === 'nomatch' || mode === 'error');
    els.micTest.hidden = !(mode === 'setup' || mode === 'mic-ok');
    els.micCancel.textContent = ['recording', 'testing', 'sys-listening'].includes(mode) ? 'Huỷ' : 'Đóng';
  }

  function openMic() {
    if (!els.micOverlay.hidden) return;
    micMode = 'mic';
    els.micOverlay.hidden = false;
    if (state.status && state.status.auddConfigured === false) {
      setMicState('setup');
      return;
    }
    startRecording();
  }

  // Listen directly to THIS PC's audio output (no microphone): for web players
  // that hide the song name from Windows.
  function openSystemListen() {
    if (!els.micOverlay.hidden) return;
    micMode = 'system';
    els.micOverlay.hidden = false;
    if (state.status && state.status.auddConfigured === false) {
      setMicState('setup');
      return;
    }
    startSystemListen();
  }

  async function startSystemListen() {
    stopCapture();
    const seq = ++mic.seq;
    setMicState('sys-listening');
    mic.deadline = performance.now() + RECORD_MS;
    mic.durationMs = RECORD_MS;
    updateCountdown();
    clearInterval(mic.ticker);
    mic.ticker = setInterval(updateCountdown, 100);
    clearTimeout(mic.timer);
    mic.timer = setTimeout(() => {
      if (seq === mic.seq && micState === 'sys-listening' && !els.micOverlay.hidden) setMicState('recognizing');
    }, RECORD_MS + 500);
    try {
      const res = await fetch('/api/recognize/system', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ seconds: Math.round(RECORD_MS / 1000) }),
      });
      const data = await res.json();
      if (seq !== mic.seq || els.micOverlay.hidden) return;
      clearInterval(mic.ticker);
      clearTimeout(mic.timer);
      if (data.error === 'not-configured') return setMicState('setup');
      if (!data.ok) {
        return setMicState('error', data.message || 'Không nhận diện được. Thử lại nhé.');
      }
      if (!data.match) return setMicState('nomatch', 'Không nhận ra bài này. Thử lại khi âm thanh to, rõ hơn nhé.');
      setMicState('match', `${data.match.title} — ${data.match.artist}`);
      pinTrack({ ...data.match, source: 'system' });
      setTimeout(() => {
        if (seq === mic.seq) closeMic();
      }, 900);
    } catch {
      if (seq !== mic.seq) return;
      clearInterval(mic.ticker);
      clearTimeout(mic.timer);
      setMicState('error', 'Không gọi được máy chủ. Kiểm tra app còn đang chạy không.');
    }
  }

  function stopCapture() {
    clearTimeout(mic.timer);
    clearInterval(mic.ticker);
    clearTimeout(nativeMicWatchdog);
    nativeMicWatchdog = null;
    mic.timer = mic.ticker = null;
    if (nativeRecording) {
      nativeRecording = false;
      nativeMicToken = '';
      try { if (window.LoiHooks && window.LoiHooks.stopMic) window.LoiHooks.stopMic(); } catch { /* ignore */ }
    }
    try { if (mic.processor) mic.processor.disconnect(); } catch { /* ignore */ }
    try { if (mic.source) mic.source.disconnect(); } catch { /* ignore */ }
    try { if (mic.mute) mic.mute.disconnect(); } catch { /* ignore */ }
    const ctx = mic.ctx;
    mic.ctx = null;
    mic.processor = mic.source = mic.mute = null;
    if (ctx && ctx.state !== 'closed') ctx.close().catch(() => {});
    if (mic.stream) mic.stream.getTracks().forEach((t) => t.stop());
    mic.stream = null;
  }

  function closeMic() {
    stopCapture();
    mic.seq++;
    els.micOverlay.hidden = true;
  }

  async function startRecording() {
    if (nativeMicAvailable()) {
      startNativeRecording(Math.round(RECORD_MS / 1000), 'recognize');
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setMicState('error', 'Trình duyệt này không hỗ trợ micro.');
      return;
    }
    setMicState('requesting');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false },
      });
    } catch (err) {
      setMicState('error', err && err.name === 'NotAllowedError'
        ? (isAndroid()
          ? 'Bạn chưa cho phép dùng micro. Vào Cài đặt điện thoại → Ứng dụng → Lời bài hát → Quyền → cho phép Micro rồi thử lại.'
          : 'Bạn chưa cho phép dùng micro. Cấp quyền micro cho trang này rồi thử lại.')
        : 'Không mở được micro trên thiết bị này.');
      return;
    }
    if (els.micOverlay.hidden) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    mic.stream = stream;
    mic.ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (mic.ctx.state === 'suspended') { try { await mic.ctx.resume(); } catch { /* keep going */ } }
    mic.source = mic.ctx.createMediaStreamSource(stream);
    mic.processor = mic.ctx.createScriptProcessor(4096, 1, 1);
    mic.mute = mic.ctx.createGain();
    mic.mute.gain.value = 0;
    mic.chunks = [];
    mic.levels = new Array(24).fill(0);
    mic.processor.onaudioprocess = (e) => {
      const data = e.inputBuffer.getChannelData(0);
      mic.chunks.push(new Float32Array(data));
      updateLevels(rms(data));
    };
    mic.source.connect(mic.processor);
    mic.processor.connect(mic.mute);
    mic.mute.connect(mic.ctx.destination);
    mic.deadline = performance.now() + RECORD_MS;
    mic.durationMs = RECORD_MS;
    setMicState('recording');
    updateCountdown();
    mic.timer = setTimeout(finishRecording, RECORD_MS);
    mic.ticker = setInterval(updateCountdown, 100);
  }

  function rms(data) {
    let sum = 0;
    for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
    return Math.sqrt(sum / data.length);
  }

  function updateLevels(level) {
    if (!Array.isArray(mic.levels) || mic.levels.length !== 24) mic.levels = new Array(24).fill(0);
    mic.levels.push(Math.min(1, level * 7));
    mic.levels.shift();
    const bars = els.micWave.children;
    for (let i = 0; i < bars.length; i++) {
      bars[i].style.transform = `scaleY(${(0.08 + (mic.levels[i] || 0) * 0.92).toFixed(3)})`;
    }
  }

  function updateCountdown() {
    const left = Math.max(0, (mic.deadline - performance.now()) / 1000);
    const total = mic.durationMs || RECORD_MS;
    els.micCountdown.textContent = `${left.toFixed(1)}s`;
    els.micProgress.style.width = `${Math.min(100, 100 - (left * 1000) / total)}%`;
  }

  async function testMic() {
    if (nativeMicAvailable()) {
      startNativeRecording(3, 'test');
      return;
    }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setMicState('error', 'Trình duyệt này không hỗ trợ micro.');
      return;
    }
    setMicState('requesting');
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      setMicState('error', err && err.name === 'NotAllowedError'
        ? 'Quyền micro đang bị từ chối. Bấm biểu tượng cạnh thanh địa chỉ → Microphone → Cho phép, rồi thử lại.'
        : 'Không mở được micro trên thiết bị này.');
      return;
    }
    if (els.micOverlay.hidden) {
      stream.getTracks().forEach((t) => t.stop());
      return;
    }
    mic.stream = stream;
    mic.ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (mic.ctx.state === 'suspended') { try { await mic.ctx.resume(); } catch { /* keep going */ } }
    mic.source = mic.ctx.createMediaStreamSource(stream);
    mic.processor = mic.ctx.createScriptProcessor(4096, 1, 1);
    mic.mute = mic.ctx.createGain();
    mic.mute.gain.value = 0;
    mic.levels = new Array(24).fill(0);
    mic.processor.onaudioprocess = (e) => updateLevels(rms(e.inputBuffer.getChannelData(0)));
    mic.source.connect(mic.processor);
    mic.processor.connect(mic.mute);
    mic.mute.connect(mic.ctx.destination);
    setMicState('testing');
    const seq = ++mic.seq;
    mic.deadline = performance.now() + 4000;
    mic.durationMs = 4000;
    updateCountdown();
    mic.ticker = setInterval(updateCountdown, 100);
    mic.timer = setTimeout(() => {
      if (seq !== mic.seq) return;
      stopCapture();
      setMicState('mic-ok');
    }, 4000);
  }

  function encodeWav(chunks, sampleRate) {
    const length = chunks.reduce((n, c) => n + c.length, 0);
    const buffer = new ArrayBuffer(44 + length * 2);
    const view = new DataView(buffer);
    const writeStr = (offset, s) => {
      for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i));
    };
    writeStr(0, 'RIFF');
    view.setUint32(4, 36 + length * 2, true);
    writeStr(8, 'WAVE');
    writeStr(12, 'fmt ');
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, 'data');
    view.setUint32(40, length * 2, true);
    let offset = 44;
    for (const chunk of chunks) {
      for (let i = 0; i < chunk.length; i++) {
        const s = Math.max(-1, Math.min(1, chunk[i]));
        view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
        offset += 2;
      }
    }
    return new Blob([view], { type: 'audio/wav' });
  }

  async function finishRecording() {
    if (!mic.ctx) return;
    const sampleRate = mic.ctx.sampleRate;
    const chunks = mic.chunks;
    mic.chunks = [];
    stopCapture();
    if (!chunks.length) {
      setMicState('error', 'Không thu được âm thanh. Thử lại nhé.');
      return;
    }
    const seq = ++mic.seq;
    setMicState('recognizing');
    try {
      const res = await fetch('/api/recognize', {
        method: 'POST',
        headers: { 'Content-Type': 'audio/wav' },
        body: encodeWav(chunks, sampleRate),
      });
      const data = await res.json();
      if (seq !== mic.seq || els.micOverlay.hidden) return;
      if (data.error === 'not-configured') return setMicState('setup');
      if (!data.ok) return setMicState('error', data.message || 'Không nhận diện được. Thử lại nhé.');
      if (!data.match) return setMicState('nomatch');
      setMicState('match', `${data.match.title} — ${data.match.artist}`);
      pinTrack({ ...data.match, source: 'mic' });
      setTimeout(() => {
        if (seq === mic.seq) closeMic();
      }, 900);
    } catch {
      if (seq !== mic.seq) return;
      setMicState('error', 'Không gửi được đoạn ghi âm. Kiểm tra kết nối rồi thử lại.');
    }
  }

  /* --------------------------------------------------------------- actions */

  async function copyLyrics() {
    let text = '';
    if (state.lyrics) text = state.lyrics.plain || stripLrc(state.lyrics.synced);
    if (!text) {
      toast('Chưa có lời để sao chép');
      return;
    }
    if (window.LoiHooks && window.LoiHooks.copy) {
      try {
        window.LoiHooks.copy(text);
        toast('Đã sao chép lời bài hát');
        return;
      } catch { /* fall through to the web clipboard */ }
    }
    try {
      await navigator.clipboard.writeText(text);
      toast('Đã sao chép lời bài hát');
    } catch {
      toast('Trình duyệt không cho phép sao chép');
    }
  }

  function toggleFocus(force) {
    const on = document.body.classList.toggle('focus', typeof force === 'boolean' ? force : undefined);
    els.focusBtn.title = on ? 'Thoát chế độ tập trung (F)' : 'Chế độ tập trung (F)';
    // singing / livestream: keep the phone screen awake while focus mode is on
    try {
      if (window.LoiHooks && window.LoiHooks.setKeepAwake) window.LoiHooks.setKeepAwake(on);
    } catch { /* optional */ }
  }

  /* ---------------------------------------------------------------- events */

  function bindEvents() {
    els.searchBtn.addEventListener('click', () => openSearch(''));
    els.micBtn.addEventListener('click', openMic);
    els.micCancel.addEventListener('click', closeMic);
    els.micRetry.addEventListener('click', () => {
      if (micMode === 'system') startSystemListen();
      else startRecording();
    });
    els.micTest.addEventListener('click', testMic);
    els.micOverlay.addEventListener('mousedown', (e) => {
      if (e.target === els.micOverlay) closeMic();
    });

    els.settingsBtn.addEventListener('click', () => openSettings());
    if (els.updateCheckBtn) els.updateCheckBtn.addEventListener('click', () => checkForUpdates(true));
    if (els.updateInstallBtn) els.updateInstallBtn.addEventListener('click', startUpdate);
    if (els.updateBannerInstall) els.updateBannerInstall.addEventListener('click', startUpdate);
    if (els.updateBannerDismiss) els.updateBannerDismiss.addEventListener('click', dismissUpdateBanner);
    if (els.androidListenBtn) {
      els.androidListenBtn.addEventListener('click', () => {
        if (window.LoiHooks && window.LoiHooks.openNotificationAccess) window.LoiHooks.openNotificationAccess();
      });
    }
    els.settingsClose.addEventListener('click', closeSettings);
    els.settingsCancel.addEventListener('click', closeSettings);
    els.settingsForm.addEventListener('submit', saveSettings);
    els.spotifyConnect.addEventListener('click', connectSpotify);
    els.spotifyReconnect.addEventListener('click', () => { window.location.href = '/auth/spotify'; });
    els.spotifyLogout.addEventListener('click', () => { window.location.href = '/auth/spotify/logout'; });
    els.copyRedirect.addEventListener('click', copyRedirectUri);
    els.settingsOverlay.addEventListener('mousedown', (e) => {
      if (e.target === els.settingsOverlay) closeSettings();
    });
    els.settingsForm.addEventListener('click', (e) => {
      const btn = e.target.closest('.field-toggle');
      if (!btn) return;
      const input = $(btn.dataset.toggle);
      if (!input) return;
      const show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Ẩn' : 'Hiện';
    });
    els.hintList.addEventListener('click', (e) => {
      if (e.target.closest('[data-open-settings]')) openSettings();
    });
    els.focusBtn.addEventListener('click', toggleFocus);
    els.offsetDown.addEventListener('click', () => setOffset(state.offset - 0.5));
    els.offsetUp.addEventListener('click', () => setOffset(state.offset + 0.5));
    els.copyBtn.addEventListener('click', copyLyrics);
    if (els.overlayBtn) els.overlayBtn.addEventListener('click', () => { if (window.LoiOverlay) window.LoiOverlay.toggle(); });
    els.unpinBtn.addEventListener('click', unpin);

    if (els.versionBtn) els.versionBtn.addEventListener('click', openVersionPicker);
    if (els.versionClose) els.versionClose.addEventListener('click', closeVersionPicker);
    if (els.versionOverlay) els.versionOverlay.addEventListener('mousedown', (e) => {
      if (e.target === els.versionOverlay) closeVersionPicker();
    });

    els.customBtn.addEventListener('click', openCustomEditor);
    els.customClose.addEventListener('click', closeCustomEditor);
    els.customCancel.addEventListener('click', closeCustomEditor);
    els.customForm.addEventListener('submit', saveCustomLyrics);
    els.customDelete.addEventListener('click', deleteCustomLyrics);
    els.customOverlay.addEventListener('mousedown', (e) => {
      if (e.target === els.customOverlay) closeCustomEditor();
    });

    els.sourceSelect.addEventListener('change', () => {
      setPreferredSource(els.sourceSelect.value);
    });

    els.searchForm.addEventListener('submit', (e) => {
      e.preventDefault();
      runSearch(els.searchInput.value);
    });

    els.searchOverlay.addEventListener('mousedown', (e) => {
      if (e.target === els.searchOverlay) closeSearch();
    });

    els.coverImg.addEventListener('error', () => {
      els.coverImg.hidden = true;
      els.coverFallback.hidden = false;
      els.bg.classList.remove('has-art');
    });

    for (const ev of ['wheel', 'touchmove', 'pointerdown']) {
      els.lyrics.addEventListener(ev, () => { state.userScrolledAt = Date.now(); }, { passive: true });
    }
    els.lyrics.addEventListener('click', resyncFromLine);
    els.lyrics.addEventListener('keydown', (e) => {
      if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(e.key)) {
        state.userScrolledAt = Date.now();
      }
    });

    document.addEventListener('keydown', (e) => {
      const el = document.activeElement;
      const typing = el && (/^(input|textarea|select)$/i.test(el.tagName) || el.isContentEditable);

      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openSearch('');
        return;
      }
      if (typing) {
        if (e.key === 'Escape') {
          if (!els.customOverlay.hidden) closeCustomEditor();
          else if (!els.settingsOverlay.hidden) closeSettings();
          else if (!els.micOverlay.hidden) closeMic();
          else if (els.versionOverlay && !els.versionOverlay.hidden) closeVersionPicker();
          else if (!els.searchOverlay.hidden) closeSearch();
          el.blur();
        }
        return;
      }
      if (e.key === '/') {
        e.preventDefault();
        openSearch('');
      } else if (e.key.toLowerCase() === 'm') {
        openMic();
      } else if (e.key.toLowerCase() === 'f') {
        toggleFocus();
      } else if (e.key === 'Escape') {
        if (!els.customOverlay.hidden) closeCustomEditor();
        else if (!els.settingsOverlay.hidden) closeSettings();
        else if (!els.micOverlay.hidden) closeMic();
        else if (els.versionOverlay && !els.versionOverlay.hidden) closeVersionPicker();
        else if (!els.searchOverlay.hidden) closeSearch();
        else if (document.body.classList.contains('focus')) toggleFocus();
      } else if (e.key === '[') {
        setOffset(state.offset - 0.5);
      } else if (e.key === ']') {
        setOffset(state.offset + 0.5);
      } else if (e.key.toLowerCase() === 'c') {
        copyLyrics();
      }
    });

    document.addEventListener('visibilitychange', () => {
      if (!document.hidden) pollNow();
    });
  }

  /* ------------------------------------------------------------------ init */

  function handleSpotifyQuery() {
    const params = new URLSearchParams(location.search);
    const sp = params.get('spotify');
    if (!sp) return;
    const messages = {
      connected: 'Đã kết nối Spotify 🎉 Giờ chỉ cần phát nhạc trên điện thoại hoặc máy khác.',
      denied: 'Bạn đã huỷ kết nối Spotify',
      error: 'Kết nối Spotify thất bại — kiểm tra lại Client ID và Redirect URI đã thêm đúng chưa.',
      disconnected: 'Đã ngắt kết nối Spotify',
      'no-setup': 'Chưa có Client ID Spotify — bấm bánh răng (Cài đặt) để kết nối nhé.',
    };
    if (messages[sp]) toast(messages[sp]);
    history.replaceState(null, '', location.pathname);
    loadStatus();
    pollNow();
  }

  function handleAppShortcut() {
    // PWA / Android launcher shortcuts: /?action=search, /?action=focus
    const params = new URLSearchParams(location.search);
    const action = params.get('action');
    if (!action) return;
    history.replaceState(null, '', location.pathname);
    if (action === 'search') openSearch('');
    else if (action === 'focus') toggleFocus(true);
  }

  function registerServiceWorker() {
    // Makes Lời installable as a PWA (desktop / Android). Only meaningful in a
    // secure context (localhost or HTTPS); silently skipped otherwise.
    if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
    window.addEventListener('load', () => {
      navigator.serviceWorker.register('/sw.js').catch(() => {});
    });
  }

  function init() {
    els.sourceSelect.value = state.source;
    // Android floating-lyrics overlay asks for a button refresh when it opens/closes.
    window.LoiOverlayChanged = () => { updateOverlayButton(); };
    initWave();
    bindEvents();
    renderRecent();
    renderIdle();
    handleSpotifyQuery();
    handleAppShortcut();
    registerServiceWorker();
    loadStatus();
    // Tự kiểm tra bản mới sau khi giao diện ổn định (không chặn khởi động).
    setTimeout(() => checkForUpdates(false), 1800);
    pollNow();
    setInterval(pollNow, 5000);
    requestAnimationFrame(tick);
  }

  init();
})();
