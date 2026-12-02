# 各宿主的技能目录

`SKILL.md`、`scripts/`、`references/` 都是宿主无关的。安装差异只在于“把包目录放到哪里”。

## DeepSeek Harness

不使用本地目录，直接在插件页添加包名 `@kwisu/document-layout-translator`，由插件管理器安装到 profile 的 `node_modules` 下。

## Codex

默认为 `~/.agents/skills/`，Windows 是 `%USERPROFILE%\.agents\skills\`。

```bash
cp -r node_modules/@kwisu/document-layout-translator ~/.agents/skills/
```

## Claude Code

默认为 `~/.claude/skills/`，Windows 是 `%USERPROFILE%\.claude\skills\`。

```bash
cp -r node_modules/@kwisu/document-layout-translator ~/.claude/skills/
```

## 其他 agent

把包目录复制到该宿主读取技能的根目录，保证目录名是 `document-layout-translator`、且根下有 `SKILL.md`。路径因宿主而异，以该宿主的文档为准。

## 通用做法

```bash
npm install --no-save @kwisu/document-layout-translator
cp -r node_modules/@kwisu/document-layout-translator "$AGENT_SKILL_DIR/"
```

`AGENT_SKILL_DIR` 换成上面对应的目录即可。也可以不用 `node_modules`：

```bash
npm pack @kwisu/document-layout-translator
tar -xzf kwisu-document-layout-translator-*.tgz
cp -r package "$AGENT_SKILL_DIR/document-layout-translator"
```
