package com.zqmxm.videodl;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import android.text.TextUtils;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebChromeClient;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * v6.6：可见浏览器抓址页——和「猫抓 cat-catch」同一条原理。
 *
 * <p>猫抓抓得到、隐藏 WebView 抓不到的根因不是正则不够，而是【运行环境】：
 * 扩展挂在用户真实浏览器里，用户自己过了「正在验证」/ 登录 / 点播放之后，
 * 浏览器才发出播放 API / m3u8 / 分片请求，扩展监听这些请求即可拿到地址。
 * 旧版隐藏 WebView 无界面、无人交互，卡在验证页永远等不到媒体请求。</p>
 *
 * <p>本页把浏览器显示出来，由用户手动完成验证与播放；APP 只做三件同等能力的事：
 * ① shouldInterceptRequest 监听 WebView 实际发出的每一个请求 URL；
 * ② 页面脚本执行前注入 hook 劫持 fetch / XHR / JSON.parse，捞响应体里的地址；
 * ③ 轮询 performance 资源表与 &lt;video&gt; src，补上懒加载 / MSE 场景。
 * 命中的地址逐条列出，点一条即回填主界面，走原有下载引擎。</p>
 *
 * <p>不自动过验证、不破解访问控制、不解密加密内容；Cookie 由用户在此浏览器里自己产生。</p>
 */
public class CaptureActivity extends Activity {
    public static final String EXTRA_URL = "start_url";
    public static final String EXTRA_RESULT_URL = "url";
    /** v6.7：把可见浏览器自己的会话凭证带回下载引擎——WebView 的 CookieManager
     * 与 HttpURLConnection 默认不共享，这是「抓到了地址却仍 403」的关键缺口。 */
    public static final String EXTRA_RESULT_COOKIE = "cookie";
    public static final String EXTRA_RESULT_REFERER = "referer";
    /** v6.9：进站页的 scheme://host[:port]，即猫抓 requestHeaders.origin / initiator。 */
    public static final String EXTRA_RESULT_ORIGIN = "origin";
    public static final String EXTRA_AUTO_START = "auto_start";
    private static final int REQ_CAPTURE = 3001;
    public static int requestCode() { return REQ_CAPTURE; }

    private EditText addressInput;
    private TextView statusText;
    private LinearLayout hitBox;
    private WebView web;
    private CheckBox autoStartBox;
    /** v6.8：承载 window.open 弹层的全屏覆盖容器——真实 Chrome 会开新标签，
     *  WebView 默认直接丢弃，这正是「进站弹页点 ❌ 才能播放」在 APP 里看不到的原因。 */
    private FrameLayout container;
    private LinearLayout popupLayer;
    private WebView popupWeb;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final LinkedHashSet<String> hits = new LinkedHashSet<>();
    private final Set<String> seen = new java.util.concurrent.CopyOnWriteArraySet<>();
    private int seenCount = 0;
    private boolean polling = false;

    private static final String POLL_JS =
            "(function(){var o=[];"
            + "try{performance.getEntriesByType('resource').forEach(function(r){o.push(r.name);});}catch(e){}"
            + "try{if(window.__catHits)o=o.concat(window.__catHits);}catch(e){}"
            + "try{document.querySelectorAll('video,source').forEach(function(v){"
            + "if(v.src)o.push(v.src);if(v.currentSrc)o.push(v.currentSrc);});}catch(e){}"
            + "return JSON.stringify(o);})()";

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setTitle("网页抓址（手动过验证后点播放）");

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFFFFFFFF);
        int pad = dp(12);
        root.setPadding(pad, pad, pad, pad);

        TextView tip = new TextView(this);
        tip.setText("用法：本站进站会先弹出一个页面，点 ❌ 关掉后才会播放。"
                + "在下面浏览器里自己关掉弹层、点播放，APP 会像猫抓一样监听网页实际发出的视频请求；"
                + "抓到后点地址即可回填下载。");
        tip.setTextSize(13);
        tip.setTextColor(0xFF444444);
        tip.setPadding(0, 0, 0, dp(8));
        root.addView(tip);

        LinearLayout addrRow = new LinearLayout(this);
        addrRow.setOrientation(LinearLayout.HORIZONTAL);
        addressInput = new EditText(this);
        addressInput.setHint("粘贴网页播放地址");
        addressInput.setSingleLine(true);
        String start = getIntent() == null ? null : getIntent().getStringExtra(EXTRA_URL);
        if (!TextUtils.isEmpty(start)) addressInput.setText(start);
        addrRow.addView(addressInput, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button openBtn = new Button(this);
        openBtn.setText("打开");
        addrRow.addView(openBtn);
        Button copyBtn = new Button(this);
        copyBtn.setText("复制命中");
        addrRow.addView(copyBtn);
        root.addView(addrRow, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        statusText = new TextView(this);
        statusText.setTextSize(13);
        statusText.setTextColor(0xFF1B5E20);
        statusText.setPadding(0, dp(6), 0, dp(4));
        root.addView(statusText);

        autoStartBox = new CheckBox(this);
        autoStartBox.setText("抓到后立即下载（同步本浏览器会话 Cookie，签名地址不易过期）");
        autoStartBox.setTextSize(12);
        autoStartBox.setChecked(true);
        root.addView(autoStartBox);

        TextView hitLabel = new TextView(this);
        hitLabel.setText("抓到的视频地址（点一条回填）：");
        hitLabel.setTextSize(13);
        root.addView(hitLabel);

        ScrollView hitScroll = new ScrollView(this);
        hitBox = new LinearLayout(this);
        hitBox.setOrientation(LinearLayout.VERTICAL);
        hitScroll.addView(hitBox);
        root.addView(hitScroll, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 0.42f));

        web = createWebView();
        root.addView(web, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));

        container = new FrameLayout(this);
        container.addView(root, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        setContentView(container);
        openBtn.setOnClickListener(v -> openPage());
        copyBtn.setOnClickListener(v -> copyHits());
        updateStatus();
        if (!TextUtils.isEmpty(start)) main.postDelayed(this::openPage, 300);
    }

    @SuppressLint("SetJavaScriptEnabled")
    private WebView createWebView() {
        WebView w = new WebView(this);
        WebSettings st = w.getSettings();
        st.setJavaScriptEnabled(true);
        st.setJavaScriptCanOpenWindowsAutomatically(true);
        st.setSupportMultipleWindows(true);
        st.setDomStorageEnabled(true);
        st.setLoadWithOverviewMode(true);
        st.setUseWideViewPort(true);
        st.setCacheMode(WebSettings.LOAD_NO_CACHE);
        try { st.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW); } catch (Throwable ignored) {}
        try { st.setMediaPlaybackRequiresUserGesture(false); } catch (Throwable ignored) {}
        try {
            CookieManager cm = CookieManager.getInstance();
            cm.setAcceptCookie(true);
            if (Build.VERSION.SDK_INT >= 21) cm.setAcceptThirdPartyCookies(w, true);
        } catch (Throwable ignored) {}
        w.addJavascriptInterface(new Bridge(), "__catBridge");
        w.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView view, String url, Bitmap favicon) {
                // 文档创建后立刻注入探针；可见浏览器里用户点播放触发的 fetch/XHR 都能被劫持
                try { view.evaluateJavascript(JsWebViewFetcher.HOOK_JS, null); } catch (Throwable ignored) {}
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                try { view.evaluateJavascript(JsWebViewFetcher.HOOK_JS, null); } catch (Throwable ignored) {}
                startPolling(view);
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                // 【猫抓核心】监听浏览器真实发出的每个请求。这里绝不自己重取主文档：
                // 验证页依赖浏览器自身的 Cookie / 重定向 / 指纹，代取会把验证流程破坏掉。
                try {
                    String u = req.getUrl().toString();
                    if (seen.add(u)) seenCount++;
                    if (JsWebViewFetcher.isMediaLike(u) && !isPageItself(u)) addHit(u);
                } catch (Throwable ignored) {}
                return super.shouldInterceptRequest(view, req);
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                return false;
            }
        });
        setupChrome(w, false);
        return w;
    }

    /** v6.8：让 window.open / target=_blank 的进站弹页真正显示出来，由用户手动点 ❌ 关掉。 */
    private void setupChrome(WebView w, boolean isPopup) {
        w.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onCreateWindow(WebView view, boolean isDialog,
                                          boolean isUserGesture, Message resultMsg) {
                showPopup(resultMsg);
                return true;
            }

            @Override
            public void onCloseWindow(WebView window) {
                // 站点脚本自己调 window.close() 时也收掉覆盖层
                if (isPopup) closePopup();
            }
        });
    }

    private void showPopup(Message resultMsg) {
        if (popupLayer != null) {
            // 已有弹层时不叠第二层，直接把 transport 交回，避免吞掉消息导致页面卡死
            try {
                WebView.WebViewTransport tr = (WebView.WebViewTransport) resultMsg.obj;
                tr.setWebView(null);
                resultMsg.sendToTarget();
            } catch (Throwable ignored) {}
            return;
        }
        LinearLayout layer = new LinearLayout(this);
        layer.setOrientation(LinearLayout.VERTICAL);
        layer.setBackgroundColor(0xFFFFFFFF);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setPadding(dp(10), dp(6), dp(10), dp(6));
        TextView label = new TextView(this);
        label.setText("进站弹层：点 ❌ 关闭后才会播放视频");
        label.setTextSize(13);
        bar.addView(label, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button close = new Button(this);
        close.setText("❌ 关闭");
        close.setAllCaps(false);
        bar.addView(close);
        layer.addView(bar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));

        WebView pw = createWebView();          // 同一套请求监听 / hook / Cookie 配置
        setupChrome(pw, true);
        layer.addView(pw, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f));
        container.addView(layer, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        popupLayer = layer;
        popupWeb = pw;
        close.setOnClickListener(v -> closePopup());

        try {
            WebView.WebViewTransport transport = (WebView.WebViewTransport) resultMsg.obj;
            transport.setWebView(pw);
            resultMsg.sendToTarget();
        } catch (Throwable ignored) {}
        statusText.setText("已显示进站弹层，点 ❌ 关掉它，视频就会开始加载");
    }

    private void closePopup() {
        if (popupLayer == null) return;
        WebView pw = popupWeb;
        container.removeView(popupLayer);
        popupLayer = null;
        popupWeb = null;
        try { if (pw != null) { pw.stopLoading(); pw.destroy(); } } catch (Throwable ignored) {}
        updateStatus();
    }

    private void openPage() {
        String u = addressInput.getText().toString().trim();
        if (!u.startsWith("http://") && !u.startsWith("https://")) {
            Toast.makeText(this, "请粘贴 http/https 开头的网页地址", Toast.LENGTH_SHORT).show();
            return;
        }
        hits.clear();
        seen.clear();
        seenCount = 0;
        renderHits();
        updateStatus();
        web.loadUrl(u);
    }

    /** 页面加载完后再持续轮询一段时间，覆盖「点播放后才拉流」的懒加载站。 */
    private void startPolling(WebView view) {
        if (polling) return;
        polling = true;
        final int[] rounds = {0};
        main.post(new Runnable() {
            @Override public void run() {
                if (isFinishing() || rounds[0]++ > 60) { polling = false; return; } // 约 2 分钟
                try {
                    view.evaluateJavascript(POLL_JS, value -> {
                        for (String u : parseJsonArray(value)) {
                            if (JsWebViewFetcher.isMediaLike(u) && !isPageItself(u)) addHit(u);
                        }
                    });
                } catch (Throwable ignored) {}
                updateStatus();
                main.postDelayed(this, 2000);
            }
        });
    }

    private boolean isPageItself(String u) {
        String cur = web.getUrl();
        if (cur == null || u == null) return false;
        String a = stripQuery(u), b = stripQuery(cur);
        return a.equalsIgnoreCase(b);
    }

    private static String stripQuery(String s) {
        int q = s.indexOf('?');
        String x = q > 0 ? s.substring(0, q) : s;
        while (x.endsWith("/")) x = x.substring(0, x.length() - 1);
        return x;
    }

    /** JS hook 回传入口：与猫抓的 content-script 回传等价。 */
    private final class Bridge {
        @JavascriptInterface
        public void push(String url) {
            main.post(() -> {
                if (JsWebViewFetcher.isMediaLike(url) && !isPageItself(url)) addHit(url);
            });
        }
    }

    private void addHit(String u) {
        String clean = UrlKit.cleanTailPublic(UrlKit.unescape(u.trim()));
        if (!UrlKit.isValidHttpUrl(clean)) return;
        if (!hits.add(clean)) return;
        renderHits();
        updateStatus();
    }

    private void renderHits() {
        hitBox.removeAllViews();
        if (hits.isEmpty()) {
            TextView none = new TextView(this);
            none.setText("（还没抓到。请先在下面浏览器里过验证、点播放）");
            none.setTextSize(12);
            none.setTextColor(0xFF999999);
            hitBox.addView(none);
            return;
        }
        int i = 0;
        for (String u : new ArrayList<>(hits)) {
            final String url = u;
            Button b = new Button(this);
            String show = u.length() > 90 ? u.substring(0, 90) + "…" : u;
            b.setText((++i) + ". " + show);
            b.setTextSize(11);
            b.setAllCaps(false);
            b.setOnClickListener(v -> {
                Intent data = new Intent();
                data.putExtra(EXTRA_RESULT_URL, url);
                // 关键：把验证页/播放页给这个浏览器会话下发的 Cookie 一并带走。
                // 否则下载引擎用 HttpURLConnection 重新请求时会因缺会话凭证 403。
                try {
                    String ck = CookieManager.getInstance().getCookie(url);
                    if (!TextUtils.isEmpty(ck)) data.putExtra(EXTRA_RESULT_COOKIE, ck);
                } catch (Throwable ignored) {}
                // v6.9：跨站 HLS 的校验来源是【进站页】，不是当前 WebView 地址
                //（后者常已是 dnxs2 视频域）。与猫抓的 origin / initiator 保持一致。
                String page = addressInput.getText().toString().trim();
                String og = CatLinkKit.originOf(page);
                if (!TextUtils.isEmpty(og)) {
                    data.putExtra(EXTRA_RESULT_ORIGIN, og);
                    data.putExtra(EXTRA_RESULT_REFERER, og + "/");
                } else if (!TextUtils.isEmpty(page)) {
                    data.putExtra(EXTRA_RESULT_REFERER, page);
                }
                data.putExtra(EXTRA_AUTO_START, autoStartBox.isChecked());
                setResult(RESULT_OK, data);
                finish();
            });
            hitBox.addView(b, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        }
    }

    private void updateStatus() {
        statusText.setText("已监听 " + seenCount + " 个网页请求，命中 " + hits.size() + " 条视频地址");
    }

    private void copyHits() {
        if (hits.isEmpty()) {
            Toast.makeText(this, "还没抓到地址", Toast.LENGTH_SHORT).show();
            return;
        }
        StringBuilder sb = new StringBuilder();
        for (String u : hits) sb.append(u).append('\n');
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("视频地址", sb.toString()));
        Toast.makeText(this, "已复制 " + hits.size() + " 条地址", Toast.LENGTH_SHORT).show();
    }

    /** 解析 evaluateJavascript 返回的 JSON 字符串数组（地址里不含逗号时足够用）。 */
    private static List<String> parseJsonArray(String value) {
        List<String> out = new ArrayList<>();
        if (value == null || "null".equals(value)) return out;
        try {
            String s = value.trim();
            if (s.startsWith("\"") && s.endsWith("\"")) {
                s = s.substring(1, s.length() - 1)
                     .replace("\\\"", "\"").replace("\\/", "/").replace("\\\\", "\\");
            }
            if (!s.startsWith("[")) return out;
            s = s.substring(1, Math.max(1, s.length() - 1));
            for (String part : s.split(",")) {
                String u = part.trim().replace("\"", "");
                if (u.startsWith("http")) out.add(u);
            }
        } catch (Throwable ignored) {}
        return out;
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    @Override
    public void onBackPressed() {
        if (popupLayer != null) { closePopup(); return; }
        super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        closePopup();
        try { if (web != null) { web.stopLoading(); web.destroy(); } } catch (Throwable ignored) {}
        super.onDestroy();
    }
}
