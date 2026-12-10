// 第 14 课：运行一个命令行程序，把结果变成文字。
//
// 同样不依赖 dsh，可以单独测试（cli.test.ts）。和第 1 课的 run_command 是同一件事的 JavaScript 版。

import { execFile } from 'node:child_process'

export interface CliResult {
  ok: boolean // 程序正常结束，退出码是 0
  text: string // 给模型看的文字
}

/**
 * 运行 command，参数是 args。不经过命令行解释器（第 1、6 课）。
 * signal：dsh 交给工具的取消信号。它被触发时，这个程序会被停掉。
 */
export function runCli(command: string, args: readonly string[], options: { timeoutMs?: number; signal?: AbortSignal } = {}): Promise<CliResult> {
  const { timeoutMs = 30_000, signal } = options
  return new Promise((resolve) => {
    execFile(command, [...args], { timeout: timeoutMs, signal, maxBuffer: 1024 * 1024, encoding: 'utf8', windowsHide: true }, (error, stdout, stderr) => {
      const output = `${stdout}${stderr}`.replace(/\r\n/g, '\n').trim()
      if (error === null) return resolve({ ok: true, text: output })
      // 出错的几种情况，各给一句模型看得懂的话（第 3 课：报错是写给模型看的）
      const failure = error as NodeJS.ErrnoException & { killed?: boolean }
      if (failure.code === 'ENOENT') return resolve({ ok: false, text: `找不到程序：${command}` })
      if (failure.name === 'AbortError') return resolve({ ok: false, text: '已取消' })
      if (failure.killed) return resolve({ ok: false, text: `超过 ${timeoutMs} 毫秒没有结束，已经停掉` })
      resolve({ ok: false, text: `退出码 ${failure.code}\n${output}`.trim() })
    })
  })
}
