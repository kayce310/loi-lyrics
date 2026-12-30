package app.loi.lyrics;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlarmManager;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.content.pm.SigningInfo;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.OutputStream;
import java.lang.ref.WeakReference;
import android.provider.Settings;
import android.service.notification.NotificationListenerService;
import android.util.Base64;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Single-activity WebView shell for Lời bài hát on Android.
 *
 * The web UI from public/ is bundled as APK assets and served from the virtual
 * https origin https://appassets.local (a secure context, so getUserMedia and
 * localStorage work). android.js, injected into the APK's index.html, talks to
 * LoiBridge for networking / media sessions and implements /api/* on-device.
 */
public class MainActivity extends Activity {
    static final String APP_HOST = "appassets.local";
    static final String START_URL = "https://appassets.local/index.html";
    static final String ACTION_SEARCH = "app.loi.lyrics.ACTION_SEARCH";
    static final String ACTION_FOCUS = "app.loi.lyrics.ACTION_FOCUS";
    static final int REQ_MIC = 41;
    static final int REQ_NATIVE_MIC = 43;

    WebView webView;
    final Handler mainHandler = new Handler(Looper.getMainLooper());
    final ExecutorService executor = Executors.newCachedThreadPool();
    private PermissionRequest pendingMicPermission;

    // --- native microphone recorder (MediaRecorder -> AAC .m4a) ------------
    // WebView getUserMedia is unreliable on many Android builds, so the mic is
    // recorded natively (MediaRecorder, the same API voice-recorder apps use)
    // and handed to the web UI as a base64 clip.
    private volatile boolean micRecording = false;
    private volatile int micGen = 0;
    private volatile String micToken = "";
    private volatile byte[] micBytes = null;
    private volatile String micMime = "audio/mp4";
    private int pendingNativeMicSeconds = 0;
    private String pendingNativeMicToken = "";

    // --- in-app self-update (downloads LoiBaiHat-android.apk from GitHub) ---
    private volatile boolean updateDownloading = false;
    private volatile boolean pendingUpdateInstall = false;
    private volatile File updateApkFile = null;
    private volatile String updateTargetVersion = "";
    // Session-state flags for the confirmation fallback: Android 12+ silently
    // installs self-updates; if an OEM build refuses that quiet session we retry
    // once through Android's own confirmation screen (same APK, no re-download).
    private volatile boolean updateForcePrompt = false;
    private volatile boolean updateSilentRequested = false;
    private volatile boolean updatePromptShown = false;

    // --- floating lyrics overlay (livestream / singing) ------------------
    private WindowManager windowManager;
    private FrameLayoutBridge overlayRoot;
    private TextView overlayCur;
    private TextView overlayNext;
    private TextView overlayAuto;
    private final List<String> overlayLinesList = new ArrayList<>();
    private int overlayIndex = 0;
    private int overlayLatestJsIndex = -1;
    private String overlayKey = "";
    private boolean overlayManual = false;
    private boolean overlayAdded = false;
    private String pendingOverlayPayload = null;
    private boolean overlaySettingsPending = false;
    private WindowManager.LayoutParams overlayLayoutParams;

    /** Small holder so the overlay can live in its own FrameLayout. */
    private static final class FrameLayoutBridge {
        final android.widget.FrameLayout view;
        FrameLayoutBridge(android.widget.FrameLayout view) { this.view = view; }
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        try {
            getWindow().setStatusBarColor(Color.parseColor("#070810"));
            getWindow().setNavigationBarColor(Color.parseColor("#070810"));
        } catch (Exception ignored) { }
        windowManager = (WindowManager) getSystemService(WINDOW_SERVICE);
        sCurrent = new WeakReference<>(this);
        prepareUpdateState();

        // If notification access is already granted but the media listener is not
        // bound (can happen after an app update or on aggressive ROMs), ask the
        // system to rebind it right away.
        try {
            if (MediaSessionService.notificationAccessGranted(this) && !MediaSessionService.isConnected()) {
                NotificationListenerService.requestRebind(new ComponentName(this, MediaSessionService.class));
            }
        } catch (Exception ignored) { }

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#070810"));
        WebSettings s = webView.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        // Never serve a stale bundled UI from WebView's HTTP cache after an app update.
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        try { webView.clearCache(true); } catch (Exception ignored) { }
        s.setTextZoom(100);
        s.setUserAgentString(s.getUserAgentString() + " LoiAndroid/1.0");
        webView.setOverScrollMode(View.OVER_SCROLL_NEVER);
        webView.setBackgroundColor(Color.parseColor("#070810"));
        webView.addJavascriptInterface(new LoiBridge(this, webView), "LoiAndroid");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return serveAsset(request);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                if (uri != null && APP_HOST.equals(uri.getHost())) return false;
                openExternal(uri == null ? null : uri.toString());
                return true;
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> handlePermissionRequest(request));
            }

            @Override
            public void onPermissionRequestCanceled(PermissionRequest request) {
                if (pendingMicPermission == request) pendingMicPermission = null;
            }
        });

        setContentView(webView);
        webView.loadUrl(urlForIntent(getIntent()));
    }

    private String versionQuery() {
        try {
            android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            long code = Build.VERSION.SDK_INT >= 28 ? pi.getLongVersionCode() : pi.versionCode;
            return "v=" + code;
        } catch (Exception e) {
            return "";
        }
    }

    /**
     * Bundled page URL with the app version in the query string. A fresh URL for
     * every app update guarantees WebView never reuses cached HTML/JS from an
     * older version (the origin stays https://appassets.local so localStorage —
     * token, own lyrics — is preserved).
     */
    private String startUrl(String extraQuery) {
        StringBuilder sb = new StringBuilder(START_URL);
        String v = versionQuery();
        boolean first = true;
        if (!v.isEmpty()) {
            sb.append('?').append(v);
            first = false;
        }
        if (extraQuery != null && !extraQuery.isEmpty()) {
            sb.append(first ? '?' : '&').append(extraQuery);
        }
        return sb.toString();
    }

    private String urlForIntent(Intent intent) {
        try {
            if (intent != null) {
                String action = intent.getAction();
                if (ACTION_SEARCH.equals(action)) return startUrl("action=search");
                if (ACTION_FOCUS.equals(action)) return startUrl("action=focus");
                Uri data = intent.getData();
                if (data != null && APP_HOST.equals(data.getHost())) {
                    String q = data.getEncodedQuery();
                    return startUrl(q);
                }
            }
        } catch (Exception ignored) { }
        return startUrl(null);
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        if (webView != null) webView.loadUrl(urlForIntent(intent));
    }

    // ------------------------------------------------------------- assets

    private static String mimeFor(String path) {
        String p = path.toLowerCase();
        if (p.endsWith(".html") || p.endsWith(".htm")) return "text/html";
        if (p.endsWith(".css")) return "text/css";
        if (p.endsWith(".js")) return "application/javascript";
        if (p.endsWith(".webmanifest")) return "application/manifest+json";
        if (p.endsWith(".json")) return "application/json";
        if (p.endsWith(".svg")) return "image/svg+xml";
        if (p.endsWith(".png")) return "image/png";
        if (p.endsWith(".jpg") || p.endsWith(".jpeg")) return "image/jpeg";
        if (p.endsWith(".webp")) return "image/webp";
        if (p.endsWith(".ico")) return "image/x-icon";
        if (p.endsWith(".woff2")) return "font/woff2";
        if (p.endsWith(".txt") || p.endsWith(".md")) return "text/plain";
        return "application/octet-stream";
    }

    private static byte[] readAll(InputStream in) throws Exception {
        ByteArrayOutputStream bos = new ByteArrayOutputStream();
        byte[] buf = new byte[32768];
        int n;
        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
        return bos.toByteArray();
    }

    private static WebResourceResponse notFound() {
        return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", new HashMap<String, String>(),
                new ByteArrayInputStream(new byte[0]));
    }

    private WebResourceResponse serveAsset(WebResourceRequest request) {
        try {
            Uri uri = request.getUrl();
            if (uri == null || !APP_HOST.equals(uri.getHost())) return null;
            String path = uri.getPath();
            if (path == null || path.isEmpty() || "/".equals(path)) path = "/index.html";
            if (path.startsWith("/api/") || path.startsWith("/auth/")) return notFound();
            String rel = path.substring(1);
            if (rel.contains("..") || rel.contains("\\")) return notFound();
            InputStream in;
            try {
                in = getAssets().open("web/" + rel);
            } catch (Exception e) {
                return notFound();
            }
            byte[] data = readAll(in);
            try { in.close(); } catch (Exception ignored) { }
            String mime = mimeFor(rel);
            Map<String, String> headers = new HashMap<>();
            headers.put("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0");
            headers.put("Pragma", "no-cache");
            headers.put("Expires", "0");
            headers.put("Access-Control-Allow-Origin", "*");
            headers.put("Content-Length", String.valueOf(data.length));
            String enc = (mime.startsWith("text/") || mime.contains("javascript") || mime.contains("json") || mime.contains("manifest")) ? "utf-8" : null;
            return new WebResourceResponse(mime, enc, 200, "OK", headers, new ByteArrayInputStream(data));
        } catch (Exception e) {
            return null;
        }
    }

    // -------------------------------------------------------- microphone

    private void handlePermissionRequest(PermissionRequest request) {
        try {
            boolean wantsAudio = false;
            for (String r : request.getResources()) {
                if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(r)) wantsAudio = true;
            }
            if (!wantsAudio) {
                request.deny();
                return;
            }
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                request.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            } else {
                pendingMicPermission = request;
                requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_MIC);
            }
        } catch (Exception e) {
            try { request.deny(); } catch (Exception ignored) { }
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        boolean granted = grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
        if (requestCode == REQ_NATIVE_MIC) {
            int seconds = pendingNativeMicSeconds;
            String token = pendingNativeMicToken;
            pendingNativeMicSeconds = 0;
            pendingNativeMicToken = "";
            if (granted && seconds > 0) startNativeMic(seconds, token);
            else notifyMicDone(token, false, "permission", 0);
            return;
        }
        if (requestCode != REQ_MIC) return;
        PermissionRequest pending = pendingMicPermission;
        pendingMicPermission = null;
        if (pending == null) return;
        try {
            if (granted) pending.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
            else pending.deny();
        } catch (Exception ignored) { }
    }

    // ----------------------------------------------------- native microphone

    void requestNativeMic(final int seconds, final String token) {
        runOnUiThread(() -> {
            int dur = Math.max(2, Math.min(10, seconds));
            String tok = token == null ? "" : token;
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                pendingNativeMicSeconds = dur;
                pendingNativeMicToken = tok;
                requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_NATIVE_MIC);
                return;
            }
            startNativeMic(dur, tok);
        });
    }

    void stopNativeMic() {
        micRecording = false;
        micGen++;
    }

    String takeNativeMic() {
        byte[] data = micBytes;
        return data == null ? "" : Base64.encodeToString(data, Base64.NO_WRAP);
    }

    private void startNativeMic(final int seconds, final String token) {
        stopNativeMic(); // cancel any earlier recording
        final int gen = ++micGen;
        micToken = token;
        micBytes = null;
        micMime = "audio/mp4";
        micRecording = true;
        Thread t = new Thread(() -> recordMicLoop(gen, seconds, token), "loi-mic");
        t.setDaemon(true);
        t.start();
    }

    /**
     * Records the microphone with MediaRecorder (AAC in an MP4 container) and
     * polls getMaxAmplitude() for the live level meter. MediaRecorder is the
     * recorder used by normal Android voice apps and keeps working on devices
     * where raw AudioRecord reads can come back empty; the compressed 8 s clip
     * is also ~10x smaller than PCM/WAV to send to AudD.
     */
    private void recordMicLoop(int gen, int seconds, String token) {
        final int dur = Math.max(2, Math.min(10, seconds));
        MediaRecorder rec = null;
        File out = new File(getCacheDir(), "loi-mic-" + gen + ".m4a");
        try {
            if (out.exists()) out.delete();
            rec = Build.VERSION.SDK_INT >= 31 ? new MediaRecorder(this) : new MediaRecorder();
            rec.setAudioSource(MediaRecorder.AudioSource.MIC);
            rec.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            rec.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            rec.setAudioChannels(1);
            rec.setAudioSamplingRate(44100);
            rec.setAudioEncodingBitRate(96000);
            rec.setOutputFile(out.getAbsolutePath());
            rec.prepare();
            rec.start();
            long deadline = SystemClock.elapsedRealtime() + dur * 1000L + 300;
            long lastLevel = 0;
            double peak = 0;
            while (micRecording && micGen == gen && SystemClock.elapsedRealtime() < deadline) {
                long now = SystemClock.elapsedRealtime();
                if (now - lastLevel >= 90) {
                    lastLevel = now;
                    int amp = 0;
                    try { amp = rec.getMaxAmplitude(); } catch (Exception ignored) { }
                    double level = Math.min(1.0, Math.max(0, amp) / 32767.0);
                    if (level > peak) peak = level;
                    sendMicLevel(gen, level);
                }
                try { Thread.sleep(20); } catch (InterruptedException ie) { break; }
            }
            boolean cancelled = micGen != gen || !micRecording;
            try { rec.stop(); } catch (Exception stopErr) { /* too short / no data */ }
            try { rec.reset(); } catch (Exception ignored) { }
            if (cancelled) {
                try { out.delete(); } catch (Exception ignored) { }
                return;
            }
            micRecording = false;
            long size = out.exists() ? out.length() : 0;
            byte[] data = null;
            if (size >= 1200) {
                try {
                    FileInputStream fis = new FileInputStream(out);
                    ByteArrayOutputStream bos = new ByteArrayOutputStream((int) size);
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = fis.read(buf)) > 0) bos.write(buf, 0, n);
                    try { fis.close(); } catch (Exception ignored) { }
                    data = bos.toByteArray();
                } catch (Exception ignored) { }
            }
            try { out.delete(); } catch (Exception ignored) { }
            if (data == null || data.length < 1200) {
                notifyMicDone(token, false, "mic-no-audio", peak);
                return;
            }
            micBytes = data;
            micMime = "audio/mp4";
            notifyMicDone(token, true, "", peak);
        } catch (Exception e) {
            if (micGen == gen) {
                micRecording = false;
                String msg = e.getMessage();
                if (msg == null || msg.trim().isEmpty()) msg = e.getClass().getSimpleName();
                if (msg.length() > 60) msg = msg.substring(0, 60);
                notifyMicDone(token, false, "mic-error: " + msg, 0);
                try { out.delete(); } catch (Exception ignored) { }
            }
        } finally {
            if (rec != null) {
                try { rec.release(); } catch (Exception ignored) { }
            }
        }
    }

    private void sendMicLevel(int gen, double rms) {
        if (gen != micGen || !micRecording) return;
        final String js = "window.__loiNative && window.__loiNative.micLevel && window.__loiNative.micLevel("
                + Math.round(Math.max(0, Math.min(1, rms)) * 1000) / 1000.0 + ")";
        mainHandler.post(() -> {
            if (gen == micGen && micRecording && webView != null) {
                try { webView.evaluateJavascript(js, null); } catch (Exception ignored) { }
            }
        });
    }

    private void notifyMicDone(String token, boolean ok, String error, double rms) {
        JSONObject info = new JSONObject();
        try {
            info.put("token", token == null ? "" : token);
            info.put("ok", ok);
            info.put("error", error == null ? "" : error);
            info.put("rms", Math.round(rms * 10000.0) / 10000.0);
            info.put("mime", ok ? micMime : "");
        } catch (Exception ignored) { }
        final String js = "window.__loiNative && window.__loiNative.micDone && window.__loiNative.micDone(" + info.toString() + ")";
        mainHandler.post(() -> {
            if (webView != null) {
                try { webView.evaluateJavascript(js, null); } catch (Exception ignored) { }
            }
        });
    }

    // -------------------------------------------------- misc UI + back

    void toast(final String message) {
        runOnUiThread(() -> {
            try { android.widget.Toast.makeText(MainActivity.this, message, android.widget.Toast.LENGTH_SHORT).show(); }
            catch (Exception ignored) { }
        });
    }

    void openExternal(final String url) {
        runOnUiThread(() -> {
            if (url == null) return;
            try {
                Uri uri = Uri.parse(url);
                String scheme = uri.getScheme();
                if (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) return;
                Intent intent = new Intent(Intent.ACTION_VIEW, uri);
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(intent);
            } catch (Exception e) {
                toast("Không mở được liên kết");
            }
        });
    }

    // -------------------------------------------------- app self-update
    // android.js checks GitHub Releases and calls startUpdateInstall(). We
    // download LoiBaiHat-android.apk, verify SHA-256 + package + signing
    // certificate + newer versionCode, then hand the APK to a PackageInstaller
    // session — the same mechanism app stores use. On Android 12+ the session
    // asks for no user action (USER_ACTION_NOT_REQUIRED +
    // UPDATE_PACKAGES_WITHOUT_USER_ACTION) once "install unknown apps" is
    // allowed for Lời bài hát, so the update installs silently in the
    // background and Android replaces + reopens the app (MY_PACKAGE_REPLACED).
    // Where the system still wants confirmation (Android 11 and older, first
    // update on some ROMs, or the permission was revoked) it sends
    // STATUS_PENDING_USER_ACTION and UpdateInstallReceiver opens Android's own
    // confirmation dialog; the update then proceeds the same way.
    //
    // Xiaomi MIUI/HyperOS adds its own check that rejects silent self-update
    // sessions ("Permission denied"), so there we ask for the normal Android
    // confirmation screen up front. On any other ROM where a quiet session is
    // refused before Android ever asks for confirmation, we retry once with
    // the same APK through that confirmation screen instead of failing.

    private static final String UPDATE_PREFS = "loi_update";
    private static final String PREF_UPDATING_TO = "updating_to";
    private static WeakReference<MainActivity> sCurrent = new WeakReference<>(null);

    void startUpdateInstall(final String url, final String sha256Hex) {
        if (url == null || !url.startsWith("https://github.com/kayce310/loi-lyrics/releases/download/")) {
            notifyUpdateStatus("error", 0, "Liên kết cập nhật không hợp lệ.");
            return;
        }
        String target = versionFromUpdateUrl(url);
        if (pendingUpdateInstall) {
            runOnUiThread(() -> commitUpdateSession());
            return;
        }
        if (updateDownloading) return;
        // The verified APK of this exact release is still in the cache (e.g. after
        // a refused session or a denied permission): retry with it, no re-download.
        File cached = updateApkFile;
        if (cached != null && cached.isFile() && cached.length() >= 200 * 1024
                && !target.isEmpty() && target.equals(updateTargetVersion)) {
            updatePromptShown = false;
            runOnUiThread(() -> commitUpdateSession());
            return;
        }
        updateTargetVersion = target;
        updateForcePrompt = false;
        updateSilentRequested = false;
        updatePromptShown = false;
        updateDownloading = true;
        Thread t = new Thread(() -> downloadUpdateApk(url, sha256Hex == null ? "" : sha256Hex.trim().toLowerCase()), "loi-update");
        t.setDaemon(true);
        t.start();
    }

    /** True on Xiaomi phones (MIUI / HyperOS), whose package manager rejects silent self-update sessions. */
    private static boolean isXiaomiRom() {
        try {
            String man = Build.MANUFACTURER == null ? "" : Build.MANUFACTURER.toLowerCase();
            String brand = Build.BRAND == null ? "" : Build.BRAND.toLowerCase();
            if (man.contains("xiaomi") || brand.contains("xiaomi") || brand.contains("redmi") || brand.contains("poco")) return true;
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Object v = sp.getMethod("get", String.class).invoke(null, "ro.miui.ui.version.name");
            return v != null && !String.valueOf(v).trim().isEmpty();
        } catch (Exception e) {
            return false;
        }
    }

    private static String versionFromUpdateUrl(String url) {
        try {
            String marker = "/download/";
            int i = url.indexOf(marker);
            if (i < 0) return "";
            String rest = url.substring(i + marker.length());
            int slash = rest.indexOf('/');
            String tag = slash >= 0 ? rest.substring(0, slash) : rest;
            return tag.replaceFirst("^[vV]", "");
        } catch (Exception e) {
            return "";
        }
    }

    private void notifyUpdateStatus(String state, int percent, String message) {
        try {
            JSONObject o = new JSONObject();
            o.put("state", state == null ? "" : state);
            o.put("percent", Math.max(0, Math.min(100, percent)));
            o.put("message", message == null ? "" : message);
            final String js = "window.__loiNative && window.__loiNative.updateStatus && window.__loiNative.updateStatus(" + o.toString() + ")";
            mainHandler.post(() -> {
                if (webView != null) {
                    try { webView.evaluateJavascript(js, null); } catch (Exception ignored) { }
                }
            });
        } catch (Exception ignored) { }
    }

    private String appVersionName() {
        try {
            return String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).versionName);
        } catch (Exception e) {
            return "";
        }
    }

    /**
     * After Android restarted the app on the new version, show "Đã cập nhật lên ..."
     * once. Also clears stale downloaded APKs from earlier attempts.
     */
    private void prepareUpdateState() {
        try {
            SharedPreferences sp = getSharedPreferences(UPDATE_PREFS, MODE_PRIVATE);
            final String target = sp.getString(PREF_UPDATING_TO, "");
            if (!target.isEmpty()) {
                sp.edit().remove(PREF_UPDATING_TO).apply();
                String cur = appVersionName();
                final String msg = (!cur.isEmpty() && target.equals(cur))
                        ? "Đã cập nhật lời bài hát lên phiên bản " + cur
                        : "Đã cập nhật lời bài hát";
                mainHandler.postDelayed(() -> {
                    try { android.widget.Toast.makeText(MainActivity.this, msg, android.widget.Toast.LENGTH_LONG).show(); } catch (Exception ignored) { }
                }, 900);
            }
            File apk = new File(getCacheDir(), "loi-update.apk");
            File part = new File(getCacheDir(), "loi-update.apk.part");
            if (apk.exists()) apk.delete();
            if (part.exists()) part.delete();
        } catch (Exception ignored) { }
    }

    private void downloadUpdateApk(String url, String sha256Hex) {
        File part = new File(getCacheDir(), "loi-update.apk.part");
        File out = new File(getCacheDir(), "loi-update.apk");
        HttpURLConnection conn = null;
        boolean verifying = false;
        try {
            updateApkFile = null;
            long existing = part.isFile() ? part.length() : 0;
            if (existing > 64L * 1024 * 1024) {
                part.delete();
                existing = 0;
            }
            MessageDigest md = MessageDigest.getInstance("SHA-256");
            if (existing > 0) {
                try (InputStream in = new FileInputStream(part)) {
                    byte[] buf = new byte[65536];
                    int n;
                    while ((n = in.read(buf)) > 0) md.update(buf, 0, n);
                }
            }
            long done = existing;
            long total = 0;
            String currentUrl = url;
            int redirects = 0;
            notifyUpdateStatus("downloading", 0, existing > 0 ? "Đang tải tiếp bản cập nhật…" : "Đang tải bản cập nhật…");
            while (true) {
                conn = (HttpURLConnection) new URL(currentUrl).openConnection();
                conn.setInstanceFollowRedirects(false);
                conn.setConnectTimeout(20000);
                conn.setReadTimeout(60000);
                conn.setRequestProperty("User-Agent", "loi-android/1.9.1");
                conn.setRequestProperty("Accept", "application/octet-stream");
                if (existing > 0) conn.setRequestProperty("Range", "bytes=" + existing + "-");
                int code = conn.getResponseCode();
                if (code == 301 || code == 302 || code == 303 || code == 307 || code == 308) {
                    String loc = conn.getHeaderField("Location");
                    conn.disconnect();
                    conn = null;
                    if (loc == null || !loc.startsWith("https://") || ++redirects > 6) throw new Exception("redirect");
                    currentUrl = loc;
                    continue;
                }
                if (code == 416 && existing > 0) {
                    // Stale or oversized partial file: start over from zero.
                    conn.disconnect();
                    conn = null;
                    part.delete();
                    existing = 0;
                    done = 0;
                    md = MessageDigest.getInstance("SHA-256");
                    continue;
                }
                boolean resumed = code == 206 && existing > 0;
                if (code != 200 && !resumed) throw new Exception("HTTP " + code);
                if (!resumed) {
                    existing = 0;
                    done = 0;
                    md = MessageDigest.getInstance("SHA-256");
                }
                long bodyLen = 0;
                try { bodyLen = conn.getContentLengthLong(); } catch (Exception ignored) { }
                if (bodyLen > 0) total = (resumed ? existing : 0) + bodyLen;
                try (InputStream in = conn.getInputStream(); FileOutputStream fos = new FileOutputStream(part, resumed)) {
                    byte[] buf = new byte[16384];
                    int n;
                    int lastPct = -1;
                    long lastReport = 0;
                    while ((n = in.read(buf)) > 0) {
                        fos.write(buf, 0, n);
                        md.update(buf, 0, n);
                        done += n;
                        long now = SystemClock.elapsedRealtime();
                        int pct = total > 0 ? (int) Math.min(99, done * 100 / total) : 0;
                        if (pct != lastPct && now - lastReport > 110) {
                            lastPct = pct;
                            lastReport = now;
                            notifyUpdateStatus("downloading", pct, "Đang tải bản cập nhật…");
                        }
                    }
                }
                break;
            }
            verifying = true;
            if (!part.isFile() || part.length() < 200 * 1024) throw new Exception("Tệp cập nhật quá nhỏ");
            if (!sha256Hex.isEmpty()) {
                byte[] digest = md.digest();
                StringBuilder sb = new StringBuilder();
                for (byte b : digest) sb.append(String.format("%02x", b & 0xff));
                if (!sb.toString().equalsIgnoreCase(sha256Hex)) throw new Exception("Mã kiểm tra SHA-256 không khớp");
            }
            try (FileInputStream zis = new FileInputStream(part)) {
                int b0 = zis.read();
                int b1 = zis.read();
                if (b0 != 'P' || b1 != 'K') throw new Exception("Tệp cập nhật không phải APK hợp lệ");
            }
            verifyUpdateApk(part);
            if (out.exists()) out.delete();
            if (!part.renameTo(out)) {
                try (InputStream in = new FileInputStream(part); FileOutputStream fos = new FileOutputStream(out)) {
                    byte[] buf = new byte[16384];
                    int n;
                    while ((n = in.read(buf)) > 0) fos.write(buf, 0, n);
                }
                part.delete();
            }
            updateApkFile = out;
            updateDownloading = false;
            runOnUiThread(() -> commitUpdateSession());
        } catch (Exception e) {
            updateDownloading = false;
            if (verifying) {
                // Hash / size / signature / package problems: never resume from a bad file.
                try { part.delete(); } catch (Exception ignored) { }
            }
            String msg = e.getMessage();
            if (msg == null || msg.trim().isEmpty()) msg = e.getClass().getSimpleName();
            if (msg.length() > 80) msg = msg.substring(0, 80);
            notifyUpdateStatus("error", 0, "Không tải được bản cập nhật (" + msg + ").");
        } finally {
            try { if (conn != null) conn.disconnect(); } catch (Exception ignored) { }
        }
    }

    /** The APK must be this app, newer, and signed with the installed app's key. */
    @SuppressWarnings("deprecation")
    private void verifyUpdateApk(File apk) throws Exception {
        PackageManager pm = getPackageManager();
        int flags = Build.VERSION.SDK_INT >= 28
                ? PackageManager.GET_SIGNING_CERTIFICATES
                : PackageManager.GET_SIGNATURES;
        PackageInfo info = pm.getPackageArchiveInfo(apk.getAbsolutePath(), flags);
        if (info == null || !getPackageName().equals(info.packageName)) {
            throw new Exception("Tệp cập nhật không đúng ứng dụng");
        }
        PackageInfo installed = pm.getPackageInfo(getPackageName(), flags);
        long newCode = Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
        long curCode = Build.VERSION.SDK_INT >= 28 ? installed.getLongVersionCode() : installed.versionCode;
        if (newCode <= curCode) throw new Exception("Bản cập nhật không mới hơn bản đang dùng");
        Signature[] newSigners;
        Signature[] curSigners;
        if (Build.VERSION.SDK_INT >= 28) {
            SigningInfo ns = info.signingInfo;
            SigningInfo cs = installed.signingInfo;
            newSigners = ns == null ? null : ns.getApkContentsSigners();
            curSigners = cs == null ? null : cs.getApkContentsSigners();
        } else {
            newSigners = info.signatures;
            curSigners = installed.signatures;
        }
        if (!sameSigners(newSigners, curSigners)) {
            throw new Exception("Chữ ký bản cập nhật không khớp ứng dụng đang cài");
        }
    }

    private static boolean sameSigners(Signature[] a, Signature[] b) {
        if (a == null || b == null || a.length == 0 || b.length == 0) return false;
        for (Signature x : a) {
            boolean found = false;
            for (Signature y : b) {
                if (x != null && x.equals(y)) { found = true; break; }
            }
            if (!found) return false;
        }
        for (Signature y : b) {
            boolean found = false;
            for (Signature x : a) {
                if (y != null && y.equals(x)) { found = true; break; }
            }
            if (!found) return false;
        }
        return true;
    }

    private boolean canInstallApk() {
        try {
            if (Build.VERSION.SDK_INT >= 26) return getPackageManager().canRequestPackageInstalls();
        } catch (Exception ignored) { }
        return true;
    }

    private void openUnknownSourcesSettings() {
        try {
            Intent intent = new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName()));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(intent);
        } catch (Exception e) {
            try {
                Intent intent = new Intent(Settings.ACTION_SECURITY_SETTINGS);
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(intent);
            } catch (Exception ignored) { }
        }
    }

    /** Before opening Android's "install unknown apps" page, explain why it is needed. */
    private void askUnknownSourcesPermission(boolean xiaomi) {
        String msg = "Android chỉ cần bạn bật “Cho phép cài đặt ứng dụng không rõ nguồn gốc” cho Lời bài hát một lần. "
                + (xiaomi ? "Sau đó MIUI/HyperOS sẽ hiện màn hình xác nhận của hệ thống — "
                          : "Sau đó app tự cài bản mới — ")
                + "đây là cập nhật đè, không phải cài mới: token, kho lời, lịch sử và quyền đã cấp vẫn giữ nguyên.";
        mainHandler.post(() -> {
            try {
                new AlertDialog.Builder(this)
                        .setTitle("Bật quyền cài đặt bản cập nhật")
                        .setMessage(msg)
                        .setPositiveButton("Mở Cài đặt", (d, w) -> openUnknownSourcesSettings())
                        .setNegativeButton("Để sau", null)
                        .show();
            } catch (Exception e) {
                openUnknownSourcesSettings();
            }
        });
    }

    /** Hands the verified APK to Android's PackageInstaller (the mechanism app stores use). */
    private void commitUpdateSession() {
        File f = updateApkFile;
        if (f == null || !f.isFile()) {
            notifyUpdateStatus("error", 0, "Không tìm thấy tệp cập nhật.");
            return;
        }
        if (!canInstallApk()) {
            pendingUpdateInstall = true;
            notifyUpdateStatus("permission", 0, "Bước 1/2: bật “Cho phép cài đặt ứng dụng không rõ nguồn gốc” cho Lời bài hát rồi quay lại. Chỉ cần một lần — bản mới được cài đè, giữ nguyên dữ liệu, kho lời và quyền đã cấp.");
            askUnknownSourcesPermission(isXiaomiRom());
            return;
        }
        pendingUpdateInstall = false;
        // Stock Android 12+: request the silent self-update path and let the
        // system decide. MIUI/HyperOS refuses that quiet path, so ask for the
        // regular confirmation screen there; updateForcePrompt is the one-time
        // fallback after an OEM refused a quiet session.
        boolean usePrompt = Build.VERSION.SDK_INT < 31 || updateForcePrompt || isXiaomiRom();
        try {
            PackageInstaller pi = getPackageManager().getPackageInstaller();
            for (PackageInstaller.SessionInfo si : pi.getMySessions()) {
                try { pi.abandonSession(si.getSessionId()); } catch (Exception ignored) { }
            }
            PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
            params.setAppPackageName(getPackageName());
            params.setSize(f.length());
            params.setInstallReason(PackageManager.INSTALL_REASON_USER);
            if (Build.VERSION.SDK_INT >= 31) {
                params.setRequireUserAction(usePrompt
                        ? PackageInstaller.SessionParams.USER_ACTION_REQUIRED
                        : PackageInstaller.SessionParams.USER_ACTION_NOT_REQUIRED);
            }
            updateSilentRequested = Build.VERSION.SDK_INT >= 31 && !usePrompt;
            updatePromptShown = false;
            int sessionId = pi.createSession(params);
            try {
                try (PackageInstaller.Session session = pi.openSession(sessionId)) {
                    try (InputStream in = new FileInputStream(f); OutputStream os = session.openWrite("base.apk", 0, f.length())) {
                        byte[] buf = new byte[65536];
                        int n;
                        while ((n = in.read(buf)) > 0) os.write(buf, 0, n);
                        session.fsync(os);
                    }
                    Intent callback = new Intent(this, UpdateInstallReceiver.class).setAction(UpdateInstallReceiver.ACTION_STATUS);
                    int piFlags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
                    PendingIntent pending = PendingIntent.getBroadcast(this, sessionId, callback, piFlags);
                    // Remember the target so the reopened app can show "Đã cập nhật lên ...".
                    String target = updateTargetVersion == null ? "" : updateTargetVersion;
                    getSharedPreferences(UPDATE_PREFS, MODE_PRIVATE).edit().putString(PREF_UPDATING_TO, target.isEmpty() ? "new" : target).commit();
                    notifyUpdateStatus("installing", 100, usePrompt
                            ? "Android sẽ hiện màn hình xác nhận — bấm “Cập nhật”/“Cài đặt”. Đây là cập nhật đè: dữ liệu, kho lời và quyền đã cấp được giữ nguyên."
                            : "Đang cài bản cập nhật… Ứng dụng sẽ tự mở lại khi xong.");
                    session.commit(pending.getIntentSender());
                }
            } catch (Exception inner) {
                try { pi.abandonSession(sessionId); } catch (Exception ignored) { }
                throw inner;
            }
        } catch (Exception e) {
            try { getSharedPreferences(UPDATE_PREFS, MODE_PRIVATE).edit().remove(PREF_UPDATING_TO).apply(); } catch (Exception ignored) { }
            pendingUpdateInstall = false;
            updateSilentRequested = false;
            String msg = e.getMessage();
            if (msg == null || msg.trim().isEmpty()) msg = e.getClass().getSimpleName();
            if (msg.length() > 80) msg = msg.substring(0, 80);
            notifyUpdateStatus("error", 0, "Không cài đặt được bản cập nhật (" + msg + ").");
        }
    }

    /** Session result callback from UpdateInstallReceiver (binder thread-safe, forwarded to the activity). */
    static void onUpdateSessionStatus(Context ctx, int status, String message) {
        final MainActivity act = sCurrent == null ? null : sCurrent.get();
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            if (act != null) {
                act.updatePromptShown = true;
                act.mainHandler.post(() -> act.notifyUpdateStatus("installing", 100,
                        "Bấm “Cập nhật” hoặc “Cài đặt” trong màn hình của Android để hoàn tất — đây là cập nhật đè, dữ liệu và quyền của bạn được giữ nguyên."));
            }
            return;
        }
        if (status == PackageInstaller.STATUS_SUCCESS) {
            // Normally Android replaces the app process before this arrives;
            // MY_PACKAGE_REPLACED then opens the new version.
            if (act != null) {
                act.mainHandler.post(() -> act.notifyUpdateStatus("installing", 100,
                        "Đã cài bản cập nhật — đang mở lại ứng dụng…"));
            }
            return;
        }
        if (act != null) {
            final MainActivity a = act;
            a.mainHandler.post(() -> a.handleUpdateSessionFailure(status, message));
        }
    }

    /** Session failure/cancel on the main thread: fall back once to Android's confirmation screen. */
    private void handleUpdateSessionFailure(int status, String detail) {
        // A quiet session refused before Android ever showed its confirmation
        // screen (some OEM builds reject USER_ACTION_NOT_REQUIRED): retry once
        // with the confirmation screen using the verified APK already on disk.
        boolean retryable = updateSilentRequested && !updatePromptShown && !updateForcePrompt
                && status != PackageInstaller.STATUS_FAILURE_STORAGE
                && status != PackageInstaller.STATUS_FAILURE_INVALID
                && status != PackageInstaller.STATUS_FAILURE_CONFLICT
                && status != PackageInstaller.STATUS_FAILURE_INCOMPATIBLE
                && status != PackageInstaller.STATUS_FAILURE_TIMEOUT;
        File f = updateApkFile;
        if (retryable && f != null && f.isFile()) {
            updateForcePrompt = true;
            pendingUpdateInstall = false;
            updateSilentRequested = false;
            notifyUpdateStatus("installing", 100, "Android cần bạn xác nhận — đang mở màn hình cập nhật…");
            mainHandler.postDelayed(() -> {
                if (updateApkFile != null && updateApkFile.isFile()) commitUpdateSession();
            }, 450);
            return;
        }
        pendingUpdateInstall = false;
        updateDownloading = false;
        updateSilentRequested = false;
        try { getSharedPreferences(UPDATE_PREFS, MODE_PRIVATE).edit().remove(PREF_UPDATING_TO).apply(); } catch (Exception ignored) { }
        String msg = updateFailureMessage(status, detail);
        notifyUpdateStatus("error", 0, msg);
        toast(msg);
    }

    private static String updateFailureMessage(int status, String detail) {
        switch (status) {
            case PackageInstaller.STATUS_FAILURE_ABORTED:
                return "Đã huỷ cài đặt bản cập nhật.";
            case PackageInstaller.STATUS_FAILURE_BLOCKED:
                return "Android đã chặn cài đặt — kiểm tra “Cho phép cài đặt ứng dụng không rõ nguồn gốc” cho Lời bài hát rồi thử lại.";
            case PackageInstaller.STATUS_FAILURE_CONFLICT:
            case PackageInstaller.STATUS_FAILURE_INCOMPATIBLE:
                return "Không cài đặt được bản cập nhật (xung đột gói hoặc chữ ký khác).";
            case PackageInstaller.STATUS_FAILURE_STORAGE:
                return "Không đủ dung lượng để cài bản cập nhật.";
            case PackageInstaller.STATUS_FAILURE_INVALID:
                return "Tệp cập nhật không hợp lệ.";
            case PackageInstaller.STATUS_FAILURE_TIMEOUT:
                return "Cài đặt quá lâu — hãy thử lại.";
            default:
                String d = detail == null ? "" : detail.trim();
                if (d.length() > 60) d = d.substring(0, 60);
                return "Không cài đặt được bản cập nhật" + (d.isEmpty() ? "." : " (" + d + ").");
        }
    }

    /** Android replaced the app with the update: open it again (onCreate shows the "Đã cập nhật" toast). */
    static void onPackageReplaced(Context ctx) {
        if (ctx == null) return;
        try {
            Intent launch = ctx.getPackageManager().getLaunchIntentForPackage(ctx.getPackageName());
            if (launch == null) return;
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            try {
                ctx.startActivity(launch);
            } catch (Exception ignored) { }
            // Background activity starts may be blocked right after an update;
            // retry once shortly through an alarm PendingIntent.
            try {
                PendingIntent pi = PendingIntent.getActivity(ctx, 7302, launch, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
                AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
                if (am != null) am.set(AlarmManager.ELAPSED_REALTIME, SystemClock.elapsedRealtime() + 1200, pi);
            } catch (Exception ignored) { }
        } catch (Exception ignored) { }
    }

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        if (webView == null) {
            moveTaskToBack(true);
            return;
        }
        String js = "(function(){try{"
                + "var ids=['searchOverlay','settingsOverlay','customOverlay','versionOverlay','micOverlay'];"
                + "var open=ids.some(function(id){var el=document.getElementById(id);return el&&!el.hidden;});"
                + "if(open||document.body.classList.contains('focus')){"
                + "document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));return true;}"
                + "return false;}catch(e){return false;}})()";
        webView.evaluateJavascript(js, value -> {
            if (value == null || !"true".equals(value.replace("\"", ""))) {
                moveTaskToBack(true);
            }
        });
    }

    // -------------------------------------------- floating lyrics overlay

    private int dp(float value) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, value, getResources().getDisplayMetrics()));
    }

    private GradientDrawable rounded(int color, float radiusDp, int strokeColor, float strokeDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(radiusDp));
        if (strokeDp > 0) g.setStroke(Math.max(1, dp(strokeDp)), strokeColor);
        return g;
    }

    private TextView chipView(String label, float weight) {
        TextView tv = new TextView(this);
        tv.setText(label);
        tv.setTextColor(0xFFEDE9FE);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setGravity(Gravity.CENTER);
        tv.setPadding(dp(6), dp(7), dp(6), dp(7));
        tv.setBackground(rounded(0x26FFFFFF, 11, 0, 0));
        tv.setClickable(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, weight);
        lp.setMargins(dp(3), 0, dp(3), 0);
        tv.setLayoutParams(lp);
        return tv;
    }

    private void buildOverlayView() {
        android.widget.FrameLayout root = new android.widget.FrameLayout(this);
        root.setBackground(rounded(0xF00B0E22, 20, 0x998B5CF6, 1.2f));
        root.setPadding(dp(16), dp(12), dp(16), dp(12));

        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        root.addView(col, new android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT, android.widget.FrameLayout.LayoutParams.WRAP_CONTENT));

        // header (drag handle + close)
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(this);
        title.setText("●  Lời bài hát  ·  kéo để di chuyển");
        title.setTextColor(0xFFA78BFA);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        title.setMaxLines(1);
        header.addView(title, new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        TextView close = new TextView(this);
        close.setText("✕");
        close.setTextColor(0xFFD6D9E8);
        close.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15f);
        close.setPadding(dp(10), dp(0), dp(4), dp(2));
        close.setClickable(true);
        close.setOnClickListener(v -> {
            removeOverlay(true);
        });
        header.addView(close, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        header.setOnTouchListener(new View.OnTouchListener() {
            float downX, downY;
            int startX, startY;
            @Override
            public boolean onTouch(View v, MotionEvent e) {
                if (overlayLayoutParams == null || overlayRoot == null) return false;
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        downX = e.getRawX();
                        downY = e.getRawY();
                        startX = overlayLayoutParams.x;
                        startY = overlayLayoutParams.y;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        overlayLayoutParams.x = startX + Math.round(e.getRawX() - downX);
                        overlayLayoutParams.y = Math.max(0, startY + Math.round(e.getRawY() - downY));
                        try { windowManager.updateViewLayout(overlayRoot.view, overlayLayoutParams); } catch (Exception ignored) { }
                        return true;
                    default:
                        return true;
                }
            }
        });
        col.addView(header, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));

        overlayCur = new TextView(this);
        overlayCur.setTextColor(Color.WHITE);
        overlayCur.setTextSize(TypedValue.COMPLEX_UNIT_SP, 19f);
        overlayCur.setTypeface(Typeface.DEFAULT_BOLD);
        overlayCur.setGravity(Gravity.CENTER);
        overlayCur.setMaxLines(4);
        overlayCur.setLineSpacing(0, 1.12f);
        LinearLayout.LayoutParams curLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        curLp.setMargins(0, dp(8), 0, 0);
        col.addView(overlayCur, curLp);

        overlayNext = new TextView(this);
        overlayNext.setTextColor(0xFFB9BDD6);
        overlayNext.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        overlayNext.setGravity(Gravity.CENTER);
        overlayNext.setMaxLines(2);
        LinearLayout.LayoutParams nextLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        nextLp.setMargins(dp(6), dp(6), dp(6), 0);
        col.addView(overlayNext, nextLp);

        LinearLayout footer = new LinearLayout(this);
        footer.setOrientation(LinearLayout.HORIZONTAL);
        footer.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams footLp = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        footLp.setMargins(0, dp(10), 0, 0);
        TextView prev = chipView("‹  Trước", 1f);
        overlayAuto = chipView("Tự động", 1.25f);
        TextView next = chipView("Tiếp  ›", 1f);
        prev.setOnClickListener(v -> {
            overlayManual = true;
            if (overlayIndex > 0) overlayIndex--;
            refreshOverlayTexts();
        });
        next.setOnClickListener(v -> {
            overlayManual = true;
            if (overlayIndex < overlayLinesList.size() - 1) overlayIndex++;
            refreshOverlayTexts();
        });
        overlayAuto.setOnClickListener(v -> {
            if (overlayManual) {
                overlayManual = false;
                if (overlayLatestJsIndex >= 0) overlayIndex = clampOverlayIndex(overlayLatestJsIndex);
            } else {
                overlayManual = true;
            }
            refreshOverlayTexts();
        });
        footer.addView(prev);
        footer.addView(overlayAuto);
        footer.addView(next);
        col.addView(footer, footLp);

        overlayRoot = new FrameLayoutBridge(root);
    }

    private int clampOverlayIndex(int idx) {
        if (overlayLinesList.isEmpty()) return 0;
        return Math.max(0, Math.min(idx, overlayLinesList.size() - 1));
    }

    private void refreshOverlayTexts() {
        if (overlayRoot == null) return;
        overlayIndex = clampOverlayIndex(overlayIndex);
        String cur = overlayLinesList.isEmpty() ? "" : overlayLinesList.get(overlayIndex);
        String next = overlayIndex + 1 < overlayLinesList.size() ? overlayLinesList.get(overlayIndex + 1) : "";
        overlayCur.setText(cur);
        overlayNext.setText(next);
        overlayNext.setVisibility(next.isEmpty() ? View.GONE : View.VISIBLE);
        overlayAuto.setText(overlayManual ? "Thủ công" : "Tự động");
        overlayAuto.setTextColor(overlayManual ? 0xFFFFD48A : 0xFF9BE7FF);
    }

    private void applyOverlayPayload(String payloadJson, boolean fromShow) {
        try {
            JSONObject o = new JSONObject(payloadJson);
            JSONArray arr = o.optJSONArray("lines");
            List<String> lines = new ArrayList<>();
            if (arr != null) {
                for (int i = 0; i < arr.length(); i++) {
                    String line = arr.optString(i, "");
                    if (line != null && !line.trim().isEmpty()) lines.add(line.trim());
                }
            }
            if (lines.isEmpty()) {
                removeOverlay(false);
                return;
            }
            String key = o.optString("key", "");
            int idx = o.optInt("index", -1);
            overlayLatestJsIndex = idx;
            if (fromShow || !key.equals(overlayKey)) {
                overlayKey = key;
                overlayManual = false;
                overlayLinesList.clear();
                overlayLinesList.addAll(lines);
                overlayIndex = idx >= 0 ? idx : 0;
            } else {
                // same lyrics: keep the user's manual position when they stepped
                List<String> before = new ArrayList<>(overlayLinesList);
                overlayLinesList.clear();
                overlayLinesList.addAll(lines);
                if (!overlayManual && idx >= 0) overlayIndex = idx;
                else if (!before.equals(lines) && overlayManual) {
                    // track changed only in content but same key: restart safely
                    overlayManual = false;
                    overlayIndex = idx >= 0 ? idx : 0;
                }
            }
            if (overlayRoot == null) buildOverlayView();
            refreshOverlayTexts();
            addOverlayToWindow();
        } catch (Exception e) {
            removeOverlay(true);
        }
    }

    private void addOverlayToWindow() {
        if (overlayAdded || overlayRoot == null) return;
        try {
            int type = Build.VERSION.SDK_INT >= 26
                    ? WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY
                    : WindowManager.LayoutParams.TYPE_PHONE;
            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    WindowManager.LayoutParams.WRAP_CONTENT, WindowManager.LayoutParams.WRAP_CONTENT, type,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.TOP | Gravity.START;
            lp.width = Math.max(dp(220), getResources().getDisplayMetrics().widthPixels - dp(24));
            lp.x = dp(12);
            lp.y = dp(84);
            overlayLayoutParams = lp;
            windowManager.addView(overlayRoot.view, lp);
            overlayAdded = true;
        } catch (Exception e) {
            overlayAdded = false;
            notifyOverlayClosed();
        }
    }

    private void removeOverlay(boolean notifyJs) {
        if (overlayAdded && overlayRoot != null) {
            try { windowManager.removeView(overlayRoot.view); } catch (Exception ignored) { }
        }
        overlayAdded = false;
        if (notifyJs) notifyOverlayClosed();
    }

    private void notifyOverlayClosed() {
        if (webView != null) webView.evaluateJavascript("window.__loiNative && window.__loiNative.overlayClosed()", null);
    }

    private void notifyOverlayDenied() {
        if (webView != null) webView.evaluateJavascript("window.__loiNative && window.__loiNative.overlayPermissionDenied()", null);
    }

    void requestOverlayShow(final String payloadJson) {
        runOnUiThread(() -> {
            if (!Settings.canDrawOverlays(MainActivity.this)) {
                pendingOverlayPayload = payloadJson;
                overlaySettingsPending = true;
                try {
                    Intent intent = new Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:" + getPackageName()));
                    startActivityForResult(intent, 0);
                } catch (Exception e) {
                    overlaySettingsPending = false;
                    pendingOverlayPayload = null;
                    notifyOverlayDenied();
                }
                return;
            }
            applyOverlayPayload(payloadJson, true);
        });
    }

    void requestOverlayLines(final String payloadJson) {
        runOnUiThread(() -> {
            if (pendingOverlayPayload != null) {
                pendingOverlayPayload = payloadJson;
                return;
            }
            if (overlayAdded) applyOverlayPayload(payloadJson, false);
        });
    }

    void requestOverlayHide() {
        runOnUiThread(() -> {
            pendingOverlayPayload = null;
            overlaySettingsPending = false;
            removeOverlay(false);
        });
    }

    private void resolvePendingOverlay() {
        if (pendingOverlayPayload == null) return;
        if (Settings.canDrawOverlays(this)) {
            String payload = pendingOverlayPayload;
            pendingOverlayPayload = null;
            applyOverlayPayload(payload, true);
        } else {
            pendingOverlayPayload = null;
            notifyOverlayDenied();
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (overlaySettingsPending) {
            overlaySettingsPending = false;
            mainHandler.postDelayed(this::resolvePendingOverlay, 350);
        }
        if (pendingUpdateInstall) {
            // Coming back from Android's "install unknown apps" page: the
            // permission can take a moment to propagate, so check twice.
            mainHandler.postDelayed(this::resumePendingUpdateInstall, 350);
            mainHandler.postDelayed(this::resumePendingUpdateInstall, 1400);
        }
    }

    private void resumePendingUpdateInstall() {
        if (pendingUpdateInstall && canInstallApk() && updateApkFile != null && updateApkFile.isFile()) {
            commitUpdateSession();
        }
    }

    @Override
    protected void onDestroy() {
        try { if (sCurrent != null && sCurrent.get() == this) sCurrent = new WeakReference<>(null); } catch (Exception ignored) { }
        try { stopNativeMic(); } catch (Exception ignored) { }
        try { removeOverlay(false); } catch (Exception ignored) { }
        try { executor.shutdownNow(); } catch (Exception ignored) { }
        super.onDestroy();
    }
}
