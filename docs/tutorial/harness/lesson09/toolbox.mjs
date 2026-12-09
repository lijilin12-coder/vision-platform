// 第 9 课的小项目：把第 3 课的工具箱用 JavaScript 再写一遍。
//
// 对照着 ../lesson03/tools.py 读。逻辑一模一样：先检查，再执行；出了错不抛异常，
// 而是把“出了什么问题”写成文字返回。
//
// export 表示“别的文件可以用这个名字”。用的那一方写：
//     import { ToolBox, ToolError } from "./toolbox.mjs";

export const MAX_RESULT_CHARS = 2000;

/** 工具自己发现做不了。说明文字是写给模型看的。 */
export class ToolError extends Error {}

const TYPE_CHECKS = {
  string: (value) => typeof value === "string",
  integer: (value) => Number.isInteger(value),
  number: (value) => typeof value === "number" && !Number.isNaN(value),
  boolean: (value) => typeof value === "boolean",
};

/** 按 JSON Schema 检查参数。没问题返回空字符串，有问题返回说明。 */
export function checkArguments(schema, args) {
  const properties = schema.properties ?? {};
  // 模型给的参数可能根本不是一个对象。Python 版不用查这个，因为 dict 的类型在别处保证了
  if (typeof args !== "object" || args === null || Array.isArray(args)) {
    return "参数应该是一个对象";
  }
  for (const name of Object.keys(args)) {
    // 不能写 properties[name] === undefined 来判断“有没有这个参数”：
    // 对象上本来就带着 toString、constructor 这些名字，模型要是起了这样的参数名就会蒙混过去
    if (!Object.hasOwn(properties, name)) {
      const known = Object.keys(properties).join("、") || "（没有）";
      return `不认识的参数 ${name}。这个工具的参数：${known}`;
    }
  }
  for (const name of schema.required ?? []) {
    if (!Object.hasOwn(args, name)) return `缺少参数 ${name}`;
  }
  for (const [name, value] of Object.entries(args)) {
    const expected = properties[name].type;
    const check = TYPE_CHECKS[expected];
    if (check && !check(value)) {
      return `参数 ${name} 应该是 ${expected}，收到的是 ${JSON.stringify(value)}`;
    }
  }
  return "";
}

/** 太长的结果只留开头，并且明说省略了多少。 */
export function truncate(text, limit = MAX_RESULT_CHARS) {
  if (text.length <= limit) return text;
  return `${text.slice(0, limit)}\n…（后面还有 ${text.length - limit} 个字符，没有显示）`;
}

export class ToolBox {
  #tools = new Map();

  /** tools：一组 { name, description, parameters, run }。run 收一个参数对象，返回一段文字。 */
  constructor(tools) {
    for (const tool of tools) this.#tools.set(tool.name, tool);
  }

  /** 交给模型看的说明：不包含 run。 */
  specs() {
    return [...this.#tools.values()].map(({ name, description, parameters }) => ({ name, description, parameters }));
  }

  /** 执行一份请求，返回要交回给模型的文字。无论发生什么都不抛异常。 */
  execute(call) {
    if (call.problem) return `错误：${call.problem}`;

    const tool = this.#tools.get(call.name);
    if (tool === undefined) {
      return `错误：没有叫 ${call.name} 的工具。可以用的工具：${[...this.#tools.keys()].join("、")}`;
    }

    const problem = checkArguments(tool.parameters, call.arguments);
    if (problem) return `错误：${problem}`;

    try {
      return truncate(String(tool.run(call.arguments)));
    } catch (error) {
      if (error instanceof ToolError) return `错误：${error.message}`;
      return `错误：工具 ${call.name} 运行时出错：${error}`;
    }
  }
}
