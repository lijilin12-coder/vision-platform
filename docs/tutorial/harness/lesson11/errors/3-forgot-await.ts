// 忘了 await（第 10 课第 3 节）。JavaScript 里这不报错，拿到的是欠条。
import type { Message, Model } from "../types.ts";

export async function firstWords(model: Model, messages: Message[]): Promise<string> {
  const reply = model.reply(messages);
  return reply.text.slice(0, 10);
}
