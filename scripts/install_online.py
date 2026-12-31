"""Standalone GitHub/gh-proxy bootstrap. Run explicitly; never imported by hooks."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from urllib.parse import urlparse
import zipfile

VERSION = "0.2.21"
REPOSITORY = "cxyqiyue/session-relay"
MAX_ARCHIVE = 16 * 1024 * 1024
MAX_FILE = 2 * 1024 * 1024
INVENTORY = "SESSION_RELAY_FILES.json"
BUNDLE_FILES = {
    "plugin.json", ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json",
    "README.md", "docs/COMPATIBILITY.md", "docs/INSTALLATION.md", "pyproject.toml",
    "scripts/relay.py", "scripts/install.py", "scripts/install_online.py", "skills/session-relay/SKILL.md",
    *("src/session_relay/" + name + ".py" for name in
      ("__init__", "cli", "core", "hooks", "integrity", "installer", "preflight", "production", "ui", "lifecycle")),
    "src/session_relay/windows_ui.ps1", "hooks/hooks.json",
}


class InstallError(Exception):
    pass


def release_urls(version, source):
    if (not isinstance(version, str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version)
            or len(version) > 32 or tuple(map(int, version.split("."))) < (0, 2, 9)):
        raise InstallError("请选择 0.2.9 或更新的明确版本号。")
    if source not in {"github", "gh-proxy"}:
        raise InstallError("下载通道必须选择 github 或 gh-proxy。")
    filename = "session-relay-" + version + "-codex-local.zip"
    base = "https://github.com/" + REPOSITORY + "/releases/download/v" + version + "/"
    if source == "gh-proxy":
        base = "https://gh-proxy.com/" + base
    return filename, base + filename, base + "SHA256SUMS"


def allowed_url(url, source):
    if source not in {"github", "gh-proxy"} or not isinstance(url, str):
        return False
    hosts = {"github.com", "release-assets.githubusercontent.com",
             "objects.githubusercontent.com", "github-releases.githubusercontent.com"}
    if source == "gh-proxy":
        hosts |= {"gh-proxy.com", "gh-proxy.org"}
    try:
        value = urlparse(url)
        return (value.scheme == "https" and value.hostname in hosts and not value.username
                and not value.password and value.port in (None, 443) and not value.fragment
                and not any(ord(c) <= 32 or ord(c) == 127 for c in url))
    except ValueError:
        return False


def download(url, destination, limit, source):
    class Redirects(urllib.request.HTTPRedirectHandler):
        max_redirections = 5

        def redirect_request(self, req, fp, code, msg, headers, newurl):
            if not allowed_url(newurl, source):
                raise InstallError("下载重定向超出所选通道，已停止。")
            return super().redirect_request(req, fp, code, msg, headers, newurl)
    if not allowed_url(url, source):
        raise InstallError("下载地址不在允许范围内。")
    opener = urllib.request.build_opener(Redirects())
    request = urllib.request.Request(url, headers={"User-Agent": "session-relay-installer/" + VERSION})
    try:
        with opener.open(request, timeout=30) as response, destination.open("wb") as output:
            if not allowed_url(response.geturl(), source):
                raise InstallError("最终下载地址超出允许范围。")
            total = 0
            while True:
                block = response.read(min(65536, limit - total + 1))
                if not block:
                    break
                total += len(block)
                if total > limit:
                    raise InstallError("下载文件超过允许大小。")
                output.write(block)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise InstallError("下载失败：请核实该版本已经发布及所选通道可用；未自动切换通道。") from exc


def checksum(text, filename):
    matches = []
    for line in text.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})  ([^/\\]+)", line)
        if match and match[2] == filename:
            matches.append(match[1].lower())
    if len(matches) != 1:
        raise InstallError("校验清单缺少目标文件或包含重复项。")
    return matches[0]


def safe_name(name):
    return (isinstance(name, str) and bool(name) and len(name) <= 240
            and not any(c in name for c in ":\\") and not any(ord(c) < 32 for c in name)
            and not name.startswith("/") and not name.endswith("/")
            and all(p not in {"", ".", ".."} for p in name.split("/"))
            and all(not p.endswith((".", " "))
                    and p.split(".")[0].upper() not in
                    {"CON", "PRN", "AUX", "NUL", *("COM" + str(i) for i in range(1, 10)),
                     *("LPT" + str(i) for i in range(1, 10))} for p in name.split("/"))
            and PurePosixPath(name).as_posix() == name
            and "HANDOFF.MD" not in name.upper().split("/")
            and ".session-relay" not in name.lower().split("/"))


def unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise InstallError("发布包 JSON 含重复字段。")
        value[key] = item
    return value


def extract_verified(archive, target, version):
    try:
        with zipfile.ZipFile(archive) as stream:
            entries = stream.infolist()
            names = [info.filename for info in entries]
            if (not 1 <= len(entries) <= 100 or len(set(n.casefold() for n in names)) != len(names)
                    or any(not safe_name(n) for n in names)
                    or any(i.file_size > MAX_FILE or i.flag_bits & 1
                           or i.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}
                           or ((i.external_attr >> 16) & 0o170000) not in {0, 0o100000} for i in entries)
                    or sum(i.file_size for i in entries) > 32 * 1024 * 1024):
                raise InstallError("ZIP 文件布局、类型或大小不符合发布包要求。")
            inventory = json.loads(stream.read(INVENTORY).decode("utf-8"), object_pairs_hook=unique_object)
            files = inventory.get("files") if isinstance(inventory, dict) else None
            if (not isinstance(inventory, dict) or set(inventory) != {"schema", "version", "surface", "files"}
                    or type(inventory.get("schema")) is not int
                    or inventory["schema"] != 1 or inventory.get("version") != version
                    or inventory.get("surface") != "codex-local" or not isinstance(files, dict)
                    or set(names) != set(files) | {INVENTORY} or set(files) != BUNDLE_FILES):
                raise InstallError("下载包的版本、类型或完整清单不匹配。")
            for name, expected in files.items():
                if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
                    raise InstallError("文件清单包含无效散列。")
                if hashlib.sha256(stream.read(name)).hexdigest() != expected:
                    raise InstallError("发布包内文件校验失败。")
            for name in ("plugin.json", ".codex-plugin/plugin.json"):
                manifest = json.loads(stream.read(name).decode("utf-8"), object_pairs_hook=unique_object)
                if not isinstance(manifest, dict) or manifest.get("version") != version:
                    raise InstallError("发布包中的插件版本不匹配。")
            versions = (("pyproject.toml", r'(?m)^version = "([^"]+)"$'),
                        ("src/session_relay/__init__.py", r'(?m)^__version__ = "([^"]+)"$'),
                        ("scripts/install_online.py", r'(?m)^VERSION = "([^"]+)"$'))
            for name, pattern in versions:
                found = re.search(pattern, stream.read(name).decode("utf-8"))
                if found is None or found[1] != version:
                    raise InstallError("发布包源码版本不匹配。")
            # Validate every member before writing any file or executing Python.
            for name in names:
                destination = target / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(stream.read(name))
    except (zipfile.BadZipFile, KeyError, ValueError, UnicodeError, RecursionError, RuntimeError) as exc:
        raise InstallError("下载内容不是有效的完整发布 ZIP。") from exc


def workspace_path(workspace):
    """Keep the supplied path identity for this check and the offline installer."""
    try:
        path = Path(workspace).absolute()
        if ".." in path.parts:
            raise InstallError("工作区路径不能包含父目录跳转。")
        for candidate in (path, *path.parents):
            metadata = candidate.lstat()
            if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & 0x400:
                raise InstallError("工作区及其上级目录不能是符号链接或重解析点。")
        if not path.is_dir():
            raise InstallError("目标工作区必须是已有目录。")
        return path
    except (OSError, ValueError) as exc:
        raise InstallError("无法检查工作区目录，未执行安装。") from exc


def install(version, source, workspace, *, open_review=True, fetch=None, runner=None):
    filename, archive_url, sums_url = release_urls(version, source)
    workspace = workspace_path(workspace)
    fetch = fetch or download
    runner = runner or subprocess.run
    with tempfile.TemporaryDirectory(prefix="session-relay-download-") as temporary:
        root = Path(temporary)
        sums, archive, bundle = root / "SHA256SUMS", root / filename, root / "bundle"
        fetch(sums_url, sums, 32768, source)
        expected = checksum(sums.read_text(encoding="utf-8"), filename)
        fetch(archive_url, archive, MAX_ARCHIVE, source)
        if archive.stat().st_size > MAX_ARCHIVE or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
            raise InstallError("发布 ZIP 的 SHA256 校验失败，未执行安装。")
        extract_verified(archive, bundle, version)
        workspace_path(workspace)
        command = [sys.executable, str(bundle / "scripts/install.py"), "--bundle", str(bundle),
                   "--workspace", str(workspace), "--replace-entry"]
        if open_review:
            command.append("--open")
        result = runner(command, timeout=120, check=False)
        if result.returncode:
            raise InstallError("本地注册未完成。请检查离线安装器的提示，客户端信任设置保持不变。")
    return {"version": version, "source": source, "status": "client-install-and-trust-required"}


class ChineseParser(argparse.ArgumentParser):
    def format_help(self):
        return (super().format_help().replace("usage: ", "用法  ")
                .replace("positional arguments:", "命令").replace("optional arguments:", "选项")
                .replace("options:", "选项").replace("show this help message and exit", "显示帮助并退出"))


def main(argv=None):
    # Standalone copies must use the same UTF-8 command contract as the offline CLI.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
    parser = ChineseParser(description="通过 GitHub 直连或 gh-proxy.com 加速下载会话交接插件，校验文件后准备安装。")
    parser.add_argument("--source", choices=["github", "gh-proxy"], help="明确选择下载通道；省略则交互二选一")
    parser.add_argument("--version", default=VERSION, help="指定发布版本，不查询账户或最新版本")
    parser.add_argument("--workspace", type=Path, default=Path.cwd(), help="选择已有工作区，默认使用当前目录")
    parser.add_argument("--no-open", action="store_true", help="只准备本地安装，不打开客户端审阅页")
    args = parser.parse_args(argv)
    try:
        source = args.source
        if source is None:
            print("请选择安装通道：1. GitHub 直连  2. gh-proxy.com 加速")
            source = {"1": "github", "2": "gh-proxy"}.get(input("输入 1 或 2：").strip())
            if source is None:
                raise InstallError("未选择有效通道，未开始下载。")
        result = install(args.version, source, args.workspace, open_review=not args.no_open)
        print(f"本地来源已准备好。请在桌面客户端核对「会话交接」{args.version}，完成安装或更新，并审阅本地命令。")
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except (InstallError, OSError, ValueError, UnicodeError, EOFError, subprocess.TimeoutExpired) as exc:
        message = str(exc) if isinstance(exc, InstallError) else "安装未完成，请检查目录、输入或连接后重试。"
        print("会话交接安装失败。" + message, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
