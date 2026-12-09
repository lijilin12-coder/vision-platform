// 第 9 课示例：类、this、“长得像就行”。
//
// 运行：node classes.mjs

import assert from "node:assert/strict";

class Budget {
  #used = 0; // 名字以 # 开头的成员是私有的：类的外面真的访问不到（不像 Python 只是约定）

  constructor(maxRounds) {
    this.maxRounds = maxRounds; // 和 Python 的 self 一样，this 必须写出来；但不用写在参数表里
  }

  spend() {
    if (this.#used >= this.maxRounds) return false;
    this.#used += 1;
    return true;
  }

  get used() {
    return this.#used; // getter：外面写 budget.used，不带括号，其实是在调用这个函数
  }
}

function plainClass() {
  const budget = new Budget(2); // 创建对象要写 new（和 C++ 一样，和 Python 不一样）
  assert.equal(budget.spend(), true);
  assert.equal(budget.spend(), true);
  assert.equal(budget.spend(), false);
  assert.equal(budget.used, 2);
  assert.equal(budget.maxRounds, 2); // 没有 # 的成员是公开的
  assert.equal(budget.whatever, undefined); // 读不存在的成员：照例不报错
}

function thisIsDecidedByTheCall() {
  // JS 最出名的坑：this 是谁，不由函数写在哪里决定，由**怎么调用**决定
  const budget = new Budget(1);
  assert.equal(budget.spend(), true); // budget.spend()：this 是 budget

  const spend = budget.spend; // 把方法单独拿出来
  assert.throws(() => spend(), TypeError); // 直接调用：this 是 undefined，一访问成员就出错

  // 把方法当回调传给别人时就会踩到。两个办法：
  const viaArrow = () => budget.spend(); // 一、包一层箭头函数（最常见）
  const viaBind = budget.spend.bind(budget); // 二、bind：做一个 this 固定为 budget 的新函数
  assert.equal(viaArrow(), false);
  assert.equal(viaBind(), false);

  // 箭头函数没有自己的 this，它用的是外面那一层的 this。所以在方法里写回调时用箭头函数
  class Collector {
    items = [];
    addAll(values) {
      values.forEach((value) => this.items.push(value)); // 这里的 this 就是 addAll 的 this
    }
  }
  const collector = new Collector();
  collector.addAll([1, 2]);
  assert.deepEqual(collector.items, [1, 2]);
}

// ---- 长得像就行 ----

class Parrot {
  say(heard) {
    return heard;
  }
}

class Scripted {
  #lines;
  #next = 0;

  constructor(lines) {
    this.#lines = [...lines];
  }

  say(heard) {
    if (this.#next >= this.#lines.length) throw new Error("台词用完了");
    return this.#lines[this.#next++];
  }
}

function converse(speaker, questions) {
  return questions.map((question) => speaker.say(question));
}

function duckTyping() {
  // 和 Python 一样是鸭子类型：只要有 say 方法就行，不用继承同一个基类
  assert.deepEqual(converse(new Parrot(), ["你好", "再见"]), ["你好", "再见"]);
  assert.deepEqual(converse(new Scripted(["第一句", "第二句"]), ["?", "?"]), ["第一句", "第二句"]);
  // 连类都不需要：随手写一个有 say 方法的对象也行
  assert.deepEqual(converse({ say: (heard) => heard + "！" }, ["你好"]), ["你好！"]);

  const actor = new Scripted(["只有一句"]);
  actor.say("?");
  assert.throws(() => actor.say("?"), { message: "台词用完了" });
}

function inheritance() {
  class Loud extends Parrot {
    say(heard) {
      return super.say(heard) + "！"; // super 调用父类的同名方法
    }
  }
  assert.equal(new Loud().say("你好"), "你好！");
  assert.ok(new Loud() instanceof Parrot);
}

plainClass();
thisIsDecidedByTheCall();
duckTyping();
inheritance();
console.log("classes.mjs：全部检查通过");
