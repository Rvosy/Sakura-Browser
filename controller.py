from __future__ import annotations

import json
import math
import queue
import random
import secrets
import shutil
import sys
import threading
import time
from concurrent.futures import Future
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlencode, urlsplit

if __package__:
    from .snapshot import SCAN, TARGET, format_snapshot
else:
    from snapshot import SCAN, TARGET, format_snapshot


OVERLAY = Path(__file__).with_name("overlay.js").read_text(encoding="utf-8")

SEARCH = {"bing": ("https://www.bing.com/search", "q"),
          "baidu": ("https://www.baidu.com/s", "wd"),
          "google": ("https://www.google.com/search", "q")}


def navigation_url(url):
    url = url.strip()
    parsed = urlsplit(url)
    if url == "about:blank" or (parsed.scheme in ("http", "https") and parsed.hostname):
        return url
    raise ValueError("请输入完整的 HTTP(S) 地址或 about:blank")


def bezier_path(start, end, pace):
    """Return cursor positions and their elapsed time from the start of a move."""
    x, y = start
    dx, dy = end[0] - x, end[1] - y
    distance = math.hypot(dx, dy)
    if pace == "instant" or not distance:
        return [(*end, 0)]
    fraction = min(distance / 900, 1)
    duration = .12 + .10 * fraction if pace == "fast" else .32 + .30 * fraction
    bend = random.uniform(-.12, .12)
    a = (x + .30 * dx - bend * dy, y + .30 * dy + bend * dx)
    b = (x + .72 * dx - bend * dy / 2, y + .72 * dy + bend * dx / 2)
    steps = round(duration * 54)
    points = []
    for step in range(1, steps + 1):
        t = step / steps
        eased = t * t * (3 - 2 * t)
        u = 1 - eased
        points.append((u**3*x + 3*u*u*eased*a[0] + 3*u*eased**2*b[0] + eased**3*end[0],
                       u**3*y + 3*u*u*eased*a[1] + 3*u*eased**2*b[1] + eased**3*end[1],
                       t * duration))
    return points


class TakenOver(Exception):
    pass


class TargetUnavailable(Exception):
    pass


class BrowserController:
    def __init__(self, profile, config, presentation):
        self.profile = Path(profile)
        self.config = dict(config)
        self.presentation = presentation
        self.driver = self.context = self.page = None
        self.preload = self.preload_state = None
        self.attached = False
        self.paused = False
        self.reason = ""
        self.handover_changed = False
        self.resume_token = secrets.token_hex(16)
        self.position = (24, 24)
        self.next_ref = 1
        self.tasks = queue.Queue()
        self.lock = threading.Lock()
        self.closed = False
        self.worker = threading.Thread(target=self._work, name="sakura-browser", daemon=True)
        self.worker.start()

    def _work(self):
        while True:
            if self.handover_changed:
                self._sync_handover()
            # Dispatch Playwright events even while the user is operating the window.
            try:
                task = self.tasks.get(timeout=.08 if self.page else None)
            except queue.Empty:
                from playwright.sync_api import Error
                try:
                    self.page.wait_for_timeout(1)
                except Error:
                    if self.page and self.page.is_closed():
                        self.page = next(iter(reversed(self.context.pages)), None)
                continue
            if task is None:
                return
            fn, args, result = task
            try:
                result.set_result(fn(*args))
            except BaseException as error:
                result.set_exception(error)

    def call(self, fn, *args):
        future = Future()
        with self.lock:
            if self.closed:
                raise RuntimeError("浏览器插件已关闭")
            self.tasks.put((fn, args, future))
        return future.result()

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            done = Future()
            self.tasks.put((self.disconnect, (), done))
            self.tasks.put(None)
        self.worker.join()
        done.result()

    def _state(self):
        return {"displayName": self.presentation.get("displayName"),
                "themeTokens": self.presentation.get("themeTokens"),
                "show_overlay": self.config.get("show_overlay", True),
                "pace": self.config.get("pace", "natural"),
                "position": self.position,
                "paused": self.paused, "reason": self.reason}

    def _prepare_navigation(self):
        state = self._state()
        if state == self.preload_state:
            return
        script = (OVERLAY + "(" + json.dumps(self.resume_token) + ");" +
                  "if (window === window.top) window.__sakuraBrowserOverlay.configure(" +
                  json.dumps(state) + ");")
        replacement = self.context.add_init_script(script=script)
        if self.preload:
            self.preload.close()
        self.preload, self.preload_state = replacement, state

    def _sync(self, page, *, handover=False):
        page.evaluate(OVERLAY, self.resume_token)
        page.evaluate("s => window.__sakuraBrowserOverlay.configure(s)", self._state())
        if handover or self.paused:
            self._overlay(page, "handover", self.paused, self.reason)

    @staticmethod
    def _overlay(page, method, *args):
        return page.evaluate("([method,args]) => window.__sakuraBrowserOverlay[method](...args)",
                             [method, args])

    def update_character(self, presentation):
        self.presentation = presentation
        if self.page and not self.page.is_closed():
            self._sync(self.page)
        if self.context:
            self._prepare_navigation()

    def configure(self, values):
        if any(self.config.get(key) != values.get(key) for key in ("browser_channel", "cdp_url")):
            self.disconnect()
        self.config = dict(values)
        if self.page and not self.page.is_closed():
            self._sync(self.page)
        if self.context:
            self._prepare_navigation()
        return "applied"

    def _select(self, page):
        self.page = page

    def _sync_handover(self):
        from playwright.sync_api import Error

        self.handover_changed = False
        self._prepare_navigation()
        for tab in self.context.pages:
            # Navigating tabs read the latest state on document initialization.
            with suppress(Error):
                self._sync(tab, handover=True)

    def _pause(self, source):
        if source["frame"] == source["page"].main_frame:
            self.paused, self.reason = True, ""
            self.handover_changed = True

    def _resume(self, source, token=None):
        if source["frame"] == source["page"].main_frame and token == self.resume_token:
            self.paused, self.reason = False, ""
            self.handover_changed = True

    def _launch(self, chromium):
        channel = self.config.get("browser_channel", "auto")
        channels = ("msedge", "chrome") if sys.platform == "win32" else ("chrome", "msedge")
        candidates = (*channels, None) if channel == "auto" else (channel,)
        from playwright.sync_api import Error
        failures = []
        for candidate in candidates:
            try:
                return chromium.launch_persistent_context(user_data_dir=str(self.profile), channel=candidate,
                                                          headless=False, no_viewport=True, chromium_sandbox=True)
            except Error as error:
                failures.append(f"{candidate or 'Chromium'}: {error}")
                if candidate == candidates[-1]:
                    raise RuntimeError("\n".join(failures)) from error

    def _ensure(self, *, profile=False):
        cdp_url = "" if profile else self.config.get("cdp_url", "").strip()
        if self.context and (
            self.attached != bool(cdp_url)
            or (self.attached and not self.context.browser.is_connected())
            or (not self.attached and not self.context.pages)
        ):
            self.disconnect()
        if not self.context:
            from playwright.sync_api import sync_playwright
            self.driver = sync_playwright().start()
            try:
                self.attached = bool(cdp_url)
                if cdp_url:
                    browser = self.driver.chromium.connect_over_cdp(cdp_url)
                    self.context = browser.contexts[0]
                else:
                    self.context = self._launch(self.driver.chromium)
                self.context.expose_binding("__sakuraBrowserPause", self._pause)
                self.context.expose_binding("__sakuraBrowserResume", self._resume)
                self.context.expose_binding("__sakuraBrowserState", lambda source: (
                    self._state() if source["frame"] == source["page"].main_frame else None))
                self._prepare_navigation()
                self.context.on("page", self._select)
            except BaseException:
                self.disconnect()
                raise
        if not self.page or self.page.is_closed():
            pages = self.context.pages
            self._select(pages[-1] if pages else self.context.new_page())
        self._sync(self.page)
        return self.page

    def disconnect(self):
        try:
            if self.context:
                from playwright.sync_api import Error
                if self.attached:
                    if self.preload and self.context.browser.is_connected():
                        self.preload.close()
                    for page in self.context.pages:
                        try:
                            page.evaluate("window.__sakuraBrowserOverlay?.dispose()")
                        except Error:
                            pass  # A closing/navigating user tab needs no overlay cleanup.
                else:
                    try:
                        self.context.close()
                    except Error as error:
                        if type(error).__name__ != "TargetClosedError" and "Target page, context or browser has been closed" not in error.message:
                            raise
        finally:
            try:
                if self.driver:
                    self.driver.stop()
            finally:
                self.driver = self.context = self.page = None
                self.preload = self.preload_state = None
                self.handover_changed = False
                self.attached = False

    def open_profile(self):
        self._ensure(profile=True).bring_to_front()
        return {"message": "已打开角色专属浏览器"}

    def clear_profile(self):
        self.disconnect()
        if self.profile.exists():
            shutil.rmtree(self.profile)
        return {"message": "已清理角色浏览器数据"}

    def _check(self, page):
        if self.paused or self._overlay(page, "isTakenOver"):
            self.paused = True
            raise TakenOver

    def _move(self, page, x, y):
        started = time.monotonic()
        for px, py, at in bezier_path(self.position, (x, y), self.config.get("pace", "natural")):
            time.sleep(max(0, started + at - time.monotonic()))
            self._check(page)
            page.mouse.move(px, py)
            self._overlay(page, "move", px, py)
            self.position = (px, py)

    def _target(self, page, options):
        box = page.evaluate(TARGET, options)
        self._check(page)
        if "error" in box:
            raise TargetUnavailable(box["error"])
        return box

    def _click(self, page, args, action="click"):
        ref = args.get("ref", "").removeprefix("@")
        if ref:
            options = {"ref": ref, "scroll": True, "smooth": self.config.get("pace") != "instant"}
            box = self._target(page, options)
            self._overlay(page, "highlight", box)
            x, y = box["x"], box["y"]
        else:
            if "x" not in args or "y" not in args:
                raise ValueError("点击需要元素 ref 或一组视口坐标 x、y")
            x, y = args["x"], args["y"]
        self._move(page, x, y)
        if action == "hover":
            return
        pace = self.config.get("pace", "natural")
        if pace != "instant":
            page.wait_for_timeout(35 if pace == "fast" else random.uniform(80, 110))
        if ref:
            box = self._target(page, {**options, "scroll": False})
            x, y = box["x"], box["y"]
            if self.position != (x, y):
                self._move(page, x, y)
        self._check(page)
        count = {"click": 1, "double_click": 2}[action]
        self._overlay(page, "click", x, y)
        self._prepare_navigation()
        page.mouse.click(x, y, click_count=count)
        self.position = (x, y)

    def _type(self, page, args):
        self._click(page, args)
        self._check(page)
        text = args["text"]
        ref = args["ref"].removeprefix("@")
        handle = page.evaluate_handle("ref => window.__sakuraRefMap?.get(ref)", ref)
        try:
            match = handle.evaluate("""(el, text) => {
              if (!el || !(el === el.getRootNode().activeElement || el.contains(el.getRootNode().activeElement)))
                throw new Error('输入框已失去焦点，请重新获取快照');
              if (el.localName !== 'select') return null;
              const options = Array.from(el.options);
              if (options.some(o => o.label === text)) return 'label';
              return options.some(o => o.value === text) ? 'value' : '';
            }""", text)
            if match is not None:
                self._check(page)
                page.keyboard.press("Escape")
                self._check(page)
                if not match:
                    raise ValueError("下拉框中没有对应的选项")
                handle.as_element().select_option(**{match: text})
        finally:
            handle.dispose()
        if match is None:
            self._type_text(page, text, args.get("clear"))
        if args.get("press_enter"):
            self._check(page)
            page.keyboard.press("Enter")

    def _type_text(self, page, text, clear):
        if clear:
            page.keyboard.press("Meta+a" if sys.platform == "darwin" else "Control+a")
            self._check(page)
            page.keyboard.press("Backspace")
        pace = self.config.get("pace", "natural")
        i = 0
        while i < len(text):
            self._check(page)
            size = 1
            if text[i].isascii():
                page.keyboard.type(text[i])
            else:
                if i+1 < len(text) and not text[i+1].isascii():
                    size = random.choice((1, 2))
                page.keyboard.insert_text(text[i:i+size])
            i += size
            if pace != "instant":
                time.sleep(random.uniform(.035, .105) * (.4 if pace == "fast" else 1))

    def _scroll(self, page, direction, amount=None):
        top, height, total, width = page.evaluate("[scrollY,innerHeight,document.documentElement.scrollHeight,innerWidth]")
        amount = abs(amount) if amount is not None else height * .8
        delta = {"up": -amount, "down": amount, "top": -top, "bottom": total-height-top}[direction]
        self._move(page, width/2, height/2)
        pace = self.config.get("pace", "natural")
        steps = {"instant": 1, "fast": 5, "natural": 12}[pace]
        for _ in range(steps):
            self._check(page)
            page.mouse.wheel(0, delta / steps)
            if steps > 1:
                page.wait_for_timeout(16)
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    def _page_action(self, page, action, tab_index=None, url="about:blank", key=None):
        if action == "list_tabs":
            return
        if action == "press_key":
            if not key:
                raise ValueError("press_key 需要 key，例如 Escape")
            page.keyboard.press(key)
        elif action == "new_tab":
            url = navigation_url(url)
            page = self.context.new_page()
            page.bring_to_front()
            if url != "about:blank":
                page.goto(url, wait_until="domcontentloaded")
        elif action in ("switch_tab", "close_tab"):
            if tab_index is None and action == "switch_tab":
                raise ValueError("切换标签页需要 tab_index")
            if tab_index is not None:
                if tab_index < 0 or tab_index >= len(self.context.pages):
                    raise ValueError("标签页编号已变化，请重新列出标签页")
                page = self.context.pages[tab_index]
            if action == "close_tab":
                # Keep the session alive when closing its last tab.
                if len(self.context.pages) == 1:
                    self.context.new_page()
                page.close()
                page = self.page if not self.page.is_closed() else self.context.pages[-1]
            self._select(page)
            self._sync(page)
            page.bring_to_front()
        else:
            {"back": page.go_back, "forward": page.go_forward,
             "reload": page.reload}[action](wait_until="domcontentloaded")

    def _paused_result(self):
        return {"pausedForUser": True, "reason": self.reason or "用户已接管，请等用户允许后再继续。"}

    def run(self, tool, args):
        if self.paused and tool != "handover":
            return self._paused_result()
        page = self._ensure()
        if tool == "handover":
            action = args["action"]
            if action not in ("pause", "resume"):
                raise ValueError("请选择 pause 或 resume")
            self.paused = action == "pause"
            self.reason = args.get("reason", "") if self.paused else ""
            self._sync_handover()
            return {"pausedForUser": self.paused, "reason": self.reason}
        from playwright.sync_api import Error
        origin = page
        origin_url = page.url
        caption = ""
        try:
            self._check(page)
            self._prepare_navigation()
            if tool == "screenshot":
                return self._capture(page, **args)
            if tool != "snapshot":
                page.bring_to_front()
                verb = {"open":"正在打开网页","search":"正在搜索","click":"正在点击","type":"正在输入",
                        "scroll":"正在滚动","page":"正在操作标签页"}[tool]
                label = args.get("label") or args.get("query") or args.get("ref")
                action = args.get("action")
                if tool == "click":
                    verb = {"hover": "正在悬停", "double_click": "正在双击"}.get(action, verb)
                if tool == "page" and action == "press_key":
                    verb, label = "正在按键", args.get("key")
                caption = verb + (f"「{label}」" if label else "") + "…"
                self.position = tuple(self._overlay(page, "activity", caption))
                self._check(page)
                if tool in ("open", "search"):
                    if tool == "search":
                        base, key = SEARCH[args.get("engine", "bing")]
                        url = base + "?" + urlencode({key: args["query"]})
                    else:
                        url = navigation_url(args["url"])
                    page.goto(url, wait_until="domcontentloaded")
                elif tool == "click":
                    self._click(page, args, args.get("action", "click"))
                elif tool == "type":
                    self._type(page, args)
                elif tool == "scroll":
                    self._scroll(page, **args)
                else:
                    self._page_action(page, **args)
                if not page.is_closed():
                    page.wait_for_timeout(35)  # Dispatch the click's navigation or popup event.
            page = self.page
            page.wait_for_load_state("domcontentloaded")
            self._sync(page)
            self._check(page)
            if page != origin and tool in ("click", "type"):
                page.bring_to_front()
            if caption:
                self._overlay(page, "activity", caption)
            reading = self.config.get("pace") != "instant" and (
                tool in ("snapshot", "open", "search", "scroll") or page != origin or page.url != origin_url
                or (tool == "page" and args.get("action") in ("back", "forward", "reload", "switch_tab", "new_tab"))
            )
            return {"snapshot": self._snapshot(page, reading=reading)}
        except TargetUnavailable as error:
            return {"isError": True, "reasonCode": "BROWSER_TARGET_UNAVAILABLE",
                    "error": f"{error}。请从当前快照重新选择目标。", "snapshot": self._snapshot(self.page)}
        except TakenOver:
            return self._paused_result()
        finally:
            for tab in {origin, page}:
                if caption and not tab.is_closed():
                    with suppress(Error):
                        tab.evaluate("window.__sakuraBrowserOverlay?.finish()")

    def _snapshot(self, page, *, reading=False):
        data = page.evaluate(SCAN, {"firstRef": self.next_ref, "reading": reading})
        self.next_ref += len(data["lines"])
        tabs = [f"{i}{'*' if tab == page else ''} {tab.title()} ({tab.url})" for i, tab in enumerate(self.context.pages)]
        return format_snapshot(data, tabs)

    def _capture(self, page, path, full_page=False, annotate=False):
        if annotate and not page.evaluate("!!window.__sakuraRefMap"):
            self._snapshot(page)
        try:
            self._overlay(page, "setVisibleForCapture", False)
            if annotate:
                page.evaluate("window.__sakuraBrowserOverlay.annotate(window.__sakuraRefMap)")
            page.screenshot(path=path, type="jpeg", quality=80, full_page=full_page)
        finally:
            if not page.is_closed():
                page.evaluate("""() => {
                  window.__sakuraBrowserOverlay?.annotate(null);
                  window.__sakuraBrowserOverlay?.setVisibleForCapture(true);
                }""")
        return {"title": page.title(), "url": page.url}
