# 官方能力边界

核对日期：2026-12-30。格式支持、具体账号可用性和本项目实测是不同事项。官方接口可能随版本改变。

| 能力 | 官方文档 | 本项目边界 |
| --- | --- | --- |
| portable 插件和 skills | 两端支持 portable 格式；实际入口由客户端和账号决定 | 纯技能包；无本地文件工具时仅返回交接文本 |
| hooks | 仅 Codex Desktop 手动安装；含 hooks 不符合公共目录收录条件 | 独立本地增强包，不自动设置 trusted |
| 新线程 | App Server 支持 stdio、thread/start、turn/start、turn/completed | 显式单次只读审阅，无监听端口；不切换 Desktop UI |
| 两端自动切换界面 | 没有足够公开证据保证 | 人工新建会话和粘贴/附加交接，不用私有接口补齐 |
| token/限额 | 请求 usage 不等于当前完整上下文占用 | 仅按可观察事件计数；不把阈值描述为官方硬限额 |

官方来源：

- 插件：https://developers.openai.com/plugins/build/plugins.md
- skills：https://developers.openai.com/plugins/build/skills
- hooks：https://learn.chatgpt.com/docs/hooks.md
- App Server：https://learn.chatgpt.com/docs/app-server
- Codex 插件：https://learn.chatgpt.com/docs/plugins
- 服务条款：https://openai.com/policies/terms-of-use/

上述是能力依据，不是官方背书或零风控保证。结构测试不代表公共目录审核通过，协议替身不代表 Desktop UI 实测。两端界面的自动创建和切换均未承诺已实现。
