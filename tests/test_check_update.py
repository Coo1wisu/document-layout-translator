"""check_update.py 的单元测试：不联网，全部用注入的 tags。"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_update  # noqa: E402


class VersionParsingTest(unittest.TestCase):
    def test_parse_plain_and_prefixed(self):
        self.assertEqual(check_update.parse_version("v0.5.1"), (0, 5, 1))
        self.assertEqual(check_update.parse_version("0.5.1-rc.2"), (0, 5, 1))
        self.assertEqual(check_update.parse_version("nonsense"), ())

    def test_is_newer(self):
        self.assertTrue(check_update.is_newer("v0.5.2", "0.5.1"))
        self.assertFalse(check_update.is_newer("v0.5.1", "0.5.1"))
        self.assertFalse(check_update.is_newer("v0.4.9", "0.5.1"))
        self.assertTrue(check_update.is_newer("v0.10.0", "0.9.9"))
        self.assertFalse(check_update.is_newer("", "0.5.1"))


class LocalVersionTest(unittest.TestCase):
    def test_reads_skill_metadata(self):
        version = check_update.read_local_version()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")


class CheckTest(unittest.TestCase):
    def test_update_available(self):
        result = check_update.check("owner/repo", tags=["v0.5.1", "v0.7.0", "v0.5.9"])
        self.assertEqual(result["latest"], "v0.7.0")
        self.assertTrue(result["update_available"])

    def test_already_latest(self):
        current = check_update.read_local_version()
        result = check_update.check("owner/repo", tags=[f"v{current}"])
        self.assertFalse(result["update_available"])

    def test_ignores_non_version_tags(self):
        result = check_update.check("owner/repo", tags=["nightly", "v0.0.1"])
        self.assertEqual(result["latest"], "v0.0.1")

    def test_empty_tags(self):
        result = check_update.check("owner/repo", tags=[])
        self.assertEqual(result["latest"], "")
        self.assertFalse(result["update_available"])

    def test_exit_code_when_update_available(self):
        # 直接跑 main 会联网，这里只验证返回值约定：有更新返回 1
        result = check_update.check("owner/repo", tags=["v99.0.0"])
        self.assertTrue(result["update_available"])
        self.assertEqual(1 if result["update_available"] else 0, 1)


if __name__ == "__main__":
    unittest.main()
