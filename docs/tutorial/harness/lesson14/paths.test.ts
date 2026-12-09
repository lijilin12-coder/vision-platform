// 运行（在这个文件夹里）：node --test

import assert from 'node:assert/strict'
import path from 'node:path'
import { test } from 'node:test'

import { protectedReason } from './paths.ts'

const workspace = path.resolve('/工作区/项目')
const protect = ['.git', '.github', 'CLAUDE.md']
const denied = (filePath: string) => protectedReason(filePath, workspace, protect) !== undefined

test('名单里的文件和目录不许改', () => {
  assert.ok(denied(path.join(workspace, 'CLAUDE.md')))
  assert.ok(denied(path.join(workspace, '.git', 'config')))
  assert.ok(denied(path.join(workspace, '.github', 'workflows', 'ci.yml')))
  assert.ok(denied(path.join(workspace, '.git'))) // 目录本身
})

test('不管路径怎么写，都认得出来', () => {
  assert.ok(denied('CLAUDE.md')) // 相对路径：相对于工作目录
  assert.ok(denied('./CLAUDE.md'))
  assert.ok(denied('src/../.git/hooks/pre-commit')) // 绕一下
  assert.ok(denied(path.join(workspace, 'src', '..', '.git', 'config')))
  assert.ok(denied('claude.md')) // 大小写
  assert.ok(denied('.GIT/config'))
  assert.ok(denied('.git\\config')) // 反斜杠
})

test('名字只是长得像的，不拦', () => {
  for (const filePath of ['CLAUDE.md.bak', '.gitignore', 'docs/CLAUDE.md', 'src/.github/x', 'git/config', 'notes.txt']) {
    assert.equal(denied(filePath), false, filePath)
  }
})

test('工作目录之外的路径不归这条规则管', () => {
  assert.equal(denied('../别的项目/CLAUDE.md'), false)
  assert.equal(denied(path.resolve('/别处/.git/config')), false)
  assert.equal(denied(workspace), false) // 工作目录本身
})

test('理由是写给模型看的：说清是哪一项、接下来怎么办', () => {
  const reason = protectedReason('.github/workflows/ci.yml', workspace, protect)
  assert.equal(reason, '不允许修改 .github：这个插件把它列为受保护的。需要改的话，请告诉用户，由用户自己来改。')
})

test('名单可以换；空的名单什么都不拦；名单里可以写多层的路径', () => {
  assert.equal(protectedReason('CLAUDE.md', workspace, []), undefined)
  assert.ok(protectedReason('docs/ddd/02-glossary.md', workspace, ['docs/ddd']) !== undefined)
  assert.equal(protectedReason('docs/dev/build.md', workspace, ['docs/ddd']), undefined)
  assert.equal(protectedReason('a.txt', workspace, ['']), undefined)
})
