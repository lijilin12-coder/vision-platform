// 第 14 课：判断一个路径是不是“受保护的”。
//
// 这是插件的规则部分：纯函数，不依赖 dsh，所以可以单独测试（paths.test.ts）。
// 把它和“接到 dsh 上”的部分（vision-tools.ts）分开，是第 2 课 build_request / HttpModel 那种分法。

import path from 'node:path'

/**
 * 模型要写 filePath 这个文件。如果它落在受保护的名单里，返回拒绝的理由；否则返回 undefined。
 *
 * protect 里的每一项是相对于工作目录的一个文件或目录，例如 ".git"、"CLAUDE.md"、".github"。
 * 工作目录之外的路径不归这条规则管（那是沙箱的事），返回 undefined。
 */
export function protectedReason(filePath: string, workspace: string, protect: readonly string[]): string | undefined {
  // 先算成绝对路径，再算出它相对于工作目录的位置。.. 在这一步就被算掉了（第 3、6 课）
  const absolute = path.resolve(workspace, filePath)
  const relative = path.relative(path.resolve(workspace), absolute)
  if (relative === '' || relative.startsWith('..') || path.isAbsolute(relative)) return undefined

  // 两种斜杠统一，大小写统一（Windows 和 macOS 默认不分大小写）
  const parts = relative.split(/[\\/]+/).map((part) => part.toLowerCase())
  for (const entry of protect) {
    const wanted = entry.split(/[\\/]+/).filter(Boolean).map((part) => part.toLowerCase())
    if (wanted.length > 0 && wanted.every((part, index) => parts[index] === part)) {
      return `不允许修改 ${entry}：这个插件把它列为受保护的。需要改的话，请告诉用户，由用户自己来改。`
    }
  }
  return undefined
}
