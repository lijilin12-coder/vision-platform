# 第 10 课：异步

> 预计用时：2.5 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

## 这一课要回答的问题

打开 `dsh` 或者项目界面的任何一个文件，到处是 `async`、`await`、`Promise`。不懂它们，一行都读不下去。

1. JavaScript 只有一个线程。那它在等网络、等文件的时候，怎么还能做别的？
2. `Promise` 是什么？`async` 和 `await` 做了什么？
3. 最常见的错是什么？
4. 几件事怎么同时做？怎么取消？

这一课的小项目是把第 4 课的循环用 JavaScript 再写一遍。前几课的 Python 版里，调用模型、执行工具都是“调用，等它返回”；JavaScript 里它们是异步的。

## 1. 只有一个线程

C++ 里要同时做几件事，就开几个线程，再用互斥量防止它们同时改一样东西。JavaScript 的做法完全不同：**你的代码只在一个线程里运行**，外加一个“待办的事”的队列。

规则只有两条：

1. **一段代码一旦开始运行，就从头跑到尾，中间不会被打断。**
2. **“等一会儿再做”的事（定时器到点了、网络回应到了）排进队列。当前这段代码跑完之后，才轮到队列里的下一件。**

这套机制叫**事件循环**。运行 `node eventloop.mjs`：

```javascript
order.push("一：开始");
setTimeout(() => order.push("四：定时器到了（等了 0 毫秒）"), 0);
Promise.resolve().then(() => order.push("三：Promise 的后续"));
order.push("二：结束");
```

```
一：开始
二：结束
三：Promise 的后续
四：定时器到了（等了 0 毫秒）
```

“0 毫秒之后做”的事排在了“结束”的后面：它得等当前这段代码跑完。

这两条规则带来的后果，和 C++ 的线程对照：

| | C++ 多线程 | JavaScript |
|---|---|---|
| 两段代码会不会同时改一个变量 | 会，所以要加锁 | **不会**。一段代码跑完之前，别的代码没有机会运行。所以没有锁 |
| 一段代码算了很久 | 别的线程照常跑 | **所有别的事都卡住**：定时器不触发，网络回应没人处理，界面不动 |
| 适合 | 计算量大的事 | 大部分时间在等的事（等网络、等文件、等人） |

[`eventloop.mjs`](eventloop.mjs) 的后两段各演示了一条：十万次 `counter += 1` 做两遍，不加锁，一次不丢；白白转 50 毫秒的循环期间，每毫秒一次的定时器一次都没有触发。

harness 正好是“大部分时间在等”的程序：等模型回答，等命令跑完，等人批准。所以它用这种做法很合适。

## 2. Promise：一张欠条

一件要等的事（比如发一个网络请求），调用它的时候不会停下来等。它**立刻**返回一样东西，叫 `Promise`。可以把它想成一张**欠条**：“结果现在没有，将来给你。”

欠条有三种状态：还没兑现；兑现了（带着结果）；被拒绝了（带着错误）。

（C++ 里也有同名的东西：C++ 教程第 16 课的 `std::promise` 和 `std::future`。想法相同，都是“结果将来才有”；不同的是 C++ 里等结果要占着一个线程，JavaScript 里不占。）

```javascript
async function slowDouble(n) {     // async：这个函数返回的是欠条
  await sleep(20);                 // await：在这里停下，等这张欠条兑现
  return n * 2;
}

const promise = slowDouble(21);    // 立刻拿到欠条
const result = await promise;      // 等它兑现，拿到 42
```

两个关键字：

| | 意思 |
|---|---|
| `async function` | 这个函数里面可以用 `await`；它返回的一定是一张欠条 |
| `await 欠条` | **在这里停下**，等欠条兑现，把结果拿出来。欠条被拒绝的话，在这里抛出异常 |

`await` 的“停下”要理解准确：**停下的只是这一个函数。** 它把“这个函数剩下的部分”排进队列，等欠条兑现了再接着做；这期间线程是空的，可以去做别的事。所以 `await` 就是第 1 节规则 1 的例外之处：一个 `async` 函数会在每个 `await` 那里让出去。

`await` 只能写在 `async` 函数里面（以及 `.mjs` 文件的最外层）。所以“异步”会传染：一个函数里有 `await`，它就得是 `async` 的；调用它的函数要等它，也得是 `async` 的；一直传到最外面。这就是为什么 `dsh` 里几乎每个函数都是 `async` 的。

（在 `async` / `await` 出现之前，要写成 `promise.then((result) => { … })`，一层套一层。旧代码里会见到，意思一样。）

## 3. 最常见的错：忘了 `await`

```javascript
const wrong = slowDouble(21);     // 忘了 await
`结果是 ${wrong}`                 // "结果是 [object Promise]"
```

**不报错。** 拿到的是欠条本身，不是结果（又是第 9 课第 3 节）。界面上出现 `[object Promise]` 这几个字，就是哪里忘了 `await`。

忘了 `await` 还有一个更隐蔽的后果：**`try` / `catch` 接不住它的错误。**

```javascript
try {
  slowDouble(-1);          // 没有 await。立刻返回欠条，这一行“成功”了
} catch {
  // 永远到不了这里：等它真的出错的时候，这段代码早就离开 try 了
}
```

没有人管的出错的欠条，会让整个 Node.js 程序退出，报 `unhandled rejection`。

所以读代码时的一条规矩：**看到调用一个 `async` 函数，就找它前面的 `await`。** 没有的话，要么是故意的（下一节：先都拿到手，再一起等），要么是个错。

## 4. 一个一个来，还是一起来

[`promises.mjs`](promises.mjs) 里，三个各要 20 毫秒的操作，两种写法：

```javascript
// 一个一个来
for (const n of [1, 2, 3]) {
  results.push(await slowDouble(n));       // 等第一个做完，才开始第二个
}

// 一起来
const promises = [1, 2, 3].map((n) => slowDouble(n));   // 三件事都开始了，拿到三张欠条
const results = await Promise.all(promises);            // 一起等
```

```
三个各要 20 毫秒的操作：一个一个来用了 62 毫秒，一起来用了 20 毫秒
```

“一起来”并没有用到三个线程。三件事都只是在**等**（等定时器、等网络），等的时候不占线程，所以可以同时等。

`Promise.all` 的结果顺序和欠条的顺序一样，不管谁先做完。

| | 做什么 | 有一个失败时 |
|---|---|---|
| `Promise.all([…])` | 等全部做完 | 整个失败，别的结果拿不到 |
| `Promise.allSettled([…])` | 等全部做完 | 每一个成功还是失败都告诉你 |
| `Promise.race([…])` | 谁先有结果用谁的 | 用来给一件事加时限 |

这对 harness 很有用。第 3 课说过，模型一次回答里可以带好几份工具请求。Python 版是一份一份做的；JavaScript 里可以一起做。

## 5. 取消

第 4 课的取消靠的是 Ctrl+C 引发的异常。JavaScript 里用的是一个开关，叫 `AbortController`：

```javascript
const controller = new AbortController();
const turn = runTurn({ …, signal: controller.signal });   // 把开关的“信号”那一头交给做事的一方
controller.abort();                                        // 按下开关
```

做事的一方自己留意：

```javascript
if (signal?.aborted) return { outcome: "cancelled", … };
```

要注意的是：**按下开关并不会让正在运行的代码停下来**（第 1 节规则 1：代码不会被打断）。它只是把一个标记设成了真。做事的一方在自己选的检查点上看一眼，发现被取消了，自己收拾好再退出。

这比 Ctrl+C 的异常好控制：第 4 课为了“取消时消息列表不能留下半截”费了不少事；这里检查点是自己选的，选在一步和一步之间，自然就不会停在半截。

同样的道理，`Promise.race` 做出来的“超时”只是**不等了**，那件慢的事并没有停。要它真的停，得把 `signal` 交给它，它自己配合。

## 6. 陆续到来的一串东西

模型的回答是一个字一个字出来的。这种“不是一次给全，而是陆续到来”的东西，用 `for await` 来读：

```javascript
for await (const token of tokens("你好，世界")) {
  received += token;       // 每到一个就可以马上显示
}
```

读 `dsh` 里和模型打交道的代码时会见到它。知道它的意思是“一个一个地等、一个一个地拿”就够了。

## 7. 小项目：异步的循环

[`agent.mjs`](agent.mjs) 是第 4 课 `loop.py` 的翻译，只保留了最核心的部分。对照着读：

```javascript
export async function runTurn({ model, toolbox, messages, maxSteps = 20, signal }) {
  let steps = 0;
  while (true) {
    if (signal?.aborted) return { outcome: "cancelled", text: "（已取消。）", steps };
    if (steps >= maxSteps) return { outcome: "max_steps", … };
    steps += 1;

    let reply;
    try {
      reply = await model.reply(messages);
    } catch (error) {
      return { outcome: "model_error", … };
    }

    const results = await Promise.all(reply.toolCalls.map((call) => toolbox.execute(call, signal)));

    messages.push({ role: "assistant", text: reply.text, toolCalls: reply.toolCalls });
    reply.toolCalls.forEach((call, index) => messages.push({ role: "tool", text: results[index], toolCallId: call.id }));

    if (reply.toolCalls.length === 0) return { outcome: "done", text: reply.text, steps };
  }
}
```

和 Python 版相比，有三处因为“异步”而不同：

| | Python 版（第 4 课） | JavaScript 版 |
|---|---|---|
| 调用模型 | `reply = model.reply(messages)` | `reply = await model.reply(messages)` |
| 一步里的几份请求 | 一份一份做 | `Promise.all`：一起做，结果按请求的顺序排 |
| 取消 | 接住 `KeyboardInterrupt` | 在检查点上看 `signal.aborted` |

注意“一步要么整个记下，要么完全不记”仍然守住了：`Promise.all` 等全部结果都到齐，才往 `messages` 里放。

测试 [`agent.test.mjs`](agent.test.mjs) 里有两条值得看：

- **`一步里的几份请求是同时做的，结果的顺序仍然和请求一致`**：三份请求，第一份最慢。测试记下了“同一时刻最多有几份在做”（是 3），以及慢的那一份最后做完、它的结果却仍然排在第一。
- **`两个回合交替着往前走`**：同时开始两个回合，记下工具开始和结束的顺序，是“甲开始、乙开始、甲结束、乙结束”，不是“甲做完了乙才开始”。一个线程，两个回合，谁也不用等谁。这就是 `dsh` 能同时带着好几个会话的原因。

### 经手，也是异步的

第 7 课的“经手”（一层套一层），在 JavaScript 里是这个样子：

```javascript
waterfall.wrap(async (call, next) => {
  if (不允许(call)) return "没有执行：……";    // 不调用 next
  const result = await next(call);            // 往里传，等里面做完
  return 抹掉密钥(result);                     // 再改结果
});
```

和 Python 版只差一个 `await`。但这个 `await` 不能忘：忘了的话，`next(call)` 立刻返回一张欠条，“改结果”那一行就跑在了里面那层做完**之前**。测试 `经手：忘了 await next……` 演示的就是这个错。

`dsh` 的文档说经手的人“必须调用 `next()` 才会往下传”。第 13 课读它的插件代码时，看到的就是上面这种形状的函数。

## 8. 和项目的关系

打开 `web/src/platform/HttpPlatformClient.ts`。`CLAUDE.md` 里说的“只有这个文件可以调用 `fetch`”就是它。它的核心是这两个方法（去掉了类型，下一课再看类型）：

```javascript
async request(method, path, body) {
  let response;
  try {
    response = await fetch(this.base + path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new PlatformError("连不上后端服务（vision-runtime 是不是没有启动？）", "client.unreachable", 0);
  }
  return this.read(response);
}

async read(response) {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new PlatformError(data?.message ?? `后端返回了状态码 ${response.status}`, data?.code ?? "client.unknown", response.status);
  }
  return data;
}
```

现在每一行都应该读得懂：

- `fetch(…)` 发一个 HTTP 请求，返回欠条；`await` 等回应。
- 外面套着 `try` / `catch`：连不上的时候 `fetch` 的欠条被拒绝，`await` 在这里抛异常，被接住，换成一句给人看的话。**这里的 `await` 不能省**，省了 `catch` 就接不住（第 3 节）。
- `response.json()` 也是异步的（回应的内容可能还没收完）。`.catch(() => null)` 是旧式写法：内容不是合法的 JSON 时，不报错，当成 `null`。
- `data?.message ?? …`：第 9 课的两个写法。后端给了原因就原样用（`CLAUDE.md`：HTTP 接口把服务的 `code`、`message` 原样交出去）。

`web/src/assistant.ts` 里还有一处第 4 节的用法：打开方案助手的页面时，要取工作流、顾问、基准图集、会话四样东西，它用 `Promise.all` 一起取，而不是一样一样等：

```typescript
[state.workflows, state.advisors, state.goldenSets, state.sessions] = await Promise.all([ … ]);
```

它和第 2 课的 `openai_protocol.py` 做的是同一类事：把一次调用写成 HTTP 请求，把回应读回来，出错时变成一个统一的错误类型。

**项目的 C++ 一侧是另一种做法。** 工位的后台加载、推理服务用的是线程（C++ 教程第 15、16 课），`CLAUDE.md` 里有一条坑专门讲“程序退出前后台加载要先结束”。那是多线程才有的麻烦。两种做法各有适合的地方：检测一幅图像是计算，要占着处理器算，适合线程；harness 是等，适合事件循环。

## 9. 动手运行

在这个文件夹里：

```bash
node eventloop.mjs
```

```bash
node promises.mjs
```

```bash
node --test
```

## 10. 练习

1. **先猜再运行。** 下面这段打印的顺序是什么？

   ```javascript
   console.log("1");
   setTimeout(() => console.log("2"), 0);
   (async () => {
     console.log("3");
     await null;
     console.log("4");
   })();
   console.log("5");
   ```

2. **限制同时做的数量。** `Promise.all` 是全部一起开始。如果模型一次提了 50 份请求，全部同时做可能把机器压垮。写一个函数 `mapLimit(items, limit, fn)`：效果和 `Promise.all(items.map(fn))` 一样，但同一时刻最多有 `limit` 件在做。用测试里那种“记下最多同时有几份”的办法验证。
3. **工具的时限。** 给 `ToolBox.execute` 加上时限：一个工具超过 `ms` 毫秒没做完，结果就是“错误：超过 … 毫秒没有结束”。用 `Promise.race`。然后想一想第 5 节：那个超时的工具真的停了吗？怎么让它停？
4. **`allSettled` 版本。** 把 `runTurn` 里的 `Promise.all` 换成 `Promise.allSettled`。现在的代码用 `Promise.all` 为什么也不会因为一份请求失败而整个失败？（看 `ToolBox.execute`。）哪一种写法更保险？
5. **（读项目）** 在 `web/src/assistant.ts` 里找出所有的 `await`。每一个在等什么？有没有哪一处是故意不写 `await` 的？

## 11. 自测题

1. JavaScript 没有锁，为什么两段代码不会同时改坏一个变量？
2. 一段代码白白转了 50 毫秒，这期间定时器会触发吗？为什么？
3. `Promise` 是什么？它有哪三种状态？
4. `await` “停下”的是什么？线程这时候在做什么？
5. 为什么一个函数用了 `await`，调用它的函数往往也得是 `async` 的？
6. 忘了写 `await`，会报错吗？会看到什么？
7. 为什么忘了 `await` 的调用，外面的 `try` / `catch` 接不住它的错误？
8. “三个各要 20 毫秒的操作一起做只用了 20 毫秒”，用了三个线程吗？
9. `Promise.all` 和 `Promise.allSettled` 的区别是什么？
10. `controller.abort()` 会让正在运行的代码立刻停下吗？
11. 异步版的循环和第 4 课的 Python 版，有哪三处不同？
12. 经手的函数里忘了写 `await next(call)`，会出什么事？

## 下一课

[第 11 课：TypeScript 的类型](../lesson11/README.md)。
