import sys
from unittest.mock import Mock

import pytest
from PIL import Image
from playwright._impl._errors import TargetClosedError
from playwright.sync_api import Error, expect

from controller import BrowserController


@pytest.fixture
def browser(tmp_path, monkeypatch):
    controller = BrowserController(tmp_path / "profile", {"pace": "fast"}, {"displayName": "小樱"})
    monkeypatch.setattr(controller, "_launch", lambda chromium: chromium.launch_persistent_context(
        controller.profile, headless=True, channel="msedge" if sys.platform == "win32" else None))
    try:
        yield controller
    finally:
        controller.close()


def cursor_position(page):
    return page.locator(".cursor").evaluate("""el => {
      if (!el.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})) return null;
      const r = el.getBoundingClientRect();
      return [r.x + 2, r.y + 2];
    }""")


def test_cursor_lifecycle(browser, tmp_path):
    def exercise():
        page = browser._ensure()
        page.route("https://cursor.test/**", lambda route: route.fulfill(
            content_type="text/html", body="""<style>* {margin:0} button {width:100vw;height:100vh;
            border:0;background:white}</style><button onclick="window.clicked=true"></button>"""))
        page.goto("https://cursor.test/")
        expect(page.locator(".name")).to_have_text("小樱")
        assert cursor_position(page) == [24, 24]
        expect(page.locator(".status")).to_have_text("小樱 · 正在使用浏览器")
        page.evaluate("""() => {
          window.moves = [];
          onpointermove = () => moves.push(document.querySelector('[data-sakura-browser]')
            .shadowRoot.querySelector('.cursor').getBoundingClientRect().x + 2);
        }""")
        browser.run("snapshot", {})
        browser.run("click", {"ref": "e1"})
        assert page.evaluate("window.clicked")
        x, y = page.evaluate("[innerWidth/2, innerHeight/2]")
        moves = page.evaluate("moves")
        assert moves[0] == 24 and any(24 < px < x for px in moves)
        expect(page.locator(".target")).to_be_visible()
        page.wait_for_timeout(1500)
        assert cursor_position(page) == [x, y]
        expect(page.locator(".target")).to_be_hidden()
        expect(page.locator(".status")).to_have_text("小樱 · 正在使用浏览器")
        expect(page.locator(".glow")).to_be_visible()
        expect(page.locator(".glow")).to_have_css("opacity", "1")
        assert page.locator(".cursor svg").evaluate("""el => {
            const m = new DOMMatrix(getComputedStyle(el).transform);
            return Math.round(Math.atan2(m.b, m.a) * 180 / Math.PI);
        }""") == -42
        page.evaluate("document.querySelector('[data-sakura-browser]').remove()")
        expect(page.locator(".glow")).to_be_visible()
        assert cursor_position(page) == [x, y]
        expect(page.locator(".capsule button")).to_have_css("pointer-events", "auto")

        path = tmp_path / "capture.jpg"
        browser.run("screenshot", {"path": str(path)})
        with Image.open(path) as capture:
            assert capture.getextrema() == ((255, 255),) * 3
        assert cursor_position(page) == [x, y]
        browser.configure({**browser.config, "show_overlay": False})
        assert cursor_position(page) is None
        expect(page.locator(".glow")).to_be_hidden()
        browser.configure({**browser.config, "show_overlay": True})
        assert cursor_position(page) == [x, y]

        browser.run("page", {"action": "new_tab"})
        assert cursor_position(browser.page) == [x, y]
        browser.run("click", {"x": 155, "y": 90})
        page.bring_to_front()
        page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(page.locator(".cursor")).to_have_css("transform", "matrix(1, 0, 0, 1, 153, 88)")
        browser.run("page", {"action": "switch_tab", "tab_index": 0})
        assert cursor_position(page) == [155, 90]
        page.reload()
        expect(page.locator(".name")).to_have_text("小樱")
        assert cursor_position(page) == [155, 90]
        browser.run("handover", {"action": "pause"})
        assert cursor_position(page) == [155, 90]
        expect(page.locator(".glow")).to_be_visible()
        page.get_by_role("button", name="交还给角色").click()

    browser.call(exercise)
    browser.call(lambda: expect(browser.page.locator(".cursor")).to_be_visible())
    assert browser.call(lambda: cursor_position(browser.page)) == [155, 90]


def test_disconnect_after_window_closed(browser):
    browser.call(browser.open_profile)
    browser.call(lambda: browser.context.browser.close())
    browser.close()


@pytest.mark.parametrize("error", [
    TargetClosedError("window closed"),
    Error("BrowserContext.close: Target page, context or browser has been closed"),
    Error("could not flush profile"),
])
def test_disconnect_errors(tmp_path, error):
    controller = BrowserController(tmp_path, {}, {})
    controller.context = Mock()
    controller.context.close.side_effect = error
    if error.message == "could not flush profile":
        with pytest.raises(Error) as caught:
            controller.close()
        assert caught.value is error
    else:
        controller.close()


def test_changed_element_returns_fresh_refs_without_clicking(browser):
    def exercise():
        page = browser._ensure()
        page.set_content('<button onclick="window.clicked=true">Original</button>')
        initial = browser.run("snapshot", {})
        assert '[e1] button "Original"' in initial["snapshot"]
        page.evaluate("""document.querySelector('button').outerHTML =
            '<button onclick="window.clicked=true">Replacement</button>'""")
        failed = browser.run("click", {"ref": "e1"})
        assert failed["isError"] and "e1" in failed["error"]
        assert '[e2] button "Replacement"' in failed["snapshot"]
        assert not page.evaluate("Boolean(window.clicked)")
        browser.run("click", {"ref": "e2"})
        assert page.evaluate("window.clicked")

    browser.call(exercise)


def test_overlay_on_first_paint(browser):
    def exercise():
        page = browser._ensure()
        browser.update_character({"displayName": "N.A.V.I.", "themeTokens": {
            "primary": "#4b9ac4", "accent": "#e36c96"}})
        # Read from the page's first inline script, before DOMContentLoaded.
        html = """<script>
          const root = document.querySelector('[data-sakura-browser]')?.shadowRoot;
          window.early = [root?.querySelector('.status').textContent,
                          root && getComputedStyle(root.querySelector('.glow')).boxShadow];
          window.inputs = 0;
          for (const name of ['pointermove','click','focusin']) document.addEventListener(name, () => inputs++);
        </script><main><h1>目录</h1><p>第一个段落</p><p>第二个段落</p>
        <a href="#more">详细介绍</a></main>"""
        page.route("https://reading.test/**", lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=html))
        browser.run("open", {"url": "https://reading.test/"})
        status, glow = page.evaluate("early")
        assert "N.A.V.I." in status and "75, 154, 196" in glow
        assert "227, 108, 150" not in glow
    browser.call(exercise)


@pytest.mark.parametrize("draw, expected", [(.1, ["one"]), (.9, ["three", "two", "one"])])
def test_reading_uses_snapshot_items_and_random_timing(browser, draw, expected):
    def exercise():
        page = browser._ensure()
        page.set_content("""<main><p id="one">Release notes</p><p id="two">Details</p>
            <p id="three">Changes</p></main><aside><side-list></side-list></aside>""")
        page.locator("side-list").evaluate("""e => {
            e.attachShadow({mode:'open'}).innerHTML = '<p>Side story</p>';
        }""")
        page.evaluate("""draw => {
          Math.random = () => draw;
          window.inputEvents = [];
          for (const name of ['pointermove','click','focusin'])
            addEventListener(name, () => inputEvents.push(name));
        }""", draw)
        assert 'Side story' in browser.run("snapshot", {})["snapshot"]
        cursor = page.locator(".cursor")
        result = cursor.evaluate("""e => {
          const animation = window.first = e.getAnimations()[0];
          const {delay,duration} = animation.effect.getTiming();
          const frames = animation.effect.getKeyframes();
          const ids = frames.slice(1).filter((_,i) => i % 2 === 0).map(f => {
            const m = new DOMMatrix(f.transform);
            return document.elementFromPoint(m.m41+2,m.m42+2).id;
          });
          const waits = frames.slice(2).filter((_,i) => i % 2 === 0)
            .map((f,i) => (f.offset - frames[2*i+1].offset) * duration);
          return {ids, delay, waits};
        }""")
        assert result["ids"] == expected
        assert result["delay"] == pytest.approx(350 + draw * 1250)
        for wait in result["waits"]:
            assert wait == pytest.approx(650 + draw * 1650)
        browser.run("snapshot", {})
        assert cursor.evaluate("e => e.getAnimations()[0] === window.first")
        cursor.evaluate("e => e.getAnimations()[0].finish()")
        end = cursor_position(page)
        assert page.evaluate("inputEvents") == []
        browser.run("handover", {"action": "pause"})
        assert cursor_position(page) == pytest.approx(end, abs=.01)
        assert cursor.evaluate("e => e.getAnimations().length") == 0
        browser.run("handover", {"action": "resume"})
        page.emulate_media(reduced_motion="reduce")
        browser.run("snapshot", {})
        assert cursor.evaluate("e => e.getAnimations().length") == 0
        page.evaluate("""addEventListener('pointermove', e => {window.firstMove = [e.clientX,e.clientY]},
                         {once:true})""")
        browser.run("click", {"action":"hover", "x":95, "y":60})
        assert page.evaluate("firstMove") == pytest.approx(end, abs=4)
    browser.call(exercise)


def test_scroll_snapshot_reads_visible_shadow_text(browser):
    def exercise():
        page = browser._ensure()
        page.set_content("""<style>body {margin:0} header {height:150vh} main {height:100vh}
            aside {float:right}</style><header>Previous screen</header><main>
            <aside>Other items</aside><feed-item></feed-item></main>""")
        page.locator("feed-item").evaluate("""el => {
            el.attachShadow({mode:'open'}).innerHTML = '<entry-body></entry-body>';
            el.shadowRoot.firstChild.attachShadow({mode:'open'}).innerHTML = '<p>New entry</p>';
        }""")
        first = browser.run("snapshot", {})["snapshot"]
        assert "Previous screen" in first and "New entry" not in first
        last = browser.run("scroll", {"direction": "bottom"})["snapshot"]
        assert "New entry" in last and "Previous screen" not in last
        assert "Other items" in last
    browser.call(exercise)
