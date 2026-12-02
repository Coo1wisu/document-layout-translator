#!/usr/bin/env python3
"""检查本技能是否有新版本。

只依赖 Python 标准库，任何宿主（DSH、Codex、Claude Code 等）都能直接运行：

    python scripts/check_update.py
    python scripts/check_update.py --json
    python scripts/check_update.py --repo someone/other-fork

行为：
  1. 从本目录 SKILL.md 的 metadata.version 读当前版本（缺失时退回 package.json）；
  2. 查询 GitHub 的 tags，取其中语义版本最高的一个；
  3. 比较二者，打印当前版本、最新版本和升级方式。

退出码：
  0  已是最新
  1  有新版本可用
  2  检查失败（网络、解析、找不到版本号等）

脚本不写任何文件，也不改动已安装的技能；升级仍由用户或宿主完成。
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_REPO = "Coo1wisu/document-layout-translator"
DEFAULT_TIMEOUT = 8.0
ROOT = Path(__file__).resolve().parent.parent
USER_AGENT = "document-layout-translator-update-check"


def read_local_version(root: Path = ROOT) -> str:
    """优先 SKILL.md 的 metadata.version，其次 package.json 的 version。"""
    skill = root / "SKILL.md"
    if skill.is_file():
        text = skill.read_text(encoding="utf-8")
        frontmatter = re.search(r"^---\r?\n(.*?)\r?\n---", text, re.S)
        if frontmatter:
            metadata = re.search(r"^metadata:\s*\r?\n((?:[ \t]+\S.*(?:\r?\n|$))*)", frontmatter.group(1), re.M)
            if metadata:
                hit = re.search(r"^[ \t]+version:\s*(.+)$", metadata.group(1), re.M)
                if hit:
                    return hit.group(1).strip().strip("\"'")
    pkg = root / "package.json"
    if pkg.is_file():
        return str(json.loads(pkg.read_text(encoding="utf-8")).get("version", "")).strip()
    raise RuntimeError("找不到版本号：SKILL.md 与 package.json 都不可读")


def parse_version(text: str) -> tuple[int, ...]:
    """把 'v0.5.1' / '0.5.1-rc.2' 解析成可比较的数字元组。"""
    match = re.search(r"(\d+(?:\.\d+)*)", str(text))
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(candidate: str, current: str) -> bool:
    left, right = parse_version(candidate), parse_version(current)
    if not left or not right:
        return False
    width = max(len(left), len(right))
    left += (0,) * (width - len(left))
    right += (0,) * (width - len(right))
    return left > right


def fetch_tags(repo: str, timeout: float = DEFAULT_TIMEOUT) -> list[str]:
    """读取 GitHub tags；失败时抛 RuntimeError，附带可读原因。"""
    url = f"https://api.github.com/repos/{repo}/tags?per_page=100"
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 404:
            raise RuntimeError(f"仓库不存在或不可见：{repo}") from exc
        if code == 403:
            raise RuntimeError("GitHub 拒绝请求（可能触发了未认证的速率限制），请稍后再试") from exc
        raise RuntimeError(f"GitHub 返回 HTTP {code}") from exc
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise RuntimeError(
            f"网络请求失败：{reason}。若本机 HTTPS 证书有问题，可尝试设置 SSL_CERT_FILE 或改用镜像仓库 --repo"
        ) from exc
    except (ValueError, TimeoutError) as exc:
        raise RuntimeError(f"响应无法解析：{exc}") from exc

    if not isinstance(payload, list):
        raise RuntimeError("GitHub 返回的数据结构不是预期列表")
    return [str(item.get("name", "")) for item in payload if isinstance(item, dict)]


def check(repo: str, timeout: float = DEFAULT_TIMEOUT, tags: list[str] | None = None) -> dict:
    """返回检查结果字典；tags 参数用于测试注入。"""
    current = read_local_version()
    names = fetch_tags(repo, timeout) if tags is None else tags
    versions = [name for name in names if parse_version(name)]
    latest = max(versions, key=parse_version, default="")
    return {
        "current": current,
        "latest": latest,
        "repo": repo,
        "update_available": bool(latest) and is_newer(latest, current),
        "tags": len(names),
    }


def upgrade_hint(repo: str, latest: str) -> str:
    slug = repo.split("/")[-1]
    return (
        f"升级方式：\n"
        f"  - DSH：插件页重新添加 git+https://github.com/{repo}.git#{latest}\n"
        f"  - 其他 agent：git -C <技能目录> fetch --tags && git -C <技能目录> checkout {latest}\n"
        f"  - 或整体替换：git clone --branch {latest} https://github.com/{repo}.git <技能目录>"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查 document-layout-translator 是否有新版本")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="GitHub 仓库，格式 owner/name")
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT, help="网络超时秒数")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--quiet", action="store_true", help="仅输出一行结果")
    args = parser.parse_args(argv)

    try:
        result = check(args.repo, args.timeout)
    except RuntimeError as exc:
        if args.json:
            print(json.dumps({"status": "error", "message": str(exc)}, ensure_ascii=False))
        else:
            print(f"检查失败：{exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({"status": "ok", **result}, ensure_ascii=False, indent=2))
    elif args.quiet:
        print(f"{result['current']} -> {result['latest'] or 'unknown'}")
    else:
        current = result["current"]
        latest = result["latest"]
        print(f"当前版本：{current}")
        print(f"最新版本：{latest or '未找到可用 tag'}")
        if not latest:
            print("远端没有可用的版本 tag。")
        elif result["update_available"]:
            print(f"有新版本可用：{current} -> {latest}")
            print(upgrade_hint(args.repo, latest))
        elif parse_version(current) > parse_version(latest):
            print(f"本地版本 {current} 高于远端最新 tag {latest}，像是未发布的开发版本。")
        else:
            print("已是最新版本。")

    return 1 if result["update_available"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
