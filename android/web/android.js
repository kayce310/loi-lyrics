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
    updateStatus(info) {
      try { if (window.LoiHooks && window.LoiHooks.onUpdateStatus) window.LoiHooks.onUpdateStatus(info || {}); } catch (e) { /* ignore */ }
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

  // Character-level closeness for alias / typo tolerance (mirrors
  // artist_text_sim in server.py): identical or containing compact names are
  // close, otherwise a normalized Levenshtein ratio.
  function artistNameSim(a, b) {
    const ca = norm(a).replace(/ /g, '');
    const cb = norm(b).replace(/ /g, '');
    if (!ca || !cb) return 0;
    if (ca === cb) return 1;
    if (Math.min(ca.length, cb.length) >= 3 && (ca.indexOf(cb) !== -1 || cb.indexOf(ca) !== -1)) return 0.9;
    let prev = new Array(cb.length + 1);
    for (let j = 0; j <= cb.length; j++) prev[j] = j;
    for (let i = 1; i <= ca.length; i++) {
      const cur = [i];
      for (let j = 1; j <= cb.length; j++) {
        cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca[i - 1] === cb[j - 1] ? 0 : 1));
      }
      prev = cur;
    }
    return 1 - prev[cb.length] / Math.max(ca.length, cb.length);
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

  /* ------------------------------------------- lyric-version trust
     Same rules as server.py: LRCLIB often holds many uploads for one song
     (official studio lyrics, live sessions, remixes, truncated copies). Trust
     is judged from the entry itself (coverage of its declared duration, long
     gaps between lines, line density, synced/plain agreement, edition tags)
     plus how well it fits the playing track, so the result never depends on
     LRCLIB's result order. */

  const VARIANT_LIVE_RE = /\b(live|concert|unplugged|in\s+concert|on\s+stage|live\s+at|live\s+from|live\s+session|studio\s+live\s+session|en\s+vivo|ao\s+vivo)\b/i;
  const VARIANT_REMIX_RE = /\b(remix|rmx|mashup|bootleg|vinahouse|nonstop|lofi|lo-fi|sped\s*up|speed(?:\s*up)?|nightcore|slowed|extended\s+mix|club\s+mix)\b/i;
  const VARIANT_COVER_RE = /\b(cover|karaoke|parody|instrumental|piano\s+version|music\s+box|lullaby)\b/i;
  const VARIANT_ACOUSTIC_RE = /\b(acoustic)\b/i;
  const JUNK_ALBUM_RE = /\b(radio|playlist|videos?|chill|đề xuất|de xuat|tuyển tập|tuyen tap|compilation|collection|top\s*\d*|hits?|nonstop|mix|lofi|lo-fi)\b/i;
  const DOMAIN_ALBUM_RE = /(https?:\/\/|www\.|\.(?:com|vn|net|org|info|io|me)\b)/i;

  function lrcStampTime(m) {
    const frac = parseInt(((m[3] || '0') + '000').slice(0, 3), 10) / 1000;
    return parseInt(m[1], 10) * 60 + parseInt(m[2], 10) + frac;
  }

  function parseLrcLines(text) {
    const out = [];
    for (const raw of String(text || '').split(/\r?\n/)) {
      const re = /\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]/g;
      const stamps = [];
      let m;
      while ((m = re.exec(raw))) stamps.push(m);
      if (!stamps.length) continue;
      const body = raw.replace(/\[[^\]]*\]/g, '').trim();
      if (!body) continue;
      out.push({ t: lrcStampTime(stamps[0]), text: body });
    }
    return out;
  }

  function variantTags(item) {
    const text = [((item && item.trackName) || ''), ((item && item.albumName) || '')].join(' ');
    const tags = [];
    if (VARIANT_LIVE_RE.test(text)) tags.push('live');
    if (VARIANT_REMIX_RE.test(text)) tags.push('remix');
    if (VARIANT_COVER_RE.test(text)) tags.push('cover');
    if (VARIANT_ACOUSTIC_RE.test(text)) tags.push('acoustic');
    return tags.sort();
  }

  function lyricQuality(item, fallbackDuration) {
    item = item || {};
    const synced = item.syncedLyrics || '';
    const declared = Number(item.duration) || 0;
    const refDur = declared || Number(fallbackDuration) || 0;
    const entries = parseLrcLines(synced);
    const tags = variantTags(item);
    if (!entries.length) {
      return {
        score: 0, hasSynced: false, lines: 0, unique: 0, coverage: null, first: null, last: null,
        maxGap: null, longGaps: 0, density: null, declared: declared || null, variant: tags,
      };
    }
    const times = entries.map((e) => e.t);
    const texts = entries.map((e) => e.text);
    const first = times[0];
    const last = times[times.length - 1];
    const gaps = [];
    for (let i = 1; i < times.length; i++) gaps.push(times[i] - times[i - 1]);
    const softThr = refDur ? Math.max(12, 0.045 * refDur) : 12;
    const hardThr = refDur ? Math.max(20, 0.075 * refDur) : 20;
    let longGaps = 0, hardGaps = 0, maxGap = 0;
    for (const g of gaps) {
      if (g > softThr) longGaps++;
      if (g > hardThr) hardGaps++;
      if (g > maxGap) maxGap = g;
    }
    let score = 0;
    let coverage = null;
    let trailing = null;
    if (refDur > 0) {
      coverage = last / refDur;
      score += 3.0 * Math.max(0, Math.min(1, (coverage - 0.5) / 0.4));
      trailing = refDur - last;
      if (trailing > Math.max(45, 0.2 * refDur)) score -= 0.5;
    } else {
      score += 1.5;
    }
    score += Math.max(0, 1.8 - 0.35 * longGaps - 0.55 * hardGaps);
    let density = null;
    if (refDur > 0) {
      density = entries.length / (refDur / 60);
      score += 1.4 * Math.max(0, Math.min(1, (density - 4) / 8));
    } else {
      score += 0.7;
    }
    const plain = item.plainLyrics || '';
    if (plain && synced) {
      const stoks = norm(texts.join(' ')).split(' ').filter(Boolean).length;
      const ptoks = norm(plain).split(' ').filter(Boolean).length;
      if (ptoks > 12 && stoks > 0 && ptoks > stoks * 1.3 + 8) score -= 0.6;
    }
    return {
      score: Math.round(Math.max(0, score) * 1000) / 1000,
      hasSynced: true,
      lines: entries.length,
      unique: new Set(texts.map((t) => norm(t))).size,
      coverage: coverage != null ? Math.round(coverage * 1000) / 1000 : null,
      first: Math.round(first * 100) / 100,
      last: Math.round(last * 100) / 100,
      maxGap: Math.round(maxGap * 10) / 10,
      longGaps,
      density: density != null ? Math.round(density * 100) / 100 : null,
      declared: declared || null,
      trailing: trailing != null ? Math.round(trailing * 10) / 10 : null,
      variant: tags,
    };
  }

  function isLowTrustQuality(q) {
    if (!q || !q.hasSynced) return false;
    const cov = q.coverage;
    const score = q.score || 0;
    if (cov != null && cov < 0.62) return true;
    // Long instrumental breaks are legitimate in slow songs; only warn when
    // they come together with a low trust score and lyrics ending early.
    if (cov != null && cov < 0.78 && (q.longGaps || 0) >= 2 && score < 2.6) return true;
    return false;
  }

  function publicQuality(q) {
    if (!q) return null;
    return {
      lines: q.lines || 0,
      coverage: q.coverage != null ? q.coverage : null,
      longGaps: q.longGaps || 0,
      maxGap: q.maxGap != null ? q.maxGap : null,
      variant: (q.variant || []).slice().sort(),
      low: isLowTrustQuality(q),
    };
  }

  function compareTitles(itemTitle, itemArtist, title, artist) {
    const itVariants = titleVariants(itemTitle, itemArtist);
    const ntVariants = titleVariants(title, artist);
    let best = null;
    for (const it of itVariants) {
      for (const nt of ntVariants) {
        const sim = setSimilarity(it, nt);
        const e = sim[0] === 1 && sim[1] === 1;
        const key = [e ? 1 : 0, Math.round(sim[0] * 1e6), Math.round(sim[1] * 1e6)];
        const better = !best || key[0] > best.key[0] ||
          (key[0] === best.key[0] && (key[1] > best.key[1] || (key[1] === best.key[1] && key[2] > best.key[2])));
        if (better) {
          const ns = new Set(nt);
          const is = new Set(it);
          best = {
            key, exact: e, jacc: sim[0], contain: sim[1],
            extraItem: it.filter((x) => !ns.has(x)).length,
            extraQuery: nt.filter((x) => !is.has(x)).length,
          };
        }
      }
    }
    return {
      exact: best ? best.exact : false, jacc: best ? best.jacc : 0, contain: best ? best.contain : 0,
      extraItem: best ? best.extraItem : 0, extraQuery: best ? best.extraQuery : 0,
      itVariants, ntVariants,
    };
  }

  function titleAcceptable(cmp, artistMatch, strict) {
    if (!cmp) return false;
    if (cmp.exact) return true;
    const jacc = cmp.jacc;
    const contain = cmp.contain;
    const extraIt = cmp.extraItem || 0;
    const extraNt = cmp.extraQuery || 0;
    if (strict) {
      if (jacc < 0.9) return false;
      if (extraNt === 0 && extraIt >= 2 && jacc < 0.95) return false;
      return true;
    }
    if (artistMatch) {
      if (extraNt === 0 && extraIt >= 2 && jacc < 0.78) return false;
      if (jacc >= 0.45) return true;
      if (contain >= 0.85 && extraIt === 0) return true;
      return false;
    }
    if (extraNt === 0 && extraIt >= 2 && jacc < 0.78) return false;
    return jacc >= 0.55 || (contain >= 0.9 && Math.min.apply(null, cmp.itVariants.map((v) => v.length)) >= 2);
  }

  function verifyMatch(item, artist, title, duration, allowRemoteArtist) {
    const cmp = compareTitles(item.trackName, item.artistName, title, artist);
    if (!cmp.itVariants.length || !cmp.ntVariants.length) return null;
    const aQuery = norm(artist);
    const aSim = aQuery ? artistSim(aQuery, norm(item.artistName)) : 0;
    const state = !aQuery ? 'unknown' : (aSim >= 0.6 ? 'match' : 'mismatch');
    // Same-title songs by unrelated artists are common ("Supercar" alone has
    // 20+ LRCLIB entries by different acts). A name mismatch is only tolerated
    // for typos / aliases — or when rankCandidates() has confirmed this act
    // dominates LRCLIB's results for the title.
    if (state === 'mismatch' && artistNameSim(artist, item.artistName) < 0.7 && !allowRemoteArtist) return null;
    // With no artist at all, a one-word title ("Supercar", "Attention") plus a
    // similar duration is too ambiguous to pick between unrelated artists'
    // songs; only distinctive multi-word titles are safe.
    if (state === 'unknown' && meaningfulTokenCount(title) < 2 && !allowRemoteArtist) return null;
    const synced = !!item.syncedLyrics;
    const instrumental = !!item.instrumental;
    const itemDur = Number(item.duration) || 0;
    const dur = Number(duration) || 0;
    const hasDur = !!(dur && itemDur);
    const diff = hasDur ? Math.abs(itemDur - dur) : null;
    let confidence;
    if (state === 'match') {
      if (!titleAcceptable(cmp, true, false)) return null;
      confidence = (cmp.exact || cmp.jacc >= 0.75 || cmp.contain >= 0.95) ? 'high' : 'medium';
    } else {
      if (!titleAcceptable(cmp, false, true)) return null;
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
    if (!titleAcceptable(cmp, artistMatch, false)) return null;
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

  // Normalized artist that clearly dominates strict title matches in a result
  // list (mirrors _dominant_title_artist in server.py): a unique title points
  // mostly at one act, a heavily reused title ("Supercar") is split between
  // unrelated artists. Returns "" when there is no strict majority.
  function dominantTitleArtistJS(results, title) {
    const counts = new Map();
    let total = 0;
    for (const item of results || []) {
      if (!item || typeof item !== 'object') continue;
      const cmp = compareTitles(item.trackName, item.artistName, title, '');
      if (!cmp.itVariants.length || !cmp.ntVariants.length) continue;
      if (!titleAcceptable(cmp, false, true)) continue;
      const a = norm(item.artistName);
      if (!a) continue;
      counts.set(a, (counts.get(a) || 0) + 1);
      total += 1;
    }
    if (!counts.size) return '';
    let top = '', topN = 0;
    for (const [k, n] of counts) {
      if (n > topN || (n === topN && k > top)) { top = k; topN = n; }
    }
    if (total === 1 || (topN >= 2 && topN * 2 > total)) return top;
    return '';
  }

  function rankCandidates(results, artist, title, duration, album) {
    const dur = Number(duration) || 0;
    const queryTags = variantTags({ trackName: title, albumName: album || '' });
    const liveQuery = queryTags.indexOf('live') !== -1;
    const tightLimit = liveQuery ? Math.max(10, 0.04 * dur) : Math.max(4, 0.02 * dur);
    const cleanT = norm(cleanQueryTitle(title) || title);
    const qAlbum = norm(album || '');
    const dominantArtist = dominantTitleArtistJS(results, title);
    const prelim = [];
    (results || []).forEach((item) => {
      if (!item || typeof item !== 'object') return;
      const remoteOk = !!dominantArtist && norm(item.artistName) === dominantArtist;
      const verdict = verifyMatch(item, artist, title, duration, remoteOk);
      if (!verdict) return;
      const base = scoreItem(item, artist, title, duration);
      if (base == null) return;
      const q = lyricQuality(item, duration);
      const itemDur = Number(item.duration) || 0;
      const durDiff = dur && itemDur ? Math.abs(itemDur - dur) : null;
      prelim.push({ item, verdict, base, q, durDiff });
    });
    if (!prelim.length) return [];
    const hasTight = dur > 0 && prelim.some((p) => p.durDiff != null && p.durDiff <= tightLimit);
    const ranked = prelim.map((p, order) => {
      let total = p.base + (p.verdict.confidence === 'high' ? 1.0 : 0);
      total += Math.min(2.5, p.q.score * 0.4);
      const tags = p.q.variant || [];
      const extra = tags.filter((t) => queryTags.indexOf(t) === -1);
      const missing = queryTags.filter((t) => tags.indexOf(t) === -1);
      if (extra.length) total -= (extra.indexOf('remix') !== -1 || extra.indexOf('cover') !== -1) ? 3.0 : 2.5;
      if (missing.length) total -= 2.0;
      if (hasTight && p.durDiff != null && p.durDiff > tightLimit) total -= 4.0;
      const cleanHit = (cleanT && norm(p.item.trackName) === cleanT) ? 1 : 0;
      if (cleanHit) total += 0.15;
      const albumRaw = String(p.item.albumName || '');
      const aIt = norm(albumRaw);
      if (aIt && DOMAIN_ALBUM_RE.test(albumRaw)) total -= 0.45;
      if (aIt && JUNK_ALBUM_RE.test(albumRaw)) total -= 0.25;
      if (qAlbum && aIt && (aIt === qAlbum || aIt.indexOf(qAlbum) !== -1 || qAlbum.indexOf(aIt) !== -1)) total += 0.4;
      return {
        total,
        order,
        sortKey: [
          Math.round(total * 10000) / 10000,
          Math.round(p.q.score * 10000) / 10000,
          -(p.durDiff != null ? p.durDiff : 99999),
          cleanHit,
          -norm(p.item.trackName || '').length,
          -aIt.length,
          aIt,
          String(p.item.id != null ? p.item.id : ''),
        ],
        item: p.item,
        confidence: p.verdict.confidence,
        quality: p.q,
      };
    });
    ranked.sort((a, b) => {
      for (let i = 0; i < a.sortKey.length; i++) {
        if (a.sortKey[i] < b.sortKey[i]) return 1;
        if (a.sortKey[i] > b.sortKey[i]) return -1;
      }
      return a.order - b.order;
    });
    return ranked.map((r) => Object.assign({}, r.item, {
      _confidence: r.confidence,
      _quality: r.quality,
      _rank: Math.round(r.total * 10000) / 10000,
      _order: r.order,
    }));
  }

  function pickBest(results, artist, title, duration, album) {
    const ranked = rankCandidates(results, artist, title, duration, album);
    if (!ranked.length) return { item: null, score: 0 };
    return { item: ranked[0], score: ranked[0]._rank || 0 };
  }

  /* ------------------------------------------------------- titles & artists */

  const QUOTE_CHARS = "'\"“”‘’`「」『』【】";
  const DECOR_WORDS = 'official|music|video|videos|mv|m|v|lyric|lyrics|audio|visualizer|visualiser|art|track|only|hd|hq|4k|8k|uhd|fhd|1080p|720p|480p|2160p|60fps|remaster|remastered|performance|stage|acoustic|cover|karaoke|instrumental|beat|vietsub|engsub|sub|phu|de|loi|viet|chinh|thuc|teaser|trailer|short|film|dance|practice|choreography|prod|produced|by|from|the|album|full|explicit|clean|radio|edit|extended|version|bonus|color|coded|letra|traducao|legendado|mmsub|amv|op|ed|ost|soundtrack|theme|remix|mashup|new|hot|trending|premiere|exclusive|reaction|officiel|officielle|clip|clips|paroles|parole|chanson|nouveaute';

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

  /* ------------------------------------------- title readings
     Port of server.py's lyrics_candidates: YouTube titles are often
     "Artist - Song (Official MV) | 4K" or "Song - Artist || Lyrics video"
     while the channel is a fan channel. Try every plausible (artist, song)
     reading of the title instead of trusting the raw metadata pair. */

  const DECOR_RE = new RegExp('^(?:' + DECOR_WORDS + ')$', 'i');
  const DECOR_STRONG_RE = /\b(official|video|videos|mv|m\/v|lyric|lyrics|audio|visuali[sz]er|vietsub|engsub|remaster(?:ed)?|live|acoustic|cover|karaoke|instrumental|performance|teaser|trailer|prod|produced|version|edit|remix|mashup|ost|soundtrack|4k|8k|hd|hq|1080p|720p|officiel|clip|paroles)\b/i;
  const TRAILING_DECOR_RE = new RegExp('\\s*(?:[-–—|]\\s*)?\\b(?:official\\s+)?(?:music\\s+video|lyric\\s+video|lyrics?\\s+video|video\\s*lyrics|visuali[sz]er|audio\\s+only|audio|m/v|mv|video)\\b(?:\\s+(?:' + DECOR_WORDS + '))*\\s*$', 'i');
  const TITLE_SEP_SPLIT_RE = /\s*(?:\||｜|•|·|\/\/)\s*|\s+\/\s+|\s+_\s+|\s+[-–—]\s+|\s*[–—]\s*/;
  const GENERIC_ARTISTS = new Set(['youtube', 'youtube music', 'vevo', 'topic', 'soundcloud', 'spotify', 'unknown']);
  const GENERIC_ARTIST_WORDS_RE = /\b(records|entertainment|official|channel|labels?|music|network|media|studio|studios|production|productions|film|group|tv|vevo|topic|soundcloud|spotify|youtube|unknown|1thek|smtown|weverse|stone)\b/i;

  function isDecoration(text) {
    const raw = String(text || '');
    if (/\b(bonus\s+track|full\s+album|out\s+now|streaming\s+now|available\s+now)\b/i.test(raw)) return true;
    if (/^\s*(ost|original\s+soundtrack)\b/i.test(raw)) return true;
    const tokens = norm(raw).split(' ').filter(Boolean);
    if (!tokens.length) return true;
    if (DECOR_STRONG_RE.test(raw)) {
      return tokens.every((t) => DECOR_RE.test(t) || /^\d+$/.test(t) || t === 'by' || t === 'the' || t === 'from');
    }
    return false;
  }

  function stripDecorBrackets(text) {
    return String(text || '').replace(/[(\[{]([^)\]}]*)[)\}\]]/g, (m, inner) => (isDecoration(inner) ? ' ' : m));
  }

  function stripTrailingDecor(text) {
    let t = String(text || '').trim();
    for (let i = 0; i < 4; i++) {
      const n = t.replace(TRAILING_DECOR_RE, '').replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, '');
      if (n === t) break;
      t = n;
    }
    return t;
  }

  function stripOst(text) {
    const t = String(text || '');
    const m = /\s*[-–—|:]?\s*\b(?:ost|original\s+soundtrack)\b\.?\s*[:.\-–—]?\s*\S.*$/i.exec(t);
    if (m && m.index > 0) return t.slice(0, m.index).replace(/[ \-–—|:(]+$/g, '');
    return t;
  }

  function splitTitleParts(title) {
    const parts = [];
    const rawParts = String(title || '').split(TITLE_SEP_SPLIT_RE);
    for (const raw of rawParts) {
      let part = stripOst(raw);
      part = stripDecorBrackets(part).trim();
      part = stripTrailingDecor(part);
      part = stripQuotes(squashSpaces(part).replace(/^[ \-–—|•]+|[ \-–—|•]+$/g, ''));
      if (!part || isDecoration(part)) continue;
      const qmatch = /["“”'‘’`「」『』【】]([^"“”'‘’`「」『』【】]{2,})["“”'‘’`「」『』【】]/.exec(part);
      if (qmatch && part.slice(qmatch.index + qmatch[0].length).trim() === '' && part.slice(0, qmatch.index).trim()) {
        const rest = stripQuotes(part.slice(0, qmatch.index));
        if (rest) parts.push(rest);
        parts.push(stripQuotes(qmatch[1]));
      } else {
        parts.push(part);
      }
    }
    return parts;
  }

  function squashSpaces(s) { return String(s || '').replace(/\s{2,}/g, ' ').trim(); }

  function isGenericArtistJS(artist) {
    const a = norm(cleanArtist(artist));
    if (!a || GENERIC_ARTISTS.has(a)) return true;
    return GENERIC_ARTIST_WORDS_RE.test(a);
  }

  function channelPartSim(channel, part) {
    const nc = norm(channel);
    const np = norm(part);
    if (!nc || !np) return 0;
    if (nc === np || nc.replace(/ /g, '') === np.replace(/ /g, '')) return 1;
    if (np.split(' ').length > nc.split(' ').length + 2) return 0;
    return artistSim(nc, np);
  }

  function lyricsCandidatesJS(artist, title) {
    const channel = cleanArtist(artist);
    const channelSpecific = !isGenericArtistJS(channel);
    const parts = splitTitleParts(title);
    const pairs = [];
    const add = (a, t) => {
      a = String(a || '').trim();
      t = String(t || '').trim();
      if (!t || isDecoration(t)) return;
      if (pairs.some((p) => p[0] === a && p[1] === t)) return;
      pairs.push([a, t]);
    };
    if (!parts.length) {
      if (channelSpecific) add(channel, title); else add('', title);
      return pairs.length ? pairs : [['', title]];
    }
    if (parts.length === 1) {
      if (channelSpecific) add(channel, parts[0]); else add('', parts[0]);
      return pairs;
    }
    let artistIdx = -1;
    let artistFromChannel = false;
    if (channelSpecific) {
      let bestSim = 0;
      for (let i = 0; i < parts.length; i++) {
        const sim = channelPartSim(channel, parts[i]);
        if (sim > bestSim) { bestSim = sim; artistIdx = i; }
      }
      if (bestSim >= 0.6) artistFromChannel = true; else artistIdx = -1;
    }
    if (artistIdx < 0) {
      for (let i = 0; i < parts.length; i++) {
        if (/\s+x\s+|\s&\s/i.test(parts[i])) { artistIdx = i; break; }
      }
    }
    if (artistIdx >= 0) {
      const songParts = parts.filter((_, i) => i !== artistIdx);
      const a = parts[artistIdx];
      for (const song of songParts) {
        add(a, song);
        if (channelSpecific && cleanArtist(a) !== channel) add(channel, song);
        if (!channelSpecific) add('', song);
      }
      if (!artistFromChannel) {
        for (const p of parts) for (const q of parts) if (p !== q) add(p, q);
      } else if (songParts.length >= 2) {
        // Fan channels often repeat their own name in the title
        // ("Artist - Song | Lyrics | Fan Channel"). Keep the channel-anchored
        // readings first, then also try the other parts with each other.
        for (let i = 0; i < songParts.length; i++) {
          for (let j = 0; j < songParts.length; j++) {
            if (i !== j) add(songParts[i], songParts[j]);
          }
        }
      }
      return pairs.slice(0, 10);
    }
    if (parts.length >= 3) {
      const first = parts[0];
      const second = parts[1];
      for (const p of parts.slice(1)) {
        add(p, first);
        if (channelSpecific) add(channel, first);
      }
      if (!channelSpecific) add('', first);
      for (const other of parts.slice(2)) {
        add(first, other);
        add(second, other);
        if (!channelSpecific) add('', other);
      }
      return pairs.slice(0, 10);
    }
    const first = parts[0];
    const second = parts[1];
    for (const pair of [[first, second], [second, first]]) {
      if (channelSpecific && pair[0] !== channel) add(channel, pair[1]);
      add(pair[0], pair[1]);
      if (!channelSpecific) add('', pair[1]);
    }
    return pairs.slice(0, 10);
  }

  function readingBonusJS(channel, artist, title) {
    let bonus = 0;
    if (channel && !isGenericArtistJS(channel)) {
      if (artistSim(norm(cleanArtist(channel)), norm(artist)) >= 0.6) bonus += 0.5;
    }
    if (norm(artist).replace(/ /g, '').length < norm(title).replace(/ /g, '').length) bonus += 0.2;
    return bonus;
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

  async function findLrclibItem(artist, title, duration, searchCache, album, pool) {
    const qTitles = queryTitleVariants(title);
    if (!qTitles.length) return null;
    const sc = searchCache || new Map();
    const search = async (params) => {
      const key = JSON.stringify(params);
      if (!sc.has(key)) sc.set(key, await lrclibSearchParams(params));
      return sc.get(key);
    };
    const consider = (results) => {
      const ranked = rankCandidates(results, artist, title, duration, album || '');
      if (pool && ranked.length) for (const rItem of ranked) pool.push(rItem);
      if (!ranked.length) return { item: null, score: 0 };
      return { item: ranked[0], score: ranked[0]._rank || 0 };
    };
    let best = null;
    let bestScore = 0;
    const pa = primaryArtist(artist);
    if (pa) {
      for (const qTitle of qTitles) {
        const r = consider(await search({ track_name: qTitle, artist_name: pa }));
        if (r.item && r.score > bestScore) { best = r.item; bestScore = r.score; }
        if (best) break;
      }
    }
    if (!best) {
      for (const qTitle of qTitles) {
        const r = consider(await search({ track_name: qTitle }));
        if (r.item && r.score > bestScore) { best = r.item; bestScore = r.score; }
        if (r.item && r.score >= 10) break;
      }
    }
    if (!best && pa) {
      for (const qTitle of qTitles) {
        const r = consider(await search({ q: `${pa} ${qTitle}` }));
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

  async function findBestItemJS(artist, title, album, duration, searchCache, pool) {
    const channel = cleanArtist(artist);
    const candidates = lyricsCandidatesJS(artist, title).slice(0, 8);
    let best = null;
    let bestTotal = 0;
    let bestPool = [];
    let bestArtistN = '';
    let bestTitleN = '';
    let bestSupport = 0;
    for (let idx = 0; idx < candidates.length; idx++) {
      const ca = candidates[idx][0];
      const ct = candidates[idx][1];
      const readPool = [];
      const item = await findLrclibItem(ca, ct, duration, searchCache, album, readPool);
      if (!item) continue;
      const bonus = readingBonusJS(channel, ca, ct);
      const total = (Number(item._rank) || 0) + bonus;
      const caN = norm(ca);
      const ctN = norm(ct);
      // Distinct verified entries found for this reading.
      const ids = new Set();
      for (const it of readPool) {
        const k = it && it.id != null ? String(it.id)
          : JSON.stringify([it && it.trackName, it && it.artistName, it && it.duration]);
        ids.add(k);
      }
      const support = ids.size;
      let take = total > bestTotal;
      // A reading and its reverse (title/artist roles swapped) can both verify:
      // a single LRCLIB upload with swapped fields may out-score a real song's
      // entries, so on close scores the better-corroborated reading wins.
      if (best && caN === bestTitleN && ctN === bestArtistN) {
        if (total > bestTotal + 2.5) take = true;
        else if (total < bestTotal - 2.5) take = false;
        else take = support > bestSupport || (support === bestSupport && total > bestTotal);
      }
      if (take) {
        best = item; bestTotal = total; bestPool = readPool;
        bestArtistN = caN; bestTitleN = ctN; bestSupport = support;
      }
      if (idx === 0 && (Number(item._rank) || 0) >= 11.0 && !isGenericArtistJS(channel) && bonus >= 0.5) break;
    }
    if (pool) for (const p of bestPool) pool.push(p);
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

  function meaningfulTokenCount(text) {
    let n = 0;
    for (const tok of tokenList(text)) {
      if (tok.length > 1 && !/^\d+$/.test(tok) && !GENERIC_TITLE_WORDS.has(tok)) n++;
    }
    return n;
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
        let meaningful = 0;
        for (const tok of tTokens) {
          if (tok.length > 1 && !/^\d+$/.test(tok) && !GENERIC_TITLE_WORDS.has(tok)) meaningful++;
        }
        // A short coincidental phrase inside a messy title is only trusted
        // when the artist matches; otherwise require a distinctive title.
        if (aSim < 0.6 && meaningful < 4) continue;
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

  function appVersion() {
    try { return String((N && N.appVersion) ? N.appVersion() : '1.9.1'); } catch (e) { return '1.9.1'; }
  }

  function makeStatus() {
    const nat = nativeNow();
    return {
      local: true,
      platform: 'android',
      version: appVersion(),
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

  function lyricTextIdentity(item) {
    const entries = parseLrcLines((item && item.syncedLyrics) || '');
    if (entries.length) return entries.map((e) => norm(e.text)).join('\n');
    return norm((item && item.plainLyrics) || '');
  }

  function buildVersions(poolItems, chosenItem, queryDuration) {
    const ranked = [];
    const seen = new Set();
    (poolItems || []).forEach((item, order) => {
      if (!item || typeof item !== 'object') return;
      const key = String(item.id != null ? item.id : '');
      if (key) {
        if (seen.has(key)) return;
        seen.add(key);
      }
      ranked.push({ rank: Number(item._rank) || 0, order, item });
    });
    ranked.sort((a, b) => (b.rank - a.rank) || (a.order - b.order));
    const chosenId = chosenItem && chosenItem.id != null ? String(chosenItem.id) : '';
    const chosenIdent = chosenItem ? lyricTextIdentity(chosenItem) : '';
    const byText = new Map();
    const clusters = [];
    for (const r of ranked) {
      const item = r.item;
      const identity = lyricTextIdentity(item);
      if (!identity) continue;
      const isSel = (chosenId && String(item.id != null ? item.id : '') === chosenId) ||
        (chosenIdent && identity === chosenIdent);
      if (byText.has(identity)) {
        if (isSel) byText.get(identity).selected = true;
        continue;
      }
      const q = item._quality || lyricQuality(item, queryDuration);
      const row = {
        id: item.id != null ? item.id : null,
        track: item.trackName || '',
        artist: item.artistName || '',
        album: item.albumName || '',
        duration: item.duration != null ? item.duration : null,
        synced: !!item.syncedLyrics,
        lines: q.lines || 0,
        coverage: q.coverage != null ? q.coverage : null,
        lastTs: q.last != null ? q.last : null,
        longGaps: q.longGaps || 0,
        trust: q.score || 0,
        variant: (q.variant || []).slice().sort(),
        lowQuality: isLowTrustQuality(q),
        selected: !!isSel,
      };
      byText.set(identity, row);
      clusters.push(row);
    }
    return clusters.slice(0, 6);
  }

  async function handleLyrics(query) {
    const id = query.get('id');
    const artist = String(query.get('artist') || '').trim();
    const title = String(query.get('title') || '').trim();
    const album = String(query.get('album') || '').trim();
    const durationNum = Number(query.get('duration')) || 0;
    const fresh = query.get('fresh') === '1';
    const preferRaw = String(query.get('prefer') || '').trim();
    const preferKey = /^\d+$/.test(preferRaw) ? preferRaw : '';
    const ownMatched = (item, base) => {
      let result = base;
      let used = item;
      if (item && result) {
        const own = customGet(item.artistName || '', item.trackName || '');
        if (own.entry) {
          const parts = customLyricsParts(own.entry.text);
          const patched = Object.assign({}, item, { syncedLyrics: parts.synced, plainLyrics: parts.plain, _confidence: 'high' });
          const shaped = shapeLyrics(patched, 'Kho của bạn');
          if (shaped) {
            shaped.custom = true; shaped.customKey = own.key; shaped.confidence = 'high';
            shaped.live = false; shaped.liveVersion = false; shaped.syncReliable = true; shaped.durationDiff = 0;
            result = shaped; used = patched;
          }
        }
      }
      return { result, item: used };
    };
    const attachQuality = (result, usedItem, pool, fallbackItem) => {
      if (!result || !result.found || result.custom) return result;
      const chosen = usedItem || fallbackItem || {};
      const q = lyricQuality(chosen, durationNum);
      result.quality = publicQuality(q);
      if (isLowTrustQuality(q)) result.lowQuality = true;
      // Sync reliability: a large duration mismatch (live take, edited video,
      // sped-up clip) means fixed timestamps cannot be trusted on their own.
      const itemDur = Number(chosen.duration) || 0;
      let durationDiff = 0;
      let reliable = true;
      if (durationNum && itemDur) {
        durationDiff = Math.round((itemDur - durationNum) * 10) / 10;
        const tol = Math.max(8, 0.04 * durationNum);
        if (Math.abs(durationDiff) > tol) reliable = false;
      }
      result.live = false;
      result.liveVersion = false;
      result.syncReliable = reliable;
      result.durationDiff = durationDiff;
      if (pool) {
        if (usedItem) {
          const idKey = usedItem.id != null ? String(usedItem.id) : '';
          const exists = pool.some((p) => String(p.id != null ? p.id : '') === idKey);
          if (!exists) pool.push(Object.assign({}, usedItem, { _quality: q }));
        }
        const versions = buildVersions(pool, usedItem, durationNum);
        if (versions.length) result.versions = versions;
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
      const applied = ownMatched(item, shapeLyrics(item, 'LRCLIB') || { found: false });
      const result = attachQuality(applied.result, applied.item || item, null, item);
      memSet(key, result);
      indexLyricsResult(result);
      return result;
    }
    if (!title) return { found: false, error: 'missing-title' };

    // 1) the listener's own lyrics always win for this track
    const own = customGet(artist, title);
    if (own.entry) return customTrackResult(own.entry, own.key, durationNum);

    // A search result found through the NetEase lyric index (not on LRCLIB):
    // fetch its NetEase lyric directly by id.
    const neRaw = String(query.get('ne') || '').trim();
    if (/^\d+$/.test(neRaw)) {
      const nck = 'ne:' + neRaw + '|cv' + customVersion();
      if (!fresh) { const hitNe = memGet(nck); if (hitNe) return hitNe; }
      let lrc = '';
      try {
        const { status, data } = await httpJson('GET', 'https://music.163.com/api/song/lyric?id=' + neRaw + '&lv=1&kv=1&tv=-1', NETEASE_HEADERS);
        if (status === 200 && data && data.lrc) lrc = cleanNeteaseLrc(String(data.lrc.lyric || ''));
      } catch (e) { lrc = ''; }
      let result = { found: false };
      if (lrc) {
        const item = {
          id: null, trackName: title, artistName: artist, albumName: album, duration: durationNum || null,
          syncedLyrics: lrc, plainLyrics: stripLrc(lrc), source: 'netease', _confidence: 'high',
        };
        const shaped = shapeLyrics(item, 'NetEase');
        if (shaped) {
          shaped.neId = neRaw;
          result = attachQuality(shaped, item, null, item);
        }
      }
      memSet(nck, result);
      indexLyricsResult(result);
      return result;
    }

    const ck = ['ly-and-3', norm(artist), norm(title), norm(album), Math.round(durationNum), 'p' + preferKey].join('|');
    if (!fresh) { const hit = memGet(ck); if (hit) return hit; }

    const sharedSearch = new Map();
    const pool = [];
    let item = await findBestItemJS(artist, title, album, durationNum, sharedSearch, pool);
    if (!item && looksLikeVideoTitle(title)) {
      // messy video title from YouTube/other apps: try parsed song phrases
      item = await findFromNoisyTitle(artist, title, durationNum, sharedSearch);
    }
    if (preferKey && pool.length) {
      const picked = pool.find((p) => String(p.id != null ? p.id : '') === preferKey);
      if (picked) item = Object.assign({}, picked);
    }
    // lyrics added under the matched (canonical) song title also apply
    const applied = ownMatched(item, shapeLyrics(item, 'LRCLIB') || { found: false });
    const result = attachQuality(applied.result, applied.item || item, pool, item);
    memSet(ck, result);
    indexLyricsResult(result);
    return result;
  }

  /* ------------------------------------------------------- self-update */

  function parseAppVersion(text) {
    const m = /(\d+)(?:\.(\d+))?(?:\.(\d+))?/.exec(String(text || ''));
    if (!m) return [0, 0, 0];
    return [Number(m[1]) || 0, Number(m[2]) || 0, Number(m[3]) || 0];
  }

  function versionNewer(latest, current) {
    const a = parseAppVersion(latest);
    const b = parseAppVersion(current);
    for (let i = 0; i < 3; i++) {
      if (a[i] !== b[i]) return a[i] > b[i];
    }
    return false;
  }

  async function handleUpdateCheck(query) {
    const force = String((query && query.get('force')) || '') === '1';
    const current = appVersion();
    const cache = lsGet('loi.android.updateCache', null);
    const now = Date.now();
    let rel = null;
    if (!force && cache && cache.data && now - Number(cache.at || 0) < 6 * 3600 * 1000) {
      rel = cache.data;
    } else {
      const headers = { 'Accept': 'application/vnd.github+json', 'User-Agent': 'loi-android/' + current };
      const { status, data } = await httpJson('GET', 'https://api.github.com/repos/kayce310/loi-lyrics/releases/latest', headers);
      if (status !== 200 || !data || typeof data !== 'object' || !data.tag_name) {
        return { ok: false, current, error: 'Không kiểm tra được bản cập nhật mới.' };
      }
      const assetList = Array.isArray(data.assets) ? data.assets : [];
      const asset = assetList.find((a) => a && a.name === 'LoiBaiHat-android.apk');
      const url = String((asset && asset.browser_download_url) || '');
      if (!asset || !url.startsWith('https://github.com/kayce310/loi-lyrics/releases/download/')) {
        return { ok: false, current, error: 'Bản phát hành mới chưa có tệp LoiBaiHat-android.apk.' };
      }
      const digest = String(asset.digest || '');
      rel = {
        tag: String(data.tag_name || ''),
        version: String(data.tag_name || '').replace(/^[vV]/, ''),
        name: String(data.name || data.tag_name || ''),
        notes: String(data.body || '').trim().slice(0, 800),
        pageUrl: String(data.html_url || 'https://github.com/kayce310/loi-lyrics/releases/latest'),
        publishedAt: String(data.published_at || ''),
        asset: {
          name: 'LoiBaiHat-android.apk',
          size: Number(asset.size || 0),
          url: url,
          sha256: digest.toLowerCase().startsWith('sha256:') ? digest.split(':').slice(1).join(':').toLowerCase() : '',
        },
      };
      lsSet('loi.android.updateCache', { at: now, data: rel });
    }
    return Object.assign({}, rel, {
      ok: true, current, latest: rel.version, available: versionNewer(rel.version, current),
    });
  }

  /* ------------------------------------------- search: titles AND lyrics */

  const LYRICS_INDEX_KEY = 'loi.android.lyricsIndex';
  const LYRICS_INDEX_MAX = 120;
  const NETEASE_HEADERS = {
    'Referer': 'https://music.163.com/',
    'Accept': 'application/json, text/plain, */*',
    'User-Agent': 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
  };
  const NETEASE_CREDIT_RE = /^(?:作词|作曲|编曲|制作人|監製|监制|混音|母带|母帶|录音|錄音|和声|和聲|配唱|出品|发行|發行|统筹|企划|策划|原唱|演唱|词|曲|lyrics?\s*by|lyricist|composed?\s*by|composer|arrangers?|arranged\s*by|produced?\s*by|producers?|written\s*by|mixed?\s*by|mix(?:ing)?|master(?:ed|ing)?\s*by|recording|recorded\s*(?:at|by)|vocals?|background|publisher|publishing|label|studio|op|sp|isrc)\s*[:：]/i;
  const NETEASE_INSTRUMENTAL_RE = /纯音乐|請欣賞|请欣赏|没有填词的纯音乐|此歌曲为没有填词/;

  function cleanNeteaseLrc(lrc) {
    const kept = [];
    let stamps = 0;
    for (const raw of String(lrc || '').replace(/\r\n/g, '\n').split('\n')) {
      const line = raw.trim();
      if (!line) continue;
      const m = /^((?:\[\d{1,3}:\d{2}(?:[.:]\d{1,3})?\])+)(.*)$/.exec(line);
      if (!m) continue;
      const text = m[2].trim();
      if (!text) continue;
      if (NETEASE_INSTRUMENTAL_RE.test(text)) return '';
      if (NETEASE_CREDIT_RE.test(text)) continue;
      stamps++;
      kept.push(line);
    }
    return stamps ? kept.join('\n') : '';
  }

  function cleanLyricLines(text) {
    const out = [];
    for (const raw of String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')) {
      const line = raw.replace(/^\s*(?:\[[^\]]*\]\s*)+/, '').trim().replace(/\s+/g, ' ');
      if (line) out.push(line);
    }
    return out;
  }

  function trimSnippet(line, maxLen) {
    const lim = maxLen || 140;
    const s = String(line || '').trim();
    return s.length <= lim ? s : (s.slice(0, lim - 1).trim() + '…');
  }

  // Mirrors lyric_match_snippet() in server.py: score 3 = exact phrase on a
  // line, 2 = most query words on a line (>= 70%), 0 = no match.
  function lyricMatchSnippet(text, q, maxLen) {
    const qn = norm(q);
    const qtoks = qn.split(' ').filter(Boolean);
    if (!qn || !text) return { score: 0, snippet: '' };
    let bestRatio = 0;
    let bestLine = '';
    for (const ln of cleanLyricLines(text)) {
      const lnn = norm(ln);
      if (!lnn) continue;
      if (qn.length >= 3 && lnn.indexOf(qn) !== -1) return { score: 3, snippet: trimSnippet(ln, maxLen) };
      if (qtoks.length === 1) {
        if (lnn.indexOf(qtoks[0]) !== -1 && !bestLine) { bestRatio = 2; bestLine = ln; }
        continue;
      }
      const lt = new Set(lnn.split(' ').filter(Boolean));
      let shared = 0;
      for (const t of qtoks) if (lt.has(t)) shared++;
      if (shared < Math.min(2, qtoks.length)) continue;
      const ratio = shared / qtoks.length;
      if (ratio >= 0.7 && ratio > bestRatio) { bestRatio = ratio; bestLine = ln; }
    }
    return bestLine ? { score: 2, snippet: trimSnippet(bestLine, maxLen) } : { score: 0, snippet: '' };
  }

  function searchCustomLyrics(q, limit) {
    const qn = norm(q);
    if (!qn) return [];
    const store = loadCustom();
    const found = [];
    for (const key of Object.keys(store)) {
      const entry = store[key];
      if (!entry || typeof entry !== 'object' || !String(entry.text || '').trim()) continue;
      const title = String(entry.title || '');
      const artist = String(entry.artist || '');
      const tn = norm(title);
      const an = norm(artist);
      const parts = customLyricsParts(entry.text);
      const m = lyricMatchSnippet(parts.plain || entry.text, q);
      let rank = 0;
      if (qn === tn) rank = 5;
      else if (tn && tn.indexOf(qn) !== -1) rank = 4;
      else if (an && an.indexOf(qn) !== -1) rank = 3;
      else if (m.score) rank = 1 + m.score / 10;
      else continue;
      found.push({
        rank,
        r: {
          id: null, custom: true, customKey: key, track: title, artist, album: '', duration: null,
          synced: lrcLastTime(entry.text) > 0, instrumental: false,
          snippet: m.snippet, matched: !!m.score, lyricMatch: !!m.score, source: 'custom',
        },
      });
    }
    found.sort((a, b) => b.rank - a.rank || String(a.r.track).toLowerCase().localeCompare(String(b.r.track).toLowerCase()));
    return found.slice(0, limit || 5).map((x) => x.r);
  }

  function lyricsIndexLoad() {
    const list = lsGet(LYRICS_INDEX_KEY, []);
    return Array.isArray(list) ? list : [];
  }

  // Keeps plain lyrics of recently fetched songs on the device so the search
  // box can find them by lyric text later (even offline).
  function indexLyricsResult(result) {
    try {
      if (!result || !result.found || result.custom) return;
      const id = result.id != null ? String(result.id) : '';
      const ne = result.neId ? String(result.neId) : '';
      if (!id && !ne) return;
      const plain = String(result.plain || '').slice(0, 6000);
      if (!plain) return;
      const entry = {
        id, ne,
        track: String(result.track || ''),
        artist: String(result.artist || ''),
        album: String(result.album || ''),
        duration: Number(result.duration) || 0,
        synced: !!result.synced,
        instrumental: !!result.instrumental,
        plain,
        at: Date.now(),
      };
      let list = lyricsIndexLoad().filter((x) => x && !(String(x.id || '') === id && String(x.ne || '') === ne && x.track === entry.track));
      list.unshift(entry);
      if (list.length > LYRICS_INDEX_MAX) list = list.slice(0, LYRICS_INDEX_MAX);
      lsSet(LYRICS_INDEX_KEY, list);
    } catch (e) { /* ignore */ }
  }

  function searchCachedLyrics(q, limit) {
    const qn = norm(q);
    if (!qn) return [];
    const found = [];
    for (const e of lyricsIndexLoad()) {
      if (!e || typeof e !== 'object' || !e.plain) continue;
      if (!(e.id || e.ne)) continue;
      const nt = norm(e.plain);
      if (nt.indexOf(qn) === -1) continue;
      const m = lyricMatchSnippet(e.plain, q);
      if (!m.score) continue;
      found.push({
        at: Number(e.at) || 0,
        score: m.score,
        r: {
          id: e.id || null,
          neId: e.ne || undefined,
          track: e.track || '',
          artist: e.artist || '',
          album: e.album || '',
          duration: Number(e.duration) || null,
          synced: !!e.synced,
          instrumental: !!e.instrumental,
          snippet: m.snippet,
          matched: true,
          lyricMatch: true,
          source: 'cache',
        },
      });
    }
    found.sort((a, b) => b.score - a.score || b.at - a.at);
    return found.slice(0, limit || 5).map((x) => x.r);
  }

  function neteaseHighlightSnippet(lines, q) {
    const cleaned = [];
    for (const raw of (Array.isArray(lines) ? lines : [])) {
      const s = String(raw || '').replace(/<\/?b>/g, '').replace(/\r/g, ' ').replace(/\s+/g, ' ').trim();
      if (s) cleaned.push(s);
    }
    if (!cleaned.length) return { score: 0, snippet: '' };
    const qn = norm(q);
    const qtoks = qn.split(' ').filter(Boolean);
    if (!qn) return { score: 0, snippet: '' };
    const joined = norm(cleaned.slice(0, 3).join(' '));
    if (qtoks.length <= 1) {
      if (qn.length >= 3 && joined.indexOf(qn) !== -1) return { score: 3, snippet: trimSnippet(cleaned[0]) };
      return { score: 0, snippet: '' };
    }
    const lt = new Set(joined.split(' ').filter(Boolean));
    let shared = 0;
    for (const t of qtoks) if (lt.has(t)) shared++;
    const ratio = shared / qtoks.length;
    if (shared >= Math.min(2, qtoks.length) && ratio >= 0.7) {
      return { score: ratio >= 0.999 ? 3 : 2, snippet: trimSnippet(cleaned[0]) };
    }
    return { score: 0, snippet: '' };
  }

  // NetEase Cloud Music lyric index (search type 1006; public, unofficial).
  async function neteaseLyricSearchJS(q, limit) {
    const lim = limit || 8;
    const hits = [];
    const seenIds = new Set();
    const push = (sid, name, artist, album, dur, m) => {
      if (!sid || !name || !m.score || !m.snippet || seenIds.has(sid)) return;
      seenIds.add(sid);
      hits.push({ id: sid, track: name, artist, album, duration: dur || null, snippet: m.snippet, score: m.score });
    };
    let songs = null;
    try {
      const body = 's=' + encodeURIComponent(q) + '&type=1006&limit=' + lim + '&offset=0&total=true';
      const r = await httpJson('POST', 'https://music.163.com/api/cloudsearch/pc',
        Object.assign({ 'Content-Type': 'application/x-www-form-urlencoded' }, NETEASE_HEADERS), body);
      if (r.status === 200 && r.data && r.data.result && Array.isArray(r.data.result.songs)) songs = r.data.result.songs;
    } catch (e) { songs = null; }
    if (Array.isArray(songs)) {
      for (const s of songs) {
        if (!s || typeof s !== 'object') continue;
        const sid = String(s.id || '');
        const name = String(s.name || '').trim();
        const artist = (Array.isArray(s.ar) ? s.ar : []).map((a) => (a && a.name) || '').filter(Boolean).join(', ');
        const album = (s.al && s.al.name) || '';
        const dur = Number(s.dt || 0) / 1000;
        push(sid, name, artist, album, dur, neteaseHighlightSnippet(s.lyrics, q));
      }
      hits.sort((a, b) => b.score - a.score);
      return hits.slice(0, lim);
    }
    try {
      const url = 'https://music.163.com/api/search/get?s=' + encodeURIComponent(q) + '&type=1006&limit=' + lim + '&offset=0';
      const r2 = await httpJson('GET', url, NETEASE_HEADERS);
      const songs2 = r2.status === 200 && r2.data && r2.data.result && Array.isArray(r2.data.result.songs) ? r2.data.result.songs : [];
      for (const s of songs2) {
        if (!s || typeof s !== 'object') continue;
        const sid = String(s.id || '');
        const name = String(s.name || '').trim();
        const artist = (Array.isArray(s.artists) ? s.artists : []).map((a) => (a && a.name) || '').filter(Boolean).join(', ');
        const album = (s.album && s.album.name) || '';
        const dur = Number(s.duration || 0) / 1000;
        const txt = s.lyrics && typeof s.lyrics === 'object' ? String(s.lyrics.txt || '') : '';
        push(sid, name, artist, album, dur, lyricMatchSnippet(txt, q));
      }
      hits.sort((a, b) => b.score - a.score);
      return hits.slice(0, lim);
    } catch (e) {
      return [];
    }
  }

  const lyricHitMem = new Map();

  async function resolveLyricHitJS(hit) {
    const artist = hit.artist || '';
    const title = hit.track || '';
    const dur = Number(hit.duration) || 0;
    const hkey = norm(title) + '\u0000' + norm(artist);
    let meta = lyricHitMem.get(hkey);
    if (!meta) {
      let ranked = [];
      try {
        const pa = primaryArtist(artist) || artist;
        const res = title ? await lrclibSearchParams({ track_name: title, artist_name: pa }) : [];
        if (res && res.length) ranked = rankCandidates(res, artist, title, dur, hit.album || '');
      } catch (e) { ranked = []; }
      if (ranked && ranked.length) {
        const top = ranked[0];
        meta = {
          id: top.id != null ? top.id : null,
          track: top.trackName || title,
          artist: top.artistName || artist,
          album: top.albumName || hit.album || '',
          duration: top.duration || hit.duration || null,
          synced: !!top.syncedLyrics,
          instrumental: !!top.instrumental,
          matched: true, lyricMatch: true, source: 'lyrics',
        };
      } else {
        meta = {
          id: null, neId: hit.id, track: title, artist, album: hit.album || '',
          duration: hit.duration || null, synced: true, instrumental: false,
          matched: true, lyricMatch: true, source: 'netease',
        };
      }
      if (lyricHitMem.size > 200) lyricHitMem.clear();
      lyricHitMem.set(hkey, meta);
    }
    return Object.assign({}, meta, { snippet: hit.snippet || '' });
  }

  async function searchLyricsOnlineJS(q, limit) {
    const hits = await neteaseLyricSearchJS(q, Math.max(limit || 8, 10));
    if (!hits.length) return [];
    const unique = [];
    const seen = new Set();
    const cap = Math.min(limit || 8, 6);
    for (const h of hits) {
      const k = norm(h.track) + '\u0000' + norm(h.artist);
      if (seen.has(k)) continue;
      seen.add(k);
      unique.push(h);
      if (unique.length >= cap) break;
    }
    return (await Promise.all(unique.map((h) => resolveLyricHitJS(h)))).filter(Boolean);
  }

  const searchMem = new Map();

  async function handleSearch(query) {
    const q = String(query.get('q') || '').trim().slice(0, 160);
    if (!q) return { results: [] };
    const qn = norm(q);
    const ck = qn + '|cv' + customVersion();
    const cachedSearch = searchMem.get(ck);
    if (cachedSearch && Date.now() - cachedSearch.at < 5 * 60 * 1000) return { results: cachedSearch.results };
    const [lrRes, online] = await Promise.all([
      httpJson('GET', 'https://lrclib.net/api/search?' + new URLSearchParams({ q }).toString(), LRCLIB_HEADERS).catch(() => ({ status: 0, data: null })),
      searchLyricsOnlineJS(q, 8).catch(() => []),
    ]);
    const items = lrRes && lrRes.status === 200 && Array.isArray(lrRes.data) ? lrRes.data.slice(0, 12) : [];
    const customResults = searchCustomLyrics(q, 5);
    const cachedLyrics = searchCachedLyrics(q, 5);
    const results = [];
    const byId = new Map();
    const bySong = new Map();
    const byNe = new Set();
    const skey = (track, artist) => norm(track) + '\u0000' + norm(artist);
    const attach = (existing, r) => {
      if (!existing.snippet && r.snippet) { existing.snippet = r.snippet; existing.matched = true; existing.lyricMatch = true; }
      if (r.synced && !existing.synced && !existing.custom) existing.synced = true;
      if (r.duration && !existing.duration) existing.duration = r.duration;
    };
    const add = (r) => {
      const rid = r.id != null ? String(r.id) : '';
      const sk = skey(r.track, r.artist);
      if (rid && byId.has(rid)) { attach(byId.get(rid), r); return; }
      if (norm(r.track) && bySong.has(sk)) { attach(bySong.get(sk), r); return; }
      if (r.neId && byNe.has(String(r.neId))) return;
      results.push(r);
      if (rid) byId.set(rid, r);
      if (norm(r.track)) bySong.set(sk, r);
      if (r.neId) byNe.add(String(r.neId));
    };
    customResults.forEach(add);
    items.forEach((i) => {
      if (!i || i.id == null) return;
      add({
        id: i.id, track: i.trackName || '', artist: i.artistName || '', album: i.albumName || '',
        duration: i.duration, synced: !!i.syncedLyrics, instrumental: !!i.instrumental, source: 'lrclib',
      });
    });
    cachedLyrics.forEach(add);
    online.forEach(add);
    const out = results.slice(0, 18);
    if (searchMem.size > 32) searchMem.clear();
    searchMem.set(ck, { at: Date.now(), results: out });
    return { results: out };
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
    if (pathname === '/api/update/check') return { status: 200, body: await handleUpdateCheck(query) };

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
    startUpdate(update) {
      const info = update || {};
      const asset = info.asset || {};
      const url = String(asset.url || '');
      const sha = String(asset.sha256 || '');
      if (!N.installUpdate || !/^https:\/\/github\.com\/kayce310\/loi-lyrics\/releases\/download\//.test(url)) {
        try { if (N.openExternal) N.openExternal(info.pageUrl || 'https://github.com/kayce310/loi-lyrics/releases/latest'); } catch (e) { /* ignore */ }
        if (window.LoiHooks && window.LoiHooks.onUpdateStatus) {
          window.LoiHooks.onUpdateStatus({ state: 'error', message: 'Không bắt đầu được cập nhật trong app — đã mở trang tải bản mới.' });
        }
        return;
      }
      try {
        N.installUpdate(url, sha);
      } catch (e) {
        if (window.LoiHooks && window.LoiHooks.onUpdateStatus) {
          window.LoiHooks.onUpdateStatus({ state: 'error', message: 'Không bắt đầu được cập nhật.' });
        }
      }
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
