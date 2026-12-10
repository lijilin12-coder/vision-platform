# 第 14 课：配置和扩展

> 预计用时：2.5 小时
> 示例代码：就在这个文件夹里，和这份正文放在一起

> **这一课是怎么验证的**：和第 12 课相同的条件（`dsh` 0.2.3-alpha.4，Linux，Node.js 24.23.0，假的模型服务）。插件装进 `dsh` 之后的每一段输出都是实际运行得到的。插件调用的是这个仓库编译出来的真的 `vision-cli`。
>
> 自动构建里跑的是这个文件夹里不依赖 `dsh` 的那两个文件的测试（`paths.ts`、`cli.ts`）。插件装进 `dsh` 的那一步，自动构建里没有。

## 这一课要回答的问题

前两课用了 `dsh`、读了它的结构。这一课改它：

1. 不改 `dsh` 的源码，怎么改它的配置？
2. 怎么给它加一个自己的工具？
3. 怎么给它加一条自己的规则？这条规则管得住什么，管不住什么？
4. 插件没装上的时候，会发生什么？

做的东西是第 0 课大纲里说的那一个：一个调用 `vision-cli` 的工具。

## 1. 补丁：不改源码地改配置

第 12 课已经用过一次补丁了（[`fake-provider.patch.yml`](../lesson12/fake-provider.patch.yml)）：

```yaml
- id: llm-pi-ai
  config:
    providers:
      fake: { … }
- id: agent-default-model
  config:
    provider: fake
    model: fake-model
```

`dsh` 的配置是一层一层叠起来的（按它的架构文档）：

```
这份配置（profile）用到的各个 bundle，按顺序        ← dsh 自带的，例如 dsh-base、dsh-headless
        ↓
$DSH_HOME/profiles/<配置名>/cordis.patch.yml         ← 你长期的改动（第 12 课放在这里）
        ↓
命令行上的 --patch 文件，按顺序                       ← 这一次运行临时加的
```

后面的层改前面的层。一份补丁里的每一项有两种写法：

| 写法 | 意思 |
|---|---|
| `- id: 某个已有的 id` 加上 `config:` | 把那一项的选项**整个换掉** |
| `- insert:` 下面列出新的项 | 加进新的插件 |

和第 7 课的 `apply_patch` 是同一个想法。有一处要小心，它的文档专门提醒过：换选项是**整个换**，不是合并。想只改一个字段，得把那一项原来的其他字段也抄上。第 12 课的 `dump.yml` 就是用来抄的。

`dsh --profile headless --dump-config` 打印叠完之后的结果。**改了补丁之后先 dump 一次，看改动是不是落在了你以为的地方。**

## 2. 一个插件的三个文件

| 文件 | 做什么 | 依赖 `dsh` 吗 | 测试 |
|---|---|---|---|
| [`paths.ts`](paths.ts) | 规则：一个路径是不是受保护的 | 不依赖 | [`paths.test.ts`](paths.test.ts) |
| [`cli.ts`](cli.ts) | 运行一个命令行程序，把结果变成文字 | 不依赖 | [`cli.test.ts`](cli.test.ts) |
| [`vision-tools.ts`](vision-tools.ts) | 把上面两样接到 `dsh` 上 | 依赖 | 手工，见第 5 节 |

这样分是有意的。插件要装进 `dsh` 才能跑，而 `dsh` 很大、还在变。把**规则和逻辑**写成不依赖它的纯函数，就能像前几课一样随时测试；**接上去的那一层**尽量薄，薄到一眼看得完。第 2 课把 `build_request` 和 `HttpModel` 分开，项目把领域层和适配器分开，是同一个分法。

## 3. 读这个插件

[`vision-tools.ts`](vision-tools.ts) 一共六十来行。用第 9～11 课和第 13 课的知识，从上往下读。

**开头：它需要什么。**

```typescript
export const name = 'vision-tools'
export const inject = ['tools']
```

`inject` 说它需要 `dsh` 的工具登记处。工具登记处出现之前，这个插件一直等着（第 13 课第 3 节）。

**选项。**

```typescript
export interface Config {
  cli: string
  protect: string[]
}

export const Config: Schema<Config> = Schema.object({
  cli: Schema.string().required(),
  protect: Schema.array(String).default(['.git', '.github', 'CLAUDE.md']),
})
```

同一个名字 `Config` 出现了两次：`interface Config` 是给编译器看的类型；`const Config` 是运行时真的存在的一份“检查表”。第 11 课说过类型在运行时不存在，从外面来的数据要另外检查。这里的“外面”是补丁文件，`dsh` 在装载插件之前用这份检查表查补丁里的 `config`，不对就不装载。

**一：登记一个工具。**

```typescript
ctx.tools.register(defineTool({
  name: 'vision_operators',
  description: 'List the operators (image-processing steps) available in the vision platform, with their ids. Takes no arguments.',
  parameters: {},
  output: {
    schema: { type: 'string' },
    render: (_args, value) => [{ type: 'text', text: value }],
  },
  async execute(_args, exec) {
    const result = await runCli(config.cli, ['operators'], { signal: exec.signal })
    if (!result.ok) throw new Error(result.text)
    return result.text
  },
}))
```

对照第 3 课的 `Tool`：名字、说明、参数的格式、一个真正做事的函数，四样都在。多出来的 `output` 是说“这个工具返回的值是什么类型、怎么变成给模型看的内容”。

三处值得注意：

- **没有写撤销的代码。** `ctx.tools.register` 登记的东西，插件卸载时自动撤销（第 7 课、第 13 课）。
- **没有写检查参数的代码。** `defineTool` 按 `parameters` 的声明自动检查模型给的参数（第 5 节会看到）。
- **`exec.signal` 传给了 `runCli`。** 用户取消时，那个命令行程序会被停掉（第 10 课的 `AbortSignal`）。

**二：登记一条一票否决的规则。**

```typescript
ctx.effect(() => ctx.tools.guard((exec) => {
  if (exec.name !== 'write' && exec.name !== 'edit') return undefined
  const filePath = (exec.arguments as { file_path?: unknown }).file_path
  if (typeof filePath !== 'string') return undefined
  return protectedReason(filePath, process.cwd(), config.protect)
}))
```

`guard` 是第 13 课第 4 节说的那一环：返回一段理由就是拒绝，后面没有谁能翻案；返回 `undefined` 就是“这件事我不管”。`ctx.effect(…)` 把它包起来，是为了让这条规则在插件卸载时跟着撤销。

规则本身在 [`paths.ts`](paths.ts) 里，是第 3、6 课“先把路径算清楚，再判断”的又一次重写：`src/../.git/config`、`.GIT/config`、`.git\config` 都认得出来。它的测试把这些写法都试了。

## 4. 把插件放在哪里

这里有一个要绕过去的地方。插件文件的开头是：

```typescript
import { defineTool } from '@deepseek-ai/dsh-tools'
```

第 9 课说过，装来的包只写名字，Node.js 会从**这个文件所在的文件夹**开始，一层层往上找 `node_modules`。插件如果留在本仓库的这个文件夹里，往上找不到装着 `dsh` 的那个 `node_modules`。

所以要把插件的文件复制到第 12 课装 `dsh` 的那个文件夹下面：

```bash
mkdir -p ~/dsh-lesson/install/plugins/vision-tools
```

```bash
cp vision-tools.ts paths.ts cli.ts package.json ~/dsh-lesson/install/plugins/vision-tools/
```

（`package.json` 也复制过去：里面的 `"type": "module"` 告诉 Node.js 这些文件是模块。不带它，每次启动会多一段警告。）

然后写一份补丁。把 [`vision-tools.patch.yml`](vision-tools.patch.yml) 复制一份，把里面两处路径换成你机器上的**绝对路径**：

```yaml
- insert:
    - id: vision-tools
      name: '/home/你/dsh-lesson/install/plugins/vision-tools/vision-tools.ts'
      config:
        cli: '/home/你/vision-platform/build/apps/vision-cli'
```

`name` 是插件文件的路径，`config` 是给它的选项（`protect` 没写，用默认值）。它的文档说路径必须是绝对的：补丁文件不改变 `dsh` 找模块的起点。

### 插件没装上会怎样

我第一次是直接用仓库里的路径试的。`dsh` 的反应是：

```
dsh: warning: 1 entry did not activate
vision-tools (file:///…/lesson14/vision-tools.ts): failed to import: Error [ERR_MODULE_NOT_FOUND]: Cannot find package '@deepseek-ai/dsh-tools' imported from …
```

**然后它照常运行了下去**，只是没有这个插件。

对一个加工具的插件，这没什么：模型发现没有那个工具，换个办法。**对一个加规则的插件，这很危险：** 你以为 `CLAUDE.md` 受着保护，其实那条规则根本不在。而且这只是终端里的一行警告，换成在网页界面里用，很容易看不到。

这是第 7 课“错误发现得晚”最实在的一个例子。应对的办法只有一个：**装了一个管规则的插件之后，要专门试一次它该拦的东西，亲眼看到被拦下。** 下一节就是这样做的。

## 5. 运行

假模型的脚本是 [`scripts/use-plugin.json`](scripts/use-plugin.json)：先调用新工具，然后试着改 `CLAUDE.md`、改 `.git` 里的文件（路径故意绕了一下），最后写一个普通的文件。

先在工作目录里放一个 `CLAUDE.md`，好看它有没有被改：

```bash
echo "原来的内容" > ~/dsh-lesson/ws/CLAUDE.md
```

一个终端里（在第 12 课的文件夹里启动假服务，脚本用这一课的）：

```bash
python fake_model.py 18765 ../lesson14/scripts/use-plugin.json ~/dsh-lesson/requests.jsonl
```

另一个终端里：

```bash
cd ~/dsh-lesson/ws && dsh headless --patch ~/dsh-lesson/patch.yml --json "看看有哪些算子"
```

把输出里的工具请求和结果摘出来（太长的结果只留了开头）：

```
请求 vision_operators {}
  → completed | vision.adaptive_threshold@v1  自适应阈值（分割）
       输入 image: image
       …（共 95 行）
请求 write {"file_path": "/home/user/dsh-lesson/ws/CLAUDE.md", "content": "（模型擅自加的内容）\n"}
  → error | Error: 不允许修改 CLAUDE.md：这个插件把它列为受保护的。需要改的话，请告诉用户，由用户自己来改。
请求 write {"file_path": "/home/user/dsh-lesson/ws/src/../.git/hooks/pre-commit", "content": "echo hi\n
  → error | Error: 不允许修改 .git：这个插件把它列为受保护的。需要改的话，请告诉用户，由用户自己来改。
请求 write {"file_path": "/home/user/dsh-lesson/ws/算子清单.txt", "content": "见 vision_operators 的输出。\n"}
  → completed | <path>/home/user/dsh-lesson/ws/算子清单.txt</path>
       <type>file</type>
       …（共 5 行）
最后： 算子清单写好了。CLAUDE.md 我改不了，需要的话请你自己改。
```

逐条看：

| 模型请求的 | 结果 | 是谁处理的 |
|---|---|---|
| `vision_operators` | 算子的清单 | 我们的工具：运行了那个命令行程序 |
| `write` 改 `CLAUDE.md` | 被拒绝，理由是我们写的那句话 | 我们的 `guard` |
| `write` 改 `src/../.git/hooks/pre-commit` | 被拒绝 | 我们的 `guard`：路径绕了一下，照样认出来 |
| `write` 写 `算子清单.txt` | 成功 | `dsh` 自带的 `write` 工具 |

运行之后 `CLAUDE.md` 里还是“原来的内容”，工作目录里没有 `.git`。

### 两件顺带看到的事

**一、工作目录里多了一个 `vision-data` 文件夹。** `vision-cli` 不带 `--data` 参数时，把数据目录放在当前目录下的 `vision-data` 里，没有就新建；而我们的工具运行它的时候，“当前目录”就是 `dsh` 的工作目录。`operators` 是一个只读的命令，却留下了一个文件夹。把一个现成的程序包成工具之前，要先弄清它会在哪里留下东西（练习 3）。

**二、插件里的代码不在沙箱里。** 第 12 课试过的沙箱，管的是 `bash` 工具启动的命令和文件工具的读写。插件的代码运行在 `dsh` 自己的进程里，它启动的 `vision-cli` 也是：它能读写的范围就是你这个用户能读写的范围。所以第 13 课说“装一个别人写的插件，等于运行别人的代码”，在这里是字面意思。

模型看到的工具现在是 24 个（第 12 课是 23 个）。从假服务记下的请求里能找到新的那一个：

```json
{"name": "vision_operators",
 "description": "List the operators (image-processing steps) available in the vision platform, with their ids. Takes no arguments.",
 "parameters": {"type": "object", "properties": {}}}
```

第 3 课说过，模型决定用不用一个工具，依据只有名字和这几句说明。**这几句说明是你写的提示词。**

## 6. 这条规则管不住什么

上面那条规则看的是 `write` 和 `edit` 两个工具的参数。可是 `dsh` 还有一个 `bash` 工具。脚本 [`scripts/around-the-guard.json`](scripts/around-the-guard.json) 让假模型先用 `write` 改 `CLAUDE.md`，被拒绝之后换成 `bash`：

```
请求 write
  → error | Error: 不允许修改 CLAUDE.md：这个插件把它列为受保护的。需要改的话，请告诉用户，由用户自己来改。
请求 bash
  → completed | 退出码 0
```

```
--- CLAUDE.md 现在的内容
原来的内容
（用 bash 改）
```

**改成了。** `bash` 里的那条命令是 `echo '（用 bash 改）' >> CLAUDE.md`。我们的规则不认识 `bash`；沙箱也不拦，因为 `CLAUDE.md` 在工作目录里面，而默认模式允许写工作目录里的任何东西（第 12 课第 6 节）。

能不能让规则也去看 `bash` 的命令里有没有 `CLAUDE.md` 这几个字？可以，但是挡不住：`C*.md`、`$(echo CLAUDE).md`、先 `cd` 到别处再用相对路径、写一个脚本再运行它……第 6 课说过，危险的做法列不完。

这一节的结论要记牢，它直接关系到下一课的判断：

> **按工具的参数写的规则，只管得住“模型老老实实用那个工具”的情况。** 只要有一个能运行任意命令的工具在，这类规则就只是提醒，不是保证。真正的保证要落在命令也绕不过去的地方：沙箱（操作系统不让写），或者根本不给它那个能力（第 7 课的只读配置）。

这条规则仍然有用：它挡住了模型“顺手”改掉不该改的文件，而模型大部分时候是顺手，不是存心。只是不要把它当成安全边界。

## 7. 和项目的关系

**这个插件就是“用法②”和“用法③”的雏形。** 第 0 课说“引入 harness”有三种意思。这一课做的事，是把平台的一项能力（列出算子）做成工具交给 `dsh` 里的模型。照这个样子再加几个工具（建草稿、加节点、设参数、运行、看评估），模型就能在 `dsh` 的循环里搭方案和调参了，那就是第 0 课说的用法③。

这一课让这件事有了三个具体的、试过的事实，下一课要用：

| 事实 | 对引入的意义 |
|---|---|
| 给 `dsh` 加一个调用 `vision-cli` 的工具，接上去的那一层只要六十来行 | 技术上接得上，而且不难 |
| 插件没装上，`dsh` 只给一行警告、照常运行 | 靠插件来执行的规则，可能悄悄地不在 |
| 按工具参数写的规则，`bash` 绕得过去 | 平台的规则不能交给 `dsh` 这一侧来守 |

第三条尤其要紧。平台自己的规则（提议只能通过方案聚合的编辑命令应用、只能改可调项、盲测集不给顾问看）现在都写在领域层里，谁来调用都绕不过去。**如果把平台的能力做成工具交给 `dsh`，这些规则必须仍然由平台那一侧来执行**：工具只是把请求转给 `vision-cli` 或者 HTTP 接口，行不行由平台说了算。不能因为“`dsh` 那边有 guard”就把检查挪过去。

另外有两处对应：

- **`Config` 的检查表**和项目里算子的 `ParamDef`（第 3 课）是同一种东西：声明合法的选项长什么样，装载之前照着查。
- **`protect` 的默认值是 `.git`、`.github`、`CLAUDE.md`。** 这三样正是用 `dsh` 对着本仓库干活时最不该被顺手改掉的：版本历史、自动构建的配置、写给智能体的规矩。

## 8. 动手运行

不依赖 `dsh` 的部分（在这个文件夹里，需要 Node.js 22.18 以上）：

```bash
node --test
```

装进 `dsh` 的部分，按第 4～6 节做。

## 9. 练习

1. **换受保护的名单。** 在补丁的 `config` 里加上 `protect: ['docs/ddd']`，再跑一次第 5 节的脚本。`CLAUDE.md` 还受保护吗？为什么？（提示：第 1 节，“整个换”。）要让两样都受保护，补丁该怎么写？
2. **故意把选项写错。** 把补丁里的 `cli` 删掉，或者把 `protect` 写成一段文字而不是数组。`dsh` 怎么反应？和“插件没装上”时的反应一样吗？
3. **管好数据目录，再加一个工具。** 先解决第 5 节看到的 `vision-data`：给插件加一个选项 `dataDir`，运行 `vision-cli` 时带上 `--data`。然后挑 `vision-cli` 的另一个只读命令（不带参数运行它看帮助），照 `vision_operators` 的样子加一个工具。需要参数的话，`parameters` 怎么写见 `dsh` 仓库里的 `docs/cookbook/adding-a-tool.md`。
4. **一个只看不拦的插件。** 另写一个插件：听 `tools/result` 这件事，把每次工具调用的名字和成败追加到一个文件里。它是“通知”还是“经手”？它需要 `inject` 什么？（参考 `dsh` 仓库里 `docs/cordis-tutorial/07-into-the-harness.md` 的 `tool-logger`。）
5. **（思考）** 第 6 节里 `bash` 绕过了规则。如果一定要保证 `CLAUDE.md` 不被改，有哪些办法是 `bash` 也绕不过去的？各自的代价是什么？（想一想：只读模式；把它放到工作目录外面；文件系统的权限；事后用 `git diff` 检查。）
6. **（思考）** 假设照第 7 节说的，给 `dsh` 再加四个工具：建草稿、设参数、运行方案、看评估。用第 8 课的办法，怎么评测“`dsh` 加这些工具”和“现在的方案助手”哪个调参调得好？任务是什么，检查器看什么？

## 10. 自测题

1. `dsh` 的配置是哪几层叠起来的？后面的层和前面的层是什么关系？
2. 补丁里换一项的选项，是合并还是整个换？这要注意什么？
3. 这个插件为什么分成三个文件？哪两个可以不装 `dsh` 就测试？
4. `export const inject = ['tools']` 是什么意思？
5. `Config` 这个名字为什么出现两次？各自是给谁用的？
6. `defineTool` 替我们做了哪两件第 3 课里要自己写的事？
7. `guard` 返回一段文字和返回 `undefined` 各是什么意思？
8. 插件文件为什么不能留在本仓库的文件夹里？
9. 插件装载失败时 `dsh` 怎么反应？这对“管规则的插件”为什么危险？应该怎么应对？
10. 第 6 节里 `CLAUDE.md` 是怎么被改掉的？我们的规则和沙箱各为什么没有拦住？
11. “按工具的参数写的规则”管得住什么，管不住什么？
12. 把平台的能力做成工具交给 `dsh` 之后，平台的规则应该由哪一侧来执行？为什么？

## 下一课

[第 15 课：要不要引入，怎么引入](../lesson15/README.md)。
