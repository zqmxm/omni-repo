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
      try{ return document.evaluate(loc.slice(6),document,null,9,null).singleNodeValue; }catch(e){ return null; }
    }
    if(loc.indexOf('text:')===0) return findByText(loc.slice(5));
    try{ return document.querySelector(loc); }catch(e){ return null; }
  };
  window.__autoDescribe=describe;
  window.__autoLocators=locators;
  window.__autoEvents=[];
  window.__autoRecording=false;
  function record(type,el,extra){
    if(!window.__autoRecording || !el || el.nodeType!==1) return;
    window.__autoEvents.push({type:type, detail:describe(el), locators:locators(el), extra:extra||{}, time:Date.now()});
  }
  document.addEventListener('click', function(e){
    var el=e.target.closest && e.target.closest('a,button,input,textarea,select,[role=button],div,span,li');
    record('click', el || e.target, {button:e.button});
  }, true);
  document.addEventListener('change', function(e){ record('input', e.target, {value:e.target.value}); }, true);
  document.addEventListener('keydown', function(e){
    if(e.key==='Enter') record('key', e.target, {key:'Enter'});
  }, true);
  window.__autoStartRecord=function(){ window.__autoRecording=true; window.__autoEvents=[]; return true; };
  window.__autoStopRecord=function(){ window.__autoRecording=false; return window.__autoEvents.slice(); };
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
    var proto=el.tagName==='TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    var setter=Object.getOwnPropertyDescriptor(proto,'value');
    if(setter) setter.set.call(el,String(value)); else el.value=String(value);
    el.dispatchEvent(new Event('input',{bubbles:true}));
    el.dispatchEvent(new Event('change',{bubbles:true}));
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

    def navigate(self, url: str) -> None:
        self.call("Page.navigate", {"url": url})
        time.sleep(0.3)

    def set_download_behavior(self, download_dir: str | Path) -> None:
        path = str(Path(download_dir).resolve())
        Path(path).mkdir(parents=True, exist_ok=True)
        self.call("Browser.setDownloadBehavior", {
            "behavior": "allow",
            "downloadPath": path,
            "eventsEnabled": True,
        }, browser=True)

    def start_recording(self) -> None:
        self.evaluate("window.__autoStartRecord()")

    def stop_recording(self) -> list[dict]:
        raw = self.evaluate("JSON.stringify(window.__autoStopRecord())")
        if not raw:
            return []
        return json.loads(raw)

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

    def scroll(self, locator: str) -> None:
        result = self.evaluate(f"window.__autoScroll({js(locator)})")
        if result != "ok":
            raise RuntimeError(str(result))

    def press_key(self, key: str) -> None:
        codes = {"Enter": 13, "Tab": 9, "Escape": 27, "Backspace": 8}
        vk = codes.get(key, 13)
        base = {"key": key, "code": key, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
        self.call("Input.dispatchKeyEvent", dict(base, type="keyDown"))
        self.call("Input.dispatchKeyEvent", dict(base, type="keyUp"))

    def screenshot(self, target: str | Path) -> None:
        result = self.call("Page.captureScreenshot", {"format": "png"})
        data = base64.b64decode(result["data"])
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_bytes(data)

    def close(self) -> None:
        for ws in (self.page_ws, self.browser_ws):
            try:
                if ws:
                    ws.close()
            except Exception:
                pass
        self.page_ws = None
        self.browser_ws = None
