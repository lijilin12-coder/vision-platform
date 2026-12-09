// 第 11 课：带类型的事件——第 7 课练习 4（“名字写错了要报错”）的答案，由编译器来做。
//
// 做法：先用一个 interface 列出“有哪些事、每件事的听众长什么样”，
// 再让 on / emit 的类型都从这张表里查。dsh 的事件用的是同一个办法（它叫 typed events）。

import type { TurnResult } from "./types.ts";

/** 这张表就是全部合法的事件。名字 → 听众的类型。 */
export interface EventMap {
  "turn/start": (text: string) => void;
  "step/done": (step: number, newMessages: number) => void;
  "turn/done": (result: TurnResult) => void;
}

export class Events {
  // 每件事对应一组听众。Partial：不是每件事都已经有人听
  readonly #listeners: { [Name in keyof EventMap]?: EventMap[Name][] } = {};

  /**
   * <Name extends keyof EventMap>：Name 只能是表里的名字之一。
   * listener 的类型是 EventMap[Name]：编译器按你写的名字去表里查出听众该长什么样。
   */
  on<Name extends keyof EventMap>(name: Name, listener: EventMap[Name]): () => void {
    const listeners: EventMap[Name][] = (this.#listeners[name] ??= []);
    listeners.push(listener);
    return () => void listeners.splice(listeners.indexOf(listener), 1);
  }

  /** Parameters<函数类型>：这个函数的参数表。所以 emit 时给的数据也按表检查。 */
  emit<Name extends keyof EventMap>(name: Name, ...data: Parameters<EventMap[Name]>): void {
    for (const listener of this.#listeners[name] ?? []) {
      (listener as (...args: Parameters<EventMap[Name]>) => void)(...data);
    }
  }
}
