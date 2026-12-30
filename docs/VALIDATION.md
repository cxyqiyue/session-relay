# 验证记录

日期：2026-12-30。遵循 DEVELOPMENT.md：只读审查和整改自审已先记录在 REVIEW.md，之后进入开发。

## 已完成的本机验证

环境：Windows、Python 3.15.3、codex-cli 0.180.0-alpha.5.1；不记录个人机器目录或凭据。

| 命令/检查 | 真实结果 |
| --- | --- |
| `python -m unittest discover -s tests -v` | 21 项通过，包含真实本地进程和 Git 临时仓库测试；不是模型或 Desktop UI 实测 |
| `python scripts/relay.py doctor` | 对安装的 Codex App Server 真实初始化成功；未启动模型 turn，未发送交接 |
| `codex app-server generate-json-schema --out .session-relay/schema` | 成功；校对 thread/start、turn/start 出站字段、必需字段及 readOnly 沙箱，默认网络受限与实现一致 |
| 两种插件构建及解压运行 | 通过；内容白名单、无 HANDOFF/状态、通用包无 hooks，产物重复构建字节一致 |
| UTF-8 源码隐私扫描 | 当前待发布源码未检出所列启发式敏感模式；不代表能识别全部隐私 |
| 干净索引导出 | 独立临时目录中 CLI、21 项完整测试、两类插件构建均通过，未依赖工作区额外文件 |

协议替身测试覆盖：initialize 生命周期、只读与 never 审批参数、单次交接、重复调用阻断、服务端审批拒绝、乱序通知、失败 turn、无效 JSON、断连、读/写超时。

本地逻辑测试覆盖：五节和占位内容、凭据/个人路径、错误不回显密钥、原子写、超大/非 UTF-8 文件、符号链接拒绝、阈值、稳定 ID 去重、并发更新、会话隔离、PreCompact、陈旧交接和 Stop 防循环、历史已删除 HANDOFF 仍阻断发布。

## 未验证与限制

- 没有在两个 Desktop 的真实 UI 上安装、切换会话或做端到端模型接续；不宣称已完成双端全自动切换。
- 没有启动收费/计入正常用量的真实模型 turn；App Server turn 协议验证使用离线替身。
- 跨平台 CI 已配置 Windows/Linux 和 Python 3.10/3.13；本地结果不能冒充在线 CI 通过。
- ChatGPT 插件可用性、目录审核、组织策略、完整上下文 token 和平台限额不能由本项目保证。

## 发布关卡

提交前运行完整索引及可达历史扫描、Git whitespace 检查、干净索引导出运行及两类打包检查。真实 HANDOFF.md 永不暂存或进入产物。仅当这些关卡通过才普通推送；最终推送结果以远端 SHA 核对及交付消息为准，不在提交前预报推送成功。

首次发布扫描已通过，首次 whitespace 检查发现 .gitignore 和 pyproject.toml 的末尾额外空行，随后删除并纳入最终复核。CI actions 已核对官方远端 v7 标签并固定到完整提交 SHA，避免浮动标签；在线运行仍以 GitHub Actions 实际结果为准。
