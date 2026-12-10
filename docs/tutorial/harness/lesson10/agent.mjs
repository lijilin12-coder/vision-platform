// 第 10 课的小项目：把第 4 课的循环用 JavaScript 再写一遍——这一次是异步的。
//
// 对照着 ../lesson04/loop.py 读。和 Python 版相比有三处不同，都是因为“异步”：
//   1. 调用模型、执行工具都要 await；
//   2. 一步里的几份工具请求可以同时做（Promise.all），不用一个一个等；
//   3. 取消不靠 Ctrl+C 的异常，而是靠一个 AbortSignal。
//
// 最后还有第 7 课的“经手”（wrap / run）的异步版本——dsh 里的 waterfall 就是这个样子。

/** 脚本模型。reply 是 async 的：真的模型要等网络，所以接口从一开始就得是异步的。 */
export class ScriptedModel {
  #lines;
  calls = []; // 每次收到的消息

  constructor(lines) {
    this.#lines = [...lines];
  }

  async reply(messages) {
    this.calls.push([...messages]);
    const index = this.calls.length - 1;
    if (index >= this.#lines.length) throw new Error(`台词用完了：这是第 ${index + 1} 次调用`);
    const line = this.#lines[index];
    return typeof line === "string" ? { text: line, toolCalls: [] } : line;
  }
}

/** 写台词用：造一个带工具请求的回答。calls 是若干个 [编号, 工具名, 参数]。 */
export function askFor(...calls) {
  return { text: "", toolCalls: calls.map(([id, name, args]) => ({ id, name, arguments: args })) };
}

/** 工具箱。工具的 run 可以是普通函数，也可以是 async 函数：await 对两种都管用。 */
export class ToolBox {
  #tools = new Map();

  constructor(tools) {
    for (const tool of tools) this.#tools.set(tool.name, tool);
  }

  async execute(call, signal) {
    const tool = this.#tools.get(call.name);
    if (tool === undefined) return `错误：没有叫 ${call.name} 的工具`;
    try {
      return String(await tool.run(call.arguments, signal));
    } catch (error) {
      return `错误：${error.message}`;
    }
  }
}

/**
 * 做一个回合。messages 会被追加。返回 { outcome, text, steps }。
 * signal：一个 AbortSignal。它被触发之后，循环在下一个检查点停下。
 */
export async function runTurn({ model, toolbox, messages, maxSteps = 20, signal }) {
  let steps = 0;
  while (true) {
    if (signal?.aborted) return { outcome: "cancelled", text: "（已取消。）", steps };
    if (steps >= maxSteps) return { outcome: "max_steps", text: `（做了 ${steps} 步还没有结束，先停在这里。）`, steps };
    steps += 1;

    let reply;
    try {
      reply = await model.reply(messages); // 在这里停下等模型。停下的只是这个回合，别的回合可以趁这个空往前走
    } catch (error) {
      return { outcome: "model_error", text: `（调用模型出错：${error.message}）`, steps };
    }

    // 几份请求一起开始、一起等。结果的顺序和请求的顺序一致，和谁先做完无关
    const results = await Promise.all(reply.toolCalls.map((call) => toolbox.execute(call, signal)));

    // 一步要么整个记下，要么完全不记（第 4 课）：全部结果都到齐了才往 messages 里放
    messages.push({ role: "assistant", text: reply.text, toolCalls: reply.toolCalls });
    reply.toolCalls.forEach((call, index) => messages.push({ role: "tool", text: results[index], toolCallId: call.id }));

    if (reply.toolCalls.length === 0) return { outcome: "done", text: reply.text, steps };
  }
}

/** “经手”的异步版本。经手的函数是 async 的：(value, next) => 结果，里面写 await next(value)。 */
export class Waterfall {
  #middlewares = [];

  wrap(middleware) {
    this.#middlewares.push(middleware);
    return () => this.#middlewares.splice(this.#middlewares.indexOf(middleware), 1); // 撤销
  }

  async run(value, final) {
    let chain = final;
    for (const middleware of [...this.#middlewares].reverse()) {
      const inner = chain;
      chain = (current) => middleware(current, inner);
    }
    return chain(value);
  }
}
