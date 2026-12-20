package app.loi.lyrics;

import android.app.Notification;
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
 * Reads the phone's active media sessions (Spotify, YouTube Music, Zing MP3,
 * music players, browser tabs, ...) so Lời can show lyrics for what is playing.
 *
 * Privacy / permission scope
 * --------------------------
 * Android only offers one system switch for this ("Notification access"), and
 * it is all-or-nothing per app. Lời deliberately limits what it does with it:
 *   - It NEVER reads notifications: onNotificationPosted / onNotificationReminder
 *     are not overridden and getActiveNotifications() is never called. Message,
 *     SMS, e-mail and social notifications are never touched.
 *   - Only media sessions (title, artist, album, artwork, play state, position)
 *     of an allow-list of music apps and browsers are read. Any other app
 *     session (Facebook, TikTok, Zalo, Messenger, Telegram, ...) is skipped
 *     before its metadata is accessed, so social / messaging apps are ignored.
 *   - The allow-list = known music app packages + apps the system classifies as
 *     audio (CATEGORY_AUDIO) or whose name says music/radio/podcast/player +
 *     browsers (apps that can open web links). Social / messaging apps are
 *     explicitly excluded even if their name contains "music" or "player".
 */
public class MediaSessionService extends NotificationListenerService {

    static final class Snap {
        String key, app, title, artist, album, art;
        boolean playing;
        double position, duration, speed;
        long refAt;
    }

    /** Music / streaming apps we know by package name (labels are checked too). */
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
            "com.zing.zalo", "com.zing.zalo.zinstant", "com.instagram.android", "com.zhiliaoapp.musically",
            "com.ss.android.ugc.trill", "com.ss.android.ugc.aweme", "com.zhiliaoapp.musically.go", "com.instagram.barcelona",
            "com.whatsapp", "com.whatsapp.w4b",
            "org.telegram.messenger", "org.telegram.plus", "org.telegram.messenger.web", "com.viber.voip",
            "com.twitter.android", "com.x.android", "com.snapchat.android", "com.reddit.frontpage", "com.discord",
            "com.linkedin.android", "com.google.android.talk", "com.microsoft.teams", "com.skype.raider",
            "com.slack", "com.kakao.talk", "jp.naver.line.android", "com.tencent.mm", "com.tencent.mobileqq",
            "com.pinterest", "com.tumblr", "com.google.android.apps.messaging", "com.samsung.android.messaging",
            "com.android.mms", "com.android.messaging", "com.samsung.android.dialer", "com.google.android.dialer",
            "com.android.dialer", "com.google.android.gm", "com.microsoft.office.outlook", "com.samsung.android.email.provider",
            "com.google.android.apps.dynamite", "com.zhiliaoapp.musically.music"
    ));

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
    private static final Pattern SELF_MUSIC_RE = Pattern.compile("(?iu)nh[ạa]c|âm nhạc|music|mp3|player|radio|podcast");
    /** Package-name fallback for apps Android 11+ hides from PackageManager lookups. */
    private static final Pattern MUSIC_PKG_RE = Pattern.compile(
            "(?i)(music|nhac|mp3|player|radio|podcast|zing|soundcloud|spotify|deezer|tidal|vlc|audiomack|nct|keeng|zingmp3)");

    private static final CopyOnWriteArrayList<Snap> SNAPS = new CopyOnWriteArrayList<>();
    private static volatile boolean enabled = false;
    private static volatile Set<String> browserCache = null;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<MediaController> controllers = new ArrayList<>();
    private final Map<MediaController, MediaController.Callback> callbacks = new HashMap<>();
    private MediaSessionManager msm;

    private ComponentName me() {
        return new ComponentName(this, MediaSessionService.class);
    }

    // ------------------------------------------------------------ allow-list

    private static String labelOf(PackageManager pm, ApplicationInfo ai, String pkg) {
        try {
            CharSequence label = pm.getApplicationLabel(ai);
            if (label != null) return label.toString().trim();
        } catch (Exception ignored) { }
        if (pkg == null) return "";
        String last = pkg.substring(pkg.lastIndexOf('.') + 1);
        return last;
    }

    private static boolean isMusicApp(PackageManager pm, ApplicationInfo ai) {
        String pkg = ai.packageName;
        if (pkg == null || KNOWN_SOCIAL.contains(pkg)) return false;
        String label = labelOf(pm, ai, pkg);
        if (SOCIAL_LABEL.matcher(label).find()) return false;
        String selfLabel = "";
        if (KNOWN_MUSIC.contains(pkg)) return true;
        if (SELF_MUSIC_RE.matcher(pkg).find() && !pkg.startsWith("com.android.")) {
            // e.g. com.somevendor.music / org.example.nhac — never system internals
            return true;
        }
        if (Build.VERSION.SDK_INT >= 26 && ai.category == ApplicationInfo.CATEGORY_AUDIO) return true;
        return MUSIC_LABEL.matcher(label).find();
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

    /** Label of a package only when the OS lets us see it; null otherwise (never throws). */
    private static String peekLabel(PackageManager pm, String pkg) {
        try {
            return labelOf(pm, pm.getApplicationInfo(pkg, 0), pkg);
        } catch (Exception e) {
            return null;
        }
    }

    /**
     * True only for music apps and browsers; messaging / social apps always return false.
     *
     * Android 11+ hides apps that are not declared in <queries>: PackageManager
     * lookups for e.g. Spotify or YouTube Music can throw NameNotFoundException
     * even though their MediaController tells us the package name. Known music
     * packages and browsers are therefore recognised from their package name
     * alone (no PackageManager call needed), and unknown music apps fall back to
     * a package-name keyword match. Nothing is ever read from social / messaging
     * packages — they are rejected by KNOWN_SOCIAL first.
     */
    static boolean isSupportedPackage(Context ctx, String pkg) {
        if (pkg == null || pkg.equals(ctx.getPackageName())) return false;
        if (KNOWN_SOCIAL.contains(pkg)) return false;
        if (KNOWN_MUSIC.contains(pkg)) return true;
        if (browsers(ctx).contains(pkg)) return isBrowser(ctx, pkg);
        PackageManager pm = ctx.getPackageManager();
        try {
            ApplicationInfo ai = pm.getApplicationInfo(pkg, 0);
            String label = labelOf(pm, ai, pkg);
            if (SOCIAL_LABEL.matcher(label).find()) return false;
            if (isMusicApp(pm, ai)) return true;
        } catch (Exception e) {
            // Not visible to us (Android 11+): rely on the package name only.
            if (!pkg.startsWith("android") && !pkg.startsWith("com.android.systemui") && MUSIC_PKG_RE.matcher(pkg).find()) {
                return true;
            }
        }
        return false;
    }

    private static boolean isBrowser(Context ctx, String pkg) {
        if (pkg == null || KNOWN_SOCIAL.contains(pkg)) return false;
        Set<String> b = browsers(ctx);
        if (!b.contains(pkg)) return false;
        String label = peekLabel(ctx.getPackageManager(), pkg);
        // Known browser package: trust it even if its label is hidden from us.
        return label == null || !SOCIAL_LABEL.matcher(label).find();
    }

    /** Installed music apps + browsers, for the in-app explanation of what Lời can read. */
    static String supportedAppsJson(Context ctx) {
        List<JSONObject> items = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        try {
            PackageManager pm = ctx.getPackageManager();
            String self = ctx.getPackageName();

            // Browsers: discovered through the https VIEW <queries> entry + known names.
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
                if (pkg == null || pkg.equals(self) || KNOWN_SOCIAL.contains(pkg)) continue;
                String label = peekLabel(pm, pkg);
                if (label == null || label.isEmpty() || SOCIAL_LABEL.matcher(label).find()) continue;
                if (!seen.add("b:" + label.toLowerCase(Locale.ROOT))) continue;
                JSONObject o = new JSONObject();
                o.put("name", label);
                o.put("kind", "browser");
                items.add(o);
            }

            // Music apps: launcher activities are visible via the MAIN/LAUNCHER <queries> entry.
            Intent launcher = new Intent(Intent.ACTION_MAIN);
            launcher.addCategory(Intent.CATEGORY_LAUNCHER);
            for (ResolveInfo ri : pm.queryIntentActivities(launcher, 0)) {
                try {
                    if (ri == null || ri.activityInfo == null) continue;
                    ApplicationInfo ai = ri.activityInfo.applicationInfo;
                    String pkg = ri.activityInfo.packageName;
                    if (pkg == null || ai == null) {
                        if (pkg == null) continue;
                        ai = pm.getApplicationInfo(pkg, 0);
                    }
                    if (pkg.equals(self) || pkg.equals("android") || pkg.startsWith("com.android.systemui")) continue;
                    if (KNOWN_SOCIAL.contains(pkg)) continue;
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

    @Override
    public void onListenerConnected() {
        super.onListenerConnected();
        enabled = true;
        try {
            msm = (MediaSessionManager) getSystemService(MEDIA_SESSION_SERVICE);
            if (msm != null) {
                msm.addOnActiveSessionsChangedListener(this::attach, me(), handler);
                attach(msm.getActiveSessions(me()));
            }
        } catch (Exception e) {
            enabled = false;
        }
    }

    @Override
    public void onListenerDisconnected() {
        enabled = false;
        detachAll();
        super.onListenerDisconnected();
    }

    @Override
    public void onDestroy() {
        enabled = false;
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
                    // Skip social / messaging / unknown apps before touching any metadata.
                    if (!isSupportedPackage(this, c.getPackageName())) continue;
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

    private String appLabel(String pkg) {
        try {
            PackageManager pm = getPackageManager();
            ApplicationInfo ai = pm.getApplicationInfo(pkg, 0);
            String label = labelOf(pm, ai, pkg);
            if (!label.isEmpty()) return label;
        } catch (Exception ignored) { }
        String last = pkg == null ? "" : pkg.substring(pkg.lastIndexOf('.') + 1);
        if (last.isEmpty()) return "Nhạc";
        return Character.toUpperCase(last.charAt(0)) + last.substring(1);
    }

    private String artToDataUrl(Bitmap bmp) {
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

    private void refresh() {
        List<Snap> out = new ArrayList<>();
        for (MediaController c : controllers) {
            try {
                if (!isSupportedPackage(this, c.getPackageName())) continue;
                MediaMetadata m = c.getMetadata();
                PlaybackState st = c.getPlaybackState();
                if (m == null) continue;
                CharSequence t = m.getText(MediaMetadata.METADATA_KEY_TITLE);
                String title = t == null ? "" : t.toString().trim();
                if (title.isEmpty()) continue;

                Snap s = new Snap();
                String pkg = c.getPackageName();
                s.key = "local:and-" + pkg;
                s.app = appLabel(pkg);
                s.title = title;
                CharSequence ar = m.getText(MediaMetadata.METADATA_KEY_ARTIST);
                if (ar == null) ar = m.getText(MediaMetadata.METADATA_KEY_ALBUM_ARTIST);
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
                s.art = artToDataUrl(art);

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
                out.add(s);
            } catch (Exception ignored) { }
        }
        SNAPS.clear();
        SNAPS.addAll(out);
    }

    private static boolean notificationAccessGranted(Context ctx) {
        try {
            String flat = Settings.Secure.getString(ctx.getContentResolver(), "enabled_notification_listeners");
            if (flat == null) return false;
            String pkg = ctx.getPackageName();
            return flat.contains(pkg + "/") || flat.contains(pkg + ":");
        } catch (Exception e) {
            return false;
        }
    }

    /** JSON for the JavaScript bridge: { enabled, connected, sessions: [{ id, app, title, artist, album, art, isPlaying, position, duration }] } */
    static String snapshotJson(Context ctx) {
        JSONObject root = new JSONObject();
        try {
            boolean access = notificationAccessGranted(ctx);
            // "enabled" reflects the permission the user granted (so the UI never
            // keeps asking after it is on); "connected" tells whether the media
            // listener service is bound right now.
            root.put("enabled", access);
            root.put("connected", enabled && access);
            JSONArray arr = new JSONArray();
            long now = SystemClock.elapsedRealtime();
            for (Snap s : SNAPS) {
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
                arr.put(o);
            }
            root.put("sessions", arr);
        } catch (Exception ignored) { }
        return root.toString();
    }
}
