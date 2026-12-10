// 端到端测试：方案助手页面（docs/ddd/19-assistant-web.md）。真的浏览器 + 真的 vision-runtime + 真的界面文件。
//
//   先编译：  cmake --build build（仓库根目录）；npm run build（web 目录）
//   再运行：  npm run e2e
//
// 走的是一个人第一次用助手的全过程：
//   1 导入一个工作流，填任务书，开始
//   2 看着它一轮一轮地调，直到出报告
//   3 候选方案在采纳之前不在“打开方案”里；可以从助手页面打开来看
//   4 采纳之后它是一份普通的方案：编辑器里能打开，命令行也能看到
//
// 顾问用的是“参数搜索”：不联网，每次结果一样。
// 环境变量 SCREENSHOT=<目录> 时，把几个关键时刻的画面存成图片。

import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync, mkdirSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const root = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const exe = (name) => join(root, "build", "apps", process.platform === "win32" ? `${name}.exe` : name);
const port = 8890 + Math.floor(Math.random() * 100);
const base = `http://127.0.0.1:${port}`;
const work = mkdtempSync(join(tmpdir(), "vision-e2e-assist-"));
const data = join(work, "数据"); // 中文数据目录
const shots = process.env.SCREENSHOT;

let failures = 0;
function check(condition, what) {
  console.log(`${condition ? "  ✓" : "  ✗"} ${what}`);
  if (!condition) failures++;
}

// 示例基准图集“亮斑示例”：24 幅图像（合格的、带亮斑的各一半），不允许漏检和误报
execFileSync(exe("vision-cli"), ["--data", data, "golden", "sample", join(work, "基准图像"), "--blind-lighting", "same"]);

const server = spawn(exe("vision-runtime"), ["--data", data, "--port", String(port), "--web", join(root, "web", "dist")], { stdio: "ignore" });
async function waitForServer() {
  for (let i = 0; i < 100; i++) {
    try {
      if ((await fetch(`${base}/api/health`)).ok) return;
    } catch {
      /* 还没起来 */
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error("vision-runtime 没有启动起来");
}

const browser = await chromium.launch();
try {
  await waitForServer();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: shots ? 2 : 1 });
  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !/status of 422/.test(m.text())) consoleErrors.push(m.text());
  });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));
  const shot = async (name) => {
    if (!shots) return;
    mkdirSync(shots, { recursive: true });
    await page.screenshot({ path: join(shots, `${name}.png`) });
  };

  await page.goto(base);
  await page.click('[data-tab="assistant"]');
  await page.waitForSelector("[data-assist-start]");

  console.log("1 导入工作流，填任务书");
  // 页面刚打开时列表还没取回来，原因会先是别的：等到它说的是“还没有工作流”
  await page.waitForFunction(() => document.querySelector("[data-assist-blocked]")?.textContent.includes("还没有工作流"));
  check(true, "没有工作流时不能开始，并且说明原因");
  check(await page.isDisabled("[data-assist-start]"), "“开始”是灰的");
  await page.setInputFiles("[data-assist-workflow-file]", join(root, "samples", "workflows", "bright-spot.json"));
  await page.waitForSelector("[data-assist-notice]");
  check((await page.textContent("[data-assist-notice]")).includes("已导入工作流"), "导入了工作流 bright-spot.json");
  await page.waitForFunction(() => document.querySelector("[data-assist-workflow]")?.value === "bright-spot");
  check((await page.locator("[data-assist-golden] option").count()) === 1, "基准图集的下拉框里是命令行建的那个");
  check((await page.inputValue("[data-assist-advisor]")) === "search", "默认的顾问是“参数搜索”");
  check((await page.locator("[data-assist-sharing]").count()) === 0, "顾问不外发数据：不出现“数据外发”的选项");
  // 需要匹配模板的工作流：能导入，但选不了
  await page.setInputFiles("[data-assist-workflow-file]", join(root, "samples", "workflows", "locate-width-measure.json"));
  await page.waitForFunction(() => document.querySelectorAll("[data-assist-workflow] option").length === 2);
  check(await page.locator('[data-assist-workflow] option[value="locate-width-measure"]').evaluate((o) => o.disabled), "需要匹配模板的工作流是灰的");
  check((await page.inputValue("[data-assist-workflow]")) === "bright-spot", "选中的仍然是亮斑检测");
  await page.fill("[data-assist-goal]", "检出零件表面的亮斑，一个都不允许；灰尘不算缺陷");
  await page.waitForFunction(() => !document.querySelector("[data-assist-start]").disabled);
  await shot("assistant-1-brief");

  console.log("2 开始，看着它调，直到出报告");
  await page.click("[data-assist-start]");
  await page.waitForSelector("[data-assist-status]");
  check((await page.locator("[data-assist-session]").count()) === 1, "左边的列表里出现了这次会话");
  // 等它结束：出现结论。参数搜索要把调参集反复跑很多遍，慢的机器上要一会儿
  await page.waitForSelector("[data-assist-conclusion]", { timeout: 180000 });
  await page.waitForSelector("[data-assist-adopt]", { timeout: 60000 });
  const conclusion = await page.textContent("[data-assist-conclusion]");
  check(conclusion.includes("调参集上达标"), `结论：${conclusion.trim()}`);
  check((await page.locator("[data-assist-round]").count()) >= 1, `逐轮的表格里有 ${await page.locator("[data-assist-round]").count()} 轮`);
  check((await page.locator("[data-assist-report] tr").count()) === 4, "报告里并排列着：调参之前、调参集、盲测集");
  check((await page.textContent("[data-assist-status]")) === "达标", "状态：达标");
  await shot("assistant-2-report");
  // 完整的报告能下载
  const report = await (await fetch(base + (await page.getAttribute("[data-assist-report-link]", "href")))).text();
  check(report.startsWith("# 助手报告"), "完整的报告（Markdown）能下载");

  console.log("3 采纳之前：候选方案不在“打开方案”里，但可以从助手页面打开来看");
  await page.click('[data-tab="editor"]');
  await page.waitForSelector("[data-recipe-select]");
  await page.waitForTimeout(300); // 等方案列表取回来
  check((await page.locator("[data-recipe-select] option:not([disabled])").count()) === 0, "“打开方案”里没有候选方案");
  await page.click('[data-tab="assistant"]');
  await page.waitForSelector("[data-assist-session]");
  await page.click("[data-assist-session]"); // 切换页面会重建组件：重新点开那次会话
  await page.waitForSelector("[data-assist-open]");
  await page.click("[data-assist-open]");
  await page.waitForSelector("[data-candidate]");
  await page.waitForFunction(() => document.querySelectorAll("[data-node]").length === 5);
  check(true, "在编辑器里打开了候选方案（5 个节点），并且提示它还没有采纳");
  await shot("assistant-3-candidate");

  console.log("4 采纳");
  await page.click('[data-tab="assistant"]');
  await page.waitForSelector("[data-assist-session]");
  await page.click("[data-assist-session]");
  await page.waitForSelector("[data-assist-adopt]");
  await page.click("[data-assist-adopt]");
  await page.waitForFunction(() => document.querySelector("[data-assist-status]")?.textContent === "已采纳");
  check((await page.locator("[data-assist-adopt]").count()) === 0, "采纳之后没有“采纳”“放弃”按钮了");
  check((await page.textContent("[data-assist-notice]")).includes("仍然需要你自己发布"), "提示：采纳不是发布");
  await page.click('[data-tab="editor"]');
  // 采纳之前，这个候选方案自己就占着下拉框里的一项（“没采纳的候选方案”），所以只数下拉框有几项的话，
  // 方案列表还没刷新时条件就已经满足了。先等“还没有采纳”的提示消失：它消失了，列表才是刷新过的
  await page.waitForSelector("[data-candidate]", { state: "detached" });
  await page.waitForFunction(() => document.querySelectorAll("[data-recipe-select] option:not([disabled])").length === 1);
  check((await page.textContent("[data-recipe-select] option:not([disabled])")).includes("助手候选"), "采纳之后，方案出现在“打开方案”里");
  check((await page.locator("[data-candidate]").count()) === 0, "不再提示“还没有采纳”");
  // recipe list 列的是方案的 ID：界面上选中的那一项的值就是它
  const adoptedId = await page.getAttribute("[data-recipe-select] option:not([disabled])", "value");
  const listed = execFileSync(exe("vision-cli"), ["--data", data, "recipe", "list"]).toString();
  check(listed.split(/\s+/).includes(adoptedId), "命令行也能看到这个方案");

  check(consoleErrors.length === 0, `浏览器控制台没有报错${consoleErrors.length ? "：" + consoleErrors.slice(0, 3).join(" | ") : ""}`);
} finally {
  await browser.close();
  server.kill();
  rmSync(work, { recursive: true, force: true });
}

console.log(failures === 0 ? "\n全部通过" : `\n有 ${failures} 项没有通过`);
process.exit(failures === 0 ? 0 : 1);
