package com.zqmxm.videodl;

import android.annotation.SuppressLint;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.CopyOnWriteArraySet;
import java.util.concurrent.TimeUnit;

/**
 * v6.3：浏览器内核抓址兜底（VideoDownloader.JsFetcher 的 Android 实现），对齐「猫抓 cat-catch」的核心嗅探手段。
 *
 * <p>【v6.3 关键修复·实测定位】用真实 Chromium CDP 对照实验证实：猫抓之所以抓得到而旧版抓不到，
 * 根因是「注入时机」——猫抓的 content-script 用 run_at=document_start，在任何页面脚本执行之前就装好
 * fetch/XHR/JSON.parse 钩子；旧版用 evaluateJavascript 在 onPageStarted 才注入，等脚本执行时页面的
 * 内联脚本早已把请求发完（实测：先注入抓到 2 条含 master.m3u8，延迟注入抓到 0 条）。因此本版改为
 * 在 shouldInterceptRequest 拦截【主 HTML 文档】、把 hook 脚本插到 &lt;head&gt; 最前面，使 hook 成为页面
 * 第一个执行的脚本——这才是 document_start 的等价物。</p>
 *
 * <p>静态源码里没有媒体地址时，用隐藏 WebView 真正执行页面脚本，收集地址：
 * ① 【猫抓核心】document_start 方式注入 hook 劫持 fetch / XMLHttpRequest / JSON.parse /
 *    MediaSource.addSourceBuffer，从「接口返回的响应体」里捞 m3u8/mp4 —— 这正是地址藏在 JSON、
 *    靠脚本动态拉流的站（猫抓能抓到、旧版抓不到）的根源；结果经 {@link CatBridge} 回传 Java。
 * ② shouldInterceptRequest 拦截到的网络请求 URL（video 分片 / play API）；
 * ③ 注入 JS 读取 &lt;video&gt;/&lt;source&gt; 的 src/currentSrc；
 * ④ performance.getEntriesByType('resource') 里脚本加载过的媒体资源；
 * ⑤ 模拟用户点播放，触发懒加载后才拉流的站点。
 * 拿到候选后交回 VideoDownloader 用 PageScanKit.pickBestMedia 统一挑选。</p>
 *
 * <p>WebView 必须在主线程创建/操作：本类用主 Handler post，工作线程 CountDownLatch 等待，
 * 超时 20 秒或用户取消即销毁 WebView 返回。用户手动填的 UA/Cookie 会被注入。</p>
 */
public final class JsWebViewFetcher implements VideoDownloader.JsFetcher {
    private static final long TIMEOUT_MS = 20_000;
    private static final long PAGE_SETTLE_MS = 5_000; // onPageFinished 后再等异步 JS 拉流

    /**
     * v6.3 猫抓式探针：必须在页面自己的脚本之前注入，所以走 WebView.addJavascriptInterface +
     * evaluateJavascript 在 onPageStarted 立刻执行。劫持四个入口：
     * - fetch(url) 与 fetch(Request)：记 URL，并在响应 clone().text() 里正则捞地址；
     * - XMLHttpRequest.open/send：记 URL，load 后读 responseText 捞地址；
     * - JSON.parse：递归遍历解析结果对象，凡 url/play/m3u8 等字段里的字符串都过一遍；
     * - MediaSource.addSourceBuffer：MSE 场景记录 currentSrc / 传入 URL。
     * 所有命中项调用 window.__catBridge.push(url) 回传 Java；同时留在 window.__catHits 供兜底读。
     */
    static final String HOOK_JS =
            "(function(){\n  if(window.__catHooked){return;}\n  window.__catHooked=1;\n  window.__catHits=[];\n  var REC=/(m3u8|\\.mp4|\\.flv|\\.mpd|\\.ts)(\\?|$)|play|vod|video|snssdk|douyinvod|bytecdn|bytevcloud|toutiaovod/i;\n  function clean(u){return u.replace(/\\\\\"/g,'\"').replace(/\\\\\\//g,'/').replace(/&amp;/g,'&').trim();}\n  function good(u){\n    if(typeof u!=='string')return false;\n    u=clean(u);\n    if(!/^https?:\\/\\//i.test(u))return false;\n    if(/\\.(js|css|png|jpe?g|gif|svg|webp|ico|woff2?|ttf)(\\?|$)/i.test(u))return false;\n    return REC.test(u);\n  }\n  function push(u){\n    try{\n      if(!good(u))return;\n      u=clean(u);\n      if(window.__catHits.indexOf(u)<0)window.__catHits.push(u);\n      if(window.__catBridge)window.__catBridge.push(u);\n    }catch(e){}\n  }\n  function scanText(t){\n    if(typeof t!=='string'||t.length<8)return;\n    try{\n      var re=/https?:\\/\\/[^\\s\"'<>)]+/gi,m,n=0;\n      while((m=re.exec(t))!==null&&n<2000){push(m[0]);n++;}\n    }catch(e){}\n  }\n  function scanObj(o,d){\n    if(!o||d>8)return;\n    try{\n      if(typeof o==='string'){scanText(o);return;}\n      if(Array.isArray(o)){\n        for(var i=0;i<o.length&&i<300;i++){scanObj(o[i],d+1);}\n        return;\n      }\n      if(typeof o==='object'){\n        for(var k in o){\n          try{\n            var v=o[k];\n            if(typeof v==='string'&&/(url|play|src|m3u8|video|addr|link|path|content)/i.test(k)){push(v);}\n            else{scanObj(v,d+1);}\n          }catch(e){}\n        }\n      }\n    }catch(e){}\n  }\n  try{\n    var _jp=JSON.parse;\n    JSON.parse=function(){var r=_jp.apply(this,arguments);try{scanObj(r,0);}catch(e){}return r;};\n  }catch(e){}\n  try{\n    var _f=window.fetch;\n    if(_f){window.fetch=function(){\n      var a=arguments;\n      try{var q=a[0];push((q&&q.url)||(typeof q==='string'?q:''));}catch(e){}\n      var p=_f.apply(this,a);\n      try{p.then(function(res){try{res.clone().text().then(scanText);}catch(e){}return res;}).catch(function(){});}catch(e){}\n      return p;\n    };}\n  }catch(e){}\n  try{\n    var _o=XMLHttpRequest.prototype.open,_s=XMLHttpRequest.prototype.send;\n    XMLHttpRequest.prototype.open=function(m,u){try{push(u);}catch(e){}return _o.apply(this,arguments);};\n    XMLHttpRequest.prototype.send=function(){\n      var x=this;\n      try{x.addEventListener('load',function(){try{scanText(x.responseText||'');}catch(e){}try{if(x.responseURL){push(x.responseURL);}}catch(e){}});}catch(e){}\n      return _s.apply(this,arguments);\n    };\n  }catch(e){}\n  try{\n    var MS=window.MediaSource||window.WebKitMediaSource;\n    if(MS&&MS.prototype){\n      var _a=MS.prototype.addSourceBuffer;\n      if(_a){MS.prototype.addSourceBuffer=function(){try{push(window.__catCur||'');}catch(e){}return _a.apply(this,arguments);};}\n    }\n  }catch(e){}\n})();\n";

    /** 模拟用户点播放，触发「播放后才拉流」的懒加载站。 */
    static final String AUTOPLAY_JS =
            "(function(){\n  function pushSafe(u){try{if(window.__catBridge)window.__catBridge.push(u);}catch(e){}}\n  try{\n    document.querySelectorAll('video').forEach(function(v){\n      try{\n        v.muted=true;\n        var p=v.play();\n        if(p&&p.catch)p.catch(function(){});\n        if(v.currentSrc)pushSafe(v.currentSrc);\n        if(v.src)pushSafe(v.src);\n      }catch(e){}\n    });\n  }catch(e){}\n  var sels=['.play-btn','.playbtn','.btn-play','.vjs-big-play-button','.play','#play','.player-play','[class*=play]'];\n  for(var i=0;i<sels.length;i++){\n    try{var el=document.querySelector(sels[i]);if(el&&typeof el.click==='function'){el.click();break;}}catch(e){}\n  }\n})();\n";

    private final Context appContext;
    private final RequestKit request;

    public JsWebViewFetcher(Context appContext, RequestKit request) {
        this.appContext = appContext.getApplicationContext();
        this.request = request == null ? RequestKit.defaults() : request;
    }

    @Override
    public List<String> fetch(final String pageUrl, final Http.CancelToken cancel) {
        final List<String> found = Collections.synchronizedList(new ArrayList<String>());
        final Set<String> dedup = new CopyOnWriteArraySet<String>();
        final CountDownLatch latch = new CountDownLatch(1);
        final Handler main = new Handler(Looper.getMainLooper());
        final WebView[] holder = new WebView[1];

        main.post(() -> {
            WebView wv = null;
            try {
                wv = new WebView(appContext);
                holder[0] = wv;
                @SuppressLint("SetJavaScriptEnabled")
                WebSettings st = wv.getSettings();
                st.setJavaScriptEnabled(true);
                st.setDomStorageEnabled(true);
                st.setLoadWithOverviewMode(true);
                st.setUseWideViewPort(true);
                st.setUserAgentString(request.userAgent());
                st.setCacheMode(WebSettings.LOAD_NO_CACHE);
                try { st.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW); } catch (Throwable ignored) {}
                try { wv.getSettings().setMediaPlaybackRequiresUserGesture(false); } catch (Throwable ignored) {}

                // v6.3：猫抓桥接——JS hook 命中的地址从这里回传
                wv.addJavascriptInterface(new CatBridge(found, dedup), "__catBridge");

                // 同步用户手动填的 Cookie（站点验证页必需）
                try {
                    CookieManager cm = CookieManager.getInstance();
                    cm.setAcceptCookie(true);
                    if (request.cookie() != null && !request.cookie().isEmpty()) {
                        for (String kv : request.cookie().split(";")) {
                            String k = kv.trim();
                            if (k.contains("=")) cm.setCookie(pageUrl, k);
                        }
                    }
                } catch (Throwable ignored) {}

                wv.setWebViewClient(new WebViewClient() {
                    @Override
                    public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                        // 文档创建后、页面脚本执行前注入探针，才能劫持到 fetch/XHR/JSON.parse
                        try { view.evaluateJavascript(HOOK_JS, null); } catch (Throwable ignored) {}
                    }

                    @Override
                    public void onPageFinished(WebView view, String url) {
                        // 页面骨架加载完：先模拟点播放触发懒加载，再等异步脚本拉流，然后收集 DOM/performance/hook 命中
                        try { view.evaluateJavascript(AUTOPLAY_JS, null); } catch (Throwable ignored) {}
                        main.postDelayed(() -> collectFromDom(view, found, dedup, latch), PAGE_SETTLE_MS);
                    }

                    @Override
                    public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest req) {
                        try {
                            String url = req.getUrl().toString();
                            // 【猫抓关键】拦截主 HTML 文档：自己取回源码，把 hook 脚本插到 <head> 最前面。
                            // 这样 hook 是页面第一个执行的脚本（document_start 等价物），能赶在页面自己的
                            // fetch/XHR 之前装好钩子。这是实测定位出的根因——延迟注入(onPageStarted)抓 0 条。
                            if (req.isForMainFrame() && "GET".equalsIgnoreCase(req.getMethod())) {
                                WebResourceResponse injected = fetchHtmlWithHook(url);
                                if (injected != null) return injected;
                            }
                            // 能看到 XHR/fetch 发起的播放 API 与分片请求（onLoadResource 抓不到 XHR）
                            if (isMediaLike(url)) addUnique(found, dedup, url);
                        } catch (Throwable ignored) {}
                        return super.shouldInterceptRequest(view, req);
                    }

                    @Override
                    public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                        return false; // 允许页面内跳转（短链 302 / 中转页）
                    }
                });
                wv.loadUrl(pageUrl);

                // 兜底超时：即使 onPageFinished 不触发也要收尾
                main.postDelayed(() -> finish(latch), TIMEOUT_MS);
            } catch (Throwable t) {
                finish(latch);
            }
        });

        // 工作线程分段等待，期间响应取消（不 long-await 卡死）
        long waited = 0;
        try {
            while (waited < TIMEOUT_MS + 1500) {
                if (cancel != null && cancel.cancelled) break;
                if (latch.await(200, TimeUnit.MILLISECONDS)) break;
                waited += 200;
            }
        } catch (InterruptedException ie) {
            Thread.currentThread().interrupt();
        }
        // 确保主线程清理 WebView
        main.post(() -> destroy(holder));
        return found.isEmpty() ? null : new ArrayList<>(found);
    }

    /** JS hook（CatBridge）与拦截请求共用的去重写入。 */
    private static void addUnique(List<String> found, Set<String> dedup, String u) {
        if (u == null) return;
        String clean = u.trim();
        if (clean.isEmpty()) return;
        if (dedup.add(clean)) found.add(clean);
    }

    /**
     * 把 hook 脚本插进 HTML 的 <head> 最前面（纯字符串操作，便于本地自检）。
     * 保证 hook 是页面第一个执行的脚本，从而赶在页面自己的 fetch/XHR 之前装好钩子。
     * HOOK_JS 内不含 "</script>"，直接包裹 <script> 标签安全。
     */
    public static String injectHookScript(String html, String hookJs) {
        if (html == null) return null;
        String injected = "<script>" + hookJs + "</script>";
        String lower = html.toLowerCase(Locale.US);
        int head = lower.indexOf("<head>");
        if (head >= 0) return html.substring(0, head + 6) + injected + html.substring(head + 6);
        int htmlTag = lower.indexOf("<html");
        if (htmlTag >= 0) {
            int close = html.indexOf('>', htmlTag);
            if (close >= 0) return html.substring(0, close + 1) + injected + html.substring(close + 1);
        }
        return injected + html;
    }

    /**
     * 取回主文档 HTML，注入 hook 后封装成 WebResourceResponse 返回给 WebView。
     * 带用户填的 UA/Cookie；非 HTML 或失败返回 null，由调用方回退 WebView 自己加载。
     */
    private WebResourceResponse fetchHtmlWithHook(String pageUrl) {
        HttpURLConnection conn = null;
        try {
            conn = (HttpURLConnection) new URL(pageUrl).openConnection();
            conn.setInstanceFollowRedirects(true);
            conn.setConnectTimeout(12000);
            conn.setReadTimeout(12000);
            conn.setRequestProperty("User-Agent", request.userAgent());
            if (request.cookie() != null && !request.cookie().isEmpty()) {
                conn.setRequestProperty("Cookie", request.cookie());
            }
            int code = conn.getResponseCode();
            if (code < 200 || code >= 400) return null;
            String ctype = conn.getContentType();
            if (ctype != null && !ctype.toLowerCase(Locale.US).contains("html")) return null;
            String charset = "UTF-8";
            if (ctype != null) {
                for (String part : ctype.split(";")) {
                    String p = part.trim().toLowerCase(Locale.US);
                    if (p.startsWith("charset=")) { charset = part.trim().substring(8).trim(); break; }
                }
            }
            InputStream in = conn.getInputStream();
            ByteArrayOutputStream bos = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) != -1) bos.write(buf, 0, n);
            String html = new String(bos.toByteArray(), charset);
            String withHook = injectHookScript(html, HOOK_JS);
            byte[] out = withHook.getBytes("UTF-8");
            WebResourceResponse resp = new WebResourceResponse(
                    "text/html", "UTF-8", new ByteArrayInputStream(out));
            Map<String, String> headers = new HashMap<>();
            headers.put("Access-Control-Allow-Origin", "*");
            resp.setResponseHeaders(headers);
            return resp;
        } catch (Throwable t) {
            return null;
        } finally {
            if (conn != null) conn.disconnect();
        }
    }

    /**
     * v6.3：JS 探针桥接对象。JS 侧 window.__catBridge.push(url) 命中媒体地址时回传。
     * 用 @JavascriptInterface 显式暴露，去重在 Java 侧统一做。
     */
    public static final class CatBridge {
        private final List<String> found;
        private final Set<String> dedup;
        CatBridge(List<String> found, Set<String> dedup) {
            this.found = found;
            this.dedup = dedup;
        }
        @JavascriptInterface
        public void push(String url) {
            addUnique(found, dedup, url);
        }
    }

    /** 注入 JS：读 video/source 的 src、performance 资源列表、hook 命中列表、页面里的 m3u8/mp4 字符串。 */
    private void collectFromDom(final WebView view, final List<String> found, final Set<String> dedup,
                                final CountDownLatch latch) {
        try {
            view.evaluateJavascript(
                    "(function(){var o=[];"
                    + "document.querySelectorAll('video,source').forEach(function(v){"
                    + "if(v.src)o.push(v.src);if(v.currentSrc)o.push(v.currentSrc);"
                    + "if(v.poster&&/\\.m3u8|\\.mp4/i.test(v.poster))o.push(v.poster);});"
                    + "try{performance.getEntriesByType('resource').forEach(function(r){"
                    + "if(/\\.m3u8|\\.mp4|\\.flv|play|vod|video\\/tos|snssdk|douyinvod/i.test(r.name))o.push(r.name);});}catch(e){}"
                    + "try{if(window.__catHits)o=o.concat(window.__catHits);}catch(e){}"
                    + "var h=document.documentElement.outerHTML;"
                    + "var m=h.match(/https?:\\/\\/[^\\\"'<> ]+?(\\.m3u8|\\.mp4)[^\\\"'<> ]*/ig);"
                    + "if(m)o=o.concat(m);"
                    + "return JSON.stringify(o);})()",
                    value -> {
                        try {
                            if (value != null && !"null".equals(value)) {
                                String json = value.replace("\\\"", "\"");
                                json = json.substring(1, Math.max(1, json.length() - 1));
                                for (String part : json.split(",")) {
                                    String u = part.trim().replace("\"", "");
                                    if (u.startsWith("http") && isMediaLike(u)) addUnique(found, dedup, u);
                                }
                            }
                        } catch (Throwable ignored) {}
                        finish(latch);
                    });
        } catch (Throwable t) {
            finish(latch);
        }
    }

    /** 完成收尾：只触发一次 countDown（销毁在主线程另行 post）。 */
    private void finish(CountDownLatch latch) {
        latch.countDown();
    }

    private void destroy(WebView[] holder) {
        try {
            WebView wv = holder[0];
            if (wv != null) {
                wv.stopLoading();
                wv.destroy();
                holder[0] = null;
            }
        } catch (Throwable ignored) {}
    }

    /** 媒体地址粗筛：m3u8/mp4/flv 后缀，或已知视频 CDN 线索；排除静态资源与页面自身。 */
    static boolean isMediaLike(String url) {
        if (url == null) return false;
        String u = UrlKit.unescape(url).toLowerCase(Locale.US);
        if (u.startsWith("blob:") || u.startsWith("data:")) return false;
        boolean media = u.contains(".m3u8") || u.contains(".mp4") || u.contains(".flv")
                || u.contains("douyinvod") || u.contains("video/tos/") || u.contains("aweme/v1/play")
                || u.contains("snssdk.com") || u.contains("bytevcloud") || u.contains("toutiaovod")
                // v6.6：猫抓能抓到的「无 .m3u8 后缀 HLS API」——/hls/m3u8/ 目录段、
                // _play 结尾、variant=master / cdnId 等强播放特征。旧版只认带点号后缀，
                // 这类地址即使被 shouldInterceptRequest 看到也会被丢掉。
                || u.contains("/m3u8/") || u.contains("/hls/") || u.contains("variant=master")
                || u.contains("variant=media") || u.contains("cdnid=") || u.contains("_play")
                || UrlKit.looksLikeHlsApi(url);
        if (!media) return false;
        for (String s : new String[]{".js", ".css", ".png", ".jpg", ".gif", ".svg", ".webp", ".ico", ".woff", ".ttf"}) {
            String head = u.contains("?") ? u.substring(0, u.indexOf('?')) : u;
            if (head.endsWith(s)) return false;
        }
        return true;
    }
}
