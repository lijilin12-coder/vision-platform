// 第 11 课的小项目：给第 10 课的循环加上类型。
//
// 和 ../lesson10/agent.mjs 逐行对照着读：会运行的代码几乎一个字没变，只是多了类型。
// 把这个文件里的类型全部擦掉，得到的就是那个文件。

import type { Message, Model, Reply, Tool, ToolCall, TurnOptions, TurnResult } from "./types.ts";

/** 脚本模型。“implements Model”可写可不写：不写它也能当 Model 用；写了，哪天接口对不上，错误会报在这个类上。 */
export class ScriptedModel implements Model {
  readonly #lines: (string | Reply)[];
  readonly calls: Message[][] = [];

  constructor(lines: (string | Reply)[]) {
    this.#lines = [...lines];
  }

  async reply(messages: Message[]): Promise<Reply> {
    this.calls.push([...messages]);
    const line = this.#lines[this.calls.length - 1];
    if (line === undefined) throw new Error(`台词用完了：这是第 ${this.calls.length} 次调用`);
    return typeof line === "string" ? { text: line, toolCalls: [] } : line;
  }
}

/** 写台词用：造一个带工具请求的回答。 */
export function askFor(...calls: [id: string, name: string, args: Record<string, unknown>][]): Reply {
  return { text: "", toolCalls: calls.map(([id, name, args]) => ({ id, name, arguments: args })) };
}

export class ToolBox {
  readonly #tools = new Map<string, Tool>();

  constructor(tools: Tool[]) {
    for (const tool of tools) this.#tools.set(tool.name, tool);
  }

  async execute(call: ToolCall, signal?: AbortSignal): Promise<string> {
    const tool = this.#tools.get(call.name); // 类型是 Tool | undefined：不处理“没有”的情况就用，编译不过
    if (tool === undefined) return `错误：没有叫 ${call.name} 的工具`;
    try {
      return await tool.run(call.arguments, signal);
    } catch (error) {
      // catch 到的东西类型是 unknown：JavaScript 里什么都可以被 throw，不一定是 Error
      return `错误：${error instanceof Error ? error.message : String(error)}`;
    }
  }
}

export async function runTurn({ model, toolbox, messages, maxSteps = 20, signal }: TurnOptions): Promise<TurnResult> {
  let steps = 0;
  while (true) {
    if (signal?.aborted) return { outcome: "cancelled", text: "（已取消。）", steps };
    if (steps >= maxSteps) return { outcome: "max_steps", text: `（做了 ${steps} 步还没有结束，先停在这里。）`, steps };
    steps += 1;

    let reply: Reply;
    try {
      reply = await model.reply(messages);
    } catch (error) {
      return { outcome: "model_error", text: `（调用模型出错：${error instanceof Error ? error.message : String(error)}）`, steps };
    }

    const results = await Promise.all(reply.toolCalls.map((call) => toolbox.execute(call, signal)));

    messages.push({ role: "assistant", text: reply.text, toolCalls: reply.toolCalls });
    reply.toolCalls.forEach((call, index) => {
      messages.push({ role: "tool", text: results[index] ?? "", toolCallId: call.id });
    });

    if (reply.toolCalls.length === 0) return { outcome: "done", text: reply.text, steps };
  }
}
