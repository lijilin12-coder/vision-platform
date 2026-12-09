"""第 13 课的测试。运行（在这个文件夹里）：python -m unittest -v"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import plugin_map
from plugin_map import CATEGORIES, SAVED, Plugin, classify, read_dump, read_saved, report

DUMP = """\
# == @deepseek-ai/dsh-base
- id: tool-plugin-manager
  name: '@deepseek-ai/dsh-plugin-manager/tools'
  disabled: true
- id: plugin-manager
  name: '@deepseek-ai/dsh-plugin-manager'
  disabled: !!js "!ctx.get('profileContext')"
# == @deepseek-ai/dsh-base, patched by @deepseek-ai/dsh-headless
- id: sandbox-policy
  name: '@deepseek-ai/dsh-sandbox-policy'
  config:
    mode: !!js process.env.DSH_PERMISSION_MODE ?? 'workspace-write'
    name: 这一行缩进更深，不是插件的包名
- id: llm-retry
  disabled: true
- id: headless-runner
  name: '@deepseek-ai/dsh-headless'
"""


class ReadDumpTest(unittest.TestCase):
    def test_reads_ids_names_and_states(self) -> None:
        self.assertEqual(
            read_dump(DUMP),
            [
                Plugin("tool-plugin-manager", "@deepseek-ai/dsh-plugin-manager/tools", "disabled"),
                Plugin("plugin-manager", "@deepseek-ai/dsh-plugin-manager", "conditional"),
                Plugin("sandbox-policy", "@deepseek-ai/dsh-sandbox-policy", ""),
                Plugin("llm-retry", "", "disabled"),  # 这一项是补丁：只改了状态，没有写包名
                Plugin("headless-runner", "@deepseek-ai/dsh-headless", ""),
            ],
        )

    def test_empty(self) -> None:
        self.assertEqual(read_dump(""), [])
        self.assertEqual(read_dump("# 只有注释\n[]\n"), [])


class SavedListTest(unittest.TestCase):
    def setUp(self) -> None:
        self.plugins = read_saved(SAVED.read_text(encoding="utf-8"))

    def test_saved_list_is_the_one_the_lesson_describes(self) -> None:
        self.assertEqual(len(self.plugins), 105)
        self.assertEqual(len({plugin.id for plugin in self.plugins}), 105)  # 没有重复
        self.assertIn(Plugin("agent-loop", "@deepseek-ai/dsh-agent-loop", ""), self.plugins)
        self.assertIn(Plugin("tool-registry-ptc", "@deepseek-ai/dsh-tool-registry-ptc", "disabled"), self.plugins)

    def test_every_plugin_is_classified_exactly_once(self) -> None:
        grouped, unknown, missing = classify(self.plugins)
        self.assertEqual(unknown, [])
        self.assertEqual(missing, [])
        self.assertEqual(sum(len(found) for found in grouped.values()), 105)
        all_ids = [plugin_id for _, ids in CATEGORIES for plugin_id in ids]
        self.assertEqual(len(all_ids), len(set(all_ids)))  # 一个插件不会分到两类里

    def test_counts_quoted_in_the_lesson(self) -> None:
        grouped, _, _ = classify(self.plugins)
        counts = {title: len(found) for title, found in grouped.items()}
        self.assertEqual(sum(count for title, count in counts.items() if title.startswith("第")), 69)
        self.assertEqual(counts["第 5 课 · 日志与上下文"], 20)
        self.assertEqual(counts["第 6 课 · 审批与沙箱"], 10)
        self.assertEqual(sum(1 for plugin in self.plugins if plugin.state == "disabled"), 7)


class ClassifyTest(unittest.TestCase):
    def test_reports_new_and_vanished_plugins(self) -> None:
        plugins = [Plugin("agent-loop", "x"), Plugin("全新的插件", "y")]
        grouped, unknown, missing = classify(plugins)
        self.assertEqual(grouped["第 4 课 · 循环"], [Plugin("agent-loop", "x")])
        self.assertEqual(unknown, [Plugin("全新的插件", "y")])
        self.assertIn("agent", missing)
        text = report(plugins)
        self.assertIn("表里没有的插件（1 个）", text)
        self.assertIn("全新的插件", text)

    def test_report_marks_states(self) -> None:
        text = report([Plugin("hmr", "x", "disabled"), Plugin("tool-bash", "y", "conditional")])
        self.assertIn("hmr（停用）", text)
        self.assertIn("tool-bash（按条件）", text)


class ScriptTest(unittest.TestCase):
    def run_main(self, argv: list[str]) -> tuple[int, str]:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = plugin_map.main(argv)
        return code, printed.getvalue()

    def test_saved_list(self) -> None:
        code, text = self.run_main([])
        self.assertEqual(code, 0)
        self.assertIn("一共 105 个插件", text)
        self.assertIn("其中 69 个对应前八课讲过的部件，36 个是这套教程没有讲到的", text)

    def test_dump_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="第十三课 ") as name:
            path = Path(name) / "dump.yml"
            path.write_text(DUMP, encoding="utf-8")
            code, text = self.run_main([str(path)])
        self.assertEqual(code, 0)
        self.assertIn("一共 5 个插件", text)
        self.assertEqual(self.run_main(["a", "b"])[0], 2)


if __name__ == "__main__":
    unittest.main()
