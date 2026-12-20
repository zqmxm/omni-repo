"""定位器：把教学时框选得到的元素信息，转成执行时可在页面内定位的表达式。

执行优先级：css 选择器 > xpath > 文本 OCR > 坐标点击。
"""
from __future__ import annotations

import json
from typing import Any

from .model import Locator


def js(value: Any) -> str:
    """把 Python 值转成 JS 字面量。"""
    return json.dumps(value, ensure_ascii=False)


def build_find_js(loc: Locator) -> str:
    """生成一段 JS，返回匹配到的元素（或 null）。

    依次尝试：CSS、XPath、可见文本、placeholder、OCR文字。
    """
    attempts = []

    if loc.css:
        attempts.append(
            f"var e=document.querySelector({js(loc.css)}); if(e) return e;"
        )
    if loc.xpath:
        attempts.append(
            "var r=document.evaluate(" + js(loc.xpath) +
            ",document,null,9,null); if(r.singleNodeValue) return r.singleNodeValue;"
        )
    # 精确文本匹配（按钮/链接）
    if loc.text:
        attempts.append(
            "var all=document.querySelectorAll('a,button,input,[role=button],div,span,li,td');"
            "for(var i=0;i<all.length;i++){var el=all[i];"
            "var t=(el.innerText||el.value||'').trim();"
            "if(t===" + js(loc.text) + ") return el;}"
        )
    if loc.placeholder:
        attempts.append(
            "var p=document.querySelector('[placeholder='+" + js(loc.placeholder) + "+']');"
            "if(!p) p=document.querySelector('input[placeholder*='+" + js(loc.placeholder[:8]) + "+']');"
            "if(p) return p;"
        )
    if loc.ocr_text and loc.ocr_text != loc.text:
        attempts.append(
            "var all=document.querySelectorAll('*');"
            "for(var i=0;i<all.length;i++){var el=all[i];"
            "var t=(el.innerText||'').trim();"
            "if(t && t.indexOf(" + js(loc.ocr_text) + ")>=0) return el;}"
        )

    body = "\n".join(attempts) if attempts else "return null;"
    return f"(function(){{\n{body}\nreturn null;}})()"


def build_element_info_js(x: int, y: int) -> str:
    """生成一段 JS：返回页面坐标 (x,y) 处元素及其祖先的描述信息。

    教学时通过 CDP Runtime.evaluate 调用，把截图框选位置映射到 DOM。
    """
    return f"""
(function(){{
  var x={x}, y={y};
  var el=document.elementFromPoint(x,y);
  if(!el) return {{ok:false, reason:'该坐标没有元素'}};
  function esc(s){{ return String(s==null?'':s).replace(/\\\\/g,'\\\\\\\\').replace(/"/g,'\\\\"'); }}
  function cssEscape(s){{ return (window.CSS&&CSS.escape)?CSS.escape(String(s)):String(s).replace(/([^a-zA-Z0-9_-])/g,'\\\\$1'); }}
  function cssPath(el){{
    if(!el||el.nodeType!==1) return '';
    if(el.id) return '#'+cssEscape(el.id);
    var parts=[];
    while(el&&el.nodeType===1){{
      var part=el.nodeName.toLowerCase();
      var idx=1;
      for(var s=el.previousSibling;s;s=s.previousSibling){{ if(s.nodeType===1&&s.nodeName===el.nodeName) idx++; }}
      if(el.id){{ parts.unshift('#'+cssEscape(el.id)); break; }}
      if(idx>1) part += ':nth-of-type('+idx+')';
      parts.unshift(part);
      el=el.parentNode;
    }}
    return parts.join(' > ');
  }}
  function xpath(el){{
    var parts=[];
    while(el&&el.nodeType===1){{
      if(el.id){{ parts.unshift('//*[@id="'+esc(el.id)+'"]'); break; }}
      var tag=el.nodeName.toLowerCase();
      var idx=1;
      for(var s=el.previousSibling;s;s=s.previousSibling){{ if(s.nodeType===1&&s.nodeName===el.nodeName) idx++; }}
      var cls=(el.getAttribute('class')||'').trim().split(/\\s+/)[0];
      if(cls) tag += '[contains(@class,"'+esc(cls)+'")]';
      if(idx>1) tag += '['+idx+']';
      parts.unshift(tag);
      el=el.parentNode;
    }}
    if(!parts.length) return '';
    var out=parts.join('/');
    return out.indexOf('//')===0?out:'/'+out;
  }}
  var r=el.getBoundingClientRect();
  return {{
    ok:true,
    tag:el.nodeName.toLowerCase(),
    id:el.id||'',
    name:el.getAttribute('name')||'',
    placeholder:el.getAttribute('placeholder')||'',
    aria:el.getAttribute('aria-label')||'',
    text:(el.innerText||el.value||'').trim().slice(0,80),
    css:cssPath(el),
    xpath:xpath(el),
    rect:{{x:r.x,y:r.y,w:r.width,h:r.height}},
    clickable: !!(el.onclick||el.tagName==='A'||el.tagName==='BUTTON'||el.getAttribute('role')==='button')
  }};
}})()
"""


def info_to_locator(info: dict, ocr_text: str = "", rel_x: float = -1.0, rel_y: float = -1.0) -> Locator:
    """把 CDP 返回的元素信息 + OCR 文字，转成 Locator。"""
    text = (info.get("text") or "").strip()
    # 优先用更有区分度的文本
    display_text = text or ocr_text
    return Locator(
        css=info.get("css", ""),
        xpath=info.get("xpath", ""),
        text=display_text,
        tag=info.get("tag", ""),
        placeholder=info.get("placeholder", ""),
        ocr_text=ocr_text,
        x=rel_x,
        y=rel_y,
    )


def build_scroll_js(loc: Locator) -> str:
    """生成滚动到元素可见的 JS。"""
    find = build_find_js(loc)
    return f"""
(function(){{
  var el={find};
  if(el){{ el.scrollIntoView({{block:'center',behavior:'instant'}}); return true; }}
  return false;
}})()
"""


def build_click_js(loc: Locator) -> str:
    """生成点击元素的 JS（含滚动到可见）。"""
    find = build_find_js(loc)
    return f"""
(function(){{
  var el={find};
  if(!el) return false;
  el.scrollIntoView({{block:'center',behavior:'instant'}});
  el.click();
  return true;
}})()
"""


def build_input_js(loc: Locator, value: str) -> str:
    """生成向输入框填值的 JS（触发 input/change 事件）。"""
    find = build_find_js(loc)
    v = js(value)
    return f"""
(function(){{
  var el={find};
  if(!el) return false;
  el.scrollIntoView({{block:'center',behavior:'instant'}});
  el.focus();
  if('value' in el) el.value={v};
  else el.textContent={v};
  el.dispatchEvent(new Event('input',{{bubbles:true}}));
  el.dispatchEvent(new Event('change',{{bubbles:true}}));
  return true;
}})()
"""
