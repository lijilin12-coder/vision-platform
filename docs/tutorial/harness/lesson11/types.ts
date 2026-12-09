// 第 11 课：这个小 harness 里的数据长什么样。
//
// 这个文件里只有类型，没有一行会运行的代码。Node.js 运行它的时候把类型全部擦掉，剩下的是空的。
// 对照 ../lesson10/agent.mjs：那里这些形状只存在于注释和作者的脑子里。

/** 模型的一份工具请求。 */
export interface ToolCall {
  id: string;
  name: string;
  arguments: Record<string, unknown>; // 一个对象，键是文字，值是什么还不知道（unknown：用之前必须先查）
}

/**
 * 一条消息。四种角色带的东西不一样，所以写成四种形状“之一”。
 * 每种形状都有 role，而且 role 的值各不相同——靠它就能分清手上是哪一种（见 basics.ts 的 describe）。
 */
export type Message =
  | { role: "system"; text: string }
  | { role: "user"; text: string }
  | { role: "assistant"; text: string; toolCalls: ToolCall[] }
  | { role: "tool"; text: string; toolCallId: string };

/** 模型的一次回答。 */
export interface Reply {
  text: string;
  toolCalls: ToolCall[];
}

/** 模型的接口：只有一个方法。实现它的类不用声明“我实现了 Model”，长得对就行。 */
export interface Model {
  reply(messages: Message[]): Promise<Reply>;
}

/** 一个工具。run 可以直接返回文字，也可以返回“将来给文字”的欠条。 */
export interface Tool {
  name: string;
  run(args: Record<string, unknown>, signal?: AbortSignal): string | Promise<string>;
}

/** 回合的结束原因：只能是这四个词之一。写成别的词，编译不过。 */
export type Outcome = "done" | "max_steps" | "model_error" | "cancelled";

export interface TurnResult {
  outcome: Outcome;
  text: string;
  steps: number;
}

/** runTurn 的参数。带 ? 的可以不给。 */
export interface TurnOptions {
  model: Model;
  toolbox: { execute(call: ToolCall, signal?: AbortSignal): Promise<string> };
  messages: Message[];
  maxSteps?: number;
  signal?: AbortSignal;
}

/**
 * 成功带着值，失败带着原因——项目里 C++ 的 Result<T> 就是这个。
 * <T> 是“泛型”：T 是一个留着以后填的类型，和 C++ 的 template<typename T> 是一回事。
 */
export type Result<T> = { ok: true; value: T } | { ok: false; code: string; message: string };
