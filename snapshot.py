"""Build a fresh DOM reference map and resolve the visible hit point of a reference."""

# Test a few points so partially covered buttons and multi-line links remain usable.
_HIT_POINT = """
function hitPoint(el, r) {
  const left = Math.max(0,r.left), right = Math.min(innerWidth,r.right);
  const top = Math.max(0,r.top), bottom = Math.min(innerHeight,r.bottom);
  if (right <= left || bottom <= top) return null;
  for (const [fx,fy] of [[.5,.5],[.15,.5],[.85,.5],[.5,.2],[.5,.8]]) {
    const x = left + (right-left)*fx, y = top + (bottom-top)*fy;
    let hit = document.elementFromPoint(x,y);
    while (hit) {
      if (el === hit || el.contains(hit)) return {x,y};
      const child = hit.shadowRoot?.elementFromPoint(x,y);
      if (child === hit) break;
      hit = child;
    }
  }
  return null;
}
"""

SCAN = """({firstRef, reading}) => {
""" + _HIT_POINT + r"""
  const roles = ['button','link','textbox','searchbox','tab','menuitem','checkbox','radio','combobox'];
  const selector = ['a[href]','button','input','textarea','select','summary','[contenteditable=true]',
                    ...roles.map(role => '[role="'+role+'"]')].join(',');
  const refs = window.__sakuraRefMap = new Map();
  const lines = [];
  const readingPoints = new Map();
  const peripheral = 'aside,nav,[role=navigation],[role=complementary],button,[role=button]';
  let preview = '';
  const range = document.createRange();
  function appendText(node, parent, start, end, collectPoints) {
    range.setStart(node, start);
    range.setEnd(node, end);
    const r = range.getBoundingClientRect();
    if (!r.width || !r.height || r.right <= 0 || r.left >= innerWidth ||
        r.bottom <= 0 || r.top >= innerHeight) return;
    // A long paragraph can start several screens above the current viewport.
    if (end - start > 48 && (r.top < 0 || r.bottom > innerHeight || r.left < 0 || r.right > innerWidth)) {
      const middle = start + Math.floor((end - start) / 2);
      appendText(node, parent, start, middle, collectPoints);
      if (preview.length < 600) appendText(node, parent, middle, end, collectPoints);
      return;
    }
    if (!parent.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})) return;
    let point;
    for (const rect of range.getClientRects()) {
      point = hitPoint(parent, rect);
      if (point) break;
    }
    if (!point) return;
    if (collectPoints && !parent.closest(peripheral))
      readingPoints.set(parent, point);
    preview += node.data.slice(start, end).replace(/\s+/g,' ').slice(0, 600-preview.length);
  }
  function scan(root, collectPoints) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    for (let el = walker.nextNode(); el; el = walker.nextNode()) {
      if (el.nodeType === Node.TEXT_NODE) {
        const parent = el.parentElement || root.host;
        if (preview.length < 600 && el.data.trim() && parent &&
            !parent.matches('script,style,noscript,title,textarea,option')) {
          const before = preview.length;
          appendText(el, parent, 0, el.length, collectPoints);
          if (preview.length > before && preview.length < 600) preview += ' ';
        }
        continue;
      }
      if (el.hasAttribute('data-sakura-browser')) continue;
      if (el.shadowRoot) scan(el.shadowRoot, collectPoints && !el.closest(peripheral));
      if (!el.matches(selector) || el.matches(':disabled,[aria-disabled=true],input[type=password]')) continue;
      const r = el.getBoundingClientRect();
      if (!r.width || !r.height || r.right <= 0 || r.left >= innerWidth ||
          r.bottom <= -innerHeight/2 || r.top >= innerHeight*1.5) continue;
      if (el.checkVisibility ? !el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true}) :
          getComputedStyle(el).visibility !== 'visible') continue;
      if (r.bottom > 0 && r.top < innerHeight && !hitPoint(el,r)) continue;
      const role = el.getAttribute('role') || ({a:'link',button:'button',select:'combobox',textarea:'textbox',
        summary:'button',input:({search:'searchbox',checkbox:'checkbox',radio:'radio',button:'button',
        submit:'button',reset:'button'})[el.type] || 'textbox'})[el.localName] || 'textbox';
      const labelledBy = (el.getAttribute('aria-labelledby') || '').split(/\s+/)
        .map(id => root.getElementById(id)?.textContent).filter(Boolean).join(' ');
      const label = labelledBy || el.getAttribute('aria-label') || el.labels?.[0]?.innerText ||
        (el.localName !== 'select' && el.innerText) || el.placeholder || el.title || (role === 'button' && el.value) || el.name || '';
      const ref = 'e'+(firstRef+refs.size);
      refs.set(ref,el);
      const details = ['['+ref+']', role, JSON.stringify(label.replace(/\s+/g,' ').trim().slice(0,100))];
      if (el.matches('input,textarea') && el.value) details.push('value='+JSON.stringify(el.value.slice(0,100)));
      if (el.checked || el.getAttribute('aria-checked') === 'true') details.push('[checked]');
      if (el.localName === 'select') {
        const names = options => Array.from(options, option => option.label.slice(0,80));
        details.push('selected='+JSON.stringify(names(el.selectedOptions)),
                    'options='+JSON.stringify(names(Array.from(el.options).slice(0,5)))+(el.length > 5 ? '…' : ''));
      }
      lines.push(details.join(' '));
    }
  }
  scan(document, reading);
  if (reading) window.__sakuraBrowserOverlay.read(Array.from(readingPoints.values()));
  const max = document.documentElement.scrollHeight - innerHeight;
  return {title:document.title,url:location.href,progress:max>0?Math.round(scrollY/max*100):0,
          preview:preview.trim(),lines};
}"""

TARGET = """async ({ref,scroll,smooth}) => {
""" + _HIT_POINT + r"""
  const el = window.__sakuraRefMap?.get(ref);
  if (!el?.isConnected) return {error:'页面元素已变化：'+ref};
  let r = el.getBoundingClientRect();
  if (scroll && !hitPoint(el,r)) {
    el.scrollIntoView({block:'center',inline:'nearest',behavior:smooth?'smooth':'instant'});
    let stable = 0;
    while (stable < 3 && !window.__sakuraBrowserOverlay.isTakenOver()) {
      await new Promise(requestAnimationFrame);
      const next = el.getBoundingClientRect();
      stable = next.top === r.top && next.left === r.left ? stable+1 : 0;
      r = next;
    }
  }
  const point = hitPoint(el,r);
  if (!point && !window.__sakuraBrowserOverlay.isTakenOver())
    return {error:'元素当前不可点击：'+ref};
  return {...point,left:r.left,top:r.top,width:r.width,height:r.height};
}"""


def format_snapshot(data, tabs):
    return "\n".join([
        f"{data['title']}  {data['url']}", "标签页（从 0 开始） " + " | ".join(tabs),
        f"滚动 {data['progress']}%  {data['preview']}", *data["lines"],
    ])
