// 第 10 课示例：Promise、async / await。
//
// 运行：node promises.mjs

import assert from "node:assert/strict";

/** 等 ms 毫秒。返回一个 Promise：ms 毫秒之后它“兑现”。 */
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** 一个假的“慢操作”：等一会儿，然后给出结果。真的读文件、发请求都是这个样子。 */
async function slowDouble(n, ms = 20) {
  await sleep(ms);
  if (n < 0) throw new Error(`不能是负数：${n}`);
  return n * 2;
}

async function basics() {
  // 调用一个 async 函数，立刻拿到的不是结果，而是一张“欠条”（Promise）
  const promise = slowDouble(21);
  assert.ok(promise instanceof Promise);

  // await：在这里停下，等欠条兑现，拿到结果。停下的只是这个函数，别的代码可以趁这个空运行
  const result = await promise;
  assert.equal(result, 42);

  // 平时两步写在一起
  assert.equal(await slowDouble(5), 10);
}

async function forgettingAwait() {
  // 最常见的错：忘了写 await。不报错——拿到的是欠条本身
  const wrong = slowDouble(21);
  assert.notEqual(wrong, 42);
  assert.equal(`结果是 ${wrong}`, "结果是 [object Promise]"); // 界面上出现这几个字，就是哪里忘了 await
  assert.equal(await wrong, 42);
}

async function errors() {
  // 出错的欠条叫“被拒绝”。await 它，就在这里抛出异常，可以用普通的 try / catch 接
  try {
    await slowDouble(-1);
    assert.fail("应该抛异常");
  } catch (error) {
    assert.equal(error.message, "不能是负数：-1");
  }

  // 要是没写 await：try / catch 接不住——抛异常的时候，这段代码早就离开 try 了
  let caught = false;
  let promise;
  try {
    promise = slowDouble(-1); // 没有 await
  } catch {
    caught = true;
  }
  assert.equal(caught, false);
  await assert.rejects(promise, { message: "不能是负数：-1" }); // 在这里把它接住，免得程序因为“没人管的错误”而退出
}

async function oneAfterAnother() {
  // 一个一个来：每个 20 毫秒，三个 60 毫秒
  const start = Date.now();
  const results = [];
  for (const n of [1, 2, 3]) {
    results.push(await slowDouble(n));
  }
  assert.deepEqual(results, [2, 4, 6]);
  return Date.now() - start;
}

async function allAtOnce() {
  // 一起来：先把三张欠条都拿到手（三件事都开始了），再一起等。总共 20 毫秒多一点
  const start = Date.now();
  const promises = [1, 2, 3].map((n) => slowDouble(n));
  const results = await Promise.all(promises); // 结果的顺序和欠条的顺序一样，不管谁先做完
  assert.deepEqual(results, [2, 4, 6]);
  return Date.now() - start;
}

async function partialFailure() {
  // Promise.all：有一个失败，整个就失败（别的结果拿不到）
  await assert.rejects(Promise.all([slowDouble(1), slowDouble(-1), slowDouble(3)]), { message: "不能是负数：-1" });

  // Promise.allSettled：每一个成功还是失败都告诉你。一份工具请求失败不该连累别的（第 3 课）
  const settled = await Promise.allSettled([slowDouble(1), slowDouble(-1), slowDouble(3)]);
  assert.deepEqual(settled.map((item) => item.status), ["fulfilled", "rejected", "fulfilled"]);
  assert.equal(settled[0].value, 2);
  assert.equal(settled[1].reason.message, "不能是负数：-1");
}

async function timeout() {
  // Promise.race：谁先有结果就用谁的。用它给一件事加上时限
  async function withTimeout(promise, ms) {
    const late = sleep(ms).then(() => {
      throw new Error(`超过 ${ms} 毫秒`);
    });
    return Promise.race([promise, late]);
  }
  assert.equal(await withTimeout(slowDouble(1, 10), 200), 2);
  await assert.rejects(withTimeout(slowDouble(1, 200), 10), { message: "超过 10 毫秒" });
  // 注意：超时之后，那件慢的事**并没有停**，只是没人等它了。真的要它停下，得用下面的办法
}

async function cancelling() {
  // AbortController：一个“取消”的开关。把它的 signal 交给做事的一方，做事的一方自己留意
  async function countTo(limit, signal) {
    for (let i = 1; i <= limit; i += 1) {
      if (signal.aborted) return `数到 ${i - 1} 被取消了`;
      await sleep(5);
    }
    return `数完了 ${limit}`;
  }
  const controller = new AbortController();
  const counting = countTo(1000, controller.signal);
  await sleep(30);
  controller.abort(); // 按下开关
  const result = await counting;
  assert.match(result, /^数到 \d+ 被取消了$/);
  assert.equal(await countTo(3, new AbortController().signal), "数完了 3");
}

async function streaming() {
  // 模型的回答是一个字一个字出来的。这种“陆续到来的一串东西”用 async 生成器和 for await 表示
  async function* tokens(text) {
    for (const char of text) {
      await sleep(2);
      yield char; // 出一个，停一下
    }
  }
  let received = "";
  for await (const token of tokens("你好，世界")) {
    received += token; // 每到一个就可以马上显示
  }
  assert.equal(received, "你好，世界");
}

await basics();
await forgettingAwait();
await errors();
const sequential = await oneAfterAnother();
const parallel = await allAtOnce();
await partialFailure();
await timeout();
await cancelling();
await streaming();
console.log(`三个各要 20 毫秒的操作：一个一个来用了 ${sequential} 毫秒，一起来用了 ${parallel} 毫秒`);
console.log("promises.mjs：全部检查通过");
