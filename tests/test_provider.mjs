// provider 行为测试：用假 ctx 调 apply，断言 list()/get() 暴露的元数据与正文。
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

import { apply, parseFrontmatter } from '../lib/index.js'

const SKILL_FILE = fileURLToPath(new URL('../SKILL.md', import.meta.url))

function createContext() {
  const registered = []
  return {
    registered,
    ctx: {
      effect(fn) {
        fn()
      },
      skills: {
        registerProvider(factory) {
          registered.push(factory)
        },
      },
      logger: { info() {}, warn() {}, error() {} },
    },
  }
}

function loadProvider() {
  const { ctx, registered } = createContext()
  apply(ctx)
  assert.equal(registered.length, 1, 'apply 应只注册一个 skill provider')
  const provider = registered[0]()
  assert.ok(provider, 'provider 工厂应返回 provider')
  return provider
}

test('list() 返回 1 条 candidate，name/description/whenToUse 均可用', async () => {
  const provider = loadProvider()
  const entries = await provider.list()

  assert.equal(entries.length, 1)
  const [entry] = entries
  assert.equal(entry.name, 'document-layout-translator')
  assert.ok(entry.description.trim().length > 0, 'description 不应为空')
  assert.ok(
    typeof entry.whenToUse === 'string' && entry.whenToUse.trim().length > 0,
    'whenToUse 不应为空（metadata / 顶层 / description 兜底）',
  )
})

test('get() 返回 content，且包含 SKILL.md 正文片段', async () => {
  const provider = loadProvider()
  const [entry] = await provider.list()
  const detail = await provider.get(entry)

  assert.ok(detail, 'get() 应返回技能详情')
  assert.equal(detail.name, entry.name)
  assert.ok(detail.whenToUse.trim().length > 0, 'get() 也要带 whenToUse')
  assert.equal(typeof detail.content, 'string')
  assert.ok(detail.content.length > 0, 'content 不应为空')

  const { body } = parseFrontmatter(readFileSync(SKILL_FILE, 'utf8'))
  const excerpt = body
    .split('\n')
    .map((line) => line.trim())
    .find((line) => line.length > 0 && !line.includes('<'))
  assert.ok(excerpt, 'SKILL.md 正文应有可用于断言的片段')
  assert.ok(
    detail.content.includes(excerpt),
    `content 应包含 SKILL.md 正文片段: ${JSON.stringify(excerpt)}`,
  )
})

test('whenToUse 取值优先级：metadata > 顶层 whenToUse > description', () => {
  const frontmatter = (extra) => `---\nname: demo\ndescription: 描述文本\n${extra}---\n\n正文\n`

  const fromMetadata = parseFrontmatter(frontmatter('metadata:\n  whenToUse: 来自 metadata\n'))
  assert.equal(fromMetadata.whenToUse, '来自 metadata')

  const fromTopLevel = parseFrontmatter(frontmatter('whenToUse: 来自顶层\n'))
  assert.equal(fromTopLevel.whenToUse, '来自顶层')

  const fromDescription = parseFrontmatter(frontmatter(''))
  assert.equal(fromDescription.whenToUse, '描述文本')

  const metadataWins = parseFrontmatter(
    frontmatter('whenToUse: 来自顶层\nmetadata:\n  whenToUse: 来自 metadata\n'),
  )
  assert.equal(metadataWins.whenToUse, '来自 metadata')
})
