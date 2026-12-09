// 第 10 课示例：只有一个线程，和一个“待办的事”的队列。
//
// 运行：node eventloop.mjs
//
// JavaScript 的代码只在一个线程里运行。“等一会儿再做”的事不是另开一个线程去等，
// 而是登记到一个队列里；当前这段代码从头到尾跑完之后，才轮到队列里的下一件。

import assert from "node:assert/strict";

// ---- 一：等待的事排在后面 ----

const order = [];

order.push("一：开始");
setTimeout(() => order.push("四：定时器到了（等了 0 毫秒）"), 0); // “0 毫秒之后做”——也得等当前这段代码跑完
Promise.resolve().then(() => order.push("三：Promise 的后续")); // 排在定时器前面：它在另一个更优先的队列里
order.push("二：结束");

// 这时候 order 里只有两项：登记的两件事都还没有做
assert.deepEqual(order, ["一：开始", "二：结束"]);

// ---- 二：一段代码不会被打断 ----

let counter = 0;
function increaseManyTimes() {
  for (let i = 0; i < 100000; i += 1) {
    counter += 1; // 没有锁。不需要：这个循环跑完之前，别的任何代码都没有机会运行
  }
}
setTimeout(increaseManyTimes, 0);
setTimeout(increaseManyTimes, 0);

// ---- 三：所以，一段代码也不能占着不放 ----

let ticks = 0;
const ticker = setInterval(() => (ticks += 1), 1); // 每 1 毫秒加一

setTimeout(() => {
  const before = ticks;
  const start = Date.now();
  while (Date.now() - start < 50) {
    // 白白转 50 毫秒。这期间定时器到点了也没有人去做它
  }
  assert.equal(ticks, before); // 这 50 毫秒里 ticks 一次都没有加
}, 10);

// ---- 最后检查 ----

setTimeout(() => {
  clearInterval(ticker);
  assert.deepEqual(order, ["一：开始", "二：结束", "三：Promise 的后续", "四：定时器到了（等了 0 毫秒）"]);
  assert.equal(counter, 200000); // 两次各加十万，一次都没有丢
  for (const line of order) console.log(line);
  console.log("eventloop.mjs：全部检查通过");
}, 100);
