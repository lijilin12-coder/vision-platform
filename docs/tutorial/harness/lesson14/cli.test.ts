// 运行（在这个文件夹里）：node --test
//
// 用 Node.js 自己来当那个“命令行程序”，这样测试不需要 vision-cli。

import assert from 'node:assert/strict'
import { test } from 'node:test'

import { runCli } from './cli.ts'

const node = process.execPath

test('正常结束：拿到输出', async () => {
  const result = await runCli(node, ['-e', 'console.log("vision.to_gray"); console.log("vision.threshold")'])
  assert.deepEqual(result, { ok: true, text: 'vision.to_gray\nvision.threshold' })
})

test('中文输出不乱码', async () => {
  const result = await runCli(node, ['-e', 'console.log("灰度化")'])
  assert.deepEqual(result, { ok: true, text: '灰度化' })
})

test('退出码不是 0：ok 是 false，带着退出码和它说的话', async () => {
  const result = await runCli(node, ['-e', 'console.error("数据目录不存在"); process.exit(2)'])
  assert.deepEqual(result, { ok: false, text: '退出码 2\n数据目录不存在' })
})

test('程序不存在', async () => {
  assert.deepEqual(await runCli('没有这个程序', []), { ok: false, text: '找不到程序：没有这个程序' })
})

test('超时', async () => {
  const result = await runCli(node, ['-e', 'setTimeout(() => {}, 30000)'], { timeoutMs: 200 })
  assert.deepEqual(result, { ok: false, text: '超过 200 毫秒没有结束，已经停掉' })
})

test('取消', async () => {
  const controller = new AbortController()
  const running = runCli(node, ['-e', 'setTimeout(() => {}, 30000)'], { signal: controller.signal })
  setTimeout(() => controller.abort(), 100)
  assert.deepEqual(await running, { ok: false, text: '已取消' })
})

test('参数原样交给程序，不经过命令行解释器', async () => {
  const result = await runCli(node, ['-e', 'console.log(JSON.stringify(process.argv.slice(1)))', 'a; rm -rf ~', '$(whoami)', '> x.txt'])
  assert.deepEqual(result, { ok: true, text: '["a; rm -rf ~","$(whoami)","> x.txt"]' })
})
