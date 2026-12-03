"""update.py 的单元测试：只用本地临时 git 仓库，不联网。"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import update  # noqa: E402


def run(*args, cwd):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if result.returncode:
        raise AssertionError(f"{args} failed ({result.returncode}): {result.stderr}")
    return result


class GitDetectionTest(unittest.TestCase):
    def test_plain_directory_is_not_git(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(update.is_git_repo(Path(tmp)))

    def test_git_directory_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            run("git", "init", "-q", cwd=tmp)
            self.assertTrue(update.is_git_repo(Path(tmp)))


class GitCheckoutTest(unittest.TestCase):
    def _make_repo(self, tmp: Path) -> Path:
        run("git", "init", "-q", cwd=tmp)
        run("git", "config", "user.email", "t@example.com", cwd=tmp)
        run("git", "config", "user.name", "t", cwd=tmp)
        target = tmp / "VERSION.txt"
        target.write_text("one\n", encoding="utf-8")
        run("git", "add", ".", cwd=tmp)
        run("git", "commit", "-qm", "v1", cwd=tmp)
        run("git", "tag", "v0.0.1", cwd=tmp)
        target.write_text("two\n", encoding="utf-8")
        run("git", "add", ".", cwd=tmp)
        run("git", "commit", "-qm", "v2", cwd=tmp)
        run("git", "tag", "v0.0.2", cwd=tmp)
        return target

    def test_checkout_moves_worktree_to_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            version_file = self._make_repo(root)
            self.assertEqual(version_file.read_text(encoding="utf-8").strip(), "two")
            update.git_checkout(root, "v0.0.1", insecure=False)
            self.assertEqual(version_file.read_text(encoding="utf-8").strip(), "one")

    def test_missing_tag_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._make_repo(root)
            with self.assertRaises(RuntimeError):
                update.git_checkout(root, "v9.9.9", insecure=False)

    def test_dirty_worktree_is_not_discarded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            version_file = self._make_repo(root)
            version_file.write_text("local edit\n", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                update.git_checkout(root, "v0.0.1", insecure=False)
            self.assertEqual(version_file.read_text(encoding="utf-8"), "local edit\n")


class MainFlowTest(unittest.TestCase):
    def test_check_mode_does_not_modify(self):
        # --check 只读：即使有更新也不动文件
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SKILL.md").write_text('---\nname: x\ndescription: y\nmetadata:\n  version: "0.0.1"\n---\n', encoding="utf-8")
            # 指向不存在的远端会在 check 阶段失败，返回 2；这里只验证不会抛异常
            code = update.main(["--check", "--repo", "nonexistent-owner/nonexistent-repo", "--timeout", "3"])
            self.assertEqual(code, 2)
            self.assertEqual(update.check_update.read_local_version(root), "0.0.1")


if __name__ == "__main__":
    unittest.main()
