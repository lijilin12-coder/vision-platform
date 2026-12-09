// 第 14 课：一个 dsh 插件。它做两件事：
//
//   1. 给模型一个新工具 vision_operators：列出视觉平台有哪些算子（背后是运行 vision-cli operators）；
//   2. 加一条不能被别的插件翻案的规则：不许用 write / edit 工具修改几个受保护的文件。
//
// 这个文件只负责“接到 dsh 上”。规则在 paths.ts，运行命令在 cli.ts，那两个文件不依赖 dsh，各有测试。
//
// 对着 dsh 0.2.3-alpha.4 写的。它处于 developer preview，插件的接口可能会变。

import type { Context } from '@deepseek-ai/cordis'
import { defineTool } from '@deepseek-ai/dsh-tools'
import Schema from '@deepseek-ai/schemastery'

import { runCli } from './cli.ts'
import { protectedReason } from './paths.ts'

export const name = 'vision-tools'

// 需要 dsh 的工具登记处。它出现之前，这个插件一直等着（第 13 课第 3 节）
export const inject = ['tools']

// 插件的选项。写在补丁文件的 config 里；dsh 在调用 apply 之前照这个声明检查，不对就不装载
export interface Config {
  cli: string
  protect: string[]
}

export const Config: Schema<Config> = Schema.object({
  cli: Schema.string().required(), // vision-cli 这个程序的路径
  protect: Schema.array(String).default(['.git', '.github', 'CLAUDE.md']),
})

export function apply(ctx: Context, config: Config) {
  // ---- 一：登记一个工具 ----
  ctx.tools.register(defineTool({
    name: 'vision_operators',
    description: 'List the operators (image-processing steps) available in the vision platform, with their ids. Takes no arguments.',
    parameters: {},
    output: {
      schema: { type: 'string' },
      render: (_args, value) => [{ type: 'text', text: value }],
    },
    async execute(_args, exec) {
      const result = await runCli(config.cli, ['operators'], { signal: exec.signal })
      if (!result.ok) throw new Error(result.text) // 抛出的错误会被 dsh 变成一条给模型看的错误结果
      return result.text
    },
  }))

  // ---- 二：登记一条“一票否决”的规则 ----
  // guard 排在 tools/pre-execute 之后；它说了“不”，后面没有谁能改成“行”（第 13 课第 4 节）。
  // 包在 ctx.effect 里：插件卸载时这条规则跟着撤销。
  ctx.effect(() => ctx.tools.guard((exec) => {
    if (exec.name !== 'write' && exec.name !== 'edit') return undefined // 不归这条规则管
    const filePath = (exec.arguments as { file_path?: unknown }).file_path
    if (typeof filePath !== 'string') return undefined // 参数不对的请求，dsh 自己会拒绝
    return protectedReason(filePath, process.cwd(), config.protect)
  }))
}
