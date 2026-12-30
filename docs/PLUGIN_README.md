# Session Relay 插件包

这是独立项目的本地交接技能与工具，不是官方认证插件。

需要 Python 3.10+。解压后在当前目录运行：

```sh
python scripts/relay.py --help
python scripts/relay.py --project TARGET_PROJECT validate
python scripts/relay.py --project TARGET_PROJECT prompt
```

先按目标项目规则填写完整的五节 HANDOFF.md，工具只校验真实内容，不替你编造总结。`prompt` 会向私密终端输出完整交接，由用户在新会话粘贴；ChatGPT 可能需要用户附加文件及关键源码。

portable 包只有通用技能与辅助工具。codex-local 包额外含 hooks，只供支持本地插件的 Codex Desktop 手动安装并正常审阅信任，不可作为公共目录通用包提交。ChatGPT 的安装入口和账号资格依实际客户端，不能假定支持 ZIP 侧载。

hooks 只累计可见模型/工具事件并提醒，不精确测量上下文，默认 95 次观察事件；无稳定事件 ID 时重投可能多计。环境变量 SESSION_RELAY_STEP_LIMIT 可调整阈值。hooks 不读取对话或发起新模型调用。

可选的 `doctor` 仅做官方 Codex App Server 初始化；`start --confirm-send` 才显式发送交接并启动一次只读审阅，可能产生正常用量。不切换 Desktop 界面，不自动继续开发，不绕过限额。独立线程可在对应项目目录用官方 `codex resume THREAD_ID` 打开 CLI 接续。

目标项目应忽略 HANDOFF.md 和 .session-relay/；这些只在本地保存。失败收据须人工核对，不能盲目删除重试。隐私扫描是启发式的，粘贴和发送前仍须检查内容。

能力说明及官方来源见 [COMPATIBILITY.md](docs/COMPATIBILITY.md)。完整源码、测试、开发流程和验证记录在项目仓库：https://github.com/cxyqiyue/session-relay 。
