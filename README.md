# session-relay

本地会话交接工具：按目标项目规则整理、校验 `HANDOFF.md`，在新会话接续。提供通用技能包与 Codex 本地 hooks 增强包。版本 0.1.0；独立项目，不代表官方认证。

## 两套独立规则

- [AGENTS.md](AGENTS.md)：用户已有的插件交接需求，原文保留。
- [DEVELOPMENT.md](DEVELOPMENT.md)：本仓库开发约束：只读检查 → 问题清单 → 整改方案与自审 → 开发验证 → 脱敏后推送；不注入其他项目。

## 支持范围

| 客户端/流程 | 实现 |
| --- | --- |
| Codex Desktop | 技能；可选本地 hooks 近似计数和交接提醒；人工新会话接续 |
| ChatGPT Desktop | 在支持插件/技能的客户端使用通用包；无本地工具时输出交接文本，用户保存或附加到新会话 |
| 独立 Codex 线程 | 显式命令，通过官方 App Server 创建一个只读交接审阅线程 |
| 双端自动切换 UI | 未实现；未发现足以保证跨两端操作的公开接口 |

95–97 步、180K–200K tokens 是项目保守交接条件，不是官方配额。hooks 仅观察可见事件，无法精确测量剩余上下文。新会话不用于绕过平台配额；不读取私有聊天数据库、不模拟点击、不切换账户。遵循公开接口不代表平台承诺永不触发风控。

## 克隆后直接运行

需要 Python 3.10+，运行时只有标准库；无需密钥文件或修改源码：

```sh
git clone https://github.com/cxyqiyue/session-relay.git
cd session-relay
python scripts/relay.py --help
python -m unittest discover -s tests -v
```

可选 `python -m pip install .` 安装 `session-relay` 命令；pip 会安装标准构建依赖。直接脚本方式不需要构建依赖。Windows 可将 `python` 换成 `py -3`；hooks 所在环境须有可用的 `python` 命令。

## 交接与接续

让助手遵守目标项目的 `AGENTS.md`，用真实信息填写项目根目录的 `HANDOFF.md`：

```markdown
## 当前总目标与验收标准
## 已完成改动清单
## 已运行验证与真实结果
## 未完成事项与下一步第一条指令
## 关键约束与已排雷结论
```

在本仓库目录执行，把 `TARGET_PROJECT` 替换为已有目标目录：

```sh
python scripts/relay.py --project TARGET_PROJECT validate
python scripts/relay.py --project TARGET_PROJECT prompt
```

`prompt` 在终端输出完整交接，供用户人工粘贴，请使用私密终端。已有草稿可通过 `write --input DRAFT.md` 校验后原子写入。工具不会生成虚构工作总结，也不自动复制剪贴板或上传交接。敏感内容检查只报告类型和行号，不回显命中值。

新建 Desktop 会话，发送 `阅读 HANDOFF.md 继续执行`。ChatGPT 无本地项目访问能力时，必须附加/粘贴交接内容并按需提供关键文件，不能只发本地文件名。目标项目也应忽略 `HANDOFF.md` 和 `.session-relay/`；工具不擅自修改其他项目的 Git 配置。

## 打包与安装

```sh
python scripts/package.py --surface portable
python scripts/package.py --surface codex-local
```

ZIP 位于忽略的 `dist/`，根目录有 `plugin.json`；解压即可直接运行 `python scripts/relay.py`。通用包只含技能和工具，不含 hooks 或 Codex 专有字段；增强包额外含 hooks，仅供 Codex Desktop 本地手动安装，不适用于公共目录提交。

Codex Desktop 支持本地插件时，在其安装界面选择解压目录并按提示审阅/信任。支持本地 marketplace 的版本也可使用 `.agents/plugins/marketplace.json`，仓库本身默认只启用技能。ChatGPT 的插件入口、账号资格、目录审核和侧载支持由实际客户端决定；本项目不承诺 ZIP 可直接侧载。无入口时使用手动交接。

增强 hooks 源位于 `integrations/codex/hooks.json`，打包时才进入 `hooks/`，避免通用源码目录被自动发现为含 hooks 插件。hooks 统计完成的模型请求和工具调用；达到默认 95 次或 `PreCompact` 时提醒，`Stop` 最多请求一次补齐交接。可用环境变量 `SESSION_RELAY_STEP_LIMIT` 调整。仅对提供稳定事件 ID 的投递去重；缺少 ID 的重投可能保守多计。不读取 transcript，不在 hook 中发起模型请求或阻止宿主压缩。

状态目录只含会话标识散列、计数和交接收据，不含正文。删除状态会重置去重与重复创建保护；须先核对已产生线程。Windows 目录权限继承项目目录。

## 可选：创建独立 Codex 线程

先按官方方式安装、登录 Codex CLI。本项目不读取或复制凭据：

```sh
python scripts/relay.py doctor
python scripts/relay.py --project TARGET_PROJECT start --confirm-send --timeout 90
```

`doctor` 仅初始化握手，不发送交接或模型请求。`start --confirm-send` 才授权一次正常模型调用，可能计入正常用量：创建只读线程，发送校验后的完整交接，要求只读审阅接续计划。它不会自动继续修改项目或切换 Desktop UI。

不自动审批服务端交互、不自动重试、不无限转交。失败/超时保留 `.session-relay/receipt-*.json`；不确定状态应先核对线程，再人工决定是否恢复。只读沙箱仍由安装的官方 Codex 及本机环境实现。

## 发布前验证

```sh
python -m unittest discover -s tests -v
python scripts/package.py --surface portable
python scripts/package.py --surface codex-local
python scripts/relay.py preflight --history
git diff --cached --check
```

先明确暂存待发布源码，再运行 `preflight`：它检查整个 Git 索引，`--history` 追加全部可达提交；工作区未暂存修改不在扫描范围。拒绝真实 `HANDOFF.md`（含嵌套/大小写变体）、状态、明显凭据、个人 home 路径和未经审查的二进制/符号链接。启发式扫描不能替代人工审查；历史问题阻断发布，不自动改写历史。打包白名单与忽略规则同时排除交接文件，源码仍可正常部署。

审查过程：[整改记录](docs/REVIEW.md)；能力依据：[兼容说明](docs/COMPATIBILITY.md)；实际结果：[验证记录](docs/VALIDATION.md)。
