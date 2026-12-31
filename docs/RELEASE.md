# 0.2.22 固定版本发布步骤

本页供维护者发布已冻结的 0.2.22。用户安装流程见 [安装教程](INSTALLATION.md)，本地与实机结果见 [验证记录](VALIDATION.md)。本页和固定清单不进入插件 ZIP。

## 发布前条件

连续两代真实开发任务必须分别有正式入口的 sent-observed 收据和目标正式 resume 的 claimed 结果。确认类别见 send_confirmation；当前无真实 hooks 事件，不能将这一通道描述为 hooks 或阈值事件自动触发验收。离线测试、注册来源、安装信任和目标领取分别报告。

0.2.22 生产代码及包内文件已冻结。[固定资产清单](releases/v0.2.22.sha256) 来自已核对的受测包。更改任何包内文件须准备新版本；不要覆盖既有 dist、来源或缓存。只修改本页、验证记录或发布工作流时，无需重建旧包。

0.2.21 的四组合测试已通过，但发布在固定资产校验失败，没有创建 Release。保留其标签和清单，不移动或覆盖。0.2.22 使用无压缩 ZIP、固定宿主和版本字段，避免平台默认元数据和压缩器差异。main CI 及 release 的四个验证组合均构建两包并核对同一份固定清单；发布门禁继续同时核对生成清单与固定清单。

## 提交与核对远端

先按 DEVELOPMENT.md 复审最终工作树。使用独立候选索引检查全部准备发布的内容及所有可达历史，确认没有 HANDOFF.md、运行状态、私有脚本、临时依赖、密钥或机器路径。保留 AGENTS.md、DEVELOPMENT.md、既有删除项和其他未跟踪文件。已通过的完整离线回归无需因仅补充审查记录而重复运行。

确认连续交接条件后，使用明确路径加入生产化变更，审阅真实索引，再运行：

~~~text
git diff --cached --check
python -B scripts/relay.py preflight --history
git diff --cached --stat
git commit -m "交付 Codex Desktop 协作交接与固定版本发布流程"
git push origin HEAD:main
git rev-parse HEAD
git ls-remote origin refs/heads/main
~~~

核对 origin 确为预期仓库，远端 main 未出现未审阅的新提交；有变化时先处理，不强推、不改历史。不要读取登录材料或改全局 Git 设置。本地提交不等于已推送，必须逐字核对远端提交 SHA。

## 固定标签和工作流

确认普通推送成功，检查本地及远端均不存在 v0.2.22 标签后执行：

~~~text
git tag -a v0.2.22 -m "Session Relay 0.2.22"
git push origin refs/tags/v0.2.22
git ls-remote origin refs/tags/v0.2.22 refs/tags/v0.2.22^{}
~~~

注解标签的解引用提交必须等于已核对的远端 main。已有标签或 Release 不移动、不覆盖、不删除；失败时保留证据，先判断已执行到哪一步。

release.yml 的 verify 在 Windows/Linux 与 Python 3.10/3.13 运行断网检查；publish 依赖 verify，核对标签与源码版本、索引和历史，构建两种 ZIP。Check assets 既核对生成的 SHA256SUMS，也核对该标签的固定清单，任一不符便不发布。然后正常 GitHub CLI 使用工作流临时令牌创建 Release，不需要在本机安装 CLI 或读取凭据。

跟进对应标签的真实 Actions 结果，保留运行链接、提交和结论。失败时不标记发布完成，不以离线工作流替身代替线上运行。

## Release 和真实下载验收

Release 必须恰有以下四个预期资产，且能由公开渠道下载：

- session-relay-0.2.22-portable.zip
- session-relay-0.2.22-codex-local.zip
- install_online.py
- SHA256SUMS

逐项核对版本、大小和散列；三个内容资产必须与固定清单一致，在线 SHA256SUMS 的目标项也须一致。两种 ZIP 检查安全布局、完整文件清单及无交接和运行状态。

verify-download 的两个独立任务分别从 github 和 gh-proxy 下载并校验发布的单文件安装器，然后从同一指定通道下载固定 Release、注册到全新的临时工作区，并用已部署 CLI 核对严格清单。禁止自动回退通道，不打开客户端或代改信任。代理失败须记录实际失败，不能因为 GitHub 通过便称两通道通过。

全部完成后在 docs/VALIDATION.md 补充真实远端 SHA、标签、Release 资产和两通道结果。可另做普通文档提交；已发布标签和包保持不变。仓库 README 可更新当前发布状态，包内候选期说明不原地替换。
