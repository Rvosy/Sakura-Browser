from __future__ import annotations

from functools import partial

if __package__:
    from .controller import BrowserController
else:
    from controller import BrowserController


STRING = {"type": "string"}
BOOL = {"type": "boolean"}
NUMBER = {"type": "number"}
REF = {"type": "string", "description": "最近一次快照中的编号，例如 e3 或 @e3"}
LABEL = {"type": "string", "description": "给用户看的目标名称，例如「搜索框」，请勿填写密码或输入内容"}


def choice(*values):
    return {"type": "string", "enum": list(values)}


TOOLS = [
    ("open", "navigate", "在前台打开 HTTP(S) 网址并返回页面快照。", {"url": STRING}, ["url"]),
    ("search", "search", "在前台搜索关键词并返回结果快照，默认使用必应。",
     {"query": STRING, "engine": choice("bing", "baidu", "google")}, ["query"]),
    ("snapshot", "snapshot", "读取当前页面正文摘要、标签页和可交互元素编号。", {}, []),
    ("click", "interact", "默认单击，double_click 双击，hover 悬停展开菜单。传 ref 或视口坐标 x、y。可传 label 展示目标名称。",
     {"ref": REF, "x": NUMBER, "y": NUMBER, "label": LABEL, "action": choice("click", "double_click", "hover")}, []),
    ("type", "interact", "点击 ref 输入文字，默认保留原文且不回车。下拉框按 text 匹配选项名称或值，可传 label 展示控件名称。",
     {"ref": REF, "text": STRING, "clear": BOOL, "press_enter": BOOL, "label": LABEL}, ["ref", "text"]),
    ("scroll", "interact", "平滑滚动并返回快照。上下翻页默认约一屏，amount 单位为像素。",
     {"direction": choice("down", "up", "top", "bottom"), "amount": NUMBER}, ["direction"]),
    ("page", "navigate", "控制页面历史或标签页并返回快照。切换时传从 0 开始的 tab_index，关闭默认当前页。press_key 向页面发送 key，例如 Escape、Enter 或 Space。",
     {"action": choice("back", "forward", "reload", "list_tabs", "switch_tab", "new_tab", "close_tab", "press_key"),
      "tab_index": {"type": "integer"}, "url": STRING, "key": STRING}, ["action"]),
    ("screenshot", "screenshot", "截取干净的页面图。full_page 截整页，annotate 标记当前快照元素编号。",
     {"full_page": BOOL, "annotate": BOOL}, []),
    ("handover", "interact", "遇到登录、支付、验证码时用 pause 和 reason 交给用户。用户明确允许继续后用 resume。",
     {"action": choice("pause", "resume"), "reason": STRING}, ["action"]),
]


def settings_descriptor():
    def select(key, label, options):
        return {"key": key, "label": label, "type": "select", "default": options[0][0],
                "options": [{"value": value, "label": name} for value, name in options]}

    return {
        "sectionId": "sakura_browser", "title": "Sakura 浏览器", "order": 45,
        "fields": [
            select("pace", "演出节奏", [("natural", "观赏模式"), ("fast", "快速模式"), ("instant", "极速模式")]),
            {"key": "show_overlay", "label": "显示角色光标、高亮与边框", "type": "boolean", "default": True},
            select("browser_channel", "浏览器", [("auto", "自动选择系统浏览器"), ("chrome", "Google Chrome"),
                                             ("msedge", "Microsoft Edge")]),
            {"key": "cdp_url", "label": "已有浏览器 CDP 地址", "type": "string", "default": "",
             "placement": "advanced", "placeholder": "留空使用角色专属窗口"},
        ],
        "actions": [{"actionId": "open_profile", "label": "打开角色专属浏览器"},
                    {"actionId": "clear_profile", "label": "清理角色浏览器数据"}],
    }


class SakuraBrowserPlugin:
    def setup(self, context):
        character = context.get("sakura.host.character")

        def presentation():
            try:
                return character.presentation()
            except RuntimeError as error:
                if getattr(error, "code", None) != "CHARACTER_NOT_FOUND":
                    raise
                return {}

        browser = BrowserController(context.data_path("profile"), context.config.get(), presentation())
        context.effect(browser.close)
        context.on("sakura.host.character.changed", lambda event: browser.call(browser.update_character, presentation()))
        context.config.on_change(lambda values: browser.call(browser.configure, values))
        artifacts = context.get("sakura.host.artifacts")

        def execute(tool, args):
            if tool != "screenshot":
                return browser.call(browser.run, tool, args)
            allocation = artifacts.allocate({"mediaType": "image/jpeg", "suffix": ".jpg"})
            artifact_id = allocation["artifactId"]
            try:
                content = browser.call(browser.run, tool, {**args, "path": allocation["path"]})
                if not content.get("pausedForUser"):
                    return {"content": content, "artifact": artifacts.commit(artifact_id)}
            except BaseException:
                artifacts.release(artifact_id)
                raise
            artifacts.release(artifact_id)
            return content

        tools = context.get("sakura.host.tools")
        for name, capability, description, properties, required in TOOLS:
            tools.register({
                "name": "sakura_browser_" + name, "description": description,
                "group": "browser", "capability": "browser." + capability,
                "risk": "low" if name == "snapshot" else "medium",
                "parameters": {"type": "object", "properties": properties, "required": required},
            }, partial(execute, name))

        context.get("sakura.host.settings").register(
            settings_descriptor(), load=context.config.get, save=context.config.update,
            actions={"open_profile": lambda values: browser.call(browser.open_profile),
                     "clear_profile": lambda values: browser.call(browser.clear_profile)},
        )
        context.get("sakura.host.logging").info("Sakura 浏览器已就绪")
