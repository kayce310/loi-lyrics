package app.loi.lyrics;

import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.util.Base64;
import android.util.LruCache;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.regex.Pattern;

/**
 * Reads the phone's active media sessions (Spotify, YouTube, YouTube Music,
 * music players, browser tabs, ...) so Lời can show lyrics for what is playing.
 *
 * Reliability first
 * -----------------
 * Like the working 1.6.0 build, EVERY active media session is read; there is
 * no allow-list of music apps that could miss a player (which broke detection
 * on Android 11+ when PackageManager hid apps). A periodic heartbeat also
 * re-reads metadata / active controllers, so missed callbacks on aggressive
 * ROMs cannot leave the app stuck without a song.
 *
 * Update-proof reading
 * --------------------
 * snapshotJson() also asks MediaSessionManager.getActiveSessions() directly
 * for our own NotificationListenerService component on every UI poll. That call
 * only needs the "Notification access" grant in system settings, NOT a live
 * bound listener instance. Some ROMs forget to re-bind a notification listener
 * after an over-the-top app update (the permission looks granted, but
 * onListenerConnected never runs and the old code showed no song until the app
 * was uninstalled and reinstalled); the direct read keeps working right away,
 * and a throttled requestRebind() nudges the system to bind the service too.
 *
 * Privacy / permission scope
 * --------------------------
 * Android only offers one system switch ("Notification access") and it is
 * all-or-nothing per app. Lời deliberately limits what it does with it:
 *   - It NEVER reads notifications: onNotificationPosted / onNotificationReminder
 *     are not overridden and getActiveNotifications() is never called. Message,
 *     SMS, e-mail and social notifications are never touched.
 *   - Only media sessions (title, artist, album, artwork, play state, position)
 *     are read. Known messaging / social apps (Facebook, Messenger, Zalo,
 *     Instagram, TikTok, Telegram, WhatsApp, Viber, X/Twitter, Snapchat,
 *     Reddit, LinkedIn, Discord, Gmail/Outlook, SMS/Phone...) are skipped
 *     before their metadata is accessed, and are also removed from the list
 *     sent to the UI, so social / messaging apps are ignored.
 *   - Everything else stays allowed: music apps of any brand, OEM players,
 *     browsers, modded clients, ...
 */
public class MediaSessionService extends NotificationListenerService {

    static final class Snap {
        String key, pkg, app, title, artist, album, art;
        boolean playing;
        double position, duration, speed;
        long refAt;
    }

    /** Music / streaming apps we know by package name (used for labels + the settings list). */
    private static final Set<String> KNOWN_MUSIC = new HashSet<>(Arrays.asList(
            "com.spotify.music", "com.spotify.lite",
            "com.google.android.apps.youtube.music", "com.google.android.youtube",
            "com.soundcloud.android", "com.apple.android.music", "com.deezer.android.app", "com.aspiro.tidal",
            "org.videolan.vlc", "com.vlc.android", "com.amazon.mp3", "com.pandora.android", "com.audiomack",
            "com.sec.android.app.music", "com.samsung.android.app.music", "com.miui.player", "com.miui.music",
            "com.heytap.music", "com.coloros.music", "com.oppo.music", "com.huawei.music", "com.android.mediacenter",
            "com.google.android.music", "com.onkyo.jp.musicplayer", "com.sony.nfx.app.sfrc", "com.htc.music",
            "com.asus.music", "com.lenovo.music", "com.transsion.music", "com.zing.mp3", "com.zing.zmp3",
            "vn.ncm.pickmusic", "com.nct.vietnam", "com.coo.music", "com.musicplayer.player", "com.bluejoy.qianqian"
    ));

    /** Messaging / social apps: never read, even if a label or category looks musical. */
    private static final Set<String> KNOWN_SOCIAL = new HashSet<>(Arrays.asList(
            "com.facebook.katana", "com.facebook.orca", "com.facebook.lite", "com.facebook.mlite",
            "com.zing.zalo", "com.zing.zalo.zinstant", "com.instagram.android", "com.instagram.barcelona",
            "com.zhiliaoapp.musically", "com.zhiliaoapp.musically.go", "com.ss.android.ugc.trill",
            "com.ss.android.ugc.aweme", "com.ss.android.ugc.live", "com.whatsapp", "com.whatsapp.w4b",
            "org.telegram.messenger", "org.telegram.plus", "org.telegram.messenger.web", "com.viber.voip",
            "com.twitter.android", "com.snapchat.android", "com.reddit.frontpage", "com.discord",
            "com.linkedin.android", "com.google.android.talk", "com.microsoft.teams", "com.skype.raider",
            "com.slack", "com.kakao.talk", "jp.naver.line.android", "com.tencent.mm", "com.tencent.mobileqq",
            "com.pinterest", "com.tumblr", "com.google.android.apps.messaging", "com.samsung.android.messaging",
            "com.android.mms", "com.android.messaging", "com.samsung.android.dialer", "com.google.android.dialer",
            "com.android.dialer", "com.google.android.gm", "com.microsoft.office.outlook",
            "com.samsung.android.email.provider", "com.google.android.apps.dynamite",
            "com.zing.zalo.preview", "com.gapo.android", "com.lotus.android", "com.mocha.android",
            "com.azarlive.android", "com.bigo.android", "com.hellochat.android", "com.likee.video"
    ));

    /** Broad package-name patterns for messaging / social apps (block-list, never an allow-list). */
    private static final Pattern SOCIAL_PKG_RE = Pattern.compile(
            "(?i)(facebook|fb\\.katana|messenger|fb\\.orca|zalo|instagram|tiktok|musically|zhiliao|ugc\\.trill|ugc\\.aweme|"
                    + "whatsapp|telegram|viber|twitter|snapchat|reddit|linkedin|discord|skype|microsoft\\.teams|slack|"
                    + "kakao|naver\\.line|line\\.android|wechat|tencent\\.mm|mobileqq|pinterest|tumblr|barcelona|signal|"
                    + "messaging|\\.mms\\b|dialer|contacts|android\\.gm\\b|gmail|outlook|mailbox|gapo\\.|lotus\\.|mocha|"
                    + "azarlive|azcar|bigo\\.|hellochat|likee|michat|zello|badoo|tinder|weverse|kik\\.|im\\.im\\b|"
                    + "googlequicksearchbox|android\\.systemui|^android$)");

    /** Browsers we know by package name; more are discovered by resolving https links. */
    private static final Set<String> KNOWN_BROWSERS = new HashSet<>(Arrays.asList(
            "com.android.chrome", "com.chrome.beta", "com.chrome.dev", "com.chrome.canary",
            "com.microsoft.emmx", "org.mozilla.firefox", "org.mozilla.firefox_beta", "org.mozilla.focus",
            "com.sec.android.app.sbrowser", "com.sec.android.app.sbrowser.beta",
            "com.opera.browser", "com.opera.mini.native", "com.brave.browser", "com.duckduckgo.mobile.android",
            "com.coccoc.trinhduyet", "com.android.browser", "com.mi.globalbrowser", "com.miui.browser",
            "com.uc.browser.en", "com.UCMobile.intl", "com.kiwibrowser.browser", "com.vivaldi.browser",
            "com.ecosia.android", "com.qwant.liberty", "org.chromium.chrome", "com.heytap.browser",
            "com.huawei.browser", "com.transsion.phoenix", "com.quark.browser", "com.naver.whale"
    ));

    private static final Pattern MUSIC_LABEL = Pattern.compile(
            "(?iu)music|nh[ạa]c|âm nhạc|am nhac|音乐|音樂|음악|mp3|player|radio|podcast|zing|soundcloud|spotify|deezer|tidal|nhaccuatui|audiomack|vlc");
    private static final Pattern SOCIAL_LABEL = Pattern.compile(
            "(?iu)facebook|messenger|zalo|instagram|tiktok|telegram|whatsapp|viber|wechat|threads|twitter|snapchat|reddit|linkedin|discord|skype|teams|slack|messag|tin nh[ắa]n|\\bsms\\b|kakao|signal|gmail|outlook|mail\\b|dialer|phone|danh b[ạa]");
    private static final Pattern MUSIC_PKG_RE = Pattern.compile(
            "(?i)(music|nhac|mp3|player|radio|podcast|zing|soundcloud|spotify|deezer|tidal|vlc|audiomack|nct|keeng|zingmp3)");

    private static final CopyOnWriteArrayList<Snap> SNAPS = new CopyOnWriteArrayList<>();
    // Album art is base64-encoded JPEG; re-encoding it every 2 s for every
    // controller is wasteful. Keyed by (package, title, artist, album, size).
    private static final LruCache<String, String> ART_CACHE = new LruCache<>(96);
    private static volatile boolean enabled = false;
    private static volatile Set<String> browserCache = null;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<MediaController> controllers = new ArrayList<>();
    private final Map<MediaController, MediaController.Callback> callbacks = new HashMap<>();
    private MediaSessionManager msm;
    private int heartbeatTick = 0;

    private ComponentName me() {
        return new ComponentName(this, MediaSessionService.class);
    }

    static boolean isConnected() {
        return enabled;
    }

    // ------------------------------------------------------------ filtering

    private static String labelOf(PackageManager pm, ApplicationInfo ai, String pkg) {
        try {
            CharSequence label = pm.getApplicationLabel(ai);
            if (label != null) return label.toString().trim();
        } catch (Exception ignored) { }
        if (pkg == null) return "";
        String last = pkg.substring(pkg.lastIndexOf('.') + 1);
        return last;
    }

    private static String peekLabel(PackageManager pm, String pkg) {
        try {
            return labelOf(pm, pm.getApplicationInfo(pkg, 0), pkg);
        } catch (Exception e) {
            return null;
        }
    }

    /**
     * True only for messaging / social apps, which are never read.
     *
     * This is a deny-list on purpose: an allow-list broke music detection on
     * Android 11+ (PackageManager hides apps, so Spotify / YouTube Music were
     * dropped). Anything that is not clearly a messaging or social app stays
     * allowed, so every music player, browser or modded client is detected.
     */
    static boolean isBlockedPackage(Context ctx, String pkg) {
        if (pkg == null) return false;
        if (KNOWN_SOCIAL.contains(pkg)) return true;
        if (SOCIAL_PKG_RE.matcher(pkg).find()) return true;
        try {
            PackageManager pm = ctx.getPackageManager();
            String label = peekLabel(pm, pkg);
            if (label != null && SOCIAL_LABEL.matcher(label).find()) {
                // never block an app that is clearly a music player (e.g. "Music & Calls")
                return !MUSIC_PKG_RE.matcher(pkg).find();
            }
        } catch (Exception ignored) { }
        return false;
    }

    static synchronized Set<String> browsers(Context ctx) {
        if (browserCache != null) return browserCache;
        Set<String> out = new HashSet<>(KNOWN_BROWSERS);
        try {
            PackageManager pm = ctx.getPackageManager();
            Intent probe = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com/"));
            probe.addCategory(Intent.CATEGORY_BROWSABLE);
            List<ResolveInfo> list = pm.queryIntentActivities(probe, PackageManager.MATCH_DEFAULT_ONLY);
            for (ResolveInfo ri : list) {
                if (ri != null && ri.activityInfo != null && ri.activityInfo.packageName != null) {
                    out.add(ri.activityInfo.packageName);
                }
            }
        } catch (Exception ignored) { }
        browserCache = out;
        return out;
    }

    private static boolean isMusicApp(PackageManager pm, ApplicationInfo ai) {
        String pkg = ai.packageName;
        if (pkg == null || KNOWN_SOCIAL.contains(pkg)) return false;
        String label = labelOf(pm, ai, pkg);
        if (SOCIAL_LABEL.matcher(label).find() && !MUSIC_PKG_RE.matcher(pkg).find()) return false;
        if (KNOWN_MUSIC.contains(pkg)) return true;
        if (Build.VERSION.SDK_INT >= 26 && ai.category == ApplicationInfo.CATEGORY_AUDIO) return true;
        return MUSIC_LABEL.matcher(label).find() || MUSIC_PKG_RE.matcher(pkg).find();
    }

    /** Installed music apps + browsers, for the in-app explanation of what Lời reads. */
    static String supportedAppsJson(Context ctx) {
        List<JSONObject> items = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        try {
            PackageManager pm = ctx.getPackageManager();
            String self = ctx.getPackageName();

            List<String> browserPkgs = new ArrayList<>();
            try {
                Intent probe = new Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com/"));
                probe.addCategory(Intent.CATEGORY_BROWSABLE);
                for (ResolveInfo ri : pm.queryIntentActivities(probe, PackageManager.MATCH_DEFAULT_ONLY)) {
                    if (ri != null && ri.activityInfo != null && ri.activityInfo.packageName != null) {
                        browserPkgs.add(ri.activityInfo.packageName);
                    }
                }
            } catch (Exception ignored) { }
            for (String pkg : browsers(ctx)) if (!browserPkgs.contains(pkg)) browserPkgs.add(pkg);
            for (String pkg : browserPkgs) {
                if (pkg == null || pkg.equals(self) || isBlockedPackage(ctx, pkg)) continue;
                String label = peekLabel(pm, pkg);
                if (label == null || label.isEmpty() || SOCIAL_LABEL.matcher(label).find()) continue;
                if (!seen.add("b:" + label.toLowerCase(Locale.ROOT))) continue;
                JSONObject o = new JSONObject();
                o.put("name", label);
                o.put("kind", "browser");
                items.add(o);
            }

            Intent launcher = new Intent(Intent.ACTION_MAIN);
            launcher.addCategory(Intent.CATEGORY_LAUNCHER);
            for (ResolveInfo ri : pm.queryIntentActivities(launcher, 0)) {
                try {
                    if (ri == null || ri.activityInfo == null) continue;
                    String pkg = ri.activityInfo.packageName;
                    if (pkg == null) continue;
                    ApplicationInfo ai = ri.activityInfo.applicationInfo;
                    if (ai == null) ai = pm.getApplicationInfo(pkg, 0);
                    if (ai == null || pkg.equals(self) || isBlockedPackage(ctx, pkg)) continue;
                    if (!isMusicApp(pm, ai)) continue;
                    String label = labelOf(pm, ai, pkg);
                    if (label.isEmpty() || !seen.add("m:" + label.toLowerCase(Locale.ROOT))) continue;
                    JSONObject o = new JSONObject();
                    o.put("name", label);
                    o.put("kind", "music");
                    items.add(o);
                } catch (Exception ignored) { }
            }
        } catch (Exception ignored) { }
        Collections.sort(items, new Comparator<JSONObject>() {
            @Override public int compare(JSONObject a, JSONObject b) {
                int ka = "music".equals(a.optString("kind")) ? 0 : 1;
                int kb = "music".equals(b.optString("kind")) ? 0 : 1;
                if (ka != kb) return ka - kb;
                return a.optString("name").compareToIgnoreCase(b.optString("name"));
            }
        });
        JSONArray arr = new JSONArray();
        for (int i = 0; i < items.size() && i < 40; i++) arr.put(items.get(i));
        return arr.toString();
    }

    // ------------------------------------------------- service / listeners

    private final Runnable heartbeat = new Runnable() {
        @Override
        public void run() {
            if (!enabled) return;
            try { refresh(); } catch (Exception ignored) { }
            heartbeatTick++;
            if (heartbeatTick % 5 == 0 && msm != null) {
                // every ~10 s make sure we follow the system's active controller list
                try {
                    List<MediaController> now = msm.getActiveSessions(me());
                    if (controllersChanged(now)) attach(now);
                } catch (Exception ignored) { }
            }
            // Adaptive cadence: 2 s while something is playing (position sync),
            // slower when paused, slower still when there is no session at all.
            boolean playing = false;
            for (Snap s : SNAPS) { if (s.playing) { playing = true; break; } }
            long delay = SNAPS.isEmpty() ? 10000L : (playing ? 2000L : 5000L);
            handler.postDelayed(this, delay);
        }
    };

    private boolean controllersChanged(List<MediaController> now) {
        Set<String> a = new HashSet<>();
        for (MediaController c : controllers) a.add(c.getPackageName());
        Set<String> b = new HashSet<>();
        if (now != null) for (MediaController c : now) b.add(c.getPackageName());
        return !a.equals(b);
    }

    @Override
    public void onListenerConnected() {
        super.onListenerConnected();
        // "enabled" only means the listener service is bound. Even if reading
        // the active sessions fails right now (some ROMs refuse until a moment
        // later), snapshotJson()'s direct read and the heartbeat keep trying.
        enabled = true;
        try {
            msm = (MediaSessionManager) getSystemService(MEDIA_SESSION_SERVICE);
            if (msm != null) {
                msm.addOnActiveSessionsChangedListener(this::attach, me(), handler);
                attach(msm.getActiveSessions(me()));
            }
        } catch (Exception ignored) { }
        handler.removeCallbacks(heartbeat);
        heartbeatTick = 0;
        handler.postDelayed(heartbeat, 2000);
    }

    @Override
    public void onListenerDisconnected() {
        enabled = false;
        handler.removeCallbacks(heartbeat);
        detachAll();
        super.onListenerDisconnected();
    }

    @Override
    public void onDestroy() {
        enabled = false;
        handler.removeCallbacks(heartbeat);
        detachAll();
        super.onDestroy();
    }

    // NOTE: onNotificationPosted / onRemoved are intentionally NOT overridden and
    // getActiveNotifications() is never called: notification content is never read.

    private void detachAll() {
        for (MediaController c : controllers) {
            MediaController.Callback cb = callbacks.get(c);
            if (cb != null) {
                try { c.unregisterCallback(cb); } catch (Exception ignored) { }
            }
        }
        controllers.clear();
        callbacks.clear();
        SNAPS.clear();
    }

    private void attach(List<MediaController> list) {
        detachAll();
        if (list != null) {
            for (MediaController c : list) {
                try {
                    // Skip messaging / social apps before touching any metadata;
                    // everything else (any music app, browser, modded client) is read.
                    if (isBlockedPackage(this, c.getPackageName())) continue;
                    MediaController.Callback cb = new MediaController.Callback() {
                        @Override public void onPlaybackStateChanged(PlaybackState state) { refresh(); }
                        @Override public void onMetadataChanged(MediaMetadata metadata) { refresh(); }
                        @Override public void onSessionDestroyed() { refresh(); }
                    };
                    c.registerCallback(cb, handler);
                    controllers.add(c);
                    callbacks.put(c, cb);
                } catch (Exception ignored) { }
            }
        }
        refresh();
    }

    private static String appLabel(Context ctx, String pkg) {
        try {
            PackageManager pm = ctx.getPackageManager();
            ApplicationInfo ai = pm.getApplicationInfo(pkg, 0);
            String label = labelOf(pm, ai, pkg);
            if (!label.isEmpty()) return label;
        } catch (Exception ignored) { }
        String last = pkg == null ? "" : pkg.substring(pkg.lastIndexOf('.') + 1);
        if (last.isEmpty()) return "Nhạc";
        return Character.toUpperCase(last.charAt(0)) + last.substring(1);
    }

    private static String artToDataUrl(Bitmap bmp) {
        if (bmp == null) return null;
        try {
            int w = bmp.getWidth();
            int h = bmp.getHeight();
            if (w <= 0 || h <= 0) return null;
            int max = 256;
            if (w > max || h > max) {
                float scale = Math.min((float) max / w, (float) max / h);
                Bitmap scaled = Bitmap.createScaledBitmap(bmp, Math.max(1, Math.round(w * scale)), Math.max(1, Math.round(h * scale)), true);
                if (scaled != bmp) bmp = scaled;
            }
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            bmp.compress(Bitmap.CompressFormat.JPEG, 82, bos);
            return "data:image/jpeg;base64," + Base64.encodeToString(bos.toByteArray(), Base64.NO_WRAP);
        } catch (Exception e) {
            return null;
        }
    }

    /** Reads one MediaController into a Snap (null when it is a blocked app or has no title). */
    private static Snap snapFromController(Context ctx, MediaController c) {
        if (c == null) return null;
        String pkg = c.getPackageName();
        if (isBlockedPackage(ctx, pkg)) return null;
        MediaMetadata m = c.getMetadata();
        PlaybackState st = c.getPlaybackState();
        if (m == null) return null;
        CharSequence t = m.getText(MediaMetadata.METADATA_KEY_TITLE);
        if (t == null) t = m.getText(MediaMetadata.METADATA_KEY_DISPLAY_TITLE);
        String title = t == null ? "" : t.toString().trim();
        if (title.isEmpty()) return null;

        Snap s = new Snap();
        s.pkg = pkg;
        s.key = "local:and-" + pkg;
        s.app = appLabel(ctx, pkg);
        s.title = title;
        CharSequence ar = m.getText(MediaMetadata.METADATA_KEY_ARTIST);
        if (ar == null) ar = m.getText(MediaMetadata.METADATA_KEY_ALBUM_ARTIST);
        if (ar == null) ar = m.getText(MediaMetadata.METADATA_KEY_DISPLAY_SUBTITLE);
        s.artist = ar == null ? "" : ar.toString().trim();
        if ("null".equals(s.artist)) s.artist = "";
        CharSequence al = m.getText(MediaMetadata.METADATA_KEY_ALBUM);
        s.album = al == null ? "" : al.toString().trim();
        long dur = m.getLong(MediaMetadata.METADATA_KEY_DURATION);
        s.duration = dur > 0 ? dur / 1000.0 : 0;
        Bitmap art = null;
        try { art = m.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART); } catch (Exception ignored) { }
        if (art == null) {
            try { art = m.getBitmap(MediaMetadata.METADATA_KEY_ART); } catch (Exception ignored) { }
        }
        if (art == null) {
            try { art = m.getBitmap(MediaMetadata.METADATA_KEY_DISPLAY_ICON); } catch (Exception ignored) { }
        }
        // Album art compression is expensive; reuse the already-encoded data URL
        // for the same track instead of re-encoding it on every 2 s refresh.
        String artKey = pkg + "|" + title + "|" + s.artist + "|" + s.album + "|"
                + (art == null ? "none" : art.getWidth() + "x" + art.getHeight());
        String artUrl = ART_CACHE.get(artKey);
        if (artUrl == null && art != null) {
            artUrl = artToDataUrl(art);
            if (artUrl != null) ART_CACHE.put(artKey, artUrl);
        }
        s.art = artUrl;

        s.speed = 1.0;
        s.refAt = SystemClock.elapsedRealtime();
        if (st != null) {
            s.playing = st.getState() == PlaybackState.STATE_PLAYING;
            double sp = st.getPlaybackSpeed();
            s.speed = sp > 0 ? sp : 1.0;
            double pos = Math.max(0, st.getPosition()) / 1000.0;
            if (s.playing && st.getLastPositionUpdateTime() > 0) {
                long dt = s.refAt - st.getLastPositionUpdateTime();
                if (dt > 0) pos += dt * s.speed / 1000.0;
            }
            s.position = Math.max(0, pos);
        }
        return s;
    }

    private static JSONObject snapJson(Snap s, long now) throws Exception {
        JSONObject o = new JSONObject();
        o.put("id", s.key);
        o.put("app", s.app);
        o.put("title", s.title);
        o.put("artist", s.artist);
        o.put("album", s.album);
        o.put("art", s.art == null ? JSONObject.NULL : s.art);
        o.put("isPlaying", s.playing);
        double pos = s.position + (s.playing ? Math.max(0, now - s.refAt) * s.speed / 1000.0 : 0);
        if (s.duration > 0 && pos > s.duration) pos = s.duration;
        o.put("position", pos);
        if (s.duration > 0) o.put("duration", s.duration);
        return o;
    }

    private void refresh() {
        List<Snap> out = new ArrayList<>();
        for (MediaController c : controllers) {
            try {
                Snap s = snapFromController(this, c);
                if (s != null) out.add(s);
            } catch (Exception ignored) { }
        }
        SNAPS.clear();
        SNAPS.addAll(out);
    }

    static boolean notificationAccessGranted(Context ctx) {
        try {
            String flat = Settings.Secure.getString(ctx.getContentResolver(), "enabled_notification_listeners");
            if (flat == null) return false;
            String pkg = ctx.getPackageName();
            return flat.contains(pkg + "/") || flat.contains(pkg + ":");
        } catch (Exception e) {
            return false;
        }
    }

    // Direct read of the system's active sessions. Reading here does NOT depend
    // on the NotificationListenerService instance being bound: as long as the
    // "Notification access" grant is in the system settings for our component,
    // MediaSessionManager.getActiveSessions() returns the controllers. This is
    // what makes auto-detect work right after an over-the-top app update on
    // ROMs that forget to rebind the listener service.
    private static final Object LIVE_LOCK = new Object();
    private static long liveAt = 0;
    private static long lastRebindAt = 0;
    private static boolean liveAccess = false;
    private static boolean liveOk = false;
    private static JSONArray liveSessions = null;

    /**
     * JSON for the JavaScript bridge:
     * { enabled, connected, live, sessions: [{ id, app, title, artist, album, art, isPlaying, position, duration }] }
     * enabled   = the user granted notification access (system setting)
     * connected = sessions can be read right now (direct query or bound listener)
     */
    static String snapshotJson(Context ctx) {
        synchronized (LIVE_LOCK) {
            long nowMs = SystemClock.elapsedRealtime();
            boolean access = notificationAccessGranted(ctx);
            if (liveAt == 0 || nowMs - liveAt > 350 || liveAccess != access) {
                liveAccess = access;
                liveAt = nowMs;
                liveOk = false;
                liveSessions = null;
                if (access) {
                    try {
                        MediaSessionManager msm = (MediaSessionManager) ctx.getSystemService(Context.MEDIA_SESSION_SERVICE);
                        if (msm != null) {
                            List<MediaController> list = msm.getActiveSessions(new ComponentName(ctx, MediaSessionService.class));
                            JSONArray arr = new JSONArray();
                            long now = SystemClock.elapsedRealtime();
                            if (list != null) {
                                for (MediaController c : list) {
                                    try {
                                        Snap s = snapFromController(ctx, c);
                                        if (s != null) arr.put(snapJson(s, now));
                                    } catch (Exception ignored) { }
                                }
                            }
                            liveSessions = arr;
                            liveOk = true;
                        }
                    } catch (Exception e) {
                        liveOk = false; // access listed but the system refuses direct reads
                        // Ask the system (throttled) to re-bind our listener service;
                        // this repairs a stale binding left over from an app update.
                        if (nowMs - lastRebindAt > 8000) {
                            lastRebindAt = nowMs;
                            try {
                                NotificationListenerService.requestRebind(new ComponentName(ctx, MediaSessionService.class));
                            } catch (Exception ignored) { }
                        }
                    }
                }
            }
            JSONArray arr = liveSessions;
            boolean ok = liveOk;
            if (!ok) {
                // fall back to sessions collected by the bound listener service
                arr = new JSONArray();
                long now = SystemClock.elapsedRealtime();
                for (Snap s : SNAPS) {
                    try {
                        if (!isBlockedPackage(ctx, s.pkg)) arr.put(snapJson(s, now));
                    } catch (Exception ignored) { }
                }
            }
            JSONObject root = new JSONObject();
            try {
                root.put("enabled", access);
                root.put("connected", (enabled && access) || liveOk);
                root.put("live", liveOk);
                root.put("sessions", arr);
            } catch (Exception ignored) { }
            return root.toString();
        }
    }
}
