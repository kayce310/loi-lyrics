/* ==========================================================================
   Lời for Android — bridge + on-device backend.

   Injected only into the APK's copy of index.html (before /app.js). It lets
   the existing web UI run on a phone without the Windows Python server:
     - window.LoiAndroid  (Java @JavascriptInterface) gives async, CORS-free
       HTTP, the current Android media sessions, clipboard, keep-awake,
       notification-access settings and the floating lyrics overlay.
     - this file implements the /api/* endpoints the UI calls (status, config,
       now, lyrics, search, custom, recognize) on top of localStorage,
       LRCLIB (https://lrclib.net) and AudD (https://api.audd.io).
   ========================================================================== */
(function () {
  'use strict';

  const N = window.LoiAndroid;
  if (!N) return;

  /* ------------------------------------------------------- native async http */

  let httpSeq = 0;
  const pendingHttp = new Map();

  window.__loiNative = {
    httpResult(id, payloadJson) {
      const done = pendingHttp.get(id);
      if (!done) return;
      pendingHttp.delete(id);
      let payload;
      try { payload = JSON.parse(payloadJson); } catch (e) { payload = { status: 0, error: 'bad-payload' }; }
      done(payload);
    },
    overlayClosed() {
      if (window.LoiOverlay) window.LoiOverlay.onNativeClosed();
    },
    overlayPermissionDenied() {
      if (window.LoiOverlay) window.LoiOverlay.onNativeClosed();
      try { N.toast('Chưa được cấp quyền hiển thị trên ứng dụng khác'); } catch (e) { /* ignore */ }
    },
    micDone(info) {
      try { if (window.LoiHooks && window.LoiHooks.onMicDone) window.LoiHooks.onMicDone(info || {}); } catch (e) { /* ignore */ }
    },
    micLevel(level) {
      try { if (window.LoiHooks && window.LoiHooks.onMicLevel) window.LoiHooks.onMicLevel(Number(level) || 0); } catch (e) { /* ignore */ }
    },
  };

  function bytesToB64(bytes) {
    let s = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      s += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return btoa(s);
  }
  function b64ToBytes(b64) {
    const bin = atob(b64 || '');
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }
  const utf8Encode = (str) => new TextEncoder().encode(String(str));
  const utf8Decode = (bytes) => new TextDecoder('utf-8').decode(bytes);

  function nativeHttp(opts) {
    // opts: { method, url, headers, body: string | Uint8Array | null }
    return new Promise((resolve) => {
      const id = 'h' + (++httpSeq);
      pendingHttp.set(id, resolve);
      try {
        let bodyB64 = '';
        if (opts.body != null && opts.body !== '') {
          bodyB64 = typeof opts.body === 'string' ? bytesToB64(utf8Encode(opts.body)) : bytesToB64(opts.body);
        }
        N.http(id, String(opts.method || 'GET').toUpperCase(), String(opts.url), JSON.stringify(opts.headers || {}), bodyB64);
      } catch (e) {
        pendingHttp.delete(id);
        resolve({ status: 0, error: String(e && e.message || e) });
      }
    });
  }

  async function httpText(method, url, headers, body) {
    const r = await nativeHttp({ method, url, headers, body });
    if (!r || !r.status) return { status: 0, text: '' };
    return { status: r.status, text: r.bodyB64 ? utf8Decode(b64ToBytes(r.bodyB64)) : '' };
  }

  async function httpJson(method, url, headers, body) {
    const r = await httpText(method, url, headers, body);
    let data = null;
    if (r.text) { try { data = JSON.parse(r.text); } catch (e) { data = null; } }
    return { status: r.status, data };
  }

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const LRCLIB_HEADERS = { 'Accept': 'application/json', 'User-Agent': 'loi-android/1.0 (local lyrics app)' };
  const jsonHeaders = { 'Content-Type': 'application/json', 'Accept': 'application/json' };

  /* ----------------------------------------------------------------- storage */

  const CFG_KEY = 'loi.android.config';
  const CUSTOM_KEY = 'loi.android.custom';

  function lsGet(key, fallback) {
    try {
      const raw = localStorage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch (e) { return fallback; }
  }
  function lsSet(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* ignore */ }
  }

  function loadCfg() {
    const c = lsGet(CFG_KEY, {}) || {};
    return { audd: { apiToken: String((c.audd && c.audd.apiToken) || '').trim() } };
  }
  function saveCfg(cfg) {
    const token = String((cfg && cfg.audd && cfg.audd.apiToken) || '').trim();
    lsSet(CFG_KEY, { audd: { apiToken: token } });
  }

  function loadCustom() {
    const store = lsGet(CUSTOM_KEY, {});
    return store && typeof store === 'object' && !Array.isArray(store) ? store : {};
  }
  function saveCustom(store) { lsSet(CUSTOM_KEY, store); }
  function customVersion() {
    const store = loadCustom();
    const stamps = Object.values(store).map((e) => Number(e && e.updatedAt) || 0);
    return `${Object.keys(store).length}-${stamps.length ? Math.max.apply(null, stamps) : 0}`;
  }

  /* ------------------------------------------------------------ text utils */
  // Compact JavaScript port of the matching rules in server.py so the phone
  // keeps the same "never show lyrics of the wrong song" promise.

  function norm(text) {
    let t = String(text || '').toLowerCase().replace(/đ/g, 'd');
    t = t.replace(/['’‘`]/g, '');
    try { t = t.normalize('NFD').replace(/\p{Mn}+/gu, ''); } catch (e) { /* old WebView */ }
    t = t.replace(/\b(feat|ft|featuring)\b/g, ' ');
    try { t = t.replace(/[^\p{L}\p{N}_]+/gu, ' '); } catch (e) { t = t.replace(/[^a-z0-9_]+/g, ' '); }
    return t.replace(/\s+/g, ' ').trim();
  }

  function tokenList(text) {
    return norm(text).split(' ').filter(Boolean);
  }

  function uniq(list) { return Array.from(new Set(list)); }

  function setSimilarity(ta, tb) {
    if (!ta.length || !tb.length) return [0, 0];
    const sb = new Set(tb);
    let inter = 0;
    for (const x of ta) if (sb.has(x)) inter++;
    return [inter / Math.max(ta.length, tb.length), inter / Math.min(ta.length, tb.length)];
  }

  function artistSim(a, b) {
    if (!a || !b) return 0;
    if (a === b) return 1;
    const ca = a.replace(/ /g, '');
    const cb = b.replace(/ /g, '');
    if (ca === cb) return 1;
    if (Math.min(ca.length, cb.length) >= 5 && (ca.indexOf(cb) !== -1 || cb.indexOf(ca) !== -1)) return 0.85;
    const ta = a.split(' ').filter(Boolean);
    const tb = b.split(' ').filter(Boolean);
    const sb = new Set(tb);
    let inter = 0;
    for (const x of ta) if (sb.has(x)) inter++;
    if (!inter) return 0;
    return inter / Math.min(ta.length, tb.length);
  }

  function titleCore(title, artist) {
    const tt = uniq(tokenList(title));
    const artistTokens = new Set(tokenList(artist));
    const rest = tt.filter((x) => !artistTokens.has(x));
    return rest.length ? rest : tt;
  }

  function titleVariants(title, artist) {
    const out = [];
    const seen = new Set();
    const add = (t) => {
      const v = titleCore(t, artist);
      if (!v.length) return;
      const key = v.slice().sort().join(' ');
      if (seen.has(key)) return;
      seen.add(key);
      out.push(v);
    };
    add(title);
    const base = String(title || '').split(/[(\[{]/)[0];
    if (base.trim() && base.trim() !== String(title || '').trim()) add(base);
    if (!out.length) out.push(tokenList(title));
    return out;
  }

  function compareTitles(itemTitle, itemArtist, title, artist) {
    const itVariants = titleVariants(itemTitle, itemArtist);
    const ntVariants = titleVariants(title, artist);
    let exact = false;
    let jacc = 0;
    let contain = 0;
    for (const it of itVariants) {
      for (const nt of ntVariants) {
        const sim = setSimilarity(it, nt);
        if (sim[0] === 1 && sim[1] === 1) exact = true; // identical token sets
        if (sim[0] > jacc) jacc = sim[0];
        if (sim[1] > contain) contain = sim[1];
      }
    }
    return { exact, jacc, contain, itVariants, ntVariants };
  }

  function verifyMatch(item, artist, title, duration) {
    const cmp = compareTitles(item.trackName, item.artistName, title, artist);
    if (!cmp.itVariants.length || !cmp.ntVariants.length) return null;
    const aQuery = norm(artist);
    const aSim = aQuery ? artistSim(aQuery, norm(item.artistName)) : 0;
    const state = !aQuery ? 'unknown' : (aSim >= 0.6 ? 'match' : 'mismatch');
    const synced = !!item.syncedLyrics;
    const instrumental = !!item.instrumental;
    const itemDur = Number(item.duration) || 0;
    const dur = Number(duration) || 0;
    const hasDur = !!(dur && itemDur);
    const diff = hasDur ? Math.abs(itemDur - dur) : null;
    let confidence;
    if (state === 'match') {
      if (!(cmp.exact || cmp.jacc >= 0.34 || cmp.contain >= 0.85)) return null;
      confidence = (cmp.exact || cmp.jacc >= 0.75 || cmp.contain >= 0.95) ? 'high' : 'medium';
    } else {
      if (!(cmp.exact || cmp.jacc >= 0.9)) return null;
      if (!(synced || instrumental)) return null;
      if (!hasDur) return null;
      const limit = state === 'mismatch' ? Math.max(3.0, 0.012 * dur) : Math.max(5.0, 0.025 * dur);
      if (diff > limit) return null;
      confidence = 'medium';
    }
    return { confidence, exact: cmp.exact, jacc: cmp.jacc, artist: state, durationDiff: diff, synced };
  }

  function scoreItem(item, artist, title, duration) {
    const cmp = compareTitles(item.trackName, item.artistName, title, artist);
    if (!cmp.itVariants.length || !cmp.ntVariants.length) return null;
    const aSim = artistSim(norm(artist), norm(item.artistName));
    const artistMatch = !!norm(artist) && aSim >= 0.6;
    let titleOk;
    if (cmp.exact) titleOk = true;
    else if (artistMatch) titleOk = cmp.jacc >= 0.34 || cmp.contain >= 0.85;
    else titleOk = cmp.jacc >= 0.55 || (cmp.contain >= 0.9 && Math.min.apply(null, cmp.itVariants.map((v) => v.length)) >= 2);
    if (!titleOk) return null;
    let score = cmp.exact ? 5.0 : 4.0 * cmp.jacc;
    if (artistMatch) score += 3.0 * aSim;
    else if (norm(artist) && norm(item.artistName) && aSim > 0) score += 0.5 * aSim;
    if (item.syncedLyrics) score += 1.5;
    if (item.instrumental) score += 0.3;
    const dur = Number(duration) || 0;
    if (dur && item.duration) {
      const diff = Math.abs(Number(item.duration) - dur);
      if (diff <= 3) score += 2.0;
      else if (diff <= 8) score += 1.2;
      else if (diff <= 20) score += 0.5;
      else if (diff > 45) score -= 0.5;
    }
    return score;
  }

  function pickBest(results, artist, title, duration) {
    let best = null;
    let bestScore = 0;
    for (const item of results || []) {
      const verdict = verifyMatch(item, artist, title, duration);
      if (!verdict) continue;
      const score = scoreItem(item, artist, title, duration);
      if (score == null) continue;
      const total = score + (verdict.confidence === 'high' ? 1.0 : 0);
      if (total > bestScore) {
        best = Object.assign({}, item, { _confidence: verdict.confidence });
        bestScore = total;
      }
    }
    return { item: best, score: bestScore };
  }

  /* ------------------------------------------------------- titles & artists */

  const QUOTE_CHARS = "'\"“”‘’`「」『』【】";
  const DECOR_WORDS = 'official|music|video|videos|mv|m/v|lyric|lyrics|audio|visualizer|visualiser|hd|hq|4k|8k|uhd|1080p|720p|60fps|remaster|remastered|performance|stage|acoustic|cover|karaoke|instrumental|vietsub|engsub|teaser|trailer|version|edit|extended|explicit|clean|live|letra|traducao|legendado|mmsub|ost|soundtrack|officiel|clip|paroles|full';

  function stripQuotes(text) {
    let t = String(text || '').trim();
    while (t.length >= 2 && QUOTE_CHARS.indexOf(t[0]) !== -1 && QUOTE_CHARS.indexOf(t[t.length - 1]) !== -1) {
      t = t.slice(1, -1).trim();
    }
    return t;
  }

  function stripFeat(text) {
    return String(text || '').replace(/\s*[(\[]?\s*\b(?:ft|feat|featuring)\.?\s+[^)\]]*[)\]]?/gi, ' ');
  }

  function cleanQueryTitle(title) {
    let s = String(title || '');
    s = s.replace(/\s*[-–—|:]?\s*\b(?:ost|original\s+soundtrack)\b\.?\s*[:.\-–—]?\s*\S.*$/i, '');
    s = s.replace(/\s*[(\[{][^)\]}]*[)\]}]/g, (m) => {
      const inner = m.replace(/[()\[\]{}]/g, ' ').trim();
      const words = norm(inner).split(' ').filter(Boolean);
      if (words.some((w) => new RegExp('^(?:' + DECOR_WORDS + ')$').test(w))) return ' ';
      return m;
    });
    s = s.replace(new RegExp('\\s*(?:[-–—|]\\s*)?\\b(?:official\\s+)?(?:music\\s+video|lyric\\s+video|lyrics?\\s+video|video\\s*lyrics|visuali[sz]er|audio\\s+only|audio|m/v|mv|video)\\b(?:\\s+(?:' + DECOR_WORDS + '))*\\s*$', 'i'), '');
    s = stripFeat(s);
    s = s.replace(/[()[\]{}]/g, ' ').replace(/\s{2,}/g, ' ').replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, '');
    return stripQuotes(s);
  }

  function cleanArtist(artist) {
    let a = String(artist || '').trim();
    a = a.replace(/\s*[-–—]\s*topic\s*$/i, '').replace(/\s*\bofficial\b\s*$/i, '').replace(/\s*vevo\s*$/i, '');
    return a.replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, '');
  }

  function primaryArtist(artist) {
    let a = cleanArtist(artist);
    a = a.replace(/[(\[{][^)\]}]*[)\]}\s]/g, ' ');
    a = stripFeat(a).replace(/\s{2,}/g, ' ').trim();
    const parts = a.split(/\s+x\s+|\s*&\s*|\s*[,;/]\s*|\s+and\s+/i);
    for (const part of parts) {
      const p = part.replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, '');
      if (p) return p;
    }
    return '';
  }

  const SCRIPT_CHUNK_RE = /[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]+(?:\s+[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]+)*/;

  function queryTitleVariants(title) {
    const qFull = cleanQueryTitle(title) || String(title || '').trim();
    const out = [];
    const add = (t) => {
      t = stripQuotes(String(t || '').replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, ''));
      if (t && out.indexOf(t) === -1) out.push(t);
    };
    add(qFull);
    const raw = stripQuotes(title || '');
    for (const base of [raw.split(/[(\[{]/)[0], qFull.split(/[(\[{]/)[0]]) {
      const b = base.replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, '');
      if (b.length >= 2) add(b);
    }
    for (const t of out.slice()) {
      const m = SCRIPT_CHUNK_RE.exec(t);
      if (m && m[0].trim() && m[0].trim() !== t) add(m[0]);
    }
    return out.slice(0, 4);
  }

  /* -------------------------------------------------------------- LRCLIB */

  const memCache = new Map();
  const MEM_TTL = 15 * 60 * 1000;
  function memGet(key) {
    const e = memCache.get(key);
    if (!e) return null;
    if (Date.now() - e.at > MEM_TTL) { memCache.delete(key); return null; }
    return e.value;
  }
  function memSet(key, value) {
    if (memCache.size > 300) memCache.clear();
    memCache.set(key, { at: Date.now(), value });
  }

  async function lrclibSearchParams(params) {
    const qs = new URLSearchParams();
    for (const k of Object.keys(params)) if (params[k]) qs.set(k, params[k]);
    const url = 'https://lrclib.net/api/search?' + qs.toString();
    for (let attempt = 0; attempt < 3; attempt++) {
      const { status, data } = await httpJson('GET', url, LRCLIB_HEADERS);
      if (status === 200 && Array.isArray(data)) return data;
      if (status === 0 || status === 429 || status >= 500) { await sleep(900 + attempt * 700); continue; }
      return [];
    }
    return [];
  }

  function stripLrc(text) {
    if (!text) return null;
    const out = String(text).split(/\r?\n/).map((line) => line.replace(/\[[^\]]*\]/g, '').trim()).join('\n').trim();
    return out || null;
  }

  const LRC_STAMP_RE = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g;
  function lrcLastTime(text) {
    let last = 0;
    let m;
    LRC_STAMP_RE.lastIndex = 0;
    while ((m = LRC_STAMP_RE.exec(String(text || '')))) {
      const frac = parseInt(((m[3] || '0') + '000').slice(0, 3), 10) / 1000;
      const t = parseInt(m[1], 10) * 60 + parseInt(m[2], 10) + frac;
      if (t > last) last = t;
    }
    return last;
  }

  async function syncedVariant(item, duration) {
    let results = [];
    for (const q of queryTitleVariants(item.trackName || '')) {
      results = await lrclibSearchParams({ track_name: q });
      if (results.length) break;
    }
    const targetTitle = titleCore(item.trackName, item.artistName);
    const targetArtist = norm(item.artistName);
    const targetDuration = Number(duration) || Number(item.duration) || 0;
    let best = null;
    let bestDiff = 1e9;
    for (const cand of results) {
      if (!cand || !cand.syncedLyrics) continue;
      const cTitle = titleCore(cand.trackName, cand.artistName);
      const cArtist = norm(cand.artistName);
      if (setSimilarity(cTitle, targetTitle)[0] < 0.6) continue;
      if (targetArtist && cArtist && artistSim(cArtist, targetArtist) < 0.6) continue;
      const diff = Math.abs((Number(cand.duration) || 0) - targetDuration);
      if (diff <= 12 && diff < bestDiff) { best = cand; bestDiff = diff; }
    }
    if (!best) return null;
    const out = Object.assign({}, best, { _confidence: item._confidence || 'high' });
    if (!out.plainLyrics) out.plainLyrics = item.plainLyrics || stripLrc(out.syncedLyrics);
    return out;
  }

  async function findLrclibItem(artist, title, duration, searchCache) {
    const qTitles = queryTitleVariants(title);
    if (!qTitles.length) return null;
    const sc = searchCache || new Map();
    const search = async (params) => {
      const key = JSON.stringify(params);
      if (!sc.has(key)) sc.set(key, await lrclibSearchParams(params));
      return sc.get(key);
    };
    let best = null;
    let bestScore = 0;
    const pa = primaryArtist(artist);
    if (pa) {
      for (const qTitle of qTitles) {
        const r = pickBest(await search({ track_name: qTitle, artist_name: pa }), artist, title, duration);
        if (r.item && r.score > bestScore) { best = r.item; bestScore = r.score; }
        if (best) break;
      }
    }
    if (!best) {
      for (const qTitle of qTitles) {
        const r = pickBest(await search({ track_name: qTitle }), artist, title, duration);
        if (r.item && r.score > bestScore) { best = r.item; bestScore = r.score; }
        if (r.item && r.score >= 10) break;
      }
    }
    if (!best && pa) {
      for (const qTitle of qTitles) {
        const r = pickBest(await search({ q: `${pa} ${qTitle}` }), artist, title, duration);
        if (r.item && r.score > bestScore) { best = r.item; bestScore = r.score; }
        if (best) break;
      }
    }
    if (best && !best.syncedLyrics) {
      const alt = await syncedVariant(best, duration);
      if (alt) best = alt;
    }
    return best;
  }

  /* ------------------------------------------- noisy video titles
     The YouTube app often reports the whole video title as the "song", e.g.
     "Gấp đôi da diết với 2 bản tình ca Anh Chưa Thương Em Đến Vậy Đâu - Rồi Em..."
     or "Artist - Song (Official MV) | 4K". When the normal search finds
     nothing, split the title into candidates, strip leading fluff and look
     each piece up on LRCLIB. An entry is accepted only when its title is
     fully contained in the candidate phrase, has synced lyrics, at least two
     meaningful words and is not longer than the playing video/session. */

  const GENERIC_TITLE_WORDS = new Set((
    'ban bản tinh tình ca nhac nhạc khuc khúc bai bài hat hát remix live cover official mv m/v lyric lyrics video audio full mix ' +
    'lien liên tuyen tuyển tap tập nhung những hay nhat nhất moi mới hot top album playlist version edit karaoke beat instrumental ' +
    'ost soundtrack music songs song best collection compilation nonstop vinahouse lofi edm acoustic bolero tre trẻ vpop usuk kpop ' +
    'label records channel entertainment tv media studio studios production group topic the and with for of in on to ' +
    'vol phan phần mot một hai ba bon bốn nam năm sau truoc trước tiep tiếp theo'
  ).split(/\s+/).filter(Boolean));

  function hasMeaningfulTokens(tokens) {
    for (const t of tokens) {
      if (t.length <= 1) continue;
      if (/^\d+$/.test(t)) continue;
      if (!GENERIC_TITLE_WORDS.has(t)) return true;
    }
    return false;
  }

  function splitTitleChunks(text) {
    return String(text || '')
      .split(/\s*(?:\||｜|•|·|\/\/|\/|–|—|\s-\s|:\s|;|\n)\s*/)
      .map((s) => s.trim())
      .filter(Boolean);
  }

  const FLUFF_WORDS = 'bản tình ca|tinh ca|tình ca|ca khúc|bai hat|bài hát|nhạc phẩm|nhac pham|bản hit|hit|bản nhạc|nhạc nền|nhac nen|' +
    'liên khúc|lien khuc|tổng hợp|tong hop|tuyển tập|tuyen tap|tuyển chọn|tuyen chon|những|nhung|với|voi|gồm|gom|cùng|cung|và|va|' +
    'playlist|album|mix|remix|nonstop|medley|collection|compilation';
  const FLUFF_PREFIX_RE = new RegExp('^.*?(?:(?:[\\s:,\\-–—|+]*(?:\\d{1,2}\\s*)?(?:' + FLUFF_WORDS + ')(?=$|[\\s:,\\-–—|+]))+)', 'i');

  function stripLeadingFluff(text) {
    const t0 = String(text || '').trim();
    const m = t0.match(FLUFF_PREFIX_RE);
    if (m && m[0].length >= 3 && m[0].length < t0.length) {
      const rest = t0.slice(m[0].length).replace(/^[\s\-–—|•:,.]+/, '').trim();
      if (rest) return rest;
    }
    return t0;
  }

  function looksLikeVideoTitle(title) {
    const t = String(title || '');
    const words = norm(t).split(' ').filter(Boolean).length;
    if (words >= 6) return true;
    if (/[|｜•·–—]|\s-\s|["“”'‘’]|\.{2,}|…/.test(t)) return true;
    return /\b(?:official|mv|m\/v|lyric|lyrics|video|live|remix|full|mix|liên khúc|tình ca|những|tuyển tập|album|playlist|cover)\b/i.test(t);
  }

  function titleCandidates(rawTitle) {
    const base = String(rawTitle || '').trim();
    const out = [];
    const seen = new Set();
    const add = (text) => {
      let t = String(text || '').replace(/\.{2,}\s*$|…+\s*$/g, '').trim();
      t = t.replace(/^\s*(?:\d{1,2}\s*[.)\-:]|track\s*\d+\s*[:.\-]?)\s*/i, '');
      t = stripQuotes(t.replace(/^[\s\-–—|•:,.]+|[\s\-–—|•:,.]+$/g, ''));
      if (!t) return;
      const words = t.split(/\s+/).filter(Boolean);
      if (words.length < 2 || words.length > 14) return;
      const key = norm(t);
      if (!key || seen.has(key)) return;
      seen.add(key);
      out.push(t);
    };
    // quoted phrases first ("...", “…”, '...', 「…」)
    const qre = /["“”'‘’「」『』]([^"“”'‘’「」『』]{4,})["“”'‘’「」『』]/g;
    let m;
    while ((m = qre.exec(base))) { add(m[1]); add(stripLeadingFluff(m[1])); }
    const chunks = splitTitleChunks(base);
    for (const c of chunks) add(c);
    // fluff-stripped versions of the title and every chunk (up to two passes),
    // then split again: "Gấp đôi … với 2 bản tình ca A - B" -> "A", "B".
    const pool = [base, ...chunks];
    for (const p of pool) {
      const s1 = stripLeadingFluff(p);
      if (s1 && s1 !== p) {
        add(s1);
        for (const c of splitTitleChunks(s1)) add(c);
        const s2 = stripLeadingFluff(s1);
        if (s2 && s2 !== s1) { add(s2); for (const c of splitTitleChunks(s2)) add(c); }
      }
    }
    if (!out.length) add(base);
    return out;
  }

  async function findFromNoisyTitle(artist, rawTitle, duration, searchCache) {
    const cands = titleCandidates(rawTitle);
    if (!cands.length) return null;
    const sc = searchCache || new Map();
    const searchCached = async (params) => {
      const key = JSON.stringify(params);
      if (!sc.has(key)) sc.set(key, await lrclibSearchParams(params));
      return sc.get(key);
    };
    let best = null;
    let bestScore = 0;
    let queries = 0;
    for (const cand of cands) {
      if (queries >= 12) break;
      const candTokens = norm(cand).split(' ').filter(Boolean);
      if (candTokens.length < 2 || !hasMeaningfulTokens(candTokens)) continue;
      let results = await searchCached({ track_name: cand });
      queries++;
      if (!results.length && queries < 12) {
        results = await searchCached({ q: cand });
        queries++;
      }
      if (!results.length) continue;
      const candSet = new Set(candTokens);
      let order = 0;
      for (const item of results) {
        order++;
        if (!item || !item.syncedLyrics) continue;
        const titleKey = norm(item.trackName || '');
        const tTokens = titleKey.split(' ').filter(Boolean);
        if (tTokens.length < 2 || !hasMeaningfulTokens(tTokens)) continue;
        // the LRCLIB title must appear in full inside the candidate phrase
        if (!tTokens.every((tok) => candSet.has(tok))) continue;
        const itemDur = Number(item.duration) || 0;
        if (!itemDur) continue;
        if (duration > 0 && itemDur > duration + 6) continue; // song can't be longer than the video/session
        const aSim = Math.max(artistSim(norm(artist), norm(item.artistName)),
          artistSim(norm(primaryArtist(artist)), norm(item.artistName)));
        let score = Math.min(8, tTokens.length) + aSim * 4 + Math.max(0, 1.5 - 0.06 * order);
        if (duration > 0) score += Math.max(0, 1 - Math.abs(duration - itemDur) / Math.max(1, duration)) * 0.5;
        if (score > bestScore) {
          best = Object.assign({}, item, { _confidence: 'medium' });
          bestScore = score;
        }
      }
    }
    return best;
  }

  function shapeLyrics(item, provider) {
    if (!item) return null;
    let synced = item.syncedLyrics || null;
    if (synced) {
      const last = lrcLastTime(synced);
      if (last <= 0 || (item.duration && last > Number(item.duration) + 30)) synced = null;
    }
    const plain = item.plainLyrics || stripLrc(synced) || stripLrc(item.syncedLyrics);
    if (!synced && !plain) return null;
    return {
      found: true,
      id: item.id != null ? item.id : null,
      track: item.trackName || '',
      artist: item.artistName || '',
      album: item.albumName || '',
      duration: item.duration != null ? item.duration : null,
      synced: synced,
      plain: plain,
      instrumental: !!item.instrumental,
      provider: provider || 'LRCLIB',
      confidence: item._confidence || 'high',
    };
  }

  /* --------------------------------------------------- custom lyrics store */

  function customLyricsParts(text) {
    const t = String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n').trim();
    if (!t) return { synced: null, plain: null };
    if (lrcLastTime(t) > 0) return { synced: t, plain: stripLrc(t) || t };
    return { synced: null, plain: t };
  }

  function customKeyFor(artist, title) { return norm(artist) + '|' + norm(title); }

  function customGet(artist, title) {
    const a = String(artist || '').trim();
    const t = String(title || '').trim();
    if (!t) return { key: null, entry: null };
    const key = customKeyFor(a, t);
    const entry = loadCustom()[key];
    if (entry && typeof entry === 'object' && String(entry.text || '').trim()) return { key, entry };
    return { key: null, entry: null };
  }

  function customTrackResult(entry, key, duration) {
    const parts = customLyricsParts(entry.text);
    return {
      found: true,
      id: null,
      track: entry.title || '',
      artist: entry.artist || '',
      album: '',
      duration: duration || null,
      synced: parts.synced,
      plain: parts.plain || '',
      instrumental: false,
      provider: 'Kho của bạn',
      confidence: 'high',
      custom: true,
      customKey: key,
      live: false,
      liveVersion: false,
      syncReliable: true,
      durationDiff: 0,
    };
  }

  /* -------------------------------------------------------- status & config */

  function nativeNow() {
    try {
      const raw = N.getNowPlaying ? N.getNowPlaying() : '';
      const parsed = JSON.parse(raw || '{}');
      return parsed && typeof parsed === 'object' ? parsed : { enabled: false, sessions: [] };
    } catch (e) { return { enabled: false, sessions: [] }; }
  }

  function makeStatus() {
    const nat = nativeNow();
    return {
      local: true,
      platform: 'android',
      spotifyConfigured: false,
      spotifyConnected: false,
      lastfmConfigured: false,
      auddConfigured: !!loadCfg().audd.apiToken,
      neteaseEnabled: false,
      notificationAccess: !!nat.enabled,
      mediaConnected: nat.connected !== undefined ? !!nat.connected : !!nat.enabled,
    };
  }

  function sanitizeId(text) {
    return String(text || '').replace(/[^a-z0-9]+/gi, '-').replace(/^-+|-+$/g, '').toLowerCase() || 'session';
  }

  function handleNow(query) {
    const prefer = String(query.get('source') || 'auto').trim().slice(0, 40) || 'auto';
    const status = makeStatus();
    const nat = nativeNow();
    const raw = Array.isArray(nat.sessions) ? nat.sessions : [];
    const used = {};
    const candidates = [];
    for (const s of raw) {
      const title = String((s && s.title) || '').trim();
      if (!title) continue;
      const app = String(s.app || 'Nhạc').trim() || 'Nhạc';
      const base = sanitizeId(app);
      const n = used[base] || 0;
      used[base] = n + 1;
      const key = 'local:' + (n === 0 ? base : `${base}-${n + 1}`);
      const playing = !!s.isPlaying;
      const duration = Number(s.duration) > 0 ? Number(s.duration) : null;
      candidates.push({
        source: 'local',
        key,
        kinds: ['local'],
        label: `Điện thoại · ${app}`,
        title,
        artist: String(s.artist || '').trim(),
        album: String(s.album || '').trim(),
        art: s.art || null,
        isPlaying: playing,
        position: duration && typeof s.position === 'number' ? Math.max(0, s.position) : null,
        duration,
        app,
        device: '',
        playing,
        unidentified: false,
        site: '',
      });
    }

    let chosen = null;
    let reason = 'none';
    if (candidates.length) {
      const pref = prefer !== 'auto' ? candidates.find((c) => c.key === prefer) : null;
      const playing = candidates.filter((c) => c.playing);
      if (prefer !== 'auto' && pref) {
        if (pref.playing) { chosen = pref; reason = 'preferred'; }
        else if (playing.length) { chosen = playing[0]; reason = 'fallback'; }
        else { chosen = pref; reason = 'paused'; }
      } else if (playing.length) {
        chosen = playing[0];
        reason = 'auto';
      } else {
        chosen = candidates[0];
        reason = 'paused';
      }
    }

    let track = null;
    if (chosen) {
      track = Object.assign({}, chosen);
      delete track.playing;
      delete track.order;
    }
    const available = candidates.map((c) => ({
      key: c.key, kinds: c.kinds, label: c.label, playing: c.playing, title: c.title, artist: c.artist,
      device: '', app: c.app, unidentified: false, site: '',
    }));
    return {
      track,
      chosen: chosen ? { key: chosen.key, label: chosen.label, reason, playing: chosen.playing } : null,
      preferred: prefer,
      available,
      sources: status,
    };
  }

  /* ----------------------------------------------------------- recognizer */

  function randomHex(n) {
    let s = '';
    try {
      const arr = new Uint8Array(n);
      crypto.getRandomValues(arr);
      for (let i = 0; i < arr.length; i++) s += arr[i].toString(16).padStart(2, '0');
    } catch (e) {
      for (let i = 0; i < n; i++) s += Math.floor(Math.random() * 256).toString(16).padStart(2, '0');
    }
    return s;
  }

  function concatBytes(parts) {
    let len = 0;
    for (const p of parts) len += p.length;
    const out = new Uint8Array(len);
    let off = 0;
    for (const p of parts) { out.set(p, off); off += p.length; }
    return out;
  }

  async function handleRecognize(payload) {
    const token = loadCfg().audd.apiToken;
    if (!token) return { body: { ok: false, error: 'not-configured' } };
    if (!payload.bytes || payload.bytes.length < 1000) {
      return { body: { ok: false, error: 'empty', message: 'Không thu được âm thanh. Thử lại nhé.' } };
    }
    const ctype = String(payload.contentType || 'audio/wav').split(';')[0].trim() || 'audio/wav';
    const ext = { 'audio/wav': 'wav', 'audio/x-wav': 'wav', 'audio/wave': 'wav', 'audio/webm': 'webm', 'audio/ogg': 'ogg', 'audio/mp4': 'm4a', 'audio/mpeg': 'mp3' }[ctype] || 'wav';
    const boundary = '----loi' + randomHex(10);
    const field = (name, value) => utf8Encode(`--${boundary}\r\nContent-Disposition: form-data; name="${name}"\r\n\r\n${value}\r\n`);
    const body = concatBytes([
      field('api_token', token),
      field('return', 'spotify'),
      utf8Encode(`--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="clip.${ext}"\r\nContent-Type: ${ctype}\r\n\r\n`),
      payload.bytes,
      utf8Encode('\r\n'),
      utf8Encode(`--${boundary}--\r\n`),
    ]);
    const { status, data } = await httpJson('POST', 'https://api.audd.io/', { 'Content-Type': `multipart/form-data; boundary=${boundary}` }, body);
    if (status !== 200 || !data) return { body: { ok: false, error: 'network', message: 'Không gọi được dịch vụ nhận diện. Kiểm tra kết nối mạng nhé.' } };
    if (data.status !== 'success') {
      const err = data.error || {};
      return { body: { ok: false, error: 'provider', message: err.error_message || 'Dịch vụ nhận diện báo lỗi.' } };
    }
    const result = data.result;
    if (!result) return { body: { ok: true, match: null } };
    const spotify = result.spotify || {};
    const images = (spotify.album && spotify.album.images) || [];
    return {
      body: {
        ok: true,
        match: {
          title: result.title || '',
          artist: result.artist || '',
          album: result.album || '',
          art: images.length ? images[0].url : null,
        },
      },
    };
  }

  /* ------------------------------------------------------------- API routing */

  async function handleLyrics(query) {
    const id = query.get('id');
    const artist = String(query.get('artist') || '').trim();
    const title = String(query.get('title') || '').trim();
    const album = String(query.get('album') || '').trim();
    const durationNum = Number(query.get('duration')) || 0;
    const fresh = query.get('fresh') === '1';
    const ownMatchedLyrics = (item, base) => {
      let result = base;
      if (item && result) {
        const own = customGet(item.artistName || '', item.trackName || '');
        if (own.entry) {
          const parts = customLyricsParts(own.entry.text);
          const patched = Object.assign({}, item, { syncedLyrics: parts.synced, plainLyrics: parts.plain, _confidence: 'high' });
          const shaped = shapeLyrics(patched, 'Kho của bạn');
          if (shaped) { shaped.custom = true; shaped.customKey = own.key; shaped.confidence = 'high'; result = shaped; }
        }
      }
      return result;
    };
    if (id) {
      // Own-lyrics version in the cache key: adding/editing/deleting "Lời của
      // bạn" for a song opened from search results takes effect immediately.
      const key = 'id:' + id + '|cv' + customVersion();
      if (!fresh) { const hit = memGet(key); if (hit) return hit; }
      const { status, data } = await httpJson('GET', 'https://lrclib.net/api/get/' + encodeURIComponent(id), LRCLIB_HEADERS);
      const item = status === 200 ? data : null;
      const result = ownMatchedLyrics(item, shapeLyrics(item, 'LRCLIB') || { found: false });
      memSet(key, result);
      return result;
    }
    if (!title) return { found: false, error: 'missing-title' };

    // 1) the listener's own lyrics always win for this track
    const own = customGet(artist, title);
    if (own.entry) return customTrackResult(own.entry, own.key, durationNum);

    const ck = ['ly-and-1', norm(artist), norm(title), norm(album), Math.round(durationNum)].join('|');
    if (!fresh) { const hit = memGet(ck); if (hit) return hit; }

    const sharedSearch = new Map();
    let item = await findLrclibItem(artist, title, durationNum, sharedSearch);
    if (!item && looksLikeVideoTitle(title)) {
      // messy video title from YouTube/other apps: try parsed song phrases
      item = await findFromNoisyTitle(artist, title, durationNum, sharedSearch);
    }
    // lyrics added under the matched (canonical) song title also apply
    const result = ownMatchedLyrics(item, shapeLyrics(item, 'LRCLIB') || { found: false });
    memSet(ck, result);
    return result;
  }

  async function handleSearch(query) {
    const q = String(query.get('q') || '').trim();
    if (!q) return { results: [] };
    const { status, data } = await httpJson('GET', 'https://lrclib.net/api/search?' + new URLSearchParams({ q }).toString(), LRCLIB_HEADERS);
    const items = status === 200 && Array.isArray(data) ? data.slice(0, 15) : [];
    return {
      results: items.map((i) => ({
        id: i.id,
        track: i.trackName || '',
        artist: i.artistName || '',
        album: i.albumName || '',
        duration: i.duration,
        synced: !!i.syncedLyrics,
        instrumental: !!i.instrumental,
      })),
    };
  }

  function handleCustomGet(query) {
    const key = String(query.get('key') || '').trim();
    const store = loadCustom();
    if (key) {
      const entry = store[key];
      return { entry: entry && typeof entry === 'object' ? entry : null };
    }
    return { entry: customGet(query.get('artist'), query.get('title')).entry };
  }

  function handleCustomSave(payload) {
    if (!payload || typeof payload !== 'object') return { status: 400, body: { ok: false, error: 'Dữ liệu không hợp lệ.' } };
    const text = String(payload.text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n').trim();
    if (!text) return { status: 400, body: { ok: false, error: 'Chưa có lời để lưu.' } };
    if (text.length > 100000) return { status: 400, body: { ok: false, error: 'Lời quá dài (tối đa 100.000 ký tự).' } };
    const store = loadCustom();
    const key = String(payload.key || '').trim();
    const stamp = Math.floor(Date.now() / 1000);
    if (key && store[key]) {
      store[key].text = text;
      store[key].synced = lrcLastTime(text) > 0;
      store[key].updatedAt = stamp;
    } else {
      const title = String(payload.title || '').trim().slice(0, 300);
      const artist = String(payload.artist || '').trim().slice(0, 300);
      if (!title) return { status: 400, body: { ok: false, error: 'Thiếu tên bài.' } };
      const k = customKeyFor(artist, title);
      store[k] = { key: k, title, artist, text, synced: lrcLastTime(text) > 0, updatedAt: stamp };
      saveCustom(store);
      return { status: 200, body: { ok: true, entry: Object.assign({}, store[k]), version: customVersion() } };
    }
    saveCustom(store);
    return { status: 200, body: { ok: true, entry: Object.assign({}, store[key]), version: customVersion() } };
  }

  function handleCustomDelete(payload) {
    const key = String((payload && payload.key) || '').trim();
    const store = loadCustom();
    const existed = Object.prototype.hasOwnProperty.call(store, key);
    if (existed) { delete store[key]; saveCustom(store); }
    return { status: 200, body: { ok: true, deleted: existed, version: customVersion() } };
  }

  function parseJsonBody(payload) {
    if (payload && payload.text) {
      try { return JSON.parse(payload.text); } catch (e) { return null; }
    }
    return null;
  }

  async function route(method, pathname, query, payload) {
    if (pathname === '/api/status') return { status: 200, body: makeStatus() };

    if (pathname === '/api/config') {
      if (method === 'GET') {
        const cfg = loadCfg();
        return {
          status: 200,
          body: {
            config: {
              audd: { apiToken: cfg.audd.apiToken },
              spotify: { clientId: '' },
              lastfm: { apiKey: '', username: '' },
              netease: { enabled: false },
            },
            status: makeStatus(),
            redirectUri: '',
            configPath: 'Trên điện thoại',
          },
        };
      }
      const body = parseJsonBody(payload) || {};
      saveCfg(body);
      return { status: 200, body: { ok: true, status: makeStatus() } };
    }

    if (pathname === '/api/now') return { status: 200, body: handleNow(query) };
    if (pathname === '/api/lyrics') return { status: 200, body: await handleLyrics(query) };
    if (pathname === '/api/search') return { status: 200, body: await handleSearch(query) };
    if (pathname === '/api/custom') {
      if (method === 'GET') return { status: 200, body: handleCustomGet(query) };
      return handleCustomSave(parseJsonBody(payload));
    }
    if (pathname === '/api/custom/delete') return handleCustomDelete(parseJsonBody(payload));

    if (pathname === '/api/recognize') {
      const body = await handleRecognize(payload || {});
      return { status: 200, body: body.body };
    }
    if (pathname === '/api/recognize/system') {
      return {
        status: 200,
        body: {
          ok: false,
          error: 'unsupported',
          message: 'Điện thoại không ghi trực tiếp được âm thanh hệ thống. Hãy đưa máy lại gần loa để nghe bằng micro, hoặc tìm bài thủ công nhé.',
        },
      };
    }
    return { status: 404, body: { error: 'not found' } };
  }

  /* ------------------------------------------------------------ fetch shim */

  async function readBody(init) {
    const b = init.body;
    if (b == null || b === '') return { text: '', bytes: null };
    if (typeof b === 'string') return { text: b, bytes: null };
    if (typeof URLSearchParams !== 'undefined' && b instanceof URLSearchParams) return { text: b.toString(), bytes: null };
    if (typeof Blob !== 'undefined' && b instanceof Blob) return { text: '', bytes: new Uint8Array(await b.arrayBuffer()) };
    if (b instanceof ArrayBuffer) return { text: '', bytes: new Uint8Array(b) };
    if (ArrayBuffer.isView(b)) return { text: '', bytes: new Uint8Array(b.buffer, b.byteOffset, b.byteLength) };
    return { text: String(b), bytes: null };
  }

  const realFetch = window.fetch.bind(window);
  window.fetch = function loiFetch(input, init) {
    const urlStr = typeof input === 'string' ? input : (input && input.url) || '';
    let u = null;
    try { u = new URL(urlStr, location.href); } catch (e) { u = null; }
    const isApi = !!(u && u.origin === location.origin && u.pathname.indexOf('/api/') === 0);
    if (!isApi) return realFetch(input, init);
    const method = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    const headers = (init && init.headers) || {};
    const contentType = headers['Content-Type'] || headers['content-type'] || (input && input.headers && input.headers.get && input.headers.get('Content-Type')) || '';
    const opts = init || {};
    return readBody(opts).then((raw) => {
      const payload = { text: raw.text, bytes: raw.bytes, contentType };
      return route(method, u.pathname, u.searchParams, payload);
    }).then((res) => new Response(JSON.stringify(res.body), {
      status: res.status || 200,
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    })).catch((err) => new Response(JSON.stringify({ ok: false, error: 'native', message: String(err && err.message || err) }), {
      status: 200,
      headers: { 'Content-Type': 'application/json; charset=utf-8' },
    }));
  };

  /* ------------------------------------------------------------- overlay UI */

  const ov = { visible: false, last: null, lastSig: '' };

  window.LoiOverlay = {
    available: true,
    get visible() { return ov.visible; },
    sync(payload) {
      const lines = payload && Array.isArray(payload.lines) ? payload.lines : [];
      if (!lines.length) {
        ov.last = null;
        ov.lastSig = '';
        if (ov.visible) this.hide();
        else if (window.LoiOverlayChanged) window.LoiOverlayChanged();
        return;
      }
      ov.last = payload;
      if (ov.visible) {
        const sig = `${payload.key}|${payload.index}`;
        if (sig !== ov.lastSig) {
          ov.lastSig = sig;
          try { N.overlayLines(JSON.stringify({ lines: payload.lines, index: payload.index, key: payload.key })); } catch (e) { /* ignore */ }
        }
      }
      if (window.LoiOverlayChanged) window.LoiOverlayChanged();
    },
    toggle() {
      if (ov.visible) this.hide();
      else this.show();
    },
    show() {
      const p = ov.last;
      if (!p || !p.lines || !p.lines.length) return;
      ov.visible = true;
      ov.lastSig = `${p.key}|${p.index}`;
      try {
        N.overlayShow(JSON.stringify({ lines: p.lines, index: p.index, key: p.key }));
      } catch (e) { ov.visible = false; }
      if (window.LoiOverlayChanged) window.LoiOverlayChanged();
    },
    hide() {
      ov.visible = false;
      try { N.overlayHide(); } catch (e) { /* ignore */ }
      if (window.LoiOverlayChanged) window.LoiOverlayChanged();
    },
    onNativeClosed() {
      ov.visible = false;
      if (window.LoiOverlayChanged) window.LoiOverlayChanged();
    },
  };

  window.LoiHooks = {
    platform: 'android',
    setKeepAwake(on) { try { N.keepAwake(!!on); } catch (e) { /* ignore */ } },
    copy(text) { N.copy(String(text || '')); },
    openNotificationAccess() { try { N.openNotificationAccess(); } catch (e) { /* ignore */ } },
    mediaEnabled() {
      const n = nativeNow();
      return !!((n.enabled && n.connected !== false) || n.live);
    },
    // Native microphone recorder (AudioRecord -> WAV). More reliable than
    // WebView getUserMedia on Android; callbacks arrive through __loiNative.
    hasMicPermission() { try { return !!(N.hasMicPermission && N.hasMicPermission()); } catch (e) { return false; } },
    recordMic(seconds, token) { N.recordMic(Number(seconds) || 8, String(token || '')); },
    stopMic() { try { N.stopMic(); } catch (e) { /* ignore */ } },
    takeMicRecording() { try { return (N.takeMicRecording && N.takeMicRecording()) || ''; } catch (e) { return ''; } },
    // Installed music apps + browsers that the notification-access permission is
    // allowed to read (messages / social apps are never included).
    supportedApps() {
      try { return JSON.parse((N.supportedMusicApps && N.supportedMusicApps()) || '[]'); } catch (e) { return []; }
    },
  };

  /* ----------------------------------------------- links & PWA niceties */

  // External links (developer.spotify.com, Google, ...) open in the browser.
  try {
    window.open = function (url) {
      try { N.openExternal(String(url || '')); } catch (e) { /* ignore */ }
      return null;
    };
    document.addEventListener('click', (e) => {
      const a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
      if (!a) return;
      const href = a.getAttribute('href') || '';
      if (/^https?:\/\//i.test(href) && href.indexOf('appassets.local') === -1) {
        e.preventDefault();
        try { N.openExternal(href); } catch (err) { /* ignore */ }
      }
    }, true);
  } catch (e) { /* ignore */ }

  // The bundled shell is already offline; never register a service worker in
  // the app, and remove any registration left over from an older build — a
  // stale service worker could keep serving old JS after an over-the-top
  // app update (only a clean uninstall would fix that otherwise).
  try {
    if (navigator.serviceWorker) {
      navigator.serviceWorker.register = function () { return Promise.reject(new Error('sw disabled in app')); };
      if (navigator.serviceWorker.getRegistrations) {
        navigator.serviceWorker.getRegistrations().then(function (regs) {
          (regs || []).forEach(function (r) { try { r.unregister(); } catch (e) { /* ignore */ } });
        }).catch(function () {});
      }
    }
    if (window.caches && caches.keys) {
      caches.keys().then(function (keys) {
        (keys || []).forEach(function (k) { try { caches.delete(k); } catch (e) { /* ignore */ } });
      }).catch(function () {});
    }
  } catch (e) { /* ignore */ }
})();
