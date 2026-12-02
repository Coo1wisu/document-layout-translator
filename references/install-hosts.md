# 各宿主的技能目录

`SKILL.md`、`scripts/`、`references/` 都是宿主无关的。安装差异只在于“把仓库放到哪里”。

技能通过 `https://github.com/Coo1wisu/document-layout-translator` 分发，用 tag 固定版本（当前 `v0.5.5`）。

## DeepSeek Harness

不需要放本地目录。插件页 →「添加插件」，填仓库地址：

```text
git+https://github.com/Coo1wisu/document-layout-translator.git#v0.5.5
```

插件管理器会装到 profile 的 `node_modules/@kwisu/document-layout-translator`。

## Codex

把 `AGENT_SKILL_DIR` 设为 Codex 配置目录下的 `skills`：

```bash
git clone --branch v0.5.5 https://github.com/Coo1wisu/document-layout-translator.git \
  "$AGENT_SKILL_DIR/document-layout-translator"
```

## Claude Code

把 `AGENT_SKILL_DIR` 设为 Claude Code 配置目录下的 `skills`：

```bash
git clone --branch v0.5.5 https://github.com/Coo1wisu/document-layout-translator.git \
  "$AGENT_SKILL_DIR/document-layout-translator"
```

## 其他 agent

把仓库克隆到该宿主读取技能的根目录，保证目录名是 `document-layout-translator`、且根下有 `SKILL.md`。路径因宿主而异，以该宿主的文档为准。

## Windows PowerShell

```powershell
$env:AGENT_SKILL_DIR = "C:\path\to\host\skills"
git clone --branch v0.5.5 https://github.com/Coo1wisu/document-layout-translator.git `
  "$env:AGENT_SKILL_DIR\document-layout-translator"
```

## 不用 git 的安装方式

下载对应 tag 的源码压缩包，解压后把目录改名放进技能目录：

```bash
# 任意版本
curl -L https://github.com/Coo1wisu/document-layout-translator/archive/refs/tags/v0.5.5.zip -o dlt.zip
unzip dlt.zip
mv document-layout-translator-0.5.4 "$AGENT_SKILL_DIR/document-layout-translator"
```

这种方式得到的目录没有 `.git`，之后升级要么重新下载，要么用 `scripts/update.py --force-copy`。

## 升级

- 克隆安装：`git -C <技能目录> fetch --tags && git -C <技能目录> checkout <新 tag>`
- 或直接让 agent 执行 `python scripts/update.py --yes`
- DSH：在插件页把地址换成新 tag 重新安装
