#!/usr/bin/env node
// 跨平台测试入口：找一个可用的 Python 解释器跑 unittest，再跑 Node 测试。
// 这样 package.json 的 test 脚本不必写死 `python`（macOS/Linux 常常只有 python3）。
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";

const PYTHON_CANDIDATES = [
  process.env.DLT_PYTHON,
  process.platform === "win32" ? "py" : null,
  "python3",
  "python",
].filter(Boolean);

function pythonArgs(base) {
  return base === "py" ? ["-3"] : [];
}

function pickPython() {
  for (const candidate of PYTHON_CANDIDATES) {
    const probe = spawnSync(candidate, [...pythonArgs(candidate), "-c", "import sys; print(sys.version_info[0])"], {
      encoding: "utf8",
    });
    if (probe.status === 0 && probe.stdout.trim() === "3") {
      return candidate;
    }
  }
  return null;
}

const python = pickPython();
if (!python) {
  console.error("[test] 找不到 Python 3。请安装 Python 或用 DLT_PYTHON 指定解释器路径。");
  process.exit(2);
}

console.log(`[test] 使用 Python: ${python}`);

const py = spawnSync(
  python,
  [...pythonArgs(python), "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py", "-v"],
  { stdio: "inherit" },
);
if (py.status !== 0) {
  process.exit(py.status ?? 1);
}

if (!existsSync("tests")) {
  console.error("[test] 缺少 tests/ 目录");
  process.exit(2);
}

const node = spawnSync(process.execPath, ["--test", "tests/"], { stdio: "inherit" });
process.exit(node.status ?? 1);
