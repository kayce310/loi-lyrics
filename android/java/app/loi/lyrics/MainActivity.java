package app.loi.lyrics;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.PixelFormat;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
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
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Single-activity WebView shell for Lời on Android.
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

    // --- native microphone recorder (AudioRecord -> WAV) -------------------
    // WebView getUserMedia is unreliable on many Android builds, so the mic is
    // recorded natively and handed to the web UI as a base64 WAV.
    private volatile boolean micRecording = false;
    private volatile int micGen = 0;
    private volatile String micToken = "";
    private volatile byte[] micWav = null;
    private int pendingNativeMicSeconds = 0;
    private String pendingNativeMicToken = "";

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
        byte[] wav = micWav;
        return wav == null ? "" : Base64.encodeToString(wav, Base64.NO_WRAP);
    }

    private void startNativeMic(final int seconds, final String token) {
        stopNativeMic(); // cancel any earlier recording
        final int gen = ++micGen;
        micToken = token;
        micWav = null;
        micRecording = true;
        Thread t = new Thread(() -> recordMicLoop(gen, seconds, token), "loi-mic");
        t.setDaemon(true);
        t.start();
    }

    private void recordMicLoop(int gen, int seconds, String token) {
        final int dur = Math.max(2, Math.min(10, seconds));
        AudioRecord rec = null;
        // 16 kHz mono is plenty for song recognition, keeps the WAV small
        // (~256 KB for 8 s) and is supported by every Android device.
        int rate = 16000;
        try {
            int minBuf = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            if (minBuf <= 0) {
                rate = 44100;
                minBuf = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            }
            if (minBuf <= 0) throw new IllegalStateException("mic-unavailable");
            int bufSize = Math.max(minBuf * 2, rate / 2);
            rec = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, bufSize);
            if (rec.getState() != AudioRecord.STATE_INITIALIZED) throw new IllegalStateException("mic-busy");
            final int targetBytes = rate * dur * 2;
            ByteArrayOutputStream pcm = new ByteArrayOutputStream(targetBytes + 1024);
            short[] buf = new short[Math.max(800, rate / 25)]; // ~40 ms chunks
            byte[] bytes = new byte[buf.length * 2];
            rec.startRecording();
            if (rec.getRecordingState() != AudioRecord.RECORDSTATE_RECORDING) throw new IllegalStateException("mic-busy");
            long deadline = SystemClock.elapsedRealtime() + dur * 1000L + 700;
            long lastLevel = 0;
            double sumSq = 0;
            long samples = 0;
            // Non-blocking reads + hard deadline: if the microphone delivers no
            // data (busy, blocked by the system, faulty hardware) the loop still
            // ends on time and the UI gets an explicit error instead of hanging.
            while (micRecording && micGen == gen && SystemClock.elapsedRealtime() < deadline && pcm.size() < targetBytes) {
                int room = (targetBytes - pcm.size()) / 2;
                int n;
                try {
                    n = rec.read(buf, 0, Math.min(buf.length, Math.max(1, room)), AudioRecord.READ_NON_BLOCKING);
                } catch (Exception readErr) {
                    break;
                }
                if (n < 0) break; // AudioRecord error code
                if (n == 0) {
                    try { Thread.sleep(8); } catch (InterruptedException ie) { break; }
                    continue;
                }
                for (int i = 0; i < n; i++) {
                    short v = buf[i];
                    bytes[i * 2] = (byte) (v & 0xff);
                    bytes[i * 2 + 1] = (byte) ((v >> 8) & 0xff);
                    double f = v / 32768.0;
                    sumSq += f * f;
                }
                samples += n;
                pcm.write(bytes, 0, n * 2);
                long now = SystemClock.elapsedRealtime();
                if (now - lastLevel >= 110) {
                    lastLevel = now;
                    sendMicLevel(gen, Math.sqrt(sumSq / Math.max(1, samples)));
                }
            }
            try { rec.stop(); } catch (Exception ignored) { }
            if (micGen != gen) return; // cancelled or replaced by a newer recording
            double rms = samples > 0 ? Math.sqrt(sumSq / samples) : 0;
            byte[] pcmBytes = pcm.toByteArray();
            int frames = pcmBytes.length / 2;
            micRecording = false;
            if (frames < rate * dur / 3) {
                notifyMicDone(token, false, samples == 0 ? "mic-no-audio" : "too-short", rms);
                return;
            }
            micWav = buildWav(pcmBytes, rate, frames);
            notifyMicDone(token, true, "", rms);
        } catch (Exception e) {
            if (micGen == gen) {
                micRecording = false;
                String msg = e.getMessage();
                notifyMicDone(token, false, msg == null ? "mic-error" : msg, 0);
            }
        } finally {
            if (rec != null) {
                try { rec.release(); } catch (Exception ignored) { }
            }
        }
    }

    private static byte[] buildWav(byte[] pcm, int rate, int frames) {
        int dataLen = frames * 2;
        byte[] wav = new byte[44 + dataLen];
        int byteRate = rate * 2;
        wav[0] = 'R'; wav[1] = 'I'; wav[2] = 'F'; wav[3] = 'F';
        putIntLE(wav, 4, 36 + dataLen);
        wav[8] = 'W'; wav[9] = 'A'; wav[10] = 'V'; wav[11] = 'E';
        wav[12] = 'f'; wav[13] = 'm'; wav[14] = 't'; wav[15] = ' ';
        putIntLE(wav, 16, 16);
        putShortLE(wav, 20, 1); // PCM
        putShortLE(wav, 22, 1); // mono
        putIntLE(wav, 24, rate);
        putIntLE(wav, 28, byteRate);
        putShortLE(wav, 32, 2);
        putShortLE(wav, 34, 16);
        wav[36] = 'd'; wav[37] = 'a'; wav[38] = 't'; wav[39] = 'a';
        putIntLE(wav, 40, dataLen);
        System.arraycopy(pcm, 0, wav, 44, Math.min(pcm.length, dataLen));
        return wav;
    }

    private static void putIntLE(byte[] b, int off, int v) {
        b[off] = (byte) (v & 0xff);
        b[off + 1] = (byte) ((v >> 8) & 0xff);
        b[off + 2] = (byte) ((v >> 16) & 0xff);
        b[off + 3] = (byte) ((v >> 24) & 0xff);
    }

    private static void putShortLE(byte[] b, int off, int v) {
        b[off] = (byte) (v & 0xff);
        b[off + 1] = (byte) ((v >> 8) & 0xff);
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

    @SuppressWarnings("deprecation")
    @Override
    public void onBackPressed() {
        if (webView == null) {
            moveTaskToBack(true);
            return;
        }
        String js = "(function(){try{"
                + "var ids=['searchOverlay','settingsOverlay','customOverlay','micOverlay'];"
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
        title.setText("●  LỜI LIVE  ·  kéo để di chuyển");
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
    }

    @Override
    protected void onDestroy() {
        try { stopNativeMic(); } catch (Exception ignored) { }
        try { removeOverlay(false); } catch (Exception ignored) { }
        try { executor.shutdownNow(); } catch (Exception ignored) { }
        super.onDestroy();
    }
}
