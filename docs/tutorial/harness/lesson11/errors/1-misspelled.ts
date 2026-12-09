// 名字写错了。JavaScript 里这不报错，得到 undefined（第 9 课第 3 节）。
import type { TurnResult } from "../types.ts";

export function summary(result: TurnResult): string {
  return `${result.outcom}：${result.steps} 步`;
}
