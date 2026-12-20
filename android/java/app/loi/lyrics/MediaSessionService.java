package app.loi.lyrics;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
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
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;

/**
 * Reads the phone's active media sessions (Spotify, YouTube Music, browser
 * players, ...) so Lời can show lyrics for what is playing, the same way the
 * Windows build reads SMTC. The user grants "Notification access" once.
 */
public class MediaSessionService extends NotificationListenerService {

    static final class Snap {
        String key, app, title, artist, album, art;
        boolean playing;
        double position, duration, speed;
        long refAt;
    }

    private static final CopyOnWriteArrayList<Snap> SNAPS = new CopyOnWriteArrayList<>();
    private static volatile boolean enabled = false;

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<MediaController> controllers = new ArrayList<>();
    private final Map<MediaController, MediaController.Callback> callbacks = new HashMap<>();
    private MediaSessionManager msm;

    private ComponentName me() {
        return new ComponentName(this, MediaSessionService.class);
    }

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
                MediaController.Callback cb = new MediaController.Callback() {
                    @Override public void onPlaybackStateChanged(PlaybackState state) { refresh(); }
                    @Override public void onMetadataChanged(MediaMetadata metadata) { refresh(); }
                    @Override public void onSessionDestroyed() { refresh(); }
                };
                try {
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
            CharSequence label = pm.getApplicationLabel(ai);
            if (label != null && label.length() > 0) return label.toString();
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

    /** JSON for the JavaScript bridge: { enabled, sessions: [{ id, app, title, artist, album, art, isPlaying, position, duration }] } */
    static String snapshotJson(Context ctx) {
        JSONObject root = new JSONObject();
        try {
            root.put("enabled", enabled && notificationAccessGranted(ctx));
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
