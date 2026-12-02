#!/usr/bin/env python3
"""把本技能更新到指定版本（默认最新 tag）。

设计前提：技能可能由不同宿主安装，目录结构不一样，所以先判断安装方式再动手。

  - 目录里有 .git（git clone / git 安装）→ 取新 tag 并 checkout
  - 没有 .git（插件管理器安装、或直接拷贝的目录）→ 克隆新版本到临时目录，
    再把文件覆盖进来（需要 --force-copy，且升级后要重载宿主）

用法：
    python scripts/update.py --check          # 只看，不改
    python scripts/update.py --yes            # 有新版就更新
    python scripts/update.py --yes --target v0.6.0
    python scripts/update.py --yes --force-copy      # 非 git 目录也覆盖升级
    python scripts/update.py --yes --insecure-git    # 本机证书有问题时放行 git 校验

退出码：
    0  已是最新，或更新成功
    1  更新失败
    2  检查失败（网络等）

更新后当前会话里的技能正文仍是旧内容，需要新开一轮对话（或重载宿主）才会读到新版本。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_update  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def is_git_repo(root: Path) -> bool:
    return (root / ".git").exists()


def git(root: Path, *args: str, insecure: bool = False) -> subprocess.CompletedProcess:
    command = ["git"]
    if insecure:
        command += ["-c", "http.sslVerify=false"]
    command += ["-C", str(root), *args]
    return subprocess.run(command, capture_output=True, text=True, timeout=180)


def git_checkout(root: Path, tag: str, insecure: bool) -> None:
    fetched = git(root, "fetch", "--tags", "origin", insecure=insecure)
    if fetched.returncode != 0:
        # 本地没有 origin，或离线；只要目标 tag 已在本地就继续
        has_tag = git(root, "rev-parse", "--verify", f"refs/tags/{tag}")
        if has_tag.returncode != 0:
            raise RuntimeError(f"git fetch 失败：{fetched.stderr.strip()[:400]}")
    switched = git(root, "checkout", "--force", tag, insecure=insecure)
    if switched.returncode != 0:
        raise RuntimeError(f"git checkout {tag} 失败：{switched.stderr.strip()[:400]}")


def copy_install(root: Path, repo: str, tag: str, insecure: bool) -> None:
    """没有 .git 的目录：浅克隆到临时目录，再把文件覆盖过来（保留 .git 之外的一切）。"""
    if insecure:
        import os

        os.environ["GIT_SSL_NO_VERIFY"] = "1"
    with tempfile.TemporaryDirectory(prefix="dlt-update-") as tmp:
        clone_dir = Path(tmp) / "pkg"
        cloned = subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", "--branch", tag, f"https://github.com/{repo}.git", str(clone_dir)],
            capture_output=True,
            text=True,
            timeout=300,
        )
        if cloned.returncode != 0:
            raise RuntimeError(f"git clone 失败：{cloned.stderr.strip()[:400]}")

        for item in clone_dir.iterdir():
            if item.name == ".git":
                continue
            target = root / item.name
            if item.is_dir():
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(item, target)
            else:
                shutil.copy2(item, target)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="更新 document-layout-translator 到最新版本")
    parser.add_argument("--repo", default=check_update.DEFAULT_REPO)
    parser.add_argument("--timeout", type=float, default=check_update.DEFAULT_TIMEOUT)
    parser.add_argument("--target", help="目标 tag；默认取远端最高的版本 tag")
    parser.add_argument("--check", action="store_true", help="只检查，不修改")
    parser.add_argument("--yes", action="store_true", help="确认执行更新")
    parser.add_argument("--force-copy", action="store_true", help="目录不是 git 仓库时也覆盖升级")
    parser.add_argument("--insecure-git", action="store_true", help="git 操作关闭证书校验（仅在证书异常时使用）")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    try:
        result = check_update.check(args.repo, args.timeout)
    except RuntimeError as exc:
        print(f"检查失败：{exc}", file=sys.stderr)
        return 2

    current = result["current"]
    target = args.target or result["latest"]

    if not target:
        print("远端没有可用的版本 tag，无法更新。")
        return 1

    needs_update = check_update.is_newer(target, current) if not args.target else target.lstrip("v") != current
    mode = "git" if is_git_repo(ROOT) else ("copy" if args.force_copy else "manual")

    if args.json:
        print(
            json.dumps(
                {
                    "current": current,
                    "target": target,
                    "mode": mode,
                    "needs_update": needs_update,
                    "root": str(ROOT),
                },
                ensure_ascii=False,
            )
        )
    else:
        print(f"当前版本：{current}")
        print(f"目标版本：{target}")
        print(f"安装方式：{ {'git': 'git 仓库', 'copy': '目录拷贝（将覆盖升级）', 'manual': '非 git 目录'}[mode] }")

    if not needs_update:
        print("已是最新，无需更新。")
        return 0

    if args.check or not args.yes:
        print("需要更新。加上 --yes 才会执行；或用 --check 只看结果。")
        if mode == "manual":
            print(
                "这个目录不是 git 仓库，脚本不会直接覆盖。\n"
                "  - DSH：在插件页重新添加新 tag 的地址\n"
                "  - 其他宿主：git clone --branch <新 tag> 到技能目录，或加 --force-copy 让本脚本覆盖"
            )
        return 0

    try:
        if mode == "git":
            git_checkout(ROOT, target, args.insecure_git)
        elif mode == "copy":
            copy_install(ROOT, args.repo, target, args.insecure_git)
        else:
            print(
                "拒绝直接覆盖：这个目录不是 git 仓库。\n"
                "确认要覆盖就加 --force-copy；DSH 用户建议在插件页重新添加。",
                file=sys.stderr,
            )
            return 1
    except (RuntimeError, subprocess.TimeoutExpired) as exc:
        print(f"更新失败：{exc}", file=sys.stderr)
        return 1

    try:
        after = check_update.read_local_version()
    except Exception as exc:  # pragma: no cover - 读取失败极少见
        print(f"更新后无法读取版本号：{exc}", file=sys.stderr)
        return 1

    if check_update.parse_version(after) != check_update.parse_version(target):
        print(f"更新后版本是 {after}，与目标 {target} 不一致，请检查安装目录。", file=sys.stderr)
        return 1

    print(f"已更新：{current} -> {after}")
    print("当前会话里的技能正文仍是旧内容，请新开一轮对话（DSH 可重启插件）后再使用。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
