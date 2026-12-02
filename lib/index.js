// 单技能包的 skill 提供方：把本包根目录的 SKILL.md 注册进 DSH 的技能目录。
// 只依赖宿主注入的 ctx，不 import 任何 @deepseek-ai/*。
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const ROOT = fileURLToPath(new URL('..', import.meta.url))
const BASE = ROOT.split('\\').join('/').replace(/\/$/u, '')
const SKILL_FILE = join(ROOT, 'SKILL.md')
const PROVIDER = 'dsh-document-layout-translator'
const RANK = 600

function unquote(value) {
  const m = /^(["'])([\s\S]*)\1$/u.exec(value.trim())
  return m ? m[2] : value.trim()
}

// 只匹配不带缩进的顶层键，避免把 metadata 里的同名键（如 version / whenToUse）当成顶层字段。
function topLevelField(frontmatter, key) {
  const hit = new RegExp(`^${key}:\\s*(.+)$`, 'mu').exec(frontmatter)
  return hit ? unquote(hit[1]) : undefined
}

// metadata 是顶层键，其子键按 YAML 约定缩进；取到下一个不缩进的行之前的内容。
function metadataBlock(frontmatter) {
  const hit = /^metadata:\s*\r?\n((?:[ \t]+\S.*(?:\r?\n|$))*)/mu.exec(frontmatter)
  return hit ? hit[1] : ''
}

function metadataField(frontmatter, key) {
  const hit = new RegExp(`^[ \\t]+${key}:\\s*(.+)$`, 'mu').exec(metadataBlock(frontmatter))
  return hit ? unquote(hit[1]) : undefined
}

// 解析 SKILL.md：
// - whenToUse 优先取 metadata.whenToUse（跨宿主通用位置）；
// - 兼容旧包的顶层 whenToUse；
// - 两者都没有时回退到 description，保证 DSH 始终有可用的触发提示。
export function parseFrontmatter(text, label = 'SKILL.md') {
  const m = /^---\r?\n([\s\S]*?)\r?\n---(?:\r?\n|$)/u.exec(text)
  if (!m) throw new Error(`${label} 缺少 YAML frontmatter`)
  const frontmatter = m[1]
  const name = topLevelField(frontmatter, 'name')
  const description = topLevelField(frontmatter, 'description')
  if (!name || !description) throw new Error(`${label} 缺少 name 或 description`)
  const whenToUse =
    metadataField(frontmatter, 'whenToUse') ??
    topLevelField(frontmatter, 'whenToUse') ??
    description
  return { name, description, whenToUse, body: text.slice(m[0].length).trim() }
}

function parse(file) {
  return parseFrontmatter(readFileSync(file, 'utf8'), file)
}

const candidate = {
  invocation: { modelInvocable: true, userInvocable: true },
  source: 'bundled',
  provider: PROVIDER,
  rank: RANK,
  locator: `${BASE}/SKILL.md`,
  path: `${BASE}/SKILL.md`,
  resourceBase: { kind: 'directory', path: BASE },
}

const provider = {
  name: PROVIDER,
  async list() {
    const skill = parse(SKILL_FILE)
    return [
      {
        ...candidate,
        name: skill.name,
        description: skill.description,
        whenToUse: skill.whenToUse,
      },
    ]
  },
  async get(entry) {
    const skill = parse(SKILL_FILE)
    if (skill.name !== entry.name) return undefined
    const { rank, locator, ...summary } = candidate
    const header = `此技能的文件都在 \`${BASE}\` 目录下；正文里的相对路径（scripts/、references/、requirements.txt）都以它为基准。\n\n`
    const content = header + skill.body.replaceAll('<skill-dir>', BASE).replaceAll('<SKILL_ROOT>', BASE)
    return {
      ...summary,
      name: skill.name,
      description: skill.description,
      whenToUse: skill.whenToUse,
      content,
    }
  },
}

export const name = 'document-layout-translator'
export const inject = ['skills']

export function apply(ctx) {
  ctx.effect(() => ctx.skills.registerProvider(() => provider))
}
