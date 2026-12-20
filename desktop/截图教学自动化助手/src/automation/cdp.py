from __future__ import annotations

import base64
import json
import subprocess
import time
from pathlib import Path

import requests
import websocket

AUTO_SCRIPT = r"""
(function(){
  if (window.__autoInjected) return true;
  window.__autoInjected = true;
  function esc(s){ return String(s == null ? '' : s).replace(/\\/g,'\\\\').replace(/"/g,'\\"'); }
  function cssEscape(s){ return (window.CSS && CSS.escape) ? CSS.escape(String(s)) : String(s).replace(/([^a-zA-Z0-9_-])/g,'\\\\$1'); }
  function xpath(el){
    var parts=[];
    while(el && el.nodeType===1){
      if(el.id){ parts.unshift('//*[@id="'+esc(el.id)+'"]'); break; }
      var tag=el.nodeName.toLowerCase();
      var idx=1;
      for(var s=el.previousSibling;s;s=s.previousSibling){ if(s.nodeType===1 && s.nodeName===el.nodeName) idx++; }
      var cls=(el.getAttribute('class')||'').trim().split(/\\s+/)[0];
      if(cls) tag += '[contains(@class,"'+esc(cls)+'")]';
      if(idx>1) tag += '['+idx+']';
      parts.unshift(tag);
      el=el.parentNode;
    }
    if(!parts.length) return '';
    var out=parts.join('/');
    return out.indexOf('//')===0 ? out : '/'+out;
  }
  function cssPath(el){
    if(!el || el.nodeType!==1) return '';
    if(el.id) return '#'+cssEscape(el.id);
    var parts=[];
    while(el && el.nodeType===1){
      var part=el.nodeName.toLowerCase();
      var idx=1;
      for(var s=el.previousSibling;s;s=s.previousSibling){ if(s.nodeType===1 && s.nodeName===el.nodeName) idx++; }
      if(el.id){ parts.unshift('#'+cssEscape(el.id)); break; }
      if(idx>1) part += ':nth-of-type('+idx+')';
      parts.unshift(part);
      el=el.parentNode;
    }
    return parts.join(' > ');
  }
  function describe(el){
    if(!el || el.nodeType!==1) return {};
    return {
      tag: el.nodeName.toLowerCase(),
      id: el.id || '',
      name: el.getAttribute('name') || '',
      placeholder: el.getAttribute('placeholder') || '',
      aria: el.getAttribute('aria-label') || '',
      text: (el.innerText || el.value || '').trim().slice(0,80),
      value: el.value == null ? '' : String(el.value),
      type: el.type || '',
      files: el.files ? Array.prototype.map.call(el.files,function(f){return f.name;}) : [],
      download: el.getAttribute('download') || '',
      href: el.getAttribute('href') || '',
      css: cssPath(el),
      xpath: xpath(el)
    };
  }
  function uniq(arr){ var seen={}, out=[]; arr.forEach(function(x){ if(x && !seen[x]){ seen[x]=1; out.push(x); } }); return out; }
  function locators(el){
    var d=describe(el), arr=[];
    if(d.id) arr.push('#'+cssEscape(d.id));
    if(d.name) arr.push('[name="'+esc(d.name)+'"]');
    if(d.placeholder) arr.push('[placeholder="'+esc(d.placeholder)+'"]');
    if(d.aria) arr.push('[aria-label="'+esc(d.aria)+'"]');
    if(d.css) arr.push(d.css);
    if(d.xpath) arr.push('xpath:'+d.xpath);
    if(d.text) arr.push('text:'+d.text);
    return uniq(arr).slice(0,6);
  }
  function findByText(txt){
    var all=document.querySelectorAll('a,button,input,textarea,select,[role=button],div,span,li');
    for(var i=0;i<all.length;i++){
      var t=(all[i].innerText || all[i].value || '').trim();
      if(t.indexOf(txt)>=0) return all[i];
    }
    return null;
  }
  window.__autoFind=function(loc){
    if(!loc) return null;
    loc=String(loc);
    if(loc.indexOf('xpath:')===0){
      try{
        var node=document.evaluate(loc.slice(6),document,null,9,null).singleNodeValue;
        return (node && node.nodeType===1) ? node : null;
      }catch(e){ return null; }
    }
    if(loc.indexOf('text:')===0) return findByText(loc.slice(5));
    try{ return document.querySelector(loc); }catch(e){ return null; }
  };
  window.__autoDescribe=describe;
  window.__autoLocators=locators;
  function record(type,el,extra){
    if(!el || el.nodeType!==1) return;
    var ev={type:type, detail:describe(el), locators:locators(el), extra:extra||{}, time:Date.now()};
    // 双通道：CDP 通过 console 实时上报；sessionStorage 保证跳转/刷新后不丢
    try{ console.log('__AUTO_EVENT__'+JSON.stringify(ev)); }catch(e){}
    try{
      var arr=JSON.parse(sessionStorage.getItem('__autoEv')||'[]');
      arr.push(ev);
      if(arr.length>1000) arr=arr.slice(-1000);
      sessionStorage.setItem('__autoEv',JSON.stringify(arr));
    }catch(e){}
  }
  document.addEventListener('click', function(e){
    var el=e.target.closest && e.target.closest('a,button,input,textarea,select,[role=button],div,span,li');
    record('click', el || e.target, {button:e.button});
  }, true);
  document.addEventListener('change', function(e){
    var el=e.target;
    var files=el && el.files ? Array.prototype.map.call(el.files,function(f){return f.name;}) : [];
    record('input', el, {value:(el && el.value != null) ? el.value : '', files:files});
  }, true);
  document.addEventListener('input', function(e){
    var el=e.target;
    if(!el || el.type==='file') return;
    clearTimeout(window.__autoInputTimer);
    window.__autoInputTimer=setTimeout(function(){
      record('input', el, {value:(el && el.value != null) ? el.value : '', files:[]});
    }, 350);
  }, true);
  document.addEventListener('keydown', function(e){
    if(e.key==='Enter') record('key', e.target, {key:'Enter'});
  }, true);
  window.__autoStartRecord=function(){
    try{ sessionStorage.setItem('__autoEv','[]'); }catch(e){}
    return true;
  };
  window.__autoStopRecord=function(){
    try{ return JSON.parse(sessionStorage.getItem('__autoEv')||'[]'); }catch(e){ return []; }
  };
  window.__autoClick=function(loc){
    var el=window.__autoFind(loc);
    if(!el) return '未找到元素: '+loc;
    el.scrollIntoView({block:'center'});
    try{ el.click(); }
    catch(e){ el.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true})); }
    return 'ok';
  };
  window.__autoInput=function(loc,value){
    var el=window.__autoFind(loc);
    if(!el) return '未找到元素: '+loc;
    el.scrollIntoView({block:'center'});
    el.focus();
    if(el.tagName==='SELECT'){
      el.value=String(value);
      el.dispatchEvent(new Event('change',{bubbles:true}));
      return 'ok';
    }
    if(el.isContentEditable){
      el.innerText=String(value);
      el.dispatchEvent(new InputEvent('input',{bubbles:true}));
      return 'ok';
    }
    if(el.type==='checkbox' || el.type==='radio'){
      el.checked=(value===true || value==='true' || value==='1' || value==='是');
      el.dispatchEvent(new Event('change',{bubbles:true}));
      return 'ok';
    }
    var proto=el.tagName==='TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    var setter=Object.getOwnPropertyDescriptor(proto,'value');
    if(setter) setter.set.call(el,String(value)); else el.value=String(value);
    el.dispatchEvent(new Event('input',{bubbles:true}));
    el.dispatchEvent(new Event('change',{bubbles:true}));
    return 'ok';
  };
  window.__autoSelect=function(loc,value){
    var el=window.__autoFind(loc);
    if(!el) return '未找到元素: '+loc;
    if(el.tagName!=='SELECT') return window.__autoInput(loc,value);
    el.scrollIntoView({block:'center'});
    el.focus();
    el.value=String(value);
    el.dispatchEvent(new Event('change',{bubbles:true}));
    return 'ok';
  };
  window.__autoFocus=function(loc){
    var el=window.__autoFind(loc);
    if(!el) return '未找到元素: '+loc;
    el.scrollIntoView({block:'center'});
    el.focus();
    return 'ok';
  };
  window.__autoScroll=function(loc){
    var el=window.__autoFind(loc);
    if(!el) return '未找到元素: '+loc;
    el.scrollIntoView({block:'center'});
    return 'ok';
  };
  return true;
})();
"""


def js(value) -> str:
    return json.dumps(value, ensure_ascii=False)


BROWSER_CANDIDATES = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)


def find_browser(explicit: str = "") -> str:
    if explicit and Path(explicit).is_file():
        return explicit
    for path in BROWSER_CANDIDATES:
        if path.is_file():
            return str(path)
    raise RuntimeError("未找到 Chrome 或 Edge，请在设置里填写浏览器完整路径")


def wait_for_debug_port(port: int, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    url = f"http://127.0.0.1:{port}/json/version"
    while time.time() < deadline:
        try:
            resp = requests.get(url, timeout=1)
            if resp.ok:
                return
        except Exception:
            pass
        time.sleep(0.3)
    raise RuntimeError(f"浏览器调试端口 {port} 未就绪")


def launch_browser(browser_path: str, url: str, port: int,
                   user_data_dir: str | Path, headless: bool = False) -> subprocess.Popen:
    exe = find_browser(browser_path)
    udd = Path(user_data_dir)
    udd.mkdir(parents=True, exist_ok=True)
    args = [
        exe,
        f"--remote-debugging-port={port}",
        f"--user-data-dir={udd}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-popup-blocking",
    ]
    if headless:
        args += ["--headless=new", "--disable-gpu"]
    if url:
        args.append(url)
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_for_debug_port(port)
    return proc


class CDPClient:
    def __init__(self, port: int = 9222, timeout: float = 10.0):
        self.port = int(port)
        self.timeout = timeout
        self.page_ws = None
        self.browser_ws = None
        self._id = 0
        self.target = None

    def connect(self, url_hint: str = "") -> "CDPClient":
        base = f"http://127.0.0.1:{self.port}"
        version = requests.get(base + "/json/version", timeout=5).json()
        browser_url = version.get("webSocketDebuggerUrl")
        if browser_url:
            self.browser_ws = websocket.create_connection(
                browser_url, timeout=self.timeout, suppress_origin=True)
        targets = requests.get(base + "/json/list", timeout=5).json()
        pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        if url_hint:
            pages.sort(key=lambda t: url_hint in t.get("url", ""), reverse=True)
        if not pages:
            raise RuntimeError("浏览器里没有可连接的页面")
        self.target = pages[0]
        self.page_ws = websocket.create_connection(
            self.target["webSocketDebuggerUrl"], timeout=self.timeout, suppress_origin=True)
        self.call("Runtime.enable")
        self.call("Page.enable")
        # 每次导航/刷新后自动重新注入，否则跳转后 __autoClick 等函数会消失
        self.call("Page.addScriptToEvaluateOnNewDocument", {"source": AUTO_SCRIPT})
        self.evaluate(AUTO_SCRIPT)
        return self

    def call(self, method: str, params: dict | None = None,
             browser: bool = False, timeout: float | None = None) -> dict:
        ws = self.browser_ws if browser and self.browser_ws else self.page_ws
        if ws is None:
            raise RuntimeError("尚未连接浏览器")
        self._id += 1
        mid = self._id
        payload = {"id": mid, "method": method, "params": params or {}}
        ws.send(json.dumps(payload, ensure_ascii=False))
        old = ws.gettimeout()
        ws.settimeout(timeout or self.timeout)
        try:
            while True:
                raw = ws.recv()
                if not raw:
                    raise RuntimeError("浏览器连接已关闭")
                msg = json.loads(raw)
                if msg.get("id") != mid:
                    continue
                if "error" in msg:
                    raise RuntimeError(msg["error"].get("message", str(msg["error"])))
                return msg.get("result", {})
        finally:
            ws.settimeout(old)

    def evaluate(self, expression: str, timeout: float | None = None):
        result = self.call("Runtime.evaluate", {
            "expression": expression,
            "returnByValue": True,
            "awaitPromise": True,
        }, timeout=timeout)
        if "exceptionDetails" in result:
            detail = result["exceptionDetails"].get("text", "JS 执行异常")
            raise RuntimeError(detail)
        return result.get("result", {}).get("value")

    def wait_ready(self, timeout: float = 15.0) -> None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                if self.evaluate("document.readyState") in ("interactive", "complete"):
                    return
            except Exception:
                pass
            time.sleep(0.2)

    def navigate(self, url: str) -> None:
        self.call("Page.navigate", {"url": url})
        self.wait_ready()
        # 双保险：即使浏览器版本不支持 addScriptToEvaluateOnNewDocument 也能继续
        self.evaluate(AUTO_SCRIPT)

    def reload(self) -> None:
        self.call("Page.reload")
        self.wait_ready()
        self.evaluate(AUTO_SCRIPT)

    def set_download_behavior(self, download_dir: str | Path) -> None:
        path = str(Path(download_dir).resolve())
        Path(path).mkdir(parents=True, exist_ok=True)
        self.call("Browser.setDownloadBehavior", {
            "behavior": "allow",
            "downloadPath": path,
            "eventsEnabled": True,
        }, browser=True)

    def _all_page_targets(self) -> list[dict]:
        """列出所有可连接的页面标签页。"""
        try:
            base = f"http://127.0.0.1:{self.port}"
            targets = requests.get(base + "/json/list", timeout=5).json()
            return [t for t in targets
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl")
                    and not str(t.get("url", "")).startswith("devtools://")]
        except Exception:
            return []

    def _eval_on_target(self, target: dict, expression: str):
        """在指定标签页临时连接执行一段 JS，读完即关。"""
        ws = None
        try:
            ws = websocket.create_connection(
                target["webSocketDebuggerUrl"], timeout=self.timeout, suppress_origin=True)
            ws.send(json.dumps({
                "id": 1, "method": "Runtime.evaluate",
                "params": {"expression": expression, "returnByValue": True,
                           "awaitPromise": True},
            }, ensure_ascii=False))
            while True:
                raw = ws.recv()
                if not raw:
                    return None
                msg = json.loads(raw)
                if msg.get("id") == 1:
                    if "exceptionDetails" in msg.get("result", {}):
                        return None
                    return msg.get("result", {}).get("result", {}).get("value")
        except Exception:
            return None
        finally:
            if ws:
                try:
                    ws.close()
                except Exception:
                    pass

    def start_recording(self) -> None:
        # 在所有标签页清空事件缓存并重新注入脚本
        for target in self._all_page_targets():
            self._eval_on_target(target, AUTO_SCRIPT + "\nwindow.__autoStartRecord();")
        self.evaluate("window.__autoStartRecord()")

    def stop_recording(self) -> list[dict]:
        merged: dict[str, dict] = {}
        # 每个标签页的 sessionStorage 都收集一遍
        for target in self._all_page_targets():
            raw = self._eval_on_target(target, "JSON.stringify(window.__autoStopRecord())")
            if not raw:
                continue
            try:
                for ev in json.loads(raw):
                    key = (ev.get("time"), ev.get("type"),
                           (ev.get("detail") or {}).get("tag", ""))
                    merged[str(key)] = ev
            except Exception:
                continue
        # 当前连接页兜底
        try:
            raw = self.evaluate("JSON.stringify(window.__autoStopRecord())")
            if raw:
                for ev in json.loads(raw):
                    key = (ev.get("time"), ev.get("type"),
                           (ev.get("detail") or {}).get("tag", ""))
                    merged[str(key)] = ev
        except Exception:
            pass
        events = sorted(merged.values(), key=lambda e: int(e.get("time") or 0))
        return events

    def find(self, locator: str) -> bool:
        return bool(self.evaluate(f"!!window.__autoFind({js(locator)})"))

    def click(self, locator: str) -> None:
        result = self.evaluate(f"window.__autoClick({js(locator)})")
        if result != "ok":
            raise RuntimeError(str(result))

    def input_text(self, locator: str, value: str) -> None:
        result = self.evaluate(f"window.__autoInput({js(locator)},{js(value)})")
        if result != "ok":
            raise RuntimeError(str(result))

    def select_option(self, locator: str, value: str) -> None:
        result = self.evaluate(f"window.__autoSelect({js(locator)},{js(value)})")
        if result != "ok":
            raise RuntimeError(str(result))

    def focus(self, locator: str) -> None:
        if not locator:
            return
        result = self.evaluate(f"window.__autoFocus({js(locator)})")
        if result != "ok":
            raise RuntimeError(str(result))

    def set_file_input_files(self, locator: str, files: list[str] | tuple[str, ...] | str) -> None:
        if isinstance(files, str):
            files = [files]
        paths = [str(Path(f).resolve()) for f in files if str(f).strip()]
        if not paths:
            raise RuntimeError("未指定要上传的文件")
        self.call("DOM.enable")
        # 定位到的元素本身、后代、祖先里找第一个 input[type=file]
        # 很多网站点的是上传区域 div，真正收文件的是隐藏 input
        finder = """(function(){
          var el = window.__autoFind(%s);
          if(!el) return null;
          function isFile(e){ return e && e.tagName === 'INPUT' && (e.type||'').toLowerCase()==='file'; }
          if(isFile(el)) return el;
          var inner = el.querySelectorAll ? el.querySelectorAll('input[type=file]') : [];
          if(inner && inner.length) return inner[0];
          var all = document.querySelectorAll('input[type=file]');
          if(el.contains){
            for(var i=0;i<all.length;i++){ if(el.contains(all[i])) return all[i]; }
          }
          var p = el.parentElement;
          var depth = 0;
          while(p && depth < 6){
            if(isFile(p)) return p;
            var near = p.querySelectorAll ? p.querySelectorAll('input[type=file]') : [];
            if(near && near.length) return near[0];
            p = p.parentElement; depth++;
          }
          return all.length ? all[0] : null;
        })()""" % js(locator)
        result = self.call("Runtime.evaluate", {"expression": finder})
        object_id = (result.get("result") or {}).get("objectId")
        if not object_id:
            raise RuntimeError("未找到上传输入框: " + locator)
        self.call("DOM.setFileInputFiles", {"files": paths, "objectId": object_id})

    def scroll(self, locator: str) -> None:
        result = self.evaluate(f"window.__autoScroll({js(locator)})")
        if result != "ok":
            raise RuntimeError(str(result))

    def press_key(self, key: str, locator: str = "") -> None:
        if locator:
            self.focus(locator)
        codes = {"Enter": 13, "Tab": 9, "Escape": 27, "Backspace": 8}
        vk = codes.get(key, 13)
        text = "\r" if key == "Enter" else ("\t" if key == "Tab" else key)
        base = {
            "key": key, "code": key, "text": text,
            "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk,
        }
        self.call("Input.dispatchKeyEvent", dict(base, type="keyDown"))
        self.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))

    def screenshot(self, target: str | Path) -> None:
        data = self.screenshot_bytes()
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_bytes(data)

    def screenshot_bytes(self) -> bytes:
        """返回当前页面截图的 PNG 字节（供 UI 显示，不落盘）。"""
        result = self.call("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": False})
        return base64.b64decode(result["data"])

    def element_at(self, x: int, y: int) -> dict:
        """教学用：返回页面坐标 (x,y) 处的 DOM 元素描述信息。

        坐标来自截图上的框选位置，需是 CSS 像素（与截图尺寸一致）。
        """
        from ..core.locator import build_element_info_js
        return self.evaluate(build_element_info_js(int(x), int(y))) or {}

    def viewport_size(self) -> tuple[int, int]:
        """返回页面视口尺寸（CSS 像素）。"""
        r = self.evaluate(
            "({w:window.innerWidth||document.documentElement.clientWidth,"
            "h:window.innerHeight||document.documentElement.clientHeight})"
        ) or {}
        return int(r.get("w", 1280)), int(r.get("h", 720))

    def close(self) -> None:
        for ws in (self.page_ws, self.browser_ws):
            try:
                if ws:
                    ws.close()
            except Exception:
                pass
        self.page_ws = None
        self.browser_ws = None
