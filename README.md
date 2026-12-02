# Sakura 浏览器

让 Sakura 的当前角色在前台浏览器中搜索、阅读和操作网页。操作过程可以在浏览器里看到，也可以随时接管。

## 功能

- 打开网址，使用必应、百度或 Google 搜索，读取网页正文摘要和可操作元素。
- 点击、输入、滚动、切换标签页，截取当前页面或整页。
- 使用角色主色显示光标、页面边缘和底部状态。翻页或滚动后，快照显示当前视口中的文字。阅读时，角色光标会从快照中的可见文字随机挑几处停留，起步和停顿的时间也会变化。登录、支付或填写验证码时，可以把操作交给你。

## 使用

1. 下载 [源码 ZIP](https://github.com/Rvosy/Sakura-Browser/archive/refs/heads/main.zip)。在 Sakura 中打开“设置 → 插件 → 更多 → 从 ZIP 安装…”，导入后在“已安装”中启用插件并应用设置。
2. 在聊天中请角色搜索关键词或打开网页。也可以先在插件设置里点“打开角色专属浏览器”。
3. 在页面上点“我来接管”暂停角色操作。完成后点“交还给角色”，或在聊天中明确告诉角色可以继续。

## 配置

| 设置 | 配置键 | 默认值 | 说明 |
| --- | --- | --- | --- |
| 演出节奏 | `pace` | `natural` | 观赏模式 `natural`、快速模式 `fast`、极速模式 `instant` |
| 显示角色光标、高亮与边框 | `show_overlay` | `true` | 控制页面内操作提示的显示 |
| 浏览器 | `browser_channel` | `auto` | 自动选择，或指定 Google Chrome（`chrome`）、Microsoft Edge（`msedge`）。自动模式也可使用 Playwright 的 Chromium |
| 已有浏览器 CDP 地址 | `cdp_url` | 空 | 留空时使用角色专属窗口。填写后连接已启用 CDP 的浏览器 |

插件设置还可以清理角色专属浏览器的数据，包括该窗口保存的登录状态。

## 运行要求

- 使用支持 Plugin API v4 和 `plugin.yaml` 中所列宿主服务的 [Sakura](https://github.com/Rvosy/Sakura)。
- 首次安装需要联网获取 Python 依赖 `playwright>=1.59`。
- 使用专属窗口时，需要安装 Chrome、Edge 或 Playwright 的 Chromium。连接已有浏览器时，需要可访问的 CDP 地址。

## 许可证

使用 [MIT 许可证](LICENSE)。
