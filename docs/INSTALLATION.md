# Codex Desktop 从零安装与使用

本教程适用于会话交接 0.2.20 候选。当前版本尚未正式发布时使用源码构建路线；Release 创建并核验后才可使用单文件下载路线。运行只需 Python 3.10+ 标准库。Windows 支持 UI 自动发送；macOS 使用校验和预填草稿。只支持 Codex Desktop。

## 1. 准备机器与目录

从 OpenAI 官方来源安装 Codex Desktop，正常登录并确认能在本地项目完成任务。从 Python 官方来源安装 Python 3.10 或更高版本；Windows 安装时启用命令行 PATH。关闭并重新打开终端，执行：

~~~powershell
python --version
python -c "import sys; assert sys.version_info >= (3,10); print('Python ready')"
~~~

若 python 打开商店或不存在，检查 Python 安装与 Windows 应用执行别名。macOS 通常将命令替换为 python3。不需要 pip install，也不要执行 Codex CLI 探测命令。

下面统一用 C:/work 作为工作区，C:/work/my-project 作为目标项目。自行建立实际目录并在 Codex 中打开工作区。工作区必须包含目标项目，路径使用 /，含空格时加引号。目录不得含链接、junction 或上级跳转。已有工作区无需重建。

## 2A. 尚未发布时，从源码构建

在仓库网页下载可信提交的源码 ZIP 并解压到独立目录，或使用已经审阅的本地源码。进入该源码目录执行：

~~~powershell
python scripts/package.py --surface codex-local --output dist/review
Get-FileHash -Algorithm SHA256 -LiteralPath dist/review/session-relay-0.2.20-codex-local.zip
Get-Content -LiteralPath dist/review/SHA256SUMS
Expand-Archive -LiteralPath dist/review/session-relay-0.2.20-codex-local.zip -DestinationPath dist/review/unpacked
python dist/review/unpacked/scripts/relay.py verify --bundle dist/review/unpacked
python dist/review/unpacked/scripts/install.py --bundle dist/review/unpacked --workspace C:/work --open
~~~

解压目录必须是新目录。核对 SHA256SUMS 中对应文件一行与 Get-FileHash 的值一致，大小写无关。自己构建的散列只能确认文件没有再变，发布者身份仍须由可信源码确认。包内严格清单检查缺失、额外文件及散列。不要把源码根目录直接注册成市场，因为它含开发材料。

## 2B. 正式 Release 后，单文件安装

在 cxyqiyue/session-relay 仓库的 Releases 中选择准确标签 v0.2.20，先确认该 Release 和资产真实存在。从同一可信 Release 取得 install_online.py 和 SHA256SUMS，先核对脚本 SHA256 后执行。缺少标签时回到 2A，不使用猜测的下载地址。

~~~powershell
Get-FileHash -Algorithm SHA256 -LiteralPath ./install_online.py
python install_online.py --source github --version 0.2.20 --workspace C:/work
~~~

需要明确选用 gh-proxy.com 时，将 --source github 换为 --source gh-proxy。省略 --source 会交互选择。失败不会自动切换通道；第三方代理能接触下载内容。脚本仅下载固定 Release 及校验清单，检查重定向、大小、版本、ZIP 安全和完整清单后再调用本地注册器；--no-open 只准备文件。校验值不能替代可信下载来源。

## 2C. 已有受信任 ZIP，或纯手动操作

先使用 Get-FileHash 与可信 SHA256SUMS 核对 codex-local ZIP，再用资源管理器解压到全新目录。可在 Codex 打开工作区，将解压包所在位置提供给助手，请它执行包内 scripts/install.py --bundle 解压目录 --workspace 工作区 --open。助手仅准备本地来源，后续安装和信任由本人完成。

熟悉本地市场格式的用户也可手动注册：先将已验证的完整包复制到工作区 .session-relay/plugins/ 下的全新版本目录，备份 .agents/plugins/marketplace.json，并将包内单插件条目的 source.path 改为相对工作区的该版本目录。已有清单须合并其他插件和策略，不直接用包内清单覆盖。推荐使用注册器完成合并、锁和备份。

## 3. 在 Codex 中安装并信任

注册器返回 local-marketplace-ready-client-install-and-trust-required 仅表示来源就绪。--open 会打开该工作区精确市场的官方插件详情。若没有打开，在 Codex 的「插件」中进入本地市场 session-relay-local，选择「会话交接」。

核对开发者 cxyqiyue、版本 0.2.20 和来源，再使用客户端的安装或更新操作。增强包含八类本地事件命令，审阅命令及调用脚本，按客户端正常流程信任。命令和脚本升级后可能需要重新审阅。工具不代替用户安装、启用、改 trust、执行策略或客户端配置。

回到「已安装」核对版本。若详情仍旧，不要反复卸载：先核对精确市场和实际缓存，已知旧测试工作区可能提供同标识。源码内 scripts/review_desktop.py 可只读比较指定市场与缓存；不会自动搜索项目或读取私有客户端数据库。只有新版正常来源可用且工作已保存时，才考虑通过客户端正常卸载重装。

## 4. 配置唯一项目与自动偏好

以下使用注册器创建的版本目录；若实际市场名或路径不同，以返回和清单为准。在 Codex 的当前任务内运行：

~~~powershell
python C:/work/.session-relay/plugins/session-relay-0.2.20-codex-local/scripts/relay.py --project C:/work/my-project configure --desktop-workspace C:/work --step-limit 95 --auto-open on --auto-send on
python C:/work/.session-relay/plugins/session-relay-0.2.20-codex-local/scripts/relay.py --project C:/work/my-project configure --bind-current
python C:/work/.session-relay/plugins/session-relay-0.2.20-codex-local/scripts/relay.py --project C:/work/my-project status --current
~~~

绑定命令必须单独执行，依赖宿主的 CODEX_THREAD_ID；普通外部终端缺少该值会拒绝。不要自己构造身份。安装位置不自动选择交接项目。已有绑定不能换到其他项目，已封存或待领取时不得删除状态绕过。将 HANDOFF.md 和 .session-relay/ 加入目标项目忽略规则，交接正文不要写密钥或聊天记录。

自动默认关闭。Windows 需同时启用 auto-open 和 auto-send。只启用 auto-open 会沿用严格交接登记并等待宿主证明，不会完成协作发送。macOS 不启用 auto-send，可用 desktop --open 打开预填草稿并自行核对后发送。

## 5. 确认真实事件与交接

在同一 Codex 任务中正常完成一次本地工具操作，然后再次执行 status --current。检查 version=0.2.20、workspace_routes_to_project=true、observed_events 中实际收到的事件，以及 effective_steps 的增长。counter.steps 是项目计数，workspace_contribution 是同一身份可核实的父工作区补计，effective_steps 已合计两者，不再相加。没有事件记录时不能宣称 hooks 已加载；检查本地执行模式、版本、工作区和信任提示。不要向真实 hook 注入假事件验收。

达到阈值后，助手收尾最小改动并写真实五节 HANDOFF.md，校验后按技能执行 desktop --open --automatic，无需等待 Stop。正常 Stop 也可核验更新文件后调用相同入口。只有通过校验且偏好开启才封存源并尝试一次发送，已有预留不会重发。Windows 须保持唯一 Codex 窗口、界面可访问且源无未发送草稿。它核对完整接续提示和可见设置，再调用 Send。发送后旧会话结束项目任务，新会话按技能自动执行 resume 命令领取当前代际，正常 UserPromptSubmit 可提前完成相同事务，再校验摘要、完整阅读交接与关键文件。

没有真实事件时，助手依技能和项目规则统计当前可见的助手及工具步骤，仍执行上述保存、校验和一次发送流程；它不能自动获得未报告的输入用量，也不能声称 hooks 已验收。事件计数与可见步骤不相加。

使用 status 检查 transfer.mode=cooperative 和 phase；正常为 dispatching、awaiting-claim、claimed。sent-observed 仅表示观察到发送后输入框清空，claimed 才表示唯一目标已领取。source_ended 和 drain_verified 保持 false，因为协作模式不声称强制终止或后台任务清退。

若 automatic-blocked-or-uncertain、dispatch-uncertain，或 dispatching 长期未完成，保留草稿和状态，不重发、不清理封存。先核对窗口、实际目标和本地诊断；发送已调用但未确认时，UI 收据的 send_observation 仅记录固定失败类别，不包含控件或草稿正文。普通接续短句不能领取待交接项目；只有当前代际的完整固定提示能领取。源停止和目标正常工作仍需实机观察，离线测试不能替代。

观察失败时，COMPOSER_ID_CHANGED_OR_UNREADABLE 表示可见输入框身份与发送前不同或不可读，COMPOSER_LABEL_CHANGED 表示原身份的标签变化，COMPOSER_HIDDEN_OR_UNAVAILABLE 表示原身份已隐藏或尺寸不可用，COMPOSER_UNAVAILABLE_OR_AMBIGUOUS 表示仍无法唯一定位。PINNED_MESSAGE_NOT_CONFIRMED 表示输入框重建后，尚未取得关联消息区中新出现的完整固定提示；DESKTOP_WINDOW_CHANGED_OR_UNREADABLE 表示窗口身份变化或不可读。它们都不触发再次发送；目标实际领取与 UI 观察分别核对。发送前输入框或窗口身份不可读则直接阻止 Send。

UI_BRIDGE_TIMEOUT 表示本地界面进程超过等待上限，UI_BRIDGE_OUTPUT_INVALID 表示返回内容无法校验，UI_BRIDGE_UNAVAILABLE 表示本地进程无法启动或通信失败。这些类别不证明 Send 是否已执行，不能据此重试。发送前检查完整提示是否已出现时，仅排除可读祖先链明确属于当前输入框的文本回显；输入框外的相同文本仍阻止独立消息确认。

成功收据的 send_confirmation 区分 original-composer-cleared（原身份输入框清空）与 rendered-pinned-prompt（输入框重建，但同一窗口、相同可见设置及关联消息区中完整提示的新出现均已核对）。后一种要求提示包含唯一代际，不能用空输入框、侧栏、部分文本、旧消息或另一面板替代。两种 UI 证据均不代表目标已领取。

## 6. 手动保存与诊断

HANDOFF.md 依次包含「当前总目标与验收标准」「已完成改动清单」「已运行验证与真实结果」「未完成事项与下一步第一条指令」「关键约束与已排雷结论」五个二级标题和正文。

~~~powershell
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT write --input DRAFT.md
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT validate
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT status
python PLUGIN_DIR/scripts/relay.py --project TARGET_PROJECT configure --auto-open off --auto-send off
~~~

替换占位路径。write 校验后原子替换，validate 不输出正文；prompt 会输出完整正文，仅在私密终端使用。摘要为 UTF-8 去 BOM、CRLF 转 LF 后的 SHA256。workdir 错误 267 时从可用目录按同一绝对路径读取；缺失或摘要不符时停止，不搜索兄弟项目。

新建手动任务可发送「阅读 my-project/HANDOFF.md 继续执行」绑定已配置且可执行项目；它不能领取待接管状态。脚本报不可用时核对 Python、实际安装目录和命令错误，不降低信任检查。

## 7. 更新、回滚与卸载

更新先保存工作并结束依赖旧版的任务，验证新包，用新版本目录注册。来源冲突时审阅旧条目后显式加 --replace-entry；注册器备份市场到 .session-relay/backups/，保留其他插件、策略、旧目录和项目设置。然后在 Codex 正常更新并审阅 hooks，再用新会话核对实际副本和事件。禁止原地覆盖客户端缓存。

回滚前关闭两个自动选项，核验旧版本包和备份，检查当前没有待处理发送。只恢复本插件的旧 source 条目，保留其他插件此后修改及所有项目执行权状态。之后从正常客户端审阅旧来源。旧严格交接状态不自动迁移，已封存记录不得删除。不要回退到含上游探测功能的历史版本。

卸载先在客户端停用插件，再按需移走已确认不用的版本目录和市场条目。保留真实 HANDOFF.md、派发收据和封存状态供核对。插件不会关闭或杀死后台任务，交接前请让助手收尾已知项目任务。

0.2.20 的自动接续允许正式 resume 命令直接校验原提示并唯一领取，不要求 UserPromptSubmit 已投递。命令参数、宿主身份要求及无事件时的自动发送流程见包内会话交接技能；不要伪造事件或修改阈值。旧严格状态仍按原语义校验。
