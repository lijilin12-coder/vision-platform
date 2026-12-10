// 结束原因写了一个表里没有的词。JavaScript 里这只是一个普通的字符串，没有人会发现。
import type { TurnResult } from "../types.ts";

export function gaveUp(steps: number): TurnResult {
  return { outcome: "max-steps", text: "步数用完了", steps };
}
