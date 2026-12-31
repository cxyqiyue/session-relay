# 会话交接

面向 **Codex Desktop** 的本地自动交接插件，开发者 **cxyqiyue**，当前正式版本 **0.2.22**。Windows 增强版在观察步数、单次输入量或压缩条件达到阈值后，请当前助手保存真实进度，校验通过后向新会话发送一次固定项目与摘要的接续任务。新会话领取当前交接代际，旧会话结束项目工作。

从干净机器开始请读 [完整安装教程](docs/INSTALLATION.md)。无需 pip 或第三方 Python 库。选择 **codex-local** 包才能获得本地事件命令。macOS 仅提供技能、校验与预填草稿；Windows UI 自动发送需要可访问的 Codex 窗口、明确绑定的项目和两个自动偏好。hooks 通道需要正常审阅和信任；未收到事件时，助手依技能执行交接。其他客户端不在支持范围内。

## 快速开始

[正式发布 v0.2.22](https://github.com/cxyqiyue/session-relay/releases/tag/v0.2.22)：[增强包](https://github.com/cxyqiyue/session-relay/releases/download/v0.2.22/session-relay-0.2.22-codex-local.zip)、[基础包](https://github.com/cxyqiyue/session-relay/releases/download/v0.2.22/session-relay-0.2.22-portable.zip)、[单文件安装器](https://github.com/cxyqiyue/session-relay/releases/download/v0.2.22/install_online.py)、[SHA256SUMS](https://github.com/cxyqiyue/session-relay/releases/download/v0.2.22/SHA256SUMS)。

先建立实际工作区，然后下载并核对安装器：

~~~powershell
Invoke-WebRequest -Uri "https://github.com/cxyqiyue/session-relay/releases/download/v0.2.22/install_online.py" -OutFile install_online.py
if ((Get-FileHash -Algorithm SHA256 -LiteralPath ./install_online.py).Hash.ToLowerInvariant() -ne "47ef75c9da306e9d782c8481bb50c3316095bb8ed6ad17624ff296f0e85827e5") { throw "安装器 SHA256 不符" }
python install_online.py --source github --version 0.2.22 --workspace C:/work
~~~

明确选择代理时，从 [gh-proxy 安装器](https://gh-proxy.com/https://github.com/cxyqiyue/session-relay/releases/download/v0.2.22/install_online.py) 取得脚本，核对相同散列，再把命令的 --source github 换为 --source gh-proxy。下载失败不会自动切换通道。本次独立实际下载与临时安装结果：github=success；gh-proxy=success。纯手动安装、源码构建、客户端信任、项目配置及回滚见 [从零教程](docs/INSTALLATION.md)。

`C:/work` 是示例工作区，须已存在并在 Codex 中打开。安装器只注册来源和打开详情。用户在客户端安装「会话交接」，核对 cxyqiyue 和版本，审阅并信任本地事件命令。不要将开发仓库根目录作为安装来源。

从 Codex 中的目标任务执行，替换实际插件和项目路径：

~~~powershell
python C:/work/.session-relay/plugins/session-relay-0.2.22-codex-local/scripts/relay.py --project C:/work/my-project configure --desktop-workspace C:/work --step-limit 95 --auto-open on --auto-send on
python C:/work/.session-relay/plugins/session-relay-0.2.22-codex-local/scripts/relay.py --project C:/work/my-project configure --bind-current
python C:/work/.session-relay/plugins/session-relay-0.2.22-codex-local/scripts/relay.py --project C:/work/my-project status --current
~~~

自动偏好默认关闭，必须显式启用。绑定单独执行，仅使用宿主提供的当前身份，不生成测试事件。教程包含无命令行安装、双下载通道、校验、真实事件检查、更新与回滚。

## 交接流程

默认 95 步为已观察的模型完成与工具完成事件近似计数，不是服务限额。宿主报告单次已完成请求输入量达到 180000，或收到 PreCompact 时，也会要求交接。输入量不跨请求累加。同一身份在工作区绑定前的可核实步数包含在 effective_steps，不再手工相加。

助手在项目根目录保存 HANDOFF.md，恰好依次包含以下五个二级标题及真实正文：

~~~markdown
## 当前总目标与验收标准
## 已完成改动清单
## 已运行验证与真实结果
## 未完成事项与下一步第一条指令
## 关键约束与已排雷结论
~~~

文件更新且五节和隐私校验通过后，助手按技能执行 desktop --open --automatic；Stop 也可调用同一入口。两条通道均要求项目已绑定且两个自动选项都开启，已有预留不会再次发送。源先持久封存，发送前预留一次派发。新提示固定项目、唯一文件、规范化摘要和公开交接代际。目标通过正式 resume 命令或正常 UserPromptSubmit 唯一领取后继续，不把私密凭证放进 URL。

Windows 适配器检查 Codex 产品、唯一窗口、源草稿、完整提示及可见模型与推理、权限和其他输入区设置，通过可访问控件发送一次。不使用剪贴板、坐标或模拟回车。可见设置一致不代表隐藏设置复制。失败或不确定时保留草稿与状态，禁止盲重试。

这是协作停止：源交接后结束项目工作，受支持的 hooks 拒绝旧源继续；插件不会强退客户端，也不保证已经运行的后台任务退出。旧严格协议状态保持原语义，不能转换或删除来绕过检查。实机结果与离线替身分别记录在 [验证记录](docs/VALIDATION.md)。

## 数据与开发

插件不请求上游 API，不查询账户、模型或线程，不启动 App Server，不读取聊天库、登录材料或剪贴板。唯一联网安装功能是用户主动执行的固定 Release 下载器。HANDOFF.md 和 .session-relay/ 只留本地，不暂存或发布。

~~~powershell
python tests/run_offline.py
pwsh -NoProfile -NonInteractive -File tests/test_windows_ui.ps1
python scripts/relay.py preflight --history
~~~

只读核对实际来源、缓存和当前事件：

~~~powershell
python -B scripts/review_desktop.py --project TARGET_PROJECT --cache-root CACHE_ROOT
python -B scripts/review_desktop.py --marketplace-root MARKET_ROOT --cache-root CACHE_ROOT --also-check-root OTHER_ROOT
~~~

CACHE_ROOT 指向实际 session-relay 缓存下包含版本目录的位置；OTHER_ROOT 仅填写已知旧市场根，不扫描其他项目。完整清单和运行字节一致才能核实副本，页面版本、安装成功和历史计数不能代替当前事件投递。规则见 [开发约束](DEVELOPMENT.md)，能力见 [兼容说明](docs/COMPATIBILITY.md)，自审见 [生产复审](docs/PRODUCTION_REVIEW.md)。

自动接续不强制依赖 hooks。未收到真实事件时，助手按技能和项目规则统计可见步骤，保存并校验五节交接后执行 desktop --open --automatic；目标依固定提示自动执行 resume 命令领取当前代际后继续，无需用户再次粘贴或批准。是否实机完成以真实发送、新身份领取及任务继续为准。
