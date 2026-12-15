# WorkBuddy AI 直连插件 / WorkBuddy AI direct provider

本插件直接连接国际版上游，不需要本地面板。它实现聊天报文转换，包含实验性轮询登录，真实账号签发尚未验证。仅当服务商已授权你的应用调用对应模型接口时使用。插件中的域名和路径来自现有适配器，未核实为面向第三方开放的推理 API。

## 配置

1. 在支持插件管理页的 Gale 中打开 **插件 → 发现**，搜索 **WorkBuddy AI** 并安装（或运行 `gale plugin install workbuddy-provider`）。启用后，在侧栏打开 **WorkBuddy → 登录新账号**，按提示完成浏览器授权。无需填写中转站或模型。
2. 授权成功后 Gale 自动创建托管中转站，使用该账号的凭据获取模型目录。新账号默认不选任何模型，点击 **+** 启用所需模型。取消登录或授权失败不会创建中转站。若拉取失败，账号仍会保留，点击 **刷新模型** 重试。
3. 每个账号分别用 **−** 移除模型、**+** 加回模型。刷新和重新登录都会保留已有选择，包括空列表。中转站页为只读，**移除账号** 会删除关联中转站和登录凭据，已有路由引用时需先调整路由。
4. 本地模型使用 `global:` 前缀，向国际版上游发送请求时去掉该前缀。目录仅表示上游列出了模型，不保证当前额度或实际调用权限。系统提示词和用量统计选项仍在该页下方。

Linux 上，WorkBuddy 按配置路径和中转站 ID 将登录凭据保存到系统密钥环。需要可用的 Secret Service 和 `/usr/bin/secret-tool`。网关重启或重新加载插件时，只有登录声明匹配才会恢复。配置文件旁的 `.gale-keyring/` 只包含随机标识。删除账号或卸载插件会移除标识并请求清除密钥环条目；密钥环不可用时，旧条目可能仍需手动清理。仅停用账号会保留登录。

密钥环不可用或在其他平台上登录时，凭据仅在当前进程内有效，系统日志会提示。解锁后可重新加载插件以恢复已保存的登录。服务商提供刷新令牌时，网关在实际请求前按需尝试刷新，失败且令牌已过期时需要重新登录。

## 行为与验证

- 上游路径为 `/v2/chat/completions`。已有系统消息优先，首条开发者消息转为系统消息。缺少系统消息时才补默认提示词。
- 上游始终请求流式输出。非流式调用合并正文、思考内容、工具调用和用量，缺少结束原因时报告失败。客户端显式设置的 `stream_options.include_usage` 优先。
- 在仓库根目录运行 `python3 scripts/test_workbuddy_provider.py /path/to/gale`，使用临时配置和本机模拟上游，不会调用真实账号。

## English

This standalone adapter targets the international service. It needs no local panel. Polling sign-in is experimental and has not been verified with a real account. Only use it with provider authorization for the inference endpoint. The existing endpoint has not been verified as a public API for third-party clients.

In a Gale build with plugin management pages, install **WorkBuddy AI** from **Plugins → Discover** or run `gale plugin install workbuddy-provider`. Enable the plugin and choose **WorkBuddy → Sign in to add account**. After browser approval Gale creates a managed relay and fetches the account's model catalog. No relay details or model IDs are required. Cancelling a new login creates nothing.

New accounts start with no selected models. Use **+** to select a model and **−** to remove it. Refreshing or signing in again preserves the selection, even when empty. The Providers page is read-only for these relays. **Unlink** removes the relay and its saved login after any route references have been removed. Gale strips the local `global:` prefix upstream. A catalog entry does not guarantee quota or access.

On Linux, WorkBuddy saves each login in the system keyring by configuration path and relay ID. This requires Secret Service and `/usr/bin/secret-tool`. Restarting the gateway or reloading plugins restores only logins with matching OAuth declarations. The `.gale-keyring/` directory beside the config contains only random identifiers. Deleting a relay or uninstalling the plugin removes its identifier and requests keyring deletion. If the keyring is unavailable, an old item may require manual cleanup. Disabling a relay preserves its login.

If storage is unavailable or the platform is unsupported, sign-in lasts for the current process and Gale records a warning. Reload plugins after unlocking to recover a saved login. Gale attempts renewal on demand when a refresh token is available. Sign in again if renewal fails after expiry.

The adapter requests SSE upstream and assembles buffered replies, including reasoning, tool calls and usage. To run the loopback integration test, use `python3 scripts/test_workbuddy_provider.py /path/to/gale` from the repository root.

## 登录排查 / Sign-in troubleshooting

每次使用 Gale 新生成的地址，保持登录框打开，只让一个客户端轮询。若浏览器显示成功但 Gale 一直等待，在 Chrome 网络面板勾选“保留日志”，检查本次 `/login/started` 之后的两个请求。

1. `GET /console/validate/refresh-token` 校验网页会话。
2. `GET /console/auth/login` 由网页发出。仅在本机核对 `state` 与初始链接一致，并检查响应是否重定向或返回非零业务码。若这一步成功但仍是 `11217`，记录时间和请求 ID 供服务商排查。不要分享完整链接、Cookie、令牌或 HAR。

Use a fresh Gale link and one poller. Keep the dialog open. In Chrome Network, preserve the log and check the two browser requests above after `/login/started`. Verify the state locally and check for redirects or business errors. If binding succeeds but polling still returns `11217`, record the time and request IDs for support. Never share full URLs, cookies, tokens or HAR files.
