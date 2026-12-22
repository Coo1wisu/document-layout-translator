# 发版流程（自动发布）

每次发版都走 GitHub Actions + npm Trusted Publishing，**不再手动 `npm publish`**。

## 步骤

1. **改版本号（两处必须一致）**
   - `package.json` 的 `version`
   - `SKILL.md` frontmatter 的 `metadata.version`

2. **提交并打 tag**

   ```bash
   git add -A
   git commit -m "chore: <版本> — <一句话>"
   git tag -a vX.Y.Z -m "X.Y.Z"
   git push origin main
   git push origin vX.Y.Z
   ```

   只推 `main` 也会触发（workflow 监听包路径的 push）；tag 只是方便安装和回溯，推送偶发网络失败时重试即可。

3. **CI 自动执行**（`.github/workflows/publish.yml`）

   - 安装文泉驿正黑（reportlab 不支持 Noto CJK 的 CFF 轮廓）
   - `npm test`（Python + Node，要求 0 skipped）
   - 断言 `package.json` === `SKILL.md` 的版本
   - registry 已有更高版本 → 失败；与本地相同 → 失败（必须先升版本）
   - 校验 npm 包内容（必需文件齐全、无 tests/字节码泄漏）
   - `npm publish --provenance --access public`（Trusted Publishing OIDC，无 token）

4. **等 CI 结束后核对**

   ```bash
   npm view @kwisu/document-layout-translator version
   npm view @kwisu/document-layout-translator dist-tags
   ```

   registry 有 1–5 分钟的缓存/复制延迟，刚成功时查不到不要慌，稍等再查。

5. **同步本机**

   - `~/.agents/skills/document-layout-translator` 从 `dlr-standalone` 复制
   - DSH：`plugin_manager install_bundle` 指向 `git+https://github.com/Coo1wisu/document-layout-translator.git#vX.Y.Z`

## 排障

- 失败时 workflow 会把 `test.log` / `publish.log` 推到 `ci-debug` 分支（公开可读）。
  没有 token 时可用 GitHub API 读：
  `GET /repos/Coo1wisu/document-layout-translator/contents/ci-debug/publish.log?ref=ci-debug`
- `E409 Cannot publish over previously staged version`：该版本已被之前的 run staged。
  跳到下一个版本号再发（本次 0.6.5 被 staged 后仍被放行，0.6.6 正常直发）。
- `E404 ... could not be found or you do not have permission`：Trusted Publisher 未配置或字段不对。
  需要 npmjs → 包 → Settings → Trusted Publishing：
  Repository `Coo1wisu/document-layout-translator`，Workflow `publish.yml`，勾 `Allow npm publish`。
- CI 的 `engines.dsh` 不参与判断；兼容范围由 `package.json` 的 `engines.dsh` 决定，升级 DSH 大版本时记得复核。
- `docs/**` 不在 workflow 触发路径里，只改文档不会触发发布。
