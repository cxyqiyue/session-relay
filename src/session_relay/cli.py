"""会话交接工具。只处理本地文件，不会主动请求模型或上游接口。"""
import argparse
import json
import os
from pathlib import Path
import sys

from . import __version__
from .core import RelayError, digest, handoff, read_text, resume_prompt


class ChineseParser(argparse.ArgumentParser):
    def format_help(self):
        return (super().format_help().replace("usage: ", "用法  ")
                .replace("positional arguments:", "命令").replace("optional arguments:", "选项")
                .replace("options:", "选项").replace("show this help message and exit", "显示帮助并退出"))


def main(argv=None):
    # Hooks and commands exchange UTF-8 even when Windows pipes use an ANSI code page.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
    parser = ChineseParser(description=__doc__)
    parser.add_argument("--version", action="version", version=__version__, help="显示版本号")
    parser.add_argument("--project", type=Path, default=Path.cwd(), help="指定已有的项目根目录")
    commands = parser.add_subparsers(dest="action", required=True)
    validator = commands.add_parser("validate", help="校验本地交接文件，不输出正文")
    validator.add_argument("--expected-digest", help="核对规范化后的交接文件摘要")
    resume = commands.add_parser("resume", help="核对原接续提示并领取当前协作代际，无需 hooks")
    resume.add_argument("--handoff", type=Path, required=True, help="原提示指定的唯一交接文件绝对路径")
    resume.add_argument("--expected-digest", required=True, help="原提示的规范化摘要")
    resume.add_argument("--generation", required=True, help="原提示的当前公开交接代际")
    write = commands.add_parser("write", help="校验草稿并一次性替换交接文件")
    write.add_argument("--input", required=True, type=Path, help="指定已有的交接草稿")
    commands.add_parser("prompt", help="输出已校验的完整交接内容，供手动接续")
    commands.add_parser("hook", help="从标准输入读取客户端提供的一次事件")
    preflight = commands.add_parser("preflight", help="检查暂存区中的私有文件和疑似密钥")
    preflight.add_argument("--history", action="store_true", help="同时检查所有可达的历史记录")
    configure = commands.add_parser("configure", help="设置项目交接偏好和提醒阈值")
    configure.add_argument("--auto-open", choices=["on", "off"], help="开启或关闭阈值后的交接登记")
    configure.add_argument("--step-limit", type=int, help="设置提醒步数，默认 95 步")
    configure.add_argument("--bind-current", action="store_true",
                           help="将当前会话绑定到已配置的项目，请单独使用")
    configure.add_argument("--desktop-workspace", type=Path,
                           help="指定项目所在工作区，默认使用项目上级目录")
    configure.add_argument("--auto-send", choices=["on", "off"],
                           help="显式启用 Windows Codex Desktop 一次自动发送")
    status = commands.add_parser("status", help="查看本地状态，不显示交接正文或个人路径")
    status.add_argument("--current", action="store_true", help="仅核对当前会话的计数和本版事件记录")
    desktop = commands.add_parser("desktop", help="准备桌面客户端中的接续草稿")
    desktop.add_argument("--open", action="store_true", help="请求打开一次桌面客户端链接")
    desktop.add_argument("--print-link", action="store_true", help="显示包含工作区路径的本地链接，不含交接正文")
    desktop.add_argument("--thread", help="按唯一标识打开已有会话")
    desktop.add_argument("--automatic", action="store_true",
                         help="按项目已开启的自动偏好封存旧会话并发送一次")
    verify = commands.add_parser("verify", help="按清单检查已解压的安装包")
    verify.add_argument("--bundle", type=Path, required=True, help="指定解压后的插件目录")
    install = commands.add_parser("install", help="在本地部署文件，可选择注册到工作区")
    install.add_argument("--bundle", type=Path, required=True, help="指定解压后的插件目录")
    target = install.add_mutually_exclusive_group(required=True)
    target.add_argument("--destination", type=Path, help="仅复制到新目录")
    target.add_argument("--workspace", type=Path, help="部署到指定工作区并注册本地来源")
    install.add_argument("--replace-entry", action="store_true", help="备份后替换原有的会话交接来源")
    install.add_argument("--open", action="store_true", help="部署完成后打开本地插件审阅页")
    args = parser.parse_args(argv)
    if args.action == "hook":
        from .hooks import run
        return run()
    try:
        from .integrity import local_path
        project = local_path(args.project) if args.action == "resume" else args.project.resolve(strict=True)
        if not project.is_dir():
            raise RelayError("项目目录必须存在。")
        if args.action == "validate":
            text = handoff(project)
            if args.expected_digest is not None and digest(text) != args.expected_digest:
                raise RelayError("交接文件摘要不符。请核对项目和文件。")
            print("交接文件校验通过。")
        elif args.action == "resume":
            from .production import resume_current
            print(json.dumps(resume_current(project, args.handoff, args.expected_digest, args.generation), sort_keys=True))
        elif args.action == "write":
            from .lifecycle import write_handoff
            write_handoff(project, read_text(args.input), os.environ.get("CODEX_THREAD_ID"))
            print("已校验并保存本地交接文件 HANDOFF.md。请勿暂存或发布。")
        elif args.action == "prompt":
            print(resume_prompt(project))
        elif args.action == "preflight":
            from .preflight import check
            issues = check(project, history=args.history)
            if issues:
                for issue in issues:
                    print(issue, file=sys.stderr)
                return 1
            print("发布检查通过，已检查暂存区" + ("及所有可达历史记录。" if args.history else "。"))
        elif args.action == "configure":
            from .production import bind_current, configure as set_config, public_config
            if args.bind_current:
                if any(v is not None for v in (args.auto_open, args.step_limit, args.desktop_workspace, args.auto_send)):
                    raise RelayError("请先配置项目，再单独使用 --bind-current。")
                result = bind_current(project)
            else:
                result = public_config(set_config(project, None if args.auto_open is None else args.auto_open == "on",
                                                  args.step_limit, args.desktop_workspace,
                                                  None if args.auto_send is None else args.auto_send == "on"))
            print(json.dumps(result, sort_keys=True))
        elif args.action == "status":
            from .hooks import current_status
            from .production import status
            print(json.dumps(current_status(project) if args.current else status(project), sort_keys=True))
        elif args.action == "desktop":
            from .production import desktop_uri, open_once
            handoff(project)
            if args.automatic and not args.open:
                raise RelayError("使用 --automatic 时必须同时指定 --open。")
            if args.open:
                print(json.dumps(open_once(project, args.thread, automatic=True if args.automatic else None), sort_keys=True))
            elif not args.print_link:
                print("交接文件校验通过。使用 --open 打开预填草稿，或用 --print-link 显示链接。"
                      "需要手动发送。模型和其他会话设置不会自动复制。")
            if args.print_link:
                print(desktop_uri(project, args.thread))
        elif args.action == "verify":
            from .integrity import verify
            print(json.dumps(verify(args.bundle), sort_keys=True))
        elif args.action == "install":
            from .installer import install as install_bundle, setup
            if args.replace_entry and args.workspace is None:
                raise RelayError("使用 --replace-entry 时必须指定 --workspace。")
            result = (setup(args.bundle, args.workspace, args.replace_entry) if args.workspace is not None
                      else install_bundle(args.bundle, args.destination))
            if args.open:
                from .production import dispatch, plugin_uri
                root = args.workspace if args.workspace is not None else args.destination
                try:
                    dispatch(plugin_uri(root / ".agents/plugins/marketplace.json"))
                    result["desktop_review"] = "dispatched"
                except RelayError:
                    result["desktop_review"] = "manual-open-required"
            print(json.dumps(result, sort_keys=True))
        return 0
    except RelayError as exc:
        print("会话交接出错。" + str(exc), file=sys.stderr)
        return 1
    except (OSError, UnicodeError, ValueError):
        print("本地操作失败，请检查路径、编码和权限。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
