(resumeToken => {
  if (window !== window.top || window.__sakuraBrowserOverlay) return;
  const host = document.createElement("div");
  host.setAttribute("data-sakura-browser", "");
  host.style.cssText = "all:initial!important;position:fixed!important;inset:0!important;z-index:2147483647!important;pointer-events:none!important";
  const root = host.attachShadow({mode: "open"});
  root.innerHTML = `
    <style>
      .stage { --primary:Highlight; --accent:var(--primary); --bubbleBackground:Canvas;
        --text:CanvasText; --border:var(--primary); position:absolute; inset:0;
        font:500 13px/1.4 "DM Sans",system-ui,sans-serif; color:var(--text); pointer-events:none }
      .glow { position:absolute; inset:0;
        box-shadow:inset 0 0 2px var(--primary),
          inset 0 5px 23px -6px color-mix(in srgb,var(--primary) 44%,transparent),
          inset 0 -5px 23px -6px color-mix(in srgb,var(--primary) 44%,transparent),
          inset 5px 0 23px -6px color-mix(in srgb,var(--primary) 44%,transparent),
          inset -5px 0 23px -6px color-mix(in srgb,var(--primary) 44%,transparent) }
      @keyframes breathe { to { opacity:.5 } }
      .cursor { position:absolute; top:0; left:0; will-change:transform }
      svg { display:block; transform-origin:2px 2px; transform:rotate(-42deg); width:20px; height:24px; filter:drop-shadow(0 1px 1px #0004) }
      .name { padding:2px 7px; border-radius:7px; background:color-mix(in srgb,var(--primary) 62%,#352433); color:white;
        font-size:11px; box-shadow:0 2px 6px #0002; white-space:nowrap }
      .name { position:absolute; left:14px; top:18px }
      .target { position:absolute; border:2px solid var(--accent); border-radius:8px;
        box-shadow:0 0 0 3px color-mix(in srgb,var(--primary) 17%,transparent); box-sizing:border-box }
      .ripple { position:absolute; width:14px; height:14px; border:2px solid var(--primary);
        border-radius:100%; animation:ripple .48s ease-out forwards }
      @keyframes ripple { from {transform:translate(-50%,-50%) scale(.4)} to {transform:translate(-50%,-50%) scale(2.6); opacity:0} }
      .capsule { position:absolute; bottom:max(18px,env(safe-area-inset-bottom)); left:50%;
        transform:translateX(-50%); display:flex; align-items:center; gap:9px; width:max-content;
        max-width:calc(100% - 32px); box-sizing:border-box; border:1px solid var(--border);
        background:color-mix(in srgb,var(--bubbleBackground) 88%,transparent); backdrop-filter:blur(16px);
        border-radius:24px; padding:5px 6px 5px 13px; box-shadow:0 4px 20px #28112224 }
      .quiet:not(.paused) .capsule { display:none }
      .dot { flex:none; width:7px; height:7px; border-radius:50%; background:var(--primary) }
      .active .dot { box-shadow:0 0 6px var(--accent); animation:breathe 1s infinite alternate }
      .status { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
      button { pointer-events:auto; flex:none; cursor:pointer; font:inherit; font-size:12px; font-weight:600;
        border:0; border-radius:18px; padding:5px 10px; color:var(--text);
        background:color-mix(in srgb,var(--accent) 26%,var(--bubbleBackground)) }
      button:hover { background:color-mix(in srgb,var(--accent) 45%,var(--bubbleBackground)) }
      .paused .dot { background:var(--border) }
      .paused .status { white-space:normal; overflow-wrap:anywhere }
      .quiet .glow,.quiet .cursor,.quiet .target,.quiet .ripple,.stage:not(.active) .target { display:none }
    </style>
    <div class="stage"><div class="glow"></div><div class="target" hidden></div>
      <div class="cursor"><svg viewBox="0 0 20 24" aria-hidden="true">
        <path d="M1.4 4.2C1.4 1.1 3.1 .5 5.2 2.6L14.6 11.7C16.7 13.7 15.9 15 13.6 15.6L10.1 16.5C9.1 16.8 8.5 17.1 7.6 17.8L5 19.7C2.9 21.3 1.4 20.5 1.4 17.9Z"
          fill="var(--primary)" stroke="var(--bubbleBackground)" stroke-width="1.2" stroke-linejoin="round"/>
      </svg><span class="name"></span></div>
      <div class="capsule"><span class="dot"></span><span class="status"></span><button type="button">我来接管</button></div>
    </div>`;
  const find = selector => root.querySelector(selector);
  const stage = find(".stage"), cursor = find(".cursor"), target = find(".target");
  const status = find(".status"), button = find("button");
  let name = "Sakura", paused = false, reason = "", activity = "", idleTimer, badges;
  let mounted = false;
  const mountObserver = new MutationObserver(mount);

  function mount() {
    if (!mounted || host.isConnected) return;
    mountObserver.disconnect();
    if (document.documentElement) {
      document.documentElement.append(host);
      mountObserver.observe(document.documentElement, {childList:true});
    }
    mountObserver.observe(document, {childList:true});
  }

  let readingAnimation, lastPosition;

  function stopReading() {
    if (!readingAnimation) return;
    cursor.style.transform = getComputedStyle(cursor).transform;
    readingAnimation.cancel();
    readingAnimation = null;
  }

  function read(points) {
    if (!points.length || readingAnimation || paused || document.hidden ||
        stage.classList.contains("quiet") || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const random = (min, max) => min + Math.random() * (max - min);
    const start = new DOMMatrix(getComputedStyle(cursor).transform);
    let x = start.m41 + 2, y = start.m42 + 2, elapsed = 0;
    const frames = [];
    function frame() {
      frames.push({transform:`translate3d(${x-2}px,${y-2}px,0)`, offset:elapsed, easing:"ease-in-out"});
    }
    frame();
    const count = Math.min(points.length, Math.floor(random(1, 4)));
    for (let i = 0; i < count; i++) {
      const [next] = points.splice(Math.floor(Math.random() * points.length), 1);
      elapsed += random(220, 440) + Math.min(500, Math.hypot(next.x-x, next.y-y) * .45);
      x = next.x;
      y = next.y;
      frame();
      if (i + 1 < count) {
        elapsed += random(650, 2300);
        frame();
      }
    }
    for (const frame of frames) frame.offset /= elapsed;
    readingAnimation = cursor.animate(frames, {delay:random(350, 1600), duration:elapsed, fill:"both"});
  }

  function render() {
    stage.classList.toggle("paused", paused);
    stage.classList.toggle("active", !!activity && !paused);
    button.textContent = paused ? "交还给角色" : "我来接管";
    button.tabIndex = 0;
    status.textContent = paused
      ? (reason ? name + " · " + reason : "已由你接管 · 完成后可交还角色")
      : name + " · " + (activity || "正在使用浏览器");
    status.title = paused ? reason : status.textContent;
  }
  function idle() {
    clearTimeout(idleTimer);
    activity = "";
    render();
  }
  function handover(value, message = "") {
    if (!value && root.activeElement === button) button.blur();
    stopReading();
    paused = value;
    reason = message;
    idle();
  }
  button.addEventListener("click", event => {
    if (paused) {
      if (event.isTrusted) window.__sakuraBrowserResume(resumeToken);
    } else {
      handover(true);
      window.__sakuraBrowserPause();
    }
  });
  function onVisibilityChange() {
    if (document.hidden) stopReading();
    else api.refresh();
  }
  const api = {
    async refresh() {
      const state = await window.__sakuraBrowserState();
      if (!state || window.__sakuraBrowserOverlay !== api) return;
      api.configure(state);
      if (state.paused || paused) handover(Boolean(state.paused), state.reason);
    },
    configure({displayName, themeTokens, show_overlay, pace, position, paused: userControl, reason: why}) {
      paused = Boolean(userControl);
      reason = why || "";
      if (paused || !show_overlay || pace === "instant") stopReading();
      if (!lastPosition || position[0] !== lastPosition[0] || position[1] !== lastPosition[1]) {
        api.move(...position);
        lastPosition = position;
      }
      name = displayName || "Sakura";
      find(".name").textContent = name;
      for (const key of ["primary","accent","bubbleBackground","text","border"]) {
        stage.style.setProperty("--" + key, themeTokens?.[key] || "");
      }
      stage.classList.toggle("quiet", !show_overlay);
      render();
      mounted = true;
      mount();
    },
    isTakenOver: () => paused,
    read,
    handover,
    activity(text) {
      stopReading();
      clearTimeout(idleTimer);
      if (activity !== text) target.hidden = true;
      activity = text;
      render();
      const m = new DOMMatrix(cursor.style.transform);
      return [m.m41 + 2, m.m42 + 2];
    },
    finish() { clearTimeout(idleTimer); idleTimer = setTimeout(idle, 1200); },
    move(x,y) { cursor.style.transform = `translate3d(${x-2}px,${y-2}px,0)`; },
    highlight({left,top,width,height}) {
      Object.assign(target.style,{left:left+"px",top:top+"px",width:width+"px",height:height+"px"});
      target.hidden = false;
    },
    click(x,y) {
      const wave = document.createElement("div");
      wave.className = "ripple";
      Object.assign(wave.style,{left:x+"px",top:y+"px"});
      stage.append(wave);
      wave.onanimationend = () => wave.remove();
      setTimeout(() => wave.remove(), 550);
    },
    setVisibleForCapture(visible) {
      host.style.setProperty("display", visible ? "block" : "none", "important");
    },
    annotate(refs) {
      badges?.remove();
      if (!refs) return;
      badges = document.createElement("div");
      badges.style.cssText = "all:initial!important;position:absolute!important;left:0!important;top:0!important;pointer-events:none!important;z-index:2147483647!important";
      const labels = badges.attachShadow({mode:"closed"});
      for (const [ref,el] of refs) {
        if (!el.isConnected) continue;
        const r = el.getBoundingClientRect();
        const badge = document.createElement("span");
        badge.textContent = "@" + ref;
        badge.style.cssText = "position:absolute;background:#52233d;color:white;border-radius:4px;padding:1px 3px;font:600 11px/14px system-ui";
        badge.style.left = Math.max(0,r.left+scrollX)+"px";
        badge.style.top = Math.max(0,r.top+scrollY)+"px";
        labels.append(badge);
      }
      document.documentElement.append(badges);
    },
    dispose() {
      clearTimeout(idleTimer);
      stopReading();
      mounted = false;
      mountObserver.disconnect();
      document.removeEventListener("visibilitychange", onVisibilityChange);
      document.removeEventListener("scroll", stopReading, true);
      host.remove();
      badges?.remove();
      delete window.__sakuraBrowserOverlay;
      delete window.__sakuraRefMap;
    },
  };
  window.__sakuraBrowserOverlay = api;
  document.addEventListener("visibilitychange", onVisibilityChange);
  document.addEventListener("scroll", stopReading, true);
})
