# 会话交接 0.2.22

安装后在「已安装」核对版本与开发者 cxyqiyue。仅支持 Codex Desktop。Windows 增强版在阈值达到后让当前助手保存真实五节交接，校验通过后自动发送一次固定项目与摘要的接续任务。目标领取当前代际后继续，旧会话结束项目工作。

从零构建、校验、安装、客户端信任、项目配置、事件验收、更新与回滚见 [完整教程](docs/INSTALLATION.md)。运行需 Python 3.10+ 标准库，无需 pip。选择 codex-local 包，正常安装并审阅本地 hooks，两个自动偏好默认关闭。

~~~powershell
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT configure --desktop-workspace TARGET_WORKSPACE --step-limit 95 --auto-open on --auto-send on
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT configure --bind-current
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT status --current
~~~

请替换实际路径。绑定命令在 Codex 任务中单独运行，仅使用宿主提供的身份。effective_steps 已包含可补计工作区步数。版本号和历史计数不证明当前 hooks 已投递，检查 observed_events 和正常任务前后变化。

交接五节依次为：当前总目标与验收标准、已完成改动清单、已运行验证与真实结果、未完成事项与下一步第一条指令、关键约束与已排雷结论，均用二级标题。HANDOFF.md 和 .session-relay/ 保留本地，禁止发布。

Windows 发送需要唯一可访问 Codex 窗口、源无草稿，精确匹配提示并核对可见设置。失败或不确定不自动重发。macOS 仅支持校验与预填草稿。源协作停止不等于后台任务全部终止，也不能保证复制隐藏设置。详见 [兼容说明](docs/COMPATIBILITY.md)。

插件不调用上游探针，不读取聊天库、登录材料或剪贴板，不自动安装或更改 trust。独立下载器只在主动执行时使用选定的固定 Release 通道。

0.2.22 的自动接续允许正式 resume 命令直接校验原提示并唯一领取，不要求 UserPromptSubmit 已投递。命令参数、宿主身份要求及无事件时的自动发送流程见包内会话交接技能；不要伪造事件或修改阈值。旧严格状态仍按原语义校验。
