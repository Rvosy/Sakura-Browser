(resumeToken => {
  if (window !== window.top || window.__sakuraBrowserOverlay) return;
  const host = document.createElement("div");
  host.setAttribute("data-sakura-browser", "");
  host.style.cssText = "all:initial!important;position:fixed!important;inset:0!important;z-index:2147483647!important;pointer-events:none!important";
  const root = host.attachShadow({mode: "open"});
  root.innerHTML = `
    <style>
      .stage { --primary:#c65884; --accent:#ed97b3; --bubbleBackground:#fff7fb;
        --text:#3e2634; --border:#e4becf; position:absolute; inset:0;
        opacity:0; visibility:hidden; transition:opacity .25s, visibility 0s .25s;
        font:500 13px/1.4 "DM Sans",system-ui,sans-serif; color:var(--text); pointer-events:none }
      .stage.active,.stage.paused { opacity:1; visibility:visible; transition-delay:0s }
      .glow { position:absolute; inset:0; opacity:0; transition:opacity .45s;
        box-shadow:inset 0 0 2px var(--accent),
          inset 5px 0 23px -6px color-mix(in srgb,var(--accent) 44%,transparent),
          inset -5px 0 23px -6px color-mix(in srgb,var(--primary) 44%,transparent) }
      .active .glow { animation:breathe 2.2s ease-in-out infinite alternate; opacity:1 }
      @keyframes breathe { to { opacity:.5 } }
      .cursor { position:absolute; top:0; left:0; opacity:0; transition:opacity .2s; will-change:transform }
      .active .cursor { opacity:1 }
      svg { display:block; width:24px; height:30px; filter:drop-shadow(0 2px 3px #0004);
        transform-origin:2px 2px; transition:transform 100ms }
      .pressed svg { transform:scale(.82) }
      .name { padding:2px 7px; border-radius:7px; background:color-mix(in srgb,var(--primary) 62%,#352433); color:white;
        font-size:11px; box-shadow:0 2px 6px #0002; white-space:nowrap }
      .name { position:absolute; left:17px; top:21px }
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
      .dot { flex:none; width:7px; height:7px; border-radius:50%; background:var(--primary) }
      .active .dot { box-shadow:0 0 6px var(--accent); animation:breathe 1s infinite alternate }
      .status { overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
      button { pointer-events:none; flex:none; cursor:pointer; font:inherit; font-size:12px; font-weight:600;
        border:0; border-radius:18px; padding:5px 10px; color:var(--text);
        background:color-mix(in srgb,var(--accent) 26%,var(--bubbleBackground)) }
      .active button,.paused button { pointer-events:auto }
      button:hover { background:color-mix(in srgb,var(--accent) 45%,var(--bubbleBackground)) }
      .paused .dot { background:var(--border) }
      .paused .status { white-space:normal; overflow-wrap:anywhere }
      .quiet .glow,.quiet .cursor,.quiet .target,.quiet .ripple,.paused .cursor,.paused .target { display:none }
    </style>
    <div class="stage"><div class="glow"></div><div class="target" hidden></div>
      <div class="cursor"><svg viewBox="0 0 24 30" aria-hidden="true">
        <path d="M2 2L21 16.5L12 17.5L8 26Z" fill="var(--primary)" stroke="white" stroke-width="1.8" stroke-linejoin="round"/>
      </svg><span class="name"></span></div>
      <div class="capsule"><span class="dot"></span><span class="status"></span><button type="button">我来接管</button></div>
    </div>`;
  const find = selector => root.querySelector(selector);
  const stage = find(".stage"), cursor = find(".cursor"), target = find(".target");
  const status = find(".status"), button = find("button");
  let name = "Sakura", paused = false, reason = "", activity = "", idleTimer, badges;

  function render() {
    stage.classList.toggle("paused", paused);
    stage.classList.toggle("active", !!activity && !paused);
    button.textContent = paused ? "交还给角色" : "我来接管";
    button.tabIndex = paused || activity ? 0 : -1;
    status.textContent = paused
      ? (reason ? name + " · " + reason : "已由你接管 · 完成后可交还角色")
      : name + " · " + (activity || "待命");
    status.title = paused ? reason : status.textContent;
  }
  function idle() {
    clearTimeout(idleTimer);
    activity = "";
    render();
  }
  function handover(value, message = "") {
    if (!value && root.activeElement === button) button.blur();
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
  const api = {
    configure({displayName, themeTokens, show_overlay}) {
      if (!host.isConnected && document.documentElement) document.documentElement.append(host);
      name = displayName || "Sakura";
      find(".name").textContent = name;
      for (const key of ["primary","accent","bubbleBackground","text","border"]) {
        stage.style.setProperty("--" + key, themeTokens?.[key] || "");
      }
      stage.classList.toggle("quiet", !show_overlay);
      render();
    },
    isTakenOver: () => paused,
    handover,
    activity(text) {
      clearTimeout(idleTimer);
      if (activity !== text) target.hidden = true;
      activity = text;
      render();
    },
    finish() { clearTimeout(idleTimer); idleTimer = setTimeout(idle, 1200); },
    move(x,y) { cursor.style.transform = `translate3d(${x-2}px,${y-2}px,0)`; },
    highlight({left,top,width,height}) {
      Object.assign(target.style,{left:left+"px",top:top+"px",width:width+"px",height:height+"px"});
      target.hidden = false;
    },
    click(x,y) {
      cursor.classList.add("pressed");
      setTimeout(() => cursor.classList.remove("pressed"), 135);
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
      host.remove();
      badges?.remove();
      delete window.__sakuraBrowserOverlay;
      delete window.__sakuraRefMap;
    },
  };
  window.__sakuraBrowserOverlay = api;
})
