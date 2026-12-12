package com.nova.assistant;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.speech.RecognizerIntent;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.webkit.JavascriptInterface;
import android.webkit.PermissionRequest;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;

public class MainActivity extends Activity {

    private static final int REQ_VOICE = 1001;
    private static final int REQ_AUDIO_PERM = 1002;

    private WebView webView;
    private TextToSpeech tts;
    private boolean ttsReady = false;

    private static final Map<String, String> APP_PACKAGES = new HashMap<>();
    private static final Map<String, String> SITE_URLS = new HashMap<>();

    static {
        APP_PACKAGES.put("instagram", "com.instagram.android");
        APP_PACKAGES.put("insta", "com.instagram.android");
        APP_PACKAGES.put("youtube", "com.google.android.youtube");
        APP_PACKAGES.put("yt", "com.google.android.youtube");
        APP_PACKAGES.put("whatsapp", "com.whatsapp");
        APP_PACKAGES.put("gmail", "com.google.android.gm");
        APP_PACKAGES.put("mail", "com.google.android.gm");
        APP_PACKAGES.put("spotify", "com.spotify.music");
        APP_PACKAGES.put("netflix", "com.netflix.mediaclient");
        APP_PACKAGES.put("linkedin", "com.linkedin.android");
        APP_PACKAGES.put("twitter", "com.twitter.android");
        APP_PACKAGES.put("x", "com.twitter.android");
        APP_PACKAGES.put("maps", "com.google.android.apps.maps");
        APP_PACKAGES.put("drive", "com.google.android.apps.docs");
        APP_PACKAGES.put("calendar", "com.google.android.calendar");
        APP_PACKAGES.put("chrome", "com.android.chrome");

        SITE_URLS.put("instagram", "https://www.instagram.com");
        SITE_URLS.put("insta", "https://www.instagram.com");
        SITE_URLS.put("youtube", "https://www.youtube.com");
        SITE_URLS.put("yt", "https://www.youtube.com");
        SITE_URLS.put("whatsapp", "https://web.whatsapp.com");
        SITE_URLS.put("gmail", "https://mail.google.com");
        SITE_URLS.put("mail", "https://mail.google.com");
        SITE_URLS.put("google", "https://www.google.com");
        SITE_URLS.put("github", "https://github.com");
        SITE_URLS.put("spotify", "https://open.spotify.com");
        SITE_URLS.put("netflix", "https://www.netflix.com");
        SITE_URLS.put("linkedin", "https://www.linkedin.com");
        SITE_URLS.put("twitter", "https://x.com");
        SITE_URLS.put("x", "https://x.com");
        SITE_URLS.put("maps", "https://maps.google.com");
        SITE_URLS.put("drive", "https://drive.google.com");
        SITE_URLS.put("calendar", "https://calendar.google.com");
        SITE_URLS.put("wikipedia", "https://en.wikipedia.org");
        SITE_URLS.put("chatgpt", "https://chatgpt.com");
        SITE_URLS.put("gemini", "https://gemini.google.com");
    }

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        webView = new WebView(this);
        setContentView(webView);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setAllowFileAccess(true);
        settings.setMediaPlaybackRequiresUserGesture(false);

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url != null && (url.startsWith("http://") || url.startsWith("https://"))) {
                    Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                    startActivity(intent);
                    return true;
                }
                return false;
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public void onPermissionRequest(final PermissionRequest request) {
                runOnUiThread(() -> request.grant(request.getResources()));
            }
        });

        initTts();
        webView.addJavascriptInterface(new AndroidBridge(), "AndroidBridge");
        webView.loadUrl("file:///android_asset/index.html");
    }

    private void initTts() {
        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                tts.setLanguage(Locale.US);
                ttsReady = true;
                tts.setOnUtteranceProgressListener(new UtteranceProgressListener() {
                    @Override
                    public void onStart(String utteranceId) {}

                    @Override
                    public void onDone(String utteranceId) {
                        runOnUiThread(() ->
                            webView.evaluateJavascript("window.onAndroidTtsDone && window.onAndroidTtsDone();", null)
                        );
                    }

                    @Override
                    public void onError(String utteranceId) {
                        runOnUiThread(() ->
                            webView.evaluateJavascript("window.onAndroidTtsDone && window.onAndroidTtsDone();", null)
                        );
                    }
                });
            }
        });
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_VOICE && resultCode == RESULT_OK && data != null) {
            ArrayList<String> matches = data.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS);
            if (matches != null && !matches.isEmpty()) {
                String spoken = JSONObject.quote(matches.get(0));
                webView.evaluateJavascript(
                    "window.onAndroidVoiceResult && window.onAndroidVoiceResult(" + spoken + ");",
                    null
                );
                return;
            }
        }
        if (requestCode == REQ_VOICE) {
            webView.evaluateJavascript("window.onAndroidVoiceEnded && window.onAndroidVoiceEnded();", null);
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        super.onDestroy();
    }

    public class AndroidBridge {

        @JavascriptInterface
        public String openAppOrUrl(String rawTarget) {
            JSONObject res = new JSONObject();
            try {
                String clean = rawTarget == null ? "" : rawTarget.trim();
                String key = clean.toLowerCase(Locale.US).replaceAll("[.!?'\"]+$", "");

                String pkg = APP_PACKAGES.get(key);
                if (pkg != null) {
                    Intent launchIntent = getPackageManager().getLaunchIntentForPackage(pkg);
                    if (launchIntent != null) {
                        launchIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                        startActivity(launchIntent);
                        res.put("ok", true);
                        res.put("mode", "native_app");
                        res.put("label", key);
                        res.put("url", SITE_URLS.getOrDefault(key, "android-app://" + pkg));
                        return res.toString();
                    }
                }

                String url = SITE_URLS.get(key);
                if (url == null) {
                    if (clean.startsWith("http://") || clean.startsWith("https://")) {
                        url = clean;
                    } else if (clean.matches("[a-zA-Z0-9.-]+\\.[a-zA-Z]{2,}(/.*)?")) {
                        url = "https://" + clean;
                    } else if (key.matches("[a-z0-9_-]{2,40}")) {
                        url = "https://www." + key + ".com";
                    } else {
                        url = "https://www.google.com/search?q=" + Uri.encode(clean);
                    }
                }

                Intent browserIntent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                browserIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(browserIntent);
                res.put("ok", true);
                res.put("mode", "browser_url");
                res.put("label", clean);
                res.put("url", url);
            } catch (Exception e) {
                try {
                    res.put("ok", false);
                    res.put("error", e.getMessage());
                } catch (Exception ignored) {}
            }
            return res.toString();
        }

        @JavascriptInterface
        public String httpRequest(String method, String urlStr, String headersJson, String bodyStr) {
            JSONObject res = new JSONObject();
            HttpURLConnection conn = null;
            try {
                URL url = new URL(urlStr);
                conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod(method == null || method.isEmpty() ? "GET" : method.toUpperCase(Locale.US));
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(60000);

                if (headersJson != null && !headersJson.isEmpty()) {
                    JSONObject hdrs = new JSONObject(headersJson);
                    Iterator<String> keys = hdrs.keys();
                    while (keys.hasNext()) {
                        String k = keys.next();
                        conn.setRequestProperty(k, hdrs.optString(k));
                    }
                }

                if ("POST".equalsIgnoreCase(conn.getRequestMethod()) && bodyStr != null) {
                    conn.setDoOutput(true);
                    byte[] out = bodyStr.getBytes(StandardCharsets.UTF_8);
                    try (OutputStream os = conn.getOutputStream()) {
                        os.write(out);
                    }
                }

                int status = conn.getResponseCode();
                InputStream stream = status >= 400 ? conn.getErrorStream() : conn.getInputStream();
                StringBuilder sb = new StringBuilder();
                if (stream != null) {
                    try (BufferedReader br = new BufferedReader(new InputStreamReader(stream, StandardCharsets.UTF_8))) {
                        String line;
                        while ((line = br.readLine()) != null) {
                            sb.append(line).append('\n');
                        }
                    }
                }
                res.put("ok", status >= 200 && status < 300);
                res.put("status", status);
                res.put("body", sb.toString());
            } catch (Exception e) {
                try {
                    res.put("ok", false);
                    res.put("error", e.getMessage());
                } catch (Exception ignored) {}
            } finally {
                if (conn != null) conn.disconnect();
            }
            return res.toString();
        }

        @JavascriptInterface
        public void speak(String text) {
            if (!ttsReady || text == null || text.trim().isEmpty()) {
                runOnUiThread(() ->
                    webView.evaluateJavascript("window.onAndroidTtsDone && window.onAndroidTtsDone();", null)
                );
                return;
            }
            String clipped = text.length() > 800 ? text.substring(0, 800) : text;
            Bundle params = new Bundle();
            tts.speak(clipped, TextToSpeech.QUEUE_FLUSH, params, "nova_utterance");
        }

        @JavascriptInterface
        public void stopSpeaking() {
            if (tts != null) tts.stop();
        }

        @JavascriptInterface
        public void startVoiceInput() {
            runOnUiThread(() -> {
                if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_AUDIO_PERM);
                }
                Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault());
                intent.putExtra(RecognizerIntent.EXTRA_PROMPT, "Talk to Nova AI...");
                try {
                    startActivityForResult(intent, REQ_VOICE);
                } catch (Exception e) {
                    webView.evaluateJavascript("window.onAndroidVoiceEnded && window.onAndroidVoiceEnded();", null);
                }
            });
        }
    }
}
