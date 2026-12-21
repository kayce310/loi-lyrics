package app.loi.lyrics;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.util.Base64;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.Iterator;

/**
 * JavaScript bridge exposed as window.LoiAndroid.
 *
 * All network requests from the on-device backend (android.js) go through
 * http(): it runs on a worker thread, ignores CORS (the caller is local app
 * code, not a web page), and reports the response back to
 * window.__loiNative.httpResult(id, payload).
 */
public class LoiBridge {
    private final MainActivity activity;
    private final WebView webView;
    private final Handler main = new Handler(Looper.getMainLooper());

    LoiBridge(MainActivity activity, WebView webView) {
        this.activity = activity;
        this.webView = webView;
    }

    @JavascriptInterface
    public void http(final String id, final String method, final String url, final String headersJson, final String bodyB64) {
        activity.executor.execute(() -> {
            JSONObject out = new JSONObject();
            HttpURLConnection conn = null;
            try {
                String m = method == null ? "GET" : method.toUpperCase();
                URL u = new URL(url);
                String scheme = u.getProtocol();
                if (!"https".equalsIgnoreCase(scheme) && !"http".equalsIgnoreCase(scheme)) {
                    throw new IllegalArgumentException("unsupported scheme");
                }
                byte[] body = (bodyB64 == null || bodyB64.isEmpty()) ? null : Base64.decode(bodyB64, Base64.DEFAULT);
                conn = (HttpURLConnection) u.openConnection();
                conn.setRequestMethod(m);
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(35000);
                conn.setInstanceFollowRedirects(true);
                conn.setUseCaches(false);

                boolean hasUA = false;
                JSONObject headers = new JSONObject(headersJson == null || headersJson.isEmpty() ? "{}" : headersJson);
                for (Iterator<String> it = headers.keys(); it.hasNext(); ) {
                    String k = it.next();
                    String v = headers.optString(k, "");
                    if (k.equalsIgnoreCase("Content-Length") || k.equalsIgnoreCase("Host")) continue;
                    if (k.equalsIgnoreCase("User-Agent")) hasUA = true;
                    conn.setRequestProperty(k, v);
                }
                if (!hasUA) conn.setRequestProperty("User-Agent", "loi-android/1.0 (local lyrics app)");

                if (body != null) {
                    conn.setDoOutput(true);
                    conn.setFixedLengthStreamingMode(body.length);
                    OutputStream os = conn.getOutputStream();
                    try {
                        os.write(body);
                        os.flush();
                    } finally {
                        try { os.close(); } catch (Exception ignored) { }
                    }
                } else if (!"GET".equals(m) && !"HEAD".equals(m)) {
                    conn.setDoOutput(true);
                    conn.setFixedLengthStreamingMode(0);
                }

                int status = conn.getResponseCode();
                InputStream is = status >= 400 ? conn.getErrorStream() : conn.getInputStream();
                byte[] resp = new byte[0];
                if (is != null) {
                    ByteArrayOutputStream bos = new ByteArrayOutputStream();
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = is.read(buf)) > 0) bos.write(buf, 0, n);
                    try { is.close(); } catch (Exception ignored) { }
                    resp = bos.toByteArray();
                }
                out.put("status", status);
                out.put("bodyB64", Base64.encodeToString(resp, Base64.NO_WRAP));
            } catch (Exception e) {
                try {
                    out.put("status", 0);
                    out.put("error", String.valueOf(e.getMessage()));
                } catch (Exception ignored) { }
            } finally {
                if (conn != null) conn.disconnect();
            }
            final String payload = out.toString();
            main.post(() -> {
                try {
                    String js = "window.__loiNative && window.__loiNative.httpResult("
                            + JSONObject.quote(id) + "," + JSONObject.quote(payload) + ")";
                    webView.evaluateJavascript(js, null);
                } catch (Exception ignored) { }
            });
        });
    }

    /** Current Android media sessions as JSON (see MediaSessionService.snapshotJson). */
    @JavascriptInterface
    public String getNowPlaying() {
        return MediaSessionService.snapshotJson(activity);
    }

    @JavascriptInterface
    public void toast(final String message) {
        activity.toast(message);
    }

    @JavascriptInterface
    public void copy(final String text) {
        main.post(() -> {
            try {
                ClipboardManager cm = (ClipboardManager) activity.getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("Lời bài hát", text == null ? "" : text));
            } catch (Exception e) {
                activity.toast("Không sao chép được");
            }
        });
    }

    @JavascriptInterface
    public void keepAwake(final boolean on) {
        main.post(() -> {
            if (activity.webView != null) activity.webView.setKeepScreenOn(on);
        });
    }

    @JavascriptInterface
    public void openExternal(final String url) {
        activity.openExternal(url);
    }

    @JavascriptInterface
    public void openNotificationAccess() {
        main.post(() -> {
            try {
                Intent intent = new Intent("android.settings.ACTION_NOTIFICATION_LISTENER_SETTINGS");
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                activity.startActivity(intent);
            } catch (Exception e) {
                activity.toast("Không mở được cài đặt quyền truy cập thông báo");
            }
        });
    }

    @JavascriptInterface
    public boolean overlaySupported() {
        return true;
    }

    @JavascriptInterface
    public void overlayShow(final String payloadJson) {
        activity.requestOverlayShow(payloadJson);
    }

    @JavascriptInterface
    public void overlayLines(final String payloadJson) {
        activity.requestOverlayLines(payloadJson);
    }

    @JavascriptInterface
    public void overlayHide() {
        activity.requestOverlayHide();
    }

    // --- native microphone (AudioRecord) ---------------------------------

    @JavascriptInterface
    public boolean hasMicPermission() {
        return activity.checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                == android.content.pm.PackageManager.PERMISSION_GRANTED;
    }

    @JavascriptInterface
    public void recordMic(final int seconds, final String token) {
        activity.requestNativeMic(seconds, token);
    }

    @JavascriptInterface
    public void stopMic() {
        activity.stopNativeMic();
    }

    @JavascriptInterface
    public String takeMicRecording() {
        return activity.takeNativeMic();
    }

    /** Installed music apps + browsers that "Tự nhận nhạc đang phát" is allowed to read. */
    @JavascriptInterface
    public String supportedMusicApps() {
        return MediaSessionService.supportedAppsJson(activity);
    }

    /** Current app versionName, used by the in-app self-update check. */
    @JavascriptInterface
    public String appVersion() {
        try {
            android.content.pm.PackageInfo pi = activity.getPackageManager().getPackageInfo(activity.getPackageName(), 0);
            return String.valueOf(pi.versionName);
        } catch (Exception e) {
            return "1.8.2";
        }
    }

    /** Downloads the new APK and installs it through PackageInstaller (keeps data/permissions). */
    @JavascriptInterface
    public void installUpdate(final String url, final String sha256Hex) {
        activity.startUpdateInstall(url, sha256Hex);
    }
}
