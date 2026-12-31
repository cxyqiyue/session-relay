# 本地验证记录

## P66 跨平台资产诊断与 0.2.22（2026-12-31）

- 指定原摘要校验、实际 0.2.20 缓存正式 resume 成功：claimed、current_session_bound=true、hook_event_recorded=false。P65 正式结果和唯一同摘要 UI 收据均 sent-observed、rendered-pinned-prompt，三个可见设置类别已核对；当前 transfer.phase=claimed，source_ended=false、drain_verified=false。没有重发或合成事件。
- 公开 Actions：v0.2.21 标签 verify 52959320157 四组合全部 success；release 52959320113 的四个 verify 全部 success，publish 在 Check assets 失败，Publish verified assets 和 verify-download 跳过。公开 Release API 返回 404；公开 job 日志返回 403，注释仅 Process completed with exit code 1.，未取得线上逐文件散列输出。
- 两个冻结 ZIP 的 create_system 均为 0。保持全部成员内容不变，仅改为 Unix 值 3，portable 的 SHA256 变为 883a33a431545eff26c919f2cddfc39ac60eec5ec5a7076dd048ccd5765d21a1，codex-local 变为 15d55a75c8a88c4325eaf22e5436041d27ba1cd05bc2319fd61c5609c611d16b；原产物未改。本机 Python 3.15.3、zlib 1.3.1.zlib-ng，旧测试只覆盖同一构建环境内重复构建。0.2.22 的验证和线上结果按实际完成后补充。
- 0.2.22 本机完整断网回归：PYTHONUTF8=0、PYTHONIOENCODING=cp1252 下 173 项全部通过（132.580 秒）；PowerShell 离线替身 52 项通过，没有访问真实窗口。重复构建模拟相反宿主 ZIP 默认元数据并禁止压缩器调用，随后两包解压运行和严格清单均通过。portable 为 150626 字节、SHA256 5af7c6a2cfe63538982b3d8c317b551b7c42bb26d343d3d3ea55abc2605e9c98；codex-local 为 155511 字节、SHA256 d770e5d82b3c398611ce8d357717a346b4bd7f28ba2c7933884c94d91ac39ebf；单文件安装器 13224 字节、SHA256 47ef75c9da306e9d782c8481bb50c3316095bb8ed6ad17624ff296f0e85827e5。固定清单为 docs/releases/v0.2.22.sha256。
- 精确 17 路径独立候选的 cached diff --check、preflight --history 通过，真实索引保持空；0.2.20、0.2.21 冻结资产复核均通过。两个工作流的新增 Python 散列步骤语法检查通过；真实四组合跨平台散列验收仍待推送后运行。
- 从独立索引导出的完整源码在 UTF-8 环境运行 173 项断网测试全部通过（127.873 秒）。从该导出构建的两包、单文件安装器和 SHA256SUMS 与冻结产物逐字节相同；portable、codex-local 分别隔离安装并通过 22、23 文件严格清单。真实索引未被独立检查改变。

- 0.2.22 已普通提交推送：main CI 52961534867 四组合全部 success，且每个组合的两包与固定清单一致。注解标签 v0.2.22 对象 182e395e3c129baa18e05dd478e3aa485d5af411，解引用为受测提交 abe83c8937c2b684b057e2e283ceef61d1050757；旧标签保留。
- 标签 verify 52961823625 全部 success；release 52961823687 的四个 verify、publish 全部 success，最终工作流结论为 success。线上恰有两 ZIP、install_online.py、SHA256SUMS 四资产，大小及 API 提供的 SHA256 与冻结资产一致。发布页：https://github.com/cxyqiyue/session-relay/releases/tag/v0.2.22。
- Actions 真实下载任务：verify-download (github)=success；verify-download (gh-proxy)=success。本机额外独立实际下载验收：github=success；gh-proxy=success。每个成功通道均独立取得四资产、核对固定散列、检查两包完整布局，并执行从该通道下载的单文件安装器，在全新临时工作区注册，最后用已部署 CLI 核对 23 文件严格清单；没有打开客户端、代改信任或自动回退。


## P65 Windows 编码修复与 0.2.21 候选（2026-12-31）

- 指定摘要 validate 和 0.2.20 正式 resume 均通过，返回 claimed、current_session_bound=true、hook_event_recorded=false。P64 对应唯一 UI 收据 sent-observed、manual_send_required=false、rendered-pinned-prompt，三个可见设置类别通过；本代状态已 claimed，没有伪造 hooks 或终止证明。
- 真实 verify 52956503441 失败注释定位到 Windows/Python 3.13 的 cp1252 中文输出异常，以及重解析点替身缺少 st_mode。本机 Python 3.15 在 PYTHONUTF8=0、PYTHONIOENCODING=cp1252 下完整断网基线运行 173 项，5 项失败；独立安装器帮助完整 traceback 确认为 UnicodeEncodeError。
- 审查后修复 CLI 与独立安装器的 UTF-8 标准流，测试显式 UTF-8 解码并强制旧编码复现，补齐重解析点替身。相同 cp1252 条件 173 项全部通过（148.491 秒），UTF-8 条件 173 项全部通过（148.596 秒）；PowerShell 离线检查 52 项通过。替身未访问真实 Desktop。
- 新版本 0.2.21 构建于独立目录，两种 ZIP 和单文件安装器散列已核对并固定到 docs/releases/v0.2.21.sha256。0.2.20 三个冻结资产散列未变；来源、缓存及既有标签未改。候选索引 cached diff --check、preflight --history 通过，无交接、状态或私有诊断入索引。真实远端 CI、发布和两通道下载待后续实际结果。

- 后续线上结果：普通推送 3ac623e3ba6069627de4fa1149cfcf96c182062e 已核对远端 main。真实 verify 52959064579 四组合全部 success。v0.2.21 标签对象 df094939b31029039279192bf51e6355f511db04，解引用等于该受测提交；release 52959320113、标签 verify 52959320157 最后仍 in_progress。四资产及双通道下载尚未验收。

## P64 连续两代 UI 确认与正式领取（2026-12-31）

- 指定唯一文件与原摘要校验通过，实际 0.2.20 缓存正式 resume 返回 claimed、current_session_bound=true、hook_event_recorded=false。当前同摘要 transfer.phase=claimed、mode=cooperative，source_ended=false、drain_verified=false。
- P63 正式结果 formal_cli_exit=0、status=sent-observed；按交接摘要筛选得到恰好一份 UI 收据，status=sent-observed、manual_send_required=false、send_confirmation=rendered-pinned-prompt，三个可见设置类别均已核对。P62 正式结果和唯一 UI 收据相同确认类别，P63 保存的首代 claimed 白名单快照与之吻合。连续两代真实 UI 发送确认、目标唯一领取并继续任务已通过。
- status --current 为 version=0.2.20、workspace_routes_to_project=true、counter=null、effective_steps=0、observed_events=[]；没有合成事件，没有将无事件技能通道描述为第 95 步或 hooks 自动触发通过。
- 发布前只读远端核对：origin/main=ad6448953c6e4239948a4fb56492ad633aa29538；本地和远端无 v0.2.20 标签，公开 Release API 返回 404。正式推送、Actions、Release 和真实双通道下载将在下列后续记录中按实际结果补充。

- 独立候选和真实索引的 preflight --history、cached diff --check 均通过；全部冻结入包源码与两包内容一致，固定资产散列通过。首个 commit 因缺少本机作者配置中止，随后仅在命令范围沿用上一提交的公开 noreply 作者，未改全局配置。生产提交 f6d22ab4af6d422568331d1633fcebb8c85889ce 已普通推送并核对远端 main；v0.2.20 注解标签已推送，标签对象为 7c7caab4cedbe097f38e8e125daedc341335c111，解引用等于该发布提交。
- 真实 main verify 运行 52955824942 失败，Windows/Python 3.13 的 python tests/run_offline.py 退出 1；Linux/Python 3.10、3.13 通过，Windows/3.10 被 fail-fast 取消。标签 release 运行 52955907377 也已返回 failure，Windows/3.13 在同一步失败。公开日志 API 返回 403，唯一失败注释为 Process completed with exit code 1.，没有取得具体异常。仅作只读查询，没有重发交接、重跑发布或移动标签。
- 为取得可读失败证据，审查后仅在后续 main CI 加入有界且转义的失败注释，保留原 runner、矩阵及失败退出码；待真实运行结果定位。固定 Release 尚未验收，四项资产及 github/gh-proxy 实际下载未通过。

## P63 首代 UI 确认、正式领取与发布准备（2026-12-31）

- 原提示指定项目、唯一文件和规范化摘要一致；实际 0.2.20 缓存的 validate 通过，正式 resume 返回 claimed、current_session_bound=true、hook_event_recorded=false。P62 正式结果 formal_cli_exit=0、status=sent-observed；唯一对应 UI 收据为 sent-observed、send_confirmation=rendered-pinned-prompt、manual_send_required=false，model-and-reasoning、permissions、other-composer-controls 已核对。相同摘要的当前 transfer.phase=claimed、mode=cooperative，source_ended=false、drain_verified=false。首代发送观察与目标领取分别核实，不改写 P61 或更早收据。
- status --current 返回 version=0.2.20、workspace_routes_to_project=true、counter=null、effective_steps=0、observed_events=[]。本次没有生成事件，不能称真实 hooks 或第 95 步触发已通过；技能通道按可见步骤继续工作。
- 正常 0.2.20 来源严格清单通过，23 文件；冻结增强 ZIP 全部 24 条目与该来源逐字节一致。所有入包源码规范化换行后与冻结包相同，两份 manifest 的解析内容一致。既有 SHA256SUMS 三项通过，未重建、覆盖产物、注册来源或修改缓存。真实索引为空。只读 git ls-remote 确认 origin/main 仍为 ad6448953c6e4239948a4fb56492ad633aa29538，未返回 v0.2.20 标签。
- 先在 PRODUCTION_REVIEW 记录 P63 证据、方案和实施前自审，再仅修改不入包的 release.yml 与仓库文档。docs/releases/v0.2.20.sha256 固定三项受测资产散列；发布工作流在既有生成清单校验后、发布前核对固定清单。docs/RELEASE.md 写明连续两代条件、脱敏提交、远端 SHA、标签、四项 Release 资产和两通道实际下载顺序。生产代码与包内文件保持冻结。
- 私有 p63_review_release.py 离线解析实际工作流，核对四平台组合、依赖和最小权限、两下载通道及发布前检查顺序；使用 Git Bash 在临时目录直接运行真实 Check assets 脚本，冻结资产通过。随后仅篡改临时安装器并重新生成其随包 SHA256SUMS，该生成清单可通过，固定清单仍拒绝；原产物和真实索引保持。报告 p63-release-review.json 标记 online_actions_verified=false，未将替身结果描述为线上 Actions 通过。仅发布流程和文档变化，无需重复已通过的 173 项生产回归或重建旧包。
- python -B .session-relay/validate_candidate.py --scan-only 的独立候选索引、所有可达历史隐私扫描与 cached diff --check 均通过；真实索引保持为空。首代正式结果、对应 UI 收据及当时 claimed 状态的白名单快照已保存在本地 p63-first-relay-verification.json，不含原始宿主身份。
- 第二代正式发送与领取、在线 Actions、固定 Release 及两条真实下载仍待下一段任务验收。尚未提交、推送、建标签或发布；下一次只用同一受测 0.2.20 正式来源交接真实发布任务。

## P62 输入框回显排除与桥接诊断（2026-12-31）

- 指定原规范化摘要通过，正式 resume 返回 claimed、current_session_bound=true、hook_event_recorded=false；当前无本版观察事件。0.2.19 受测正常来源的 23 文件严格校验通过。P61 结果仍为 blocked-or-uncertain，UI 收据为 automatic-blocked-or-uncertain，未写入确认或观察类别；本代已领取，不改旧收据或重发。
- 只读实机执行生产函数：View 约 1798ms，RenderedPromptMatches 累计约 2715ms 为 true，PinnedPromptAbsent 累计约 3091ms 为 false，源草稿为空。假定旧身份的纯 ObserveSend 约 4337ms 返回 rendered-pinned-prompt，未调用 Send；不能把这些当前静态证据补写为前代发送成功，也无法从旧收据证明其失败必然由输入回显或超时导致。
- 先在 PRODUCTION_REVIEW 记录 P62 证据、方案与自审，再实现仅排除当前输入框可证明的 Text 回显，并为桥接超时、输出无效和进程不可用持久化固定诊断。同步九个当前版本文件为独立 0.2.20；旧包、来源、缓存和规则保留。
- 守卫下定向 UI 19 项通过（2.461 秒）；生产 PowerShell 入口和函数的 52 项离线检查通过。新增回显与输入框外相同文本、祖先无法证明及不可读身份拒绝、桥接失败诊断脱敏与一次发送去重。未访问真实窗口或发送测试消息。
- 独立候选索引及全部可达历史隐私扫描、diff --check、干净导出通过；173 项 Python 断网测试全部通过（131.823 秒），52 项 PowerShell 离线检查通过。私有候选脚本只在内存将 timeout=180 扩为 420，真实索引始终为空，原规则与开发约束未改。
- 两种 0.2.20 ZIP 从干净导出各重复构建，字节一致；隔离安装和严格清单通过。portable 22 文件，SHA256=3eca7427eb63f277fadcc0db18de8d930214ca08dfffe5c0e29054c01fdc5c31；codex-local 23 文件，SHA256=70a15d50ee17a5d6bc7031998b76c0fa674d5d92bf05aa8cee908d11e8c0e2fd；独立安装器 SHA256=45d336baa1a7d0943b5962af67478a64d3032e66425bbe0697eb8d05df1202ff。全部校验值通过，23/24 个 ZIP 条目均不含交接、运行状态或字节码；0.2.19 原产物的校验值也保持有效。0.2.20 包内来源和产物自此冻结。
- 受测增强包已注册为父工作区独立 0.2.20 来源，23 文件核验通过。仅本插件 source 改变；原市场字节备份、旧来源逐文件散列、客户端缓存快照、原规则及项目配置均保持。注册前实际 0.2.19 缓存通过自身 CLI 严格校验，全部 24 个 ZIP 条目与受测包字节相同；本代未出现 P61 的旧 0.2.18 额外字节码问题，历史失败保留。没有打开审阅页、代装、启用或改变信任。
- status --current 路由正确，effective_steps=0、counter=null、observed_events=[]，未伪造事件或改计数。下一次仅使用受测 0.2.20 正式入口交接当前真实开发任务；真实结果以本地 p62-task-relay-result.json 和 UI 收据为准。连续 UI 确认及领取、真实阈值事件、固定版本 Release 和两条实际下载通道仍待验收。HEAD 仍为 ad64489，未提交、推送、建标签或发布。

## P61 输入框重建的独立消息证据与 0.2.19 候选（2026-12-31）

- 原提示摘要通过校验，正式 resume 返回 claimed、current_session_bound=true、hook_event_recorded=false；本版事件仍为空。P60 收据保留 COMPOSER_ID_CHANGED_OR_UNREADABLE，不重发、不改写。只读实机检查确认完整固定提示是唯一可见消息区的直接 Text 子节点，消息区与输入框共享父 Group；生产 RenderedPromptMatches=true、PinnedPromptAbsent=false、source_has_draft=false。此为当前静态观察，不补记前代发送成功。
- 先在 PRODUCTION_REVIEW 的 P61 记录证据、方案和自审，再增加严格的完整提示确认路径、固定 send_confirmation 白名单及窗口身份检查；发布候选统一 0.2.19，不覆盖 0.2.18。
- 守卫下 UI 定向 17 项通过。新增 PowerShell 替身首次失败于 PropertyCondition.Value 实际返回 Int32、替身错误按 ControlType 对象比较；只修正替身为 ControlType.Id 后通过，未修改生产判定迁就替身。最终生产函数及入口共 45 项离线检查通过，未访问真实窗口或派发测试消息。
- 私有 validate_candidate.py 仅在内存将 timeout=180 扩为 420。候选索引和全部可达历史脱敏扫描、diff --check、干净导出均通过；171 项 Python 断网测试通过（144.054 秒），45 项 PowerShell 离线检查通过，真实索引保持为空。日志为本地 p61-candidate.log。
- 两包从干净导出重复构建字节一致并通过隔离安装及完整清单：portable 22 文件，SHA256=f1cb15ce813b0c75e95b22ad41f90b24d6baabff32c5bd5fb0041e5e6d90ee23；codex-local 23 文件，SHA256=01daa29c0db98093d4901ef4b5d1ebe1b5e4e95f21b725e71d587057eaa1b50a。独立安装器 SHA256=b724d17c28cd4ff594bf40debe4ceb8f5a753f4f2fc6cedab6316255d04bc453，全部 SHA256SUMS 核对通过。
- 受测增强包已注册为父工作区独立 0.2.19 来源，23 文件核验通过；仅本插件 source 改变，原市场字节备份、旧来源逐文件摘要、缓存快照、规则和项目配置均保持。未打开审阅页、代装或改信任。注册已成功，但后置的 0.2.18 缓存严格校验退出 1：安装包中有额外内容，请重新解压到新目录。定位为 4 个既有 __pycache__ 文件（__init__、core、production、ui），无包内文件缺失或变化，全部 24 个 ZIP 条目字节一致。旧缓存未修改，不把此项写成通过，不重跑已完成的来源替换。
- 接下来仅用受测 0.2.19 正式入口发送当前真实开发任务，结果以本地 p61-task-relay-result.json 和对应 UI 收据为准。连续 UI 确认及领取、真实阈值事件、在线 Release 与双通道下载仍分别验收；尚未提交、推送、建标签或发布。

## P60 固定输入框身份与 0.2.18 候选（2026-12-31）

- 原提示的唯一文件及摘要通过校验，正式 resume 返回 claimed、current_session_bound=true、hook_event_recorded=false；当前工作区路由正确、counter=null、observed_events=[]。P59 的 UI 收据仍为 COMPOSER_UNAVAILABLE_OR_AMBIGUOUS，保持原样，没有重发或补记成功。只读当前窗口确认输入框可见、为空、身份可读，停止控件存在，可见设置与 P59 一致；无法由此恢复前代发送瞬间的身份。
- 实施前在 PRODUCTION_REVIEW 记录旧 AutomationElement 发送后再次读取身份的失效风险及最小方案。生产入口现于 Invoke 前复制非空 RuntimeId，发送后与固定数组比较；同身份、可见性、标签、设置和清空要求保持。选择函数区分身份变化或不可读、标签变化、隐藏和歧义，Python 继续白名单过滤，不保存原始控件内容。旧对象失效已由替身复现，但尚不能认定前代实机失败必然属于同一原因。
- 守卫下 UI 定向 14 项、resume 定向 5 项通过；PowerShell 生产函数和入口替身 25 项通过，包括旧对象失效后同身份新包装对象、发送前无身份不调用 Send、标签变化、隐藏、身份替换、歧义和未知错误脱敏。未访问真实窗口或发送测试消息。
- 独立候选索引及全部可达历史隐私扫描、空白检查、干净导出通过；168 项 Python 断网测试通过（136.572 秒），25 项 PowerShell 离线检查通过。私有候选脚本仅在内存将 timeout=180 扩为 420，真实索引保持不变。
- dist/0.2.18-local-only 两种包各重复构建字节一致，隔离安装和完整清单通过：portable 22 文件，SHA256=d59285bb81e30370ea5ed062eb2bad8e614af78b304609c1699589d806e5f281；codex-local 23 文件，SHA256=b2f5500607b1b4089c35a8268c9341a840741dc13f17dd4d952dd8f6e9472684。独立安装器 SHA256=d12e8703285b77180a99bb9e7a1b799af978873f571d8a53d16ea6d8f7f5fa4d，所有 SHA256SUMS 核验通过。已有包保持原样。
- 受测增强包注册为父工作区 0.2.18 来源，23 文件核验通过。仅本插件 source 改变，原市场字节备份、旧来源逐文件摘要、客户端缓存、规则和项目配置均保持。未打开审阅页、代装或改信任。实际缓存 0.2.17 用其自身 CLI 核验通过，全部 24 个 ZIP 条目与 P59 受测包字节相同；注册不等于客户端已升级。
- 下一次仅用受测 0.2.18 正式入口交接当前真实开发任务，不发送探针，不重发旧代。结果以本地 p60-task-relay-result.json 和对应 UI 收据为准，不预填成功。真实阈值事件、连续 UI 确认及领取、在线发布和双通道下载仍分别验收；未提交、推送或发布。

## P59 正式自动领取、指南统一与 0.2.17 干净候选（2026-12-31）

- 指定唯一 HANDOFF 的原规范化摘要和当前公开代际通过正式 resume 命令领取，返回 claimed、current_session_bound=true、hook_event_recorded=false。当前工作区路由正确，counter=null、observed_events=[]；没有伪造事件。前代正式发送记录仍是不确定，没有重发或改写旧收据。
- 复审后统一 README、安装教程和兼容表：事件缺失时助手按可见步骤遵守项目规则，保存、校验后直接调用 desktop --open --automatic，目标用 resume 领取；Stop 与 UserPromptSubmit 均可参与相同流程，无独占前置要求。
- Windows 生产 ObserveSend 保留同一输入框、可见设置及清空确认，新增固定白名单失败诊断。Python 桥接和本地 UI 收据仅接受这些类别，未知内容归为 UI_OBSERVATION_UNAVAILABLE，不保存或回显控件正文。定向 UI 14 项及 resume 5 项通过，PowerShell 生产函数替身 18 项通过，未访问真实窗口或发送消息。
- 在独立候选索引和干净源码导出中，全部可达历史与候选隐私扫描、空白检查通过；168 项 Python 断网测试通过（134.932 秒），18 项 PowerShell 替身检查通过。私有辅助脚本仅在内存将 timeout=180 扩至 420，真实索引未变。
- 两种 0.2.17 ZIP 从干净导出重复构建字节一致，隔离安装与完整清单通过：portable 22 文件，SHA256=7ad87dc3430d09a43d42b205212d8706d5c2976636da6af4c60449c4b196527a；codex-local 23 文件，SHA256=7a5730b3a061a166a7ed4cde350caecd4f322ac3a2dde72825923fcd9ea7c0ba。独立安装器 SHA256=29b752813ef8970dda99d1b267af6350fef68b1b03b7050ddb65f57df66a492a；全部 SHA256SUMS 已核对。版本目录与这些产物保留，不原地覆盖。
- 受测增强 ZIP 已注册为 0.2.17 正常来源，23 文件复核通过，插件审阅页已派发。核实仅本插件 source 路径改变，原市场字节已备份，旧来源每个文件及项目规则、配置均保持。当前客户端缓存仍为 0.2.16，未代用户安装、启用或改变信任。review_desktop 中旧缓存的 candidate_inventory_valid=false 表示无法按 0.2.17 候选清单验证，不能据此认定旧缓存损坏。
- 真实 UI 发送确认、连续自动接续、在线 Actions、固定版本 Release 及双通道真实下载仍分别待验收。没有提交、推送或创建标签；本轮后续正式一次派发的结果只认本地实际收据，不在此预填成功。为验证无需 hooks 的真实连续接续，将使用已核验的 0.2.17 正常来源交接当前开发任务；这是实机流程测试，不计作第 95 步阈值自动触发通过，客户端缓存升级不作为当前已获授权正式命令的前置条件。

## P57 标签发布流程准备与实际缓存复核（2026-12-31）

- 用户确认本地运行，随后明确反馈已更新至 0.2.16 并完成本地命令审阅。再次 review_desktop 确认唯一缓存为 0.2.16，严格清单有效、与部署完全一致，运行字节与源码相同。当前身份仍已领取且路由正确，counter=null、observed_events=[]。用户完成审阅和缓存匹配均不能替代真实事件投递验收。
- git ls-remote origin refs/heads/main 成功，实际远端仍为 ad6448953c6e4239948a4fb56492ad633aa29538，与本地原 HEAD 一致。未推送、创建标签或发布。系统没有 GitHub CLI，新增 .github/workflows/release.yml，标签版本校验后依赖 Windows/Linux 与 Python 3.10/3.13 全部检查，再构建两包并发布四项资产。下载验收分别通过 github 与 gh-proxy 获取并校验发布的独立脚本，然后调用该已下载脚本注册和核验部署；两条通道独立报告，不回退。
- 仅在忽略目录取得 PyYAML 6.0.3 作为本地校验依赖，不改项目依赖。初次源码构建依赖等待已中断，随后从明确 CPython 3.13 Windows wheel 只取 yaml 纯 Python 文件，不加载跨版本扩展。工作流 YAML 解析、依赖及标签触发检查、两个内嵌 Python 段 AST 校验通过。真实执行版本输出步骤成功；github 与 gh-proxy 下载步骤分别使用本地发布资产替身，下载独立安装器、校验、隔离注册和完整清单均通过。未在线执行 Actions 或取得真实 Release，不把替身流程写成在线通过。

## P56 授权直接领取与 0.2.15 实际加载核对（2026-12-31）

- 唯一 HANDOFF 按用户原提示摘要校验通过，公开代际匹配。实际缓存只有 0.2.15，严格 inventory 有效，开发者、两份清单、八类事件和运行字节均与已部署受测来源一致。
- 正常提示提交后状态仍为 dispatch-uncertain，当前身份未路由，counter=null、observed_events=[]。用户明确授权本次直接领取后，使用安装副本的 bind_session，以宿主提供的真实身份、指定代际和原摘要执行绑定事务，结果 phase=claimed、workspace_routes_to_project=true，执行权检查通过。未伪造 UserPromptSubmit、Stop 或其他事件，真实 hooks 验收仍未通过。
- 插件配置 enabled=true，八类事件存在 trusted_hash 和 trusted_content_hash；仅此不能证明当前内容已匹配信任或事件已执行。未改客户端配置或信任。正式阈值和连续自动交接仍待真实验证，尚未提交、推送或发布。
- 用户确认当前任务为本地运行，不能再把云端编排当作已确定原因。一次正常导航至宿主提供的当前会话后，只读 snapshot 为 inspected、source_has_draft=false，可见设置可读取。没有发送消息。
- 0.2.16 修正 hooks.NOTICE 的旧清退门槛，同步两个 manifest、Python 包版本、独立在线安装器和当前教程版本。使用私有候选脚本的内存副本把检查超时扩为 420 秒；独立索引及全部可达历史扫描、空白检查、干净导出通过。161 项 Python 断网测试全部通过（129.585 秒），13 项 PowerShell 生产函数替身检查通过，未访问真实 Desktop 或发送消息。
- dist/0.2.16-local-only/ 两种包均重复构建字节一致，隔离安装和完整清单校验通过：portable 22 个文件，SHA256=e6e67a477071c6084b0e79d6477b6d3a9926db152ca31634515957e941d00adb；codex-local 23 个文件，SHA256=0da0946a1334ce86d361840d5b216006ddbecd1b97c0d97933e2f05ca3bb1359；另含清单自身。独立安装器 SHA256=3d232e93b0e71bb47e3c266369ebdb8872687379c7e63d5f19332e82f738d82c，所有 SHA256SUMS 核验通过。
- 使用受测增强 ZIP 注册 0.2.16 正常来源，23 文件核验通过；真实市场仅本插件来源改变，原市场备份、旧目录逐文件散列、项目配置和客户端配置字节均保持。正式审阅页已派发，未代装或改信任；等待用户正常更新及审阅后再核对实际副本和事件。配置中的 origin 已只读核对为指定仓库，真实暂存区仍为空。

## P55 协作发送候选 0.2.15（2026-12-31）

- 指定唯一交接规范化摘要校验通过，规则原文与真实暂存区保持不变。0.2.15 新增独立 schema 2 协作停止，保持 schema 1 严格状态兼容。正式 open_once 和 Stop 接通一次 UI 发送，目标使用公开代际、项目与摘要正常领取，不伪造终止或清退。
- 生命周期定向 29 项通过（11.037 秒），UI 定向 12 项通过（1.768 秒）。新用例覆盖保存前不发送、坏文件、同步领取、两代交接、迟到失败、并发唯一领取、绑定落盘失败、首次新身份计数、错误代际/摘要和损坏记录。Windows 产品选择新增 Codex ProductName 检查，UI 预留锁和源计数锁均不跨实际发送。
- 首次直接 UI 定向测试的配置用例错误地累积自动选项，意外进入真实桥接并打开临时工作区。随后发现文件夹信任对话框，没有成功发送或领取证据。该次运行已中断，修正为每次显式设置两个选项并断言 UI 发送器未被调用。两次仅匹配取消控件的检查均未执行控件，未改变信任。再次正式只读 snapshot 返回 inspected、source_has_draft=false、可见设置可读。后续完整测试继承断网与应用进程守卫，不将这次意外当作实机验收。
- 首次干净导出 161 项有两项失败（135.333 秒）：旧状态测试仍断言 automatic_send=false；重写插件指南缺少「已安装」字样。同步修正能力断言、说明和两份中文详情后，独立索引与全部可达历史扫描、空白检查和干净导出通过；完整 161 项 Python 断网测试通过（132.175 秒），13 项 PowerShell 生产函数替身检查通过。两包各重复构建字节一致，隔离安装及完整清单通过。
- dist/0.2.15-local-only/：portable SHA256=8ccf068b62e5a71ba552a479577bda95bc13647f252adceea2b57d1c4ef7e549；codex-local SHA256=de777ed4ad7ea8f41c4b879d8908c276b3c79292ce4e02ff81b3cc22c1edf0f5。两包分别 22/23 个被核验文件，另有清单自身。候选来自白名单干净导出，不含 HANDOFF、状态或私有辅助脚本。
- 当前开发身份通过已安装 0.2.14 正式 bind-current 绑定，偏好保持关闭，原配置未被重置；诊断仍无当前身份事件，不能认定本轮 hooks 已投递。公开文档工具没有返回正文，不声称完成本轮新接口复核。真实发送、目标领取、连续实机交接与在线发布仍分别待验证。

## P54 旧版发送记录与 0.2.14 工作区升级（2026-12-31）

- 用户报告旧版曾多次自动接续。只读检查 0.2.4 和 0.2.5 的历史增强 ZIP，Windows 正式入口当时确实能调用自动发送。项目保留一条 sent-observed 回执，可见模型与推理、权限、其他输入区设置已核对。还留有一条发出前停止的记录、一条普通链接派发记录。三条记录不能还原全部接续次数。旧版发送后检查同一输入框清空，没有新会话唯一领取和后台任务清退证明。0.2.6 开始暂停正式自动发送。未修改回执，未重放旧版发送。
- 0.2.14 沿用 P53 的首句项目绑定和 P51–P52 的有效计数。在独立候选索引和干净导出中通过历史及空白检查、156 项 Python 断网测试（160.274 秒）和 9 项 PowerShell 离线检查。两包各构建两次，字节一致，隔离安装及清单验证通过。基础包 SHA256 为 1677b8ca69e43bd48c7bac5802821b202fc33202e9d9a502305a70dd410d2987，增强包为 3cb8398edb70321fdba17d8911cd9205c2e1371e6c5895640042f4e00cf21a36。与 P53 的差异仅两份清单、包版本、安装器版本、三份指南及文件清单。四组 0.2.13 与一组 0.2.14 的校验文件均通过。用本地文件代替网络下载，两个通道各自从模拟的 P49 工作区升级并重复注册，备份、原目录、项目配置和候选库校验通过。
- 实机工作区使用受测 ZIP 内的离线注册器更新既有来源。确认原清单备份逐字节一致、仅本插件来源路径改变、旧目录和项目设置均保留。新目录的 24 个文件逐字节匹配增强 ZIP，运行内容与源码相同。官方详情页可见「会话交接」「cxyqiyue」「0.2.14」「立即试用」和「在设置中管理」。只读核对控件，未点击安装、启用或信任。首次和第二次复查时缓存仍为 0.2.13，逐文件匹配 P49，尚无 0.2.14 事件。旧缓存的 candidate_inventory_valid=false 表示未通过 0.2.14 的严格版本检查，不能据此推断旧文件损坏。
- 后续三次复查中，0.2.14 成为唯一副本，其 24 个文件与增强包逐字节一致。旧版入口已不存在，新版入口存在且校验交接文件通过。两版事件命令文件逐字节相同，八条 Windows 命令都依赖宿主提供的插件目录。切换前本身份项目计数由 67 增到 69，随后停在 72，工作区 11 步，有效 83。项目计数最后写入早于新缓存目录修改，项目与工作区均未观察到本身份的 0.2.14 事件。若旧会话保留旧版根路径，原命令将无法找到入口。没有拿到实际运行时的目录选择证据，仍需在自然新会话中对照。未手改缓存或信任。
- 本轮未使用真实网络下载、未派发接续提示、未验证旧任务清退或多轮唯一接管，没有生产推送和发布。当前版本仍禁止实际自动发送。

## P53 从父工作区发出接续语后的项目绑定（2026-12-31）

**实机观察。** 本机唯一缓存、父工作区来源和详情修订版增强 ZIP 的 24 个文件逐字节相符，运行代码与开发目录的差异只有 hooks.py。观察到工作区 UserPromptSubmit、PreToolUse、PostToolUse 和 PostModelRequest。按旧版正式流程绑定本次身份前，项目从 2 增至 8 步，工作区从 5 增至 11 步。绑定后配置字节不变，后续项目收到 PostModelRequest。复查项目 47 步、工作区 11 步，源码计算为 58 步，安装副本仍只显示项目 47 步。两个自动偏好均关闭，阈值 95。未代装或改变市场、信任及客户端配置。

**历史记录。** 两个已绑定身份分别留下项目 85 加工作区 10、项目 60 加工作区 35 的计数。各自两处的稳定标识交集为空，两者都记录过 Stop，due 和 prompted 均为 false，触发原因均为空。另一个身份仍为 56 加 10，项目仅记录三种事件。未确定该身份停止投递的原因。命令能否运行取决于本地运行环境、信任和匹配条件，历史记录无法证明某次事件已送达。详见[事件文档](https://learn.chatgpt.com/docs/hooks)。

**离线复现与修复。** 在临时工作区用普通接续语及带反引号和补充问题的接续语复现。原实现两者都未绑定，首次模型完成记录在父工作区。修订后两者都在提示提交时绑定，并提供由已校验文件计算的规范化摘要，后续计数只落到目标项目。相对路径、同名文件、冲突、权限、无效五节、链接和无配置项目均有回归。独立进程对比 P49 旧包和本次包，以相同的 10 加 84 步记录再完成一次模型请求。旧包路由未建立，使用正式命令显式绑定后仍为 due=false，Stop 返回空对象。新包已自动绑定，due=true，Stop 首次返回 block 提醒保存。测试没有向真实宿主注入事件。

**构建与部署检查。** 断网定向验证 24 项绑定测试和 4 项打包相关测试通过。独立候选索引及可达历史检查、空白检查、干净导出后的 156 项 Python 测试（126.223 秒）、9 项 PowerShell 离线检查通过。基础包 SHA256 为 593a26cd8cde9f595d9af1731194001ded629623017dbf7cf1fd893d2c90c2a7，增强包为 23077f286f156eb040c808fa34e47548a05be11437d19fe8961281bb14c072a7。两种 ZIP 各重复构建两次，内容一致，隔离安装与完整校验通过。与 P52 仅 hooks.py、技能、包内三份说明及文件清单不同。四组 0.2.13 产物的校验文件均通过。以本地文件代替下载，独立安装器的 GitHub 及 gh-proxy.com 两个通道各在隔离工作区注册两次，运行内容匹配源码，项目配置保持原样。没有实测在线下载或客户端升级。

**生产阻断。** 新逻辑未在本机安装或通过自然第 95 步、恢复及压缩测试。[桌面链接](https://learn.chatgpt.com/docs/reference/commands)只预填。未找到可同时证明旧会话无法恢复、后台任务全部退出并将凭证私密交给唯一新会话的宿主能力。没有实际自动派发、设置继承或连续接管验收，没有推送或发布。

## P51–P52 绑定前步数、同版本代码核对与隔离升级（2026-12-31）

- 新身份首次检查时项目共 3 步、父工作区 8 步。后两次检查分别为 4 和 9、5 和 10。工作区自然收到 UserPromptSubmit、PreToolUse、PostToolUse、PostModelRequest。项目最初收到两种工具事件。来源、唯一缓存与 P49 增强 ZIP 各 24 个文件相同，旧测试市场仍为 no-catalog。确认配置、工作区和两处执行权后，只用该副本为本次身份执行 configure --bind-current。配置摘要未变，路由生效，随后项目收到 PostModelRequest，工作区保持 10 步。复查项目到达 64 步，源码 status --current 报告有效 74 步。旧身份仍是项目 56 步、工作区 10 步。两组不同身份的记录始终分离，无法确认旧身份停止投递的原因。
- P49 市场来源与缓存的 matches_deployment 为 true，两处清单与源码一致，运行代码与本次源码的 runtime_matches_source 均为 false。安装副本仍按项目原始步数提醒。旧记录、目录时间和版本号无法证明某次命令通过信任检查。按[官方本地事件指南](https://developers.openai.com/codex/hooks/)核对，执行与本地运行环境、信任和匹配条件有关。普通新建会话不匹配当前 SessionStart 的 resume 和 compact。此次未观察到 SessionStart、PreCompact 或实机阈值提醒。没有改动缓存、市场、信任、客户端或阈值，没有注入真实事件。
- 临时目录中先复现阈值漏报。工作区和项目各 2 步，旧版在阈值 4 时返回空对象。修复后同一用例返回一次 PostToolUse.additionalContext，项目 steps 仍为 2，effective_steps 为 4，trigger 为 step-limit。父记录损坏时曾复现开发核对中断，修复后仅受影响的父字段未知。断网守卫下 16 项绑定、8 项部署核对、6 项打包与路由定向检查分批通过，筛选范围有交叉。
- 打包后独立 Python 进程读取隔离的 10 和 84 步记录，明确绑定后第 95 步提醒、重复投递去重、未更新交接时的 Stop 提醒、五节原子写入、摘要验证及更新后停止检查通过。使用临时状态和本地事件替身，未对真实客户端发送消息。通过干净导出的 148 项 Python 离线测试（121.712 秒）与 9 项 PowerShell 离线检查，临时候选索引、可达历史和空白检查通过。
- 使用独立输出目录重复构建，基础包 SHA256 为 0544fe31f9295d047cbc4e549249b68c72c601eeeabbe2fc73328290d99818f7，增强包为 6aefb816d7bed49303ad32bdb59fe0c1b4b7eb2eefd7dda92a39ff60851d300e。两种包均可隔离安装和严格校验。与 P49 对比仅 hooks.py、技能、包内三份说明和文件清单有变化。独立安装器不变。原包、详情修订包和本次产物的 SHA256SUMS 全部通过。新包隔离来源和缓存的运行代码对照均为 true。
- 在断网守卫中用本地 ZIP 和校验文件替代下载，运行本次独立安装脚本。GitHub 直连和 gh-proxy.com 各自从隔离的 0.2.11 注册升级到本次 0.2.13，再重复注册，原包、清单备份、项目配置、收据、绑定及原始计数均保留。没有测试在线下载、客户端激活或信任。没有通过宿主端不可恢复终止、全部任务清退、唯一私密投递或设置继承验收，继续禁止实际自动派发和发布。

- 在额外的临时工作区同时保留原 0.2.13 标准目录和 P49 带摘要的来源目录。用本次包注册，普通模式如期提示「已有其他会话交接来源」。加 --replace-entry 后如期停止并报告「已安装的同版本文件与此包不符，请使用经审阅的新版本。」已有 55 个文件全部不变，第二次尝试新增一份与原清单逐字节相同的备份。该选项只能替换条目，不能强行覆盖同版本目录。真实来源仍保留 P49。
- [SessionEnd](https://learn.chatgpt.com/docs/hooks#sessionend) 在主会话关闭时通知，执行时间上限三秒，不能据此确认不可恢复或所有在途任务已退出。[新会话链接](https://learn.chatgpt.com/docs/reference/commands)用于预填。此次公开接口核对未找到能同时证明清退、阻止源恢复并向唯一目标私密派发的能力。

## P50 当前计数与安装目录时间核对（2026-12-31）

仅开发工具修改。断网守卫下筛选 test_deployment.py 的 review 与 check_other_markets，7 项均通过（35.178 秒）。实际 --project 复查，唯一副本匹配，project_counter_write_vs_cache_dir 为 before。工作区路由正确，项目 56 步、父工作区 10 步，多次复核都没有增长。当前会话的新提示未在项目观察记录中出现 UserPromptSubmit。仅确认历史计数早于缓存目录的最后修改，未定位停滞原因。没有更改信任、安装、配置或计数。此阶段尚未重跑全套测试。

## 0.2.13 插件详情与同版本来源核对（P49，2026-12-31）

- 接续时，工作区来源和唯一缓存各 24 个文件均与原受测增强包一致。确认项目已配置、工作区匹配、无转移或封存后，使用原安装脚本的 configure --bind-current 仅映射当前开发身份。工作区保留 10 步，项目计数继续增长，阈值 95，自动选项均关闭。未迁移计数或修改项目配置。
- 断网守卫下的 12 项定向检查通过，含链接、同版本摘要目录、部署核对及双通道下载替身。独立候选索引、可达历史、空白检查与干净导出通过。137 项 Python 离线回归（92.745 秒）与 9 项 PowerShell 离线检查通过。使用私有核验脚本的独立输出目录运行，两类 ZIP 各构建两次字节一致，隔离安装、清单和 SHA256SUMS 通过。基础包 SHA256 为 f9cee1a3f8709dc7fb242492b4443a74406e5115c379a53004ae119f117742af，增强包为 0800b945805c9dfea35da07d81749e6d00e6103602baa2d783ffe41773dd9181。各包与原版仅两份插件清单及 SESSION_RELAY_FILES.json 不同，独立安装脚本逐字节未变。
- 原包和工作区旧来源均保留。备份工作区清单后，唯一变动为会话交接的来源路径追加文件清单摘要前缀 -40c92c83623d。新来源通过严格检查且全部 24 个文件与详情修订包一致。切换后首次核对，部署的 manifests_match_source 为 true，缓存的该字段和 matching_cache_found 为 false。稍后使用 --marketplace-root 与 --project 各自复查，两项均变为 true。唯一缓存的 24 个文件逐字节匹配修订包，原来源的 24 个文件仍逐字节匹配原包。未确定缓存刷新原因。旧测试市场仍为 no-catalog。未直接操作缓存、代装、改用户配置或信任。
- 通过官方本地市场详情入口打开「会话交接」。最初读取无可见边界的控件时，坐标整数转换失败，去掉该转换后只读核验通过。真实页面内「开发者」「类别」「版本」同行值依次是 cxyqiyue、Productivity、0.2.13。「网站」行有可用的跳转图标，介绍末尾有可用的「仓库 ↗」文字链接。两个超链接控件的目标分别匹配开发者博客和 GitHub 项目。页面还显示「立即试用」及「在设置中管理」。未点击外链，未验证实际浏览器窗口或刷新后从「已安装」重新进入的效果。当前客户端没有独立的仓库信息行。
- 项目和工作区合计仍只观察到 PreToolUse、PostToolUse、PostModelRequest、UserPromptSubmit、Stop 和 SessionEnd。未观察到 SessionStart 或 PreCompact。缓存变化前后两次检查中当前项目计数停在 56，不能据已有记录推断刷新后的事件投递或信任状态。未注入事件。参考已有的 [SessionEnd](https://learn.chatgpt.com/docs/hooks#sessionend) 与[新会话链接](https://learn.chatgpt.com/docs/reference/commands)核验记录，结束通知和预填均无法证明源会话不可恢复和全部在途工作退出。现有工具也无法向唯一新会话私密投递凭证。未开启真实派发、验证设置继承或在线下载安装，未提交、推送或发布。

## 0.2.13 已安装详情与同名测试市场（P48，2026-12-31）

- 用户复核旧入口仍显示 Session Relay 0.2.1。仅核对本机安装事件，12 月 30 日旧安装来自 desktop-validation 测试市场，12 月 31 日卸载后在工作区市场安装成功。两者仍在桌面项目根列表中，测试根排在工作区之前。旧来源的 20 个文件与 0.2.1 本地增强 ZIP 对应，新来源和唯一缓存的 24 个文件逐字节匹配 0.2.13 增强 ZIP。当前会话由宿主提供新版技能。旧来源的英文名称、版本和署名与旧页面相符。无法从排序单独证明某次详情实际选择的路径。
- 原测试清单仅提供这个插件，核验摘要后改名为 marketplace.json.0.2.1-disabled。备份内容、工作区清单、项目配置、用户配置散列复核通过，未改旧包或安装缓存。两种 review_desktop.py 入口均通过。显式检查额外根，原测试根与开发仓库均为 no-catalog，工作区与唯一安装缓存匹配。按插件标识打开未观察到可确认的详情。通过工作区清单绝对路径打开的文档显示「会话交接」、0.2.13、cxyqiyue、「立即试用」和「在设置中管理」。未代操作控件。用户停用旧来源前从「已安装」确认 Session Relay 0.2.1，停用后再次从「插件 → 已安装」进入详情，确认显示「会话交接 0.2.13，cxyqiyue」。本次显示问题已验收，未要求重启。
- 确认现有项目已配置、父工作区匹配且无转移和封存后，仅通过安装副本的 configure --bind-current 绑定当前开发会话，路由从 false 变为 true。工作区计数保留在 35，项目计数继续增长，未迁移。项目内当前会话有 PreToolUse、PostToolUse、PostModelRequest，绑定前工作区还记录 UserPromptSubmit。合看项目与工作区本版原生观察记录另有 Stop 与 SessionEnd。尚未观察到 SessionStart 和 PreCompact。没有注入事件。现有宿主能力仍无法证实旧会话禁止恢复、后台任务完全清退和私密唯一派发，未开启自动接管。
- 测试守卫下运行 test_deployment.py 的 review 和 check_other_markets 筛选，5 项通过。python -B .session-relay/validate_candidate.py --test-only 独立候选索引、历史扫描、空白检查及干净导出通过，135 项 Python 离线回归通过（86.812 秒），9 项 PowerShell 离线检查通过。另在临时目录对两种包各重复构建两次，逐字节匹配原 0.2.13 受测 ZIP 和独立安装脚本，隔离安装与严格清单验证通过，未替换既有产物。未提交、推送或发布。

## 0.2.13 开发者署名与已安装副本核对（2026-12-31，本地候选）

### 客户端安装后的复核

- 用户反馈从 0.2.13 详情点击「立即试用」后仍显示 0.2.1。先前已安装的确为旧包。随后两次检查缓存为空、此插件启用项不再存在。仅在这个状态变化后重新打开经核验的本地详情，未触发安装操作。下一次检查中 Codex 已启用该插件，唯一缓存已变为 0.2.13。恰在此次检查，设置来源的详情仍显示 Session Relay、0.2.1 和旧开发者。两次复核没有发现第二份启用条目或第二个版本缓存。无法从本地副本判断客户端具体用哪个来源填充了旧页面。
- 0.2.13 缓存全部 24 个文件与受测部署逐字节一致，标准作者和展示署名均匹配。已安装脚本 validate 和 status --current 通过。未模拟事件，当前项目出现 PreToolUse、PostToolUse 和 PostModelRequest，计数由 1 增至 7，父目录旧计数停在 47。其余五类尚无当前版本的实测记录。用户不需要再卸载或绑定项目。开发目录下的历史 desktop-validation 本地测试市场仍有同名条目指向 0.2.1。它和两个旧包的内置市场能解释同名资料的来源之一，但没有证据证明客户端选择了其中任何一条。未改动旧目录或清单。
- 为本机生成仅打开插件详情的快捷方式，位于已忽略的私有目录，不写入发行物。核验链接内容和 Git 忽略状态。初次生成因字符串换行导致 Python SyntaxError，未写文件，改用正确转义后通过。新增文档前一次 --scan-only 通过。正常更新后仍待确认客户端已安装页是否持久刷新。本次未操作客户端安装、启用、信任或卸载控件。自动接管与发布仍受阻。

### 构建与安装前的检查

- 交接校验通过，真实暂存区为空。用户确认 0.2.1 来自「已安装」。父目录市场在 10:02:11 更新为 0.2.12，Codex 桌面进程在 10:13:36 启动。当前技能路径及仅有的缓存目录指向 0.2.1，含四类事件。缓存与原 0.2.1 增强 ZIP、父目录来源与原 0.2.12 增强 ZIP 分别逐文件一致。用户确已重启，使用中的旧版没有随来源更新。无法确定客户端启动时实际选取的市场路径。
- 已配置项目指向当前父目录，未见转移或封存，自动开关均关闭，阈值 95。原 0.2.12 部署执行 status --current 后以 configure --bind-current 仅绑定当前身份。路由从 false 变为 true，项目配置未变，父目录计数 7、12、22，目标项目无计数和事件。此项仅用于开发验证，日常安装或更新不需要绑定。
- 六项定向离线测试全部通过。更新指南后运行 python -B .session-relay/validate_candidate.py，独立候选索引、可达历史检查、空白检查、干净导出、134 项 Python 断网测试（71.933 秒）、9 项 PowerShell 离线检查全部通过。两种包各构建两次结果一致，干净安装后严格核验通过。基础包 22 项另含清单，增强包 23 项另含清单。两包的标准作者、两份展示署名、Python 包作者均为 cxyqiyue。两种下载通道使用测试替身，未访问在线发行包。
- SHA256 校验通过。基础包 474a176609823ea84b3771b54450ff24bcad0a86f2256d21b1859f8bda32f4cb，增强包 f207f8d1d9f681d2fdfbdd8899f190bb8a7c37d0c36f695a2d97046dc2f5ae91，独立脚本 21d3152f72d47dbb7c3948439d09563b05d0480066d050561317ef76fcbb3341。
- 从受测增强 ZIP 临时解压并验证，执行包内 scripts/install.py --bundle BUNDLE_DIR --workspace MARKET_ROOT --replace-entry。父目录清单只改变本插件来源，备份与原文件一致。新旧版本目录各 24 个文件均与对应 ZIP 一致。用户配置和项目配置逐字节未变。未添加用户级市场、安装旧版或修改命令信任。
- 以原插件标识请求官方安装入口一次，未观察到新版安装确认或缓存变化。使用本地市场路径打开官方详情一次，只读核对「会话交接」、0.2.13、开发者 cxyqiyue 和三段中文介绍，可见「更多操作」「立即试用」「在设置中管理」。未调用任何控件。python -B scripts/review_desktop.py --marketplace-root MARKET_ROOT --cache-root CACHE_ROOT 与 --project 模式均确认来源署名匹配，缓存仅 0.2.1。项目路由正确，暂无新版事件。该页面仅证明来源展示正确。未执行自动发送、归档、提交、推送或发布。

## 0.2.12 中文版与客户端版本复核（2026-12-31，未发布）

- 0.2.11 父工作区来源的 24 个文件与原增强包一致。当前身份首次核对路由为 false。确认已有项目绑定配置、父工作区及执行权后使用已验证版本的 configure --bind-current，路由变为 true，项目配置未改。父工作区旧计数由 10 继续增加，项目计数仍为空。用户确认已安装处显示 0.2.1。本机缓存只有 0.2.1，两个清单与文件目录一致，只有四类事件。没有更改客户端缓存、信任或历史计数。
- 新增 scripts/review_desktop.py 区别部署、缓存和当前身份的两处记录。仅在临时项目做模型请求格式、失败重试、去重、无标识兼容、输入量边界和只读缓存检查。中文改动前 python -B .session-relay/validate_candidate.py --test-only 通过干净导出的 131 项 Python 和 9 项 PowerShell 离线检查。公开命令输入定义要求 request_id，不能据概要页省略该字段推断其不存在。
- 用户要求插件说明全部中文。0.2.12 的两份展示清单、随包指南、技能及命令提示已更新。五项定向检查通过。python -B .session-relay/validate_candidate.py 的独立候选索引、可达历史、空白检查、干净导出、132 项断网 Python 回归（64.710 秒）和 9 项 PowerShell 离线检查通过。两包各构建两次结果相同，解压、隔离安装、清单及独立脚本散列通过。基础包 22 个文件另含清单，SHA256 为 3217e8f84b3bbf986352d433ec2b8c47e64fc2cf6e4448fecbe06142ba7fd540。增强包 23 个文件另含清单，SHA256 为 a12c11d22b6c8d8b63ac3284c4c4a81d0482f5db04f163136c95cb02df750ffa。
- 从受测增强包临时解压运行 scripts/install.py --bundle BUNDLE_DIR --workspace TARGET_WORKSPACE --replace-entry --open。只更新原父工作区本插件来源。备份、原目录、配置、增强包全部文件和注册差异核验通过。桌面链接已派发。只读核对本地来源详情页显示「会话交接」、0.2.12、中文开发者和三段中文说明。未操作任何界面控件。用户随后反馈仍显示旧版或有报错，尚无具体报错。最后一次检查仍只见 0.2.1 缓存，项目没有 0.2.12 事件记录。未安装、未改信任、未重启客户端、未执行自动发送或归档，未提交、推送或发布。
- [本地插件更新说明](https://developers.openai.com/plugins/build/plugins.md)要求更新市场条目指向的文件后重启客户端。完整退出会打断当前开发，留待用户保存工作并正常重启后再次检查。未证实重启会解决此机器上的版本差异。新版实际加载、事件信任、源会话不可恢复、在途任务清理及真实唯一接管仍待验证。

## 0.2.11 来源隔离、观察记录、领取顺序与恢复检查（未发布）

### P45 续审与 P46 工作区注册（2026-12-31）

- 接续先校验项目 HANDOFF，核对原 0.2.10 部署全部文件与 ZIP 一致。当前可见的正常插件缓存和技能目录只有 0.2.1，与上一轮不同，未改写或删除。两份 0.2.11 ZIP 及独立脚本的 SHA256SUMS 核验通过，包内路径集合和逐文件散列均通过。补做 python -B .session-relay/validate_candidate.py --scan-only，独立候选索引、可达历史和 cached diff --check 通过，真实暂存区未变。
- 从原 0.2.11 增强 ZIP 临时解压后运行包内 scripts/install.py --bundle BUNDLE_DIR --workspace TARGET_WORKSPACE --replace-entry --open。返回 local-marketplace-ready-client-install-and-trust-required 和 desktop_review=dispatched。正常父工作区部署通过 verify，23 个文件及 inventory 与原包全部一致，旧版 24 个文件逐字节未变。原 catalog 备份一致，只替换该插件的 source 并补足 ON_INSTALL 及 Productivity。只读 UI Automation 匹配可见的中文插件名称与 0.2.11 版本，未调用控件。
- 本次新身份未映射。核对项目 opt-in、父工作区与执行权后从已校验的部署运行 configure --bind-current，返回 current_session_bound=true，项目配置逐字节未变，阈值 95，自动偏好均关闭。status --current 的路由从 false 变为 true，counter=null、observed_events=[]、trigger=null，transfer.phase=none。未迁移历史计数。打开详情页后的复查仍仅见缓存 0.2.1，enabled=true，七类事件有本地信任散列记录。未确认 0.2.11 正常安装、信任或事件投递。
- 本次可读取公开 hooks、桌面命令和插件文档。只读核对本机 26.1218.14179.0 的内嵌命令 schema，确认 SessionStart 来源含 resume、compact，输出含 additionalContext、continue、stopReason，PreCompact 输出含 continue、stopReason。六类执行检查所用顶层字段均出现在对应 schema 中。SessionEnd 输入的 reason 仅有 other，无法区分退出原因。此处只检查字段，未构造真实事件，无法据此确认宿主执行或停止行为。现有公开入口与工具未提供可信的不可恢复终止、独立清退及私密交付接口，保持自动派发和生产发布阻断。
- 此次只更新审查和验证记录、准备正常来源及精确路由。未改运行代码、重建、升版、代装、修改信任、发送、归档、提交、推送或发布。以下为此前构建阶段的记录。

### 构建阶段

- 本机旧缓存的 0.2.10 运行代码与受测部署规范换行后一致，额外包含 .git、HANDOFF.md、.session-relay、dist 等独立副本。未读取这些副本正文。父工作区和源码原有同名注册，已移除源码注册。插件已启用，原有七类 hooks 有信任记录但键中不含版本。当前身份路由正确，无计数，不能从既有记录推断当前命令已运行。源码 status --current 返回当前版本 0.2.11、workspace_routes_to_project=true、counter=null、observed_events=[]，未启动客户端验收。
- P42–P44 运行 python -B .session-relay/validate_candidate.py --test-only，125 项 Python 断网回归（61.423 秒）与 9 项 PowerShell 离线检查通过。增加 SessionStart 后首轮 127 项中两项报 UnboundLocalError: cannot access local variable 'directory' where it is not associated with a value（58.263 秒）。已更名局部变量并保留回归。
- 修正后 python -B .session-relay/validate_candidate.py 完整通过。独立候选索引、全部可达历史扫描与 cached diff --check 通过，干净导出 127 项断网回归全部通过（56.126 秒），PowerShell 7 的 9 项离线检查通过。两包各重复构建逐字节相同，解压、隔离安装、完整清单校验通过。产物在 dist/0.2.11-local-only/，portable 22 文件另含 inventory，SHA256=8a6c9129f5fb797b3a6799c1217347e7e59526d0b16ccafb4985d50ed72b9496；codex-local 23 文件另含 inventory，SHA256=9c69596b5f6e7ee095a90d696d80a9245744fca2815db8c6971f11f0230c2fc2。另有独立安装器和 SHA256SUMS。未向正常父工作区注册 0.2.11、未实机安装信任、未自动发送或归档，未提交、推送或发布。
- 公开文档的本地直连补充核对遇到 hooks 超时、插件页 HTTP 403。命令 hooks 的实际执行、SessionStart 在本机的停止语义、旧会话不可恢复、在途任务清退和真实自动接管均未验收。历史版本验证不替代本版本实测。

## 0.2.10 在线工作区路径修复（未发布）

P41 后续只读验收：正常缓存与宿主技能已变为 0.2.10；预期 23 项文件均存在，22 项与受测部署按规范换行后一致，唯一 README 差异恰等于仓库开发 README。两份 manifest=0.2.10、SessionEnd=3，全部运行代码一致；无 inventory，不称完整缓存 verify。当前宿主身份路由正确，但项目及父工作区均无该身份计数，真实命令 hooks 与超时提示尚未验收；未把其他历史计数归给当前会话。只读 UI 未定位明确的信任状态，已仅询问用户 hooks 信任/报错状态，未要求再次安装、未改信任或注入事件。

本节后续实机审阅准备：用户再次要求继续后，按 P40 的只读复审/自审，复核最终增强 ZIP 散列不变。从最终 ZIP 临时解压校验后，调用包内离线注册器在原已指定父工作区创建 0.2.10 新不可变目录及正常 marketplace 审阅来源，23 文件 inventory 与原包一致。catalog 只替换本插件 source，原目录、配置和备份逐项核验通过；官方详情页派发成功。随后只读 UI Automation 实际匹配中文 Document/Text 名称与 0.2.10 版本，未调用任何控件。正常安装和 hooks 信任仍需用户在客户端完成，已发出操作请求；未收到完成确认前不称实际安装通过。本次准备不改变下述受测源码及产物散列，仍无真实源终止/清退/自动接管。

P40 还使用受测 0.2.10 正式绑定实现，为当前宿主提供的身份建立精确项目映射，返回 current_session_bound=true，项目配置逐字节保持，自动偏好关闭、阈值 95。后续只读路由检查为 true、transfer.phase=none；当前会话计数状态未出现，0.2.10 缓存尚不存在，没有安装/信任完成确认。这些结果不能代替真实 hooks 验收。首次只按 Codex 进程名定位未找到窗口，核对产品元数据后确认进程名为 ChatGPT、产品为 Codex；私有检查按产品名筛选后才得到上述正常详情页证据，没有使用坐标或调用控件。

接续时唯一 HANDOFF 校验通过，先按 P39 完成只读复审与自审，再修改独立在线脚本。新增 workspace_path 保留原路径身份，下载前检查叶节点与全部祖先的 lstat，拒绝符号链接、Windows reparse 标志、父路径跳转及无效目录；调用离线注册器前再检查。没有改写缓存、安装插件或更改信任。

- 在线安装器 20 项断网定向回归通过（10.461 秒）；真实符号链接及 Windows junction 均执行通过，没有跳过。另覆盖模拟重解析属性、不可读祖先、无效目录、下载后路径变化和相对路径原样传给离线注册器。
- 首次干净导出 116 项中 115 项通过，仅新导入 stat 被本地模块白名单拒绝（54.908 秒）；为纯本地标准库补充 stat，网络和应用进程守卫保持原样。三项 PublicationTests 均通过，上轮 Windows 空值环境导致的 Git init 故障未再出现。
- 修正后 python .session-relay/validate_candidate.py --test-only：完整候选索引及可达历史扫描、cached diff --check 和干净导出通过；116 项 Python 断网测试全部通过（54.865 秒），PowerShell 7 的 9 项内存替身检查通过。此时源码仍 0.2.9，随后统一 0.2.10，以避开已缓存的同版本中途快照。
- 最终 0.2.10 执行 python .session-relay/validate_candidate.py：再次从独立索引干净导出，完整 116 项 Python 断网测试通过（62.808 秒），PowerShell 7 的 9 项检查通过；完整候选及可达历史扫描、cached diff --check 通过。两种 ZIP 各重复构建逐字节一致，解压后安装到隔离临时目录并校验 inventory 通过：portable 22 文件、codex-local 23 文件，各另含 inventory 自身。隔离安装不是实际客户端部署。
- 最终产物 dist/0.2.10-local-only/：portable SHA256=36e7b87ad510c44ad6a6c89e1e6b20e645bdf1d2617660f842e522d5eb953999；codex-local SHA256=d3845eb9e8db54b32d1fa08d132d3f5df86c714840362c032781e4e74e444ada；独立 install_online.py SHA256=e192bb42f172c1f36d4efdd8bd5a2760e285393c57f68fb31b324612c20ee236。随后直接核对最终 SHA256SUMS 三项、包内文件数、无交接和状态、portable 不带 hooks、增强包 SessionEnd=3、独立脚本与源码规范换行后一致，并从仓库外临时目录执行该产物 --help，均通过。
- 只读核对缓存 0.2.9：无 inventory，两份 manifest/hooks 配置与版本变更前源码一致，hooks.py、production.py、cli.py 及新在线脚本不同。没有将缓存目录视为最终源码加载证明。
- Python pathlib/os 官方文档请求成功；hooks 文档 20 秒超时、命令文档 15 秒超时、插件文档返回 403。当前工具未提供可信的源终止、不可恢复及在途清退接口；没有上游探针、真实源归档或自动派发，完整自动接管仍阻断生产发布。
- P39 阶段未向实际工作区注册或部署候选；后续 P40 的真实本地审阅准备见本节开头。两个阶段均未代用户安装客户端插件、改 trust、提交、推送或发布 Release。完整自动接管仍未完成，不将本地产物和离线回归称为生产可用。

## 0.2.9 接续与 SessionEnd 修正（未发布）

- 源码SessionEnd从5改为3秒，构建和解压包回归覆盖。初始缓存0.2.8后来消失，当前0.2.9缓存timeout也是3，但三项运行模块与最终源码不一致，无inventory，不能声称完整加载或提示已消失。没有执行安装或改信任。
- 在线安装器14项断网定向通过（7.743秒），包括两个明确通道模拟下载真实本地产物并执行真实离线注册器。绑定8项通过（1.576秒）；源码test_relay.py的42项通过（13.054秒）；PublicationTests独立3项通过（7.567秒）。
- PowerShell7取得官方Agent Plugins 1.0.0完整schema，对源码plugin.json执行Test-Json返回True。不等于实际客户端兼容验收。
- 首次候选扫描拦截虚构凭据URL负例，拆开构造后未放宽扫描；两次独立索引/可达历史扫描和干净导出通过。完整110项第一次108通过/2errors（49.244秒），第二次108通过/2failures（47.287秒）。原样stderr：error: missing config value GIT_CONFIG_VALUE_0 / fatal: unable to parse command-line config。
- 已定位为绑定测试恢复Windows原生空值环境的问题，改用整个environ引用的普通dict替身。随后同进程先绑定后发布的11项断网联合回归全部通过（9.539秒）；最后修改后完整干净110项和本轮PowerShell9项尚未重跑。
- 真实configure --bind-current成功，偏好仍关闭；缓存路由只读可解析映射。steps5/due=false仅快照，不证明绑定后有新事件。未注入事件、归档或派发。
- git diff --check通过，真实索引为空，AGENTS/DEVELOPMENT未改，HANDOFF/状态/dist不跟踪。未生成最终dist/0.2.9-local-only、未部署、未提交推送或Release。在线workspace提前resolve的链接边界、缓存快照不一致和真实源终止/在途清退仍阻断验收。


## 0.2.8 客户端契约修复与真实 hooks 验证准备

用户要求继续直至生产使用。本轮公开网页读取实际超时，已纠正“本轮读取成功”的不准确表述。为核实接口，只读检查正常安装的 Codex 程序资源：客户端包版本 26.1218.14179.0，主程序产品版本 159.0.8154.113；未执行 CLI、App Server 或任何账户/模型/线程查询，也未读取用户聊天库或登录材料。

内嵌输出 schema 与语义错误文本确认 PreToolUse 不支持 continue:false、stopReason，支持 permissionDecision:deny 且必须有非空 permissionDecisionReason。0.2.8 新增 hooks.execution_denied 按事件输出；UserPromptSubmit 使用 decision:block 与 reason，Stop 保持 continue:false，诊断事件不冒充强制拒绝。18 项 lifecycle 定向回归通过（8.214 秒）。

同一客户端识别 Agent Plugins 1.0.0 schema 与 com.openai 扩展，路径类型提示要求 ./ 前缀。源码根 manifest 迁移到标准 schema/机器 name/技能目录及扩展；原生 manifest 显式注册 hooks。唯一配置从 integrations/codex/hooks.json 移到 hooks/hooks.json，解决源码安装没有约定文件且没有注册的问题。增强包保留注册；portable 构建移除两个 manifest 的 hooks 注册，不产生悬空路径。hooks 命令优先使用本机 hooks 配置出现的 CLAUDE_PLUGIN_ROOT，并保留 PLUGIN_ROOT 回退；测试隔离宿主变量，真实启动解压包命令验证两种情况。完整公开 schema 复核与客户端生效仍待验收，不能将本地字段契约称为完整官方格式通过。

实际验证：

- python .session-relay/validate_candidate.py --test-only：独立候选索引/全部可达历史 preflight、cached diff --check 通过；干净导出断网 88 项 Python 测试通过（40.865 秒），PowerShell 7 的 9 项内存替身检查通过。
- 文档统一 0.2.8 后，python .session-relay/validate_candidate.py --package-only：再次完整候选/历史扫描和干净导出，两种 ZIP 重复构建字节一致；解压安装和完整清单通过，portable 21 文件、codex-local 22 文件（另有 inventory 自身）。
- 产物 dist/0.2.8-local-only/：portable SHA256=21b1befd57535d149b101a3557a7e5ed4b032d2d5f6e13de0cfc1ec672054cb5；codex-local SHA256=ff77747bb0e384047ddf9e563aa134d09ad79ec69bb7899f42965cfec5dec4a7。
- 从最终增强 ZIP 向已指定父工作区部署 0.2.8 新不可变目录并更新本地 marketplace；部署后 22 文件校验通过。旧目录保留，catalog 自动备份；未更改客户端安装或 trust，未启用自动发送。这是正常审阅准备，不是已安装或生产发布。
- 当前输入区 source_has_draft=true、设置可读，只报告布尔值；未读取正文、清除草稿或自动打开详情页。已通过异步问题请求用户正常安装/信任 0.2.8，等待外部动作，不能按时间推断批准。

本轮当前任务 UI 元素有两个同前缀聊天行，均有可 Invoke 的归档聊天按钮；标题有 ExpandCollapse 无 Invoke。AutomationId/HelpText 没有匹配宿主线程 ID，ItemStatus 为空。标题 Invoke 曾返回不支持模式；随后仅按实际支持模式 Expand/Collapse，未找到匹配的归档 MenuItem。未调用任何归档或发送动作。标题重复、源身份未可信绑定，以及缺少独立在途任务清退证据，继续阻断自动源终止适配器。没有生产调用 verify_shutdown/dispatch_once 的实现；未将测试证明当作真实证明。

## 0.2.7 交接协议与唯一接管（完整自动化仍未完成）

用户指出：0.2.6 在补充旧会话必须完全结束之后直接关闭自动入口、要求人工接续，没有完成自动化目标。本轮据 DEVELOPMENT.md 先只读审查并记录 P31/P32 和实施范围，再开发。当前没有经过真实验证的宿主终止、在途任务清退及不可恢复适配器，完整自动交接仍阻断；本轮没有真实派发、部署、代装或修改 trust，没有提交推送。

实现：新增 lifecycle.py 的持久交接状态机、跨代源封存、项目锁、严格状态校验、清退适配边界、派发前持久预留及目标唯一领取。Stop 不再调用 open_once，改为封存源并返回 continue:false；SessionEnd 只记结束，不默认清退完成。新增 PreToolUse/SessionEnd 配置；已知执行入口检查失败时拒绝继续，诊断失败不创建续行循环。UserPromptSubmit 在校验原绑定后领取，避免先消耗其他项目绑定会话的凭证。领取可在发送器内部同步完成，迟到回执不能覆盖成功领取。源封存写入成功、交接状态写入失败时，整个项目进入 recovery-required，禁止其他会话接管或自动重建。

0.2.7 版本在两个 manifest、pyproject.toml 与 __init__.py 一致。技能、README、插件说明、安装和兼容文档统一中文边界，移除当前可实际自动发送及默认要求人工新建的矛盾说明。正式 automatic 入口仍报告缺少宿主适配器；不提供 CLI 注入清退证书，不绕过入口使用内部 UI 原型。

真实运行结果：

- 定向 python -m unittest discover -s tests -p test_lifecycle.py -v：初始 16 项通过（4.914 秒）。
- 首次 python .session-relay/validate_candidate.py --test-only：独立候选索引及可达历史扫描、cached diff --check 通过；干净导出断网 85 项通过（36.070 秒）；PowerShell 7 的 9 项生产脚本内存替身检查通过。
- 复查发现部分写入后项目未整体拒绝的边界，记录方案后修正并增加项目凭证隔离、绑定冲突不消耗领取及磁盘失败保护。
- 最终 python .session-relay/validate_candidate.py：完整候选索引/可达历史扫描、cached diff --check 通过；干净导出 87 项断网测试通过（39.361 秒）；PowerShell 7 的 9 项离线检查通过。两类 ZIP 各重复构建字节一致，解压后独立目录安装和严格清单校验通过，portable 21 文件、codex-local 22 文件（另含 inventory 自身）。真实索引保持为空，AGENTS.md、DEVELOPMENT.md 与 HEAD 无差异。
- 产物仅在忽略目录 dist/0.2.7-local-only/，未部署：portable SHA256=f14859ff7a4ae3b957d1828c2c3c95be96df95bd6baa99bc24f7d1e4ccbba78c；codex-local SHA256=dfee1ba1d5715cf38e7cfac9c05bf8dc2f2f97f33c9f9491d0067e39f3d5632f。
- 本轮只读 status：项目 auto-open/auto-send 仍关闭、project_bound=true、阈值 95；真实 sessions=[]、transfer.phase=none。既有摘要 7a69fff44c67234270f905c8bd9f5aa8e5472e51c96548df61f567d160d424ce 的 UI 收据当前显示 sent-observed，与旧交接中的不确定记录不同；未更改它，也不能由该值推出旧源已结束、由谁发送或本轮自动接管成功。
- 公开官方文档请求本轮失败（HttpRequestException / HttpResponseException），没有以其他上游探针替代。SessionEnd/共同停止字段沿用既有记录，只测本地输出，不能称本轮官方复核或真实宿主通过。P30 manifest 兼容仍待复核。

本地协议测试不证明真实宿主结束了线程或清退了进程。当前工具目录未提供结束/归档线程接口，局部 hooks 不能覆盖全部执行路径；尚无生产适配器调用 verify_shutdown 或 dispatch_once。这是完整自动化的具体剩余工作，安全暂停不是最终交付。

## 0.2.6 未发布安全整改与中文说明

用户因英文插件说明返回，未确认安装或信任 0.2.5；随后要求自动交接成功后旧会话必须完全结束，禁止新旧会话同时开发。两个 manifest 的描述、原生展示名称/短说明/长说明/维护者及技能正文已改为中文。正式 open_once 的自动发送入口一律拒绝，status 明确 automatic_send=false；当前项目 auto-open/auto-send 均已关闭。内部 UI 原型只保留离线回归用途，技能禁止绕过正式入口实际发送。

本轮 python .session-relay/validate_candidate.py --test-only：独立索引完整候选/可达历史扫描和 diff --check 通过，干净导出 69 项断网测试全部通过（34.008 秒），PowerShell 7 的 9 项生产脚本离线检查通过。新增回归证明显式自动请求也不调用 UI、不派发 URL、不写发送收据。原 AGENTS.md、DEVELOPMENT.md 与真实索引保留；没有构建、部署或发布 0.2.6 包，未提交推送。

这是安全暂停，并非完整自动交接实现。当前没有可验证的源会话终止与在途工作清退协议；PreToolUse 不是完整强制边界，PreModelRequest 不能阻止请求。最新官方插件文档还出现 manifest/extensions 格式变化，现有结构测试仍基于旧格式，须继续整改。未解除这些阻断前，不再自动发送真实交接或让用户安装新的候选包。旧 0.2.5 的包、父工作区部署和审阅页显示记录保留为历史，不视作满足新要求。

## 0.2.5 发送确认修复与实际接续复核

本次接续首先完整读取项目规则和唯一交接，规范化文本摘要一致；随后执行源码 status 及已知技能路径的 validate --expected-digest。该交接的 desktop-ui 收据为 automatic-blocked-or-uncertain、dispatch_started=true。本接续会话已存在，未再次发送、未改写旧收据；现有证据不能证明旧自动发送完全成功。项目与父工作区仍无真实 hooks 计数或绑定。宿主技能缓存路径已标为 0.2.4，但缺少 inventory 和 hooks/hooks.json，不能冒称增强包已正常安装或信任。

代码复核发现旧确认循环在发送后仍按完整原提示匹配输入框，因而无法识别清空后的同一输入框。0.2.5 的 ComposerMatches/ObserveSend 保留发送前全文校验，发送后核对原输入框 RuntimeId、可见性及可见设置，确认空白才返回 sent-observed。其他草稿、替换或歧义输入框、未知身份和设置变化均不确认，不自动重试。

验证结果：

- python -m unittest discover -s tests -p test_ui.py -v：11 项通过（1.817 秒）。
- python .session-relay/validate_candidate.py：独立索引干净导出，68 项断网测试通过（37.482 秒）；PowerShell 7 执行 tests/test_windows_ui.ps1 的 9 项检查通过。该脚本直接加载生产 PowerShell 函数和入口，只替换窗口数据源为内存对象，不访问真实窗口或派发消息。CI 已加入 Windows 专用步骤，未宣称在线跑过。
- 上述完整命令在额外验证系统 Windows PowerShell 时停止：脚本未签名，执行策略返回 UnauthorizedAccess。没有更改或绕过策略；此回退仍未验证，不影响已通过的 PowerShell 7 检查。
- 随后仅恢复未完成步骤：python .session-relay/validate_candidate.py --package-only，再次完成全候选索引/可达历史扫描、diff --check 和干净导出；两种 ZIP 各重复构建字节一致，解压、独立目录安装及 inventory 校验通过（portable 20 文件，codex-local 21 文件）。真实索引仍为空，AGENTS.md 与 DEVELOPMENT.md 未变，唯一交接摘要未变。

产物为 dist/0.2.5-local-only/：portable SHA256=9514bbe8085f3384f2e9bcdf7ff362e80fbc719f939836fe537fa17a20b03906；codex-local SHA256=e7073bc11e495c4078a2a7e781c381b266c6e86ddffa9ca782dc2121949aea88。旧版本目录与产物保留。真实 UI 只读 snapshot 曾确认 6.1 Sol / 极高、完全访问；一次界面检查因设置 schema 不可用被拒绝，未派发，后续原始有界 snapshot 返回上述设置且提示源草稿存在，未读取其正文或更改草稿。这些只读结果与离线回归都不能替代新的真实自动发送、正常安装信任和宿主事件验收。仍未提交或推送。

本轮已从最终 ZIP 向已指定父工作区部署 0.2.5 不可变目录并更新本地 marketplace，部署后 21 文件校验通过；旧目录、客户端缓存和信任配置未改。已派发官方插件详情入口，随后 UI Automation 仅按精确产品标签查找，确认可见 Session Relay（Document/Text）及 0.2.5（Text）。用户尚需通过正常客户端完成安装与 hooks 审阅信任；页面显示不等于已经安装。

## 0.2.4 空富文本误判的实际修复

用户已处理草稿后，0.2.3 实际交接仍在派发前停止。只读核对证实输入长度 1，WhitespaceOnly=true；没有修改或清空用户文本。0.2.4 将源草稿判断和发送后空框确认改为 Trim 后长度。真实 snapshot 随即返回 source_has_draft=false，源模型/推理 6.1 Sol / 极高、权限完全访问，其他输入区选项为空。

0.2.4 从独立候选索引干净导出运行 68 项断网测试，全部通过（32.657 秒）；完整候选/历史 preflight 和 diff --check 通过。两类 ZIP 可重复构建、解压安装和完整清单校验通过，portable 20 文件、codex-local 21 文件。产物在 dist/0.2.4-local-only/，SHA256：portable b1be991b8e24d8b14f3223ccba813c234e52d00c4ec04cbe09374d647af24219，codex-local 375f8626e8667b4f93d5bb4ccbe0d3dcf8d364bb597040005902c09700fd6d3e。

已准备父工作区 0.2.4 不可变部署及 marketplace，旧 0.2.3 保留；未打开详情页、未代用户安装/信任。当前真实自动接续结果看本地 desktop-ui 收据；不能将实际源设置读取成功描述为已经发送成功。真实 hooks、客户端升级和隐藏配置边界仍按下文记录。


## 0.2.3 路径恢复、父工作区与 Windows UI 候选

用户明确授权本地 Desktop 界面自动化，继续禁止主动查询上游 API。新增正斜杠路径及 workdir 267 精确路径回退、schema 3 的工作区/自动发送配置、Windows UI 设置核对及一次发送、UserPromptSubmit 精确项目绑定。无法确认原工作区时，按用户最新要求默认使用交接项目父目录；项目及唯一 HANDOFF 摘要不变。

最终通过 .session-relay/validate_candidate.py：从独立 Git 索引干净导出执行 68 项断网测试，全部通过（34.468 秒）；完整候选索引和可达历史扫描、cached diff --check 通过。真实索引保持不变。两类 ZIP 各重复构建，字节一致，解压、安装和完整清单校验通过（portable 20 文件，codex-local 21 文件，另有 inventory）。ZIP SHA256 分别为 754f704fa89403ab5e8476b378bbfefd7118d18a0848a880cf796c7a82dc5d15 和 4eea922def479042fbe455f84efd1d65aae7166b851a219223f5114fd675e5b4；产物在 dist/0.2.3-local-only/。

真实 UI 读取确认源模型/推理为 6.1 Sol / 极高，权限为完全访问，其他输入区选项为空；未读取或打印草稿正文。最初发现未发送草稿，未切换。用户已表示处理好，接下来仅进行本开发任务的实际接续，不额外发起模型探针。此次发送结果须以本地 desktop-ui 收据为准，不能把离线替身测试描述为真实发送成功。ExpandCollapse 虽被控件声明，实际展开/收起报状态错误；截图曾返回句柄无效，未使用坐标点击。

0.2.3 已向父工作区部署不可变版本目录并注册本地 marketplace，21 文件校验通过；源码项目已显式绑定，auto-open/auto-send 开启，工作区为父目录，阈值 95。没有打开插件详情页或更改客户端信任；当前技能缓存仍是 0.2.2，0.2.3 客户端升级及五个 hooks 的正常审阅信任尚待完成。源项目及父工作区尚无真实 hooks 会话计数证据。官方现行文档区分本地线程命令 hooks 与 cloud orchestration（后者仅 Global MCP），不能把没有事件直接归因于插件或冒称真实 hooks 通过。

未提交、未推送，原 AGENTS.md 与 DEVELOPMENT.md 保持不变。原始索引/历史扫描成功不解除真实 UI、hooks、隐藏设置继承等剩余生产阻断。


## 0.2.2 多项目保护开发中

用户已确认 0.2.1 新会话预填可见，并指出同一 workspace 多个项目残留同名 HANDOFF 的风险。0.2.2 已实现规范化项目目录/唯一文件/文本摘要绑定、validate --expected-digest、配置 schema 2 的显式 project_bound，以及安装不再隐式绑定项目。

python tests/run_offline.py：48 项通过（28.643 秒）。随后进一步要求自动打开必须显式 project_bound，并增强 Git 根场景回归；定向 unittest 1 项通过（0.120 秒）。当前尚未完成最终全测、干净 0.2.2 构建、文档同步和客户端升级。现有 dist/0.2.1-local-only 是历史受测包，不是 0.2.2 发布产物。实际已安装/信任的是 0.2.1；真实宿主事件到达仍待在安装后的正常新会话观察。详细接续步骤保存在本地 HANDOFF.md。

## 0.2.1 生产继续开发

公开官方文档现已可读取。新发现并修正标准 manifest 的 schema/id/技能路径和 extensions、hooks 诊断事件与模型上下文输出区分、当前新会话 route/path 参数；补充 workspace 本地 marketplace 注册、备份、冲突保护及显式打开官方本地插件页。安装不会修改客户端 enabled/trusted。

0.2.1 首轮 41 项通过（24.340 秒）；随后加入项目子目录边界和插件页流程，45 项通过（28.055 秒），均使用 python tests/run_offline.py。新增完整解压包 hook 本地进程生命周期测试后，干净索引导出中最终 46 项通过（33.271 秒）。

完整候选索引及可达历史 preflight --history、cached diff --check 均通过。两类 ZIP 从干净导出构建，各重复构建逐字节一致，并通过解压安装及完整 inventory 校验；无交接、运行状态或已移除上游模块。产物位于 dist/0.2.1-local-only/。上述 hook 生命周期是合成本地事件进程测试，不代表真实客户端事件到达。

已建立本地隔离验收 workspace 并执行真实 install --workspace --open，系统返回 dispatched。随后只读 UIAutomation 在桌面客户端匹配到 Document/Text 为 Session Relay、版本文本为 0.2.1，确认详情页实际显示；没有模拟点击或改信任。用户随后明确确认已安装 0.2.1 并完成 hooks 信任；本机客户端实际插件缓存中的 0.2.1 再次通过全部 19 文件 inventory 校验。

真实宿主事件状态在安装前启动的当前任务中暂未出现，不能以合成测试替代。当前官方新会话 URL 实际派发成功；用户确认新会话打开，但返回当前聊天后尚未明确确认 composer 预填。按用户再次要求显式重开草稿，保留自动派发收据，没有自动重试或发送。仍需在安装后的正常新会话继续本开发任务，观察宿主真实事件并完成预填确认，之后才可解除生产发布阻断。

以下 0.2.0 结果仅作为历史基线；其结构测试未发现现行文档兼容问题，不可作为 0.2.1 或生产发布的验收凭据。

## 0.2.0 历史基线

日期：2026-12-30。范围仅 Codex Desktop；遵循 DEVELOPMENT.md 的复审、自审、开发验证顺序。原 AGENTS.md 不变。

## 本次基线与结果

- 接续后先运行 `python -m unittest discover -s tests -v`：26 项通过（10.291 秒）。已移除上游命令和模块，未重跑历史 API 查询。
- 新增完整 bundle 校验、本地安装器和断网回归守卫；初次 33 项测试中 6 项因守卫未兼容 Windows 的 `subprocess.Popen` audit 参数格式失败，生产逻辑未发生网络调用。已修正参数解析，33 项通过后补充状态及 UUID 边界回归，最终 36 项全部通过（20.399 秒）。
- 公开官方文档重新核对受阻：插件开发页 HTTP 403，Codex 文档请求超时；没有以其他 API 或 Codex 命令代替查询。

## 验证命令

```sh
python tests/run_offline.py
python scripts/package.py --surface portable
python scripts/package.py --surface codex-local
python scripts/relay.py preflight --history
git diff --cached --check
```

断网守卫由测试 Python 及继承的 Python 子进程加载：拒绝 socket 事件、应用派发和非本地测试命令；只允许测试 Python 与限定的本地 Git 命令。另有生产/安装源码依赖检查及守卫自身回归。它不是操作系统网络沙箱，不能对任意外部程序提供网络隔离保证。

覆盖交接五节、隐私检查、原子写、输入边界、链接/reparse 拒绝、并发状态、去重与 Stop 防循环、项目配置、一次 Desktop 派发、无正文状态、构建可重复性、完整清单/散列/额外文件、干净解压执行、两包安装、拒绝覆盖、复制失败清理及发布历史扫描。所有 Desktop 派发测试使用替身，不打开实际客户端。

## 干净快照与产物实测

- 用独立临时 Git 索引纳入全部候选源码，不改变真实索引；`preflight --history` 检查该完整快照与全部可达历史，通过。`git diff --cached --check` 通过，原 AGENTS.md 和 DEVELOPMENT.md 与 HEAD 无差异。
- 从该索引完整导出到全新临时目录，执行 `python tests/run_offline.py`：36 项全部通过（16.587 秒）。不依赖工作区私有 helper、旧 wheel 或外部安装依赖。
- 从干净导出分别构建两种 ZIP，每种再次构建并逐字节比较，结果一致；解压、安装到新目录并校验成功。portable 校验 18 个清单文件，codex-local 为 19 个；另有 inventory 文件自身。
- 当前候选产物保存到忽略目录 `dist/0.2.0-local-only/`，与旧包隔离；包含两种 ZIP 和 SHA256SUMS。包内无 HANDOFF.md、运行状态、测试或历史 API 模块。散列清单用于传输完整性核对，不作为发布者签名。
- 所有候选改动仍未提交或推送；真实索引保持接续时状态。生产验收阻断项见下节。

## 生产发布关卡

真实 Desktop 本地加载、人工信任、hooks 事件及新会话预填闭环尚未通过。这些仍阻断完整生产验收和生产推送；本地测试通过不代表客户端安装已生效。没有启动模型或上游探针作为验证。

CI 配置覆盖 Windows/Linux、Python 3.10/3.13；本机使用 Windows/Python 3.15.3，不能把本地结果记为在线 CI 成功。

旧版本曾包含已移除的上游功能，其验证不适用于当前候选版本。不得发布遗留的 0.1 包或本地旧 wheel。当前产物必须重新从已审源码构建。最终提交、推送和远端 SHA 以实际发生记录为准。
