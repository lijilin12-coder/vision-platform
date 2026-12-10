// 可能没有的东西，没查就用。JavaScript 里这要到运行时才报 “Cannot read properties of undefined”。
import type { Tool } from "../types.ts";

export function runByName(tools: Map<string, Tool>, name: string): string | Promise<string> {
  const tool = tools.get(name);
  return tool.run({});
}
