"""第 1 课的测试。

运行（在这个文件夹里）：python -m unittest -v
"""

import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from journal import Entry, Journal, format_entry, main, run_command

HERE = Path(__file__).parent

# 用和当前相同的 Python 去运行另一段 Python。-X utf8 让它的输出一定是 UTF-8
PYTHON = [sys.executable, "-X", "utf8"]


class DemosTest(unittest.TestCase):
    """三个示例文件各自检查自己；这里只确认它们能从头跑到尾。"""

    def test_demos_pass(self) -> None:
        for name in ["values", "functions", "classes"]:
            with self.subTest(name):
                finished = subprocess.run(
                    PYTHON + [str(HERE / f"{name}.py")], capture_output=True
                )
                output = finished.stdout.decode("utf-8")
                self.assertEqual(finished.returncode, 0, finished.stderr.decode("utf-8"))
                self.assertIn(f"{name}.py：全部检查通过", output)


class RunCommandTest(unittest.TestCase):
    def test_returns_exit_code_and_output(self) -> None:
        outcome = run_command(PYTHON + ["-c", "print('你好'); raise SystemExit(3)"])
        self.assertEqual(outcome["exit_code"], 3)
        self.assertEqual(outcome["output"].strip(), "你好")

    def test_missing_program_is_data_not_exception(self) -> None:
        outcome = run_command(["没有这个程序"])
        self.assertIsNone(outcome["exit_code"])
        self.assertEqual(outcome["error"], "找不到程序：没有这个程序")

    def test_timeout_is_data_not_exception(self) -> None:
        outcome = run_command(PYTHON + ["-c", "import time; time.sleep(30)"], timeout=0.5)
        self.assertIsNone(outcome["exit_code"])
        self.assertIn("没有结束", outcome["error"])

    def test_windows_line_endings_become_plain_newlines(self) -> None:
        # 直接写字节，这样在 Linux 上也能造出 Windows 式的换行
        code = "import sys; sys.stdout.buffer.write(b'one\\r\\ntwo\\r\\n')"
        outcome = run_command(PYTHON + ["-c", code])
        self.assertEqual(outcome["output"], "one\ntwo\n")

    def test_output_that_is_not_utf8_does_not_crash(self) -> None:
        code = "import sys; sys.stdout.buffer.write(b'ok \\xff\\xfe')"
        outcome = run_command(PYTHON + ["-c", code])
        self.assertEqual(outcome["exit_code"], 0)
        self.assertTrue(outcome["output"].startswith("ok "))


class JournalTest(unittest.TestCase):
    def setUp(self) -> None:
        # main 会往屏幕上打印。测试时把打印的内容收进 self.printed，不让它混进测试报告
        self.printed = io.StringIO()
        redirect = contextlib.redirect_stdout(self.printed)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        # 每个测试用一个新的临时目录，测试结束后自动删掉。
        # 目录名故意带中文和空格：路径处理不对的话，这里会先发现
        self._directory = tempfile.TemporaryDirectory(prefix="记事本 ")
        self.addCleanup(self._directory.cleanup)
        self.journal = Journal(Path(self._directory.name) / "journal.jsonl")

    def test_empty_when_file_does_not_exist(self) -> None:
        self.assertEqual(self.journal.entries(), [])

    def test_entries_come_back_in_order(self) -> None:
        self.journal.append(Entry("note", "第一条"))
        self.journal.append(Entry("command", "ctest", {"exit_code": 0, "output": "通过\n"}))
        self.assertEqual(
            self.journal.entries(),
            [
                Entry("note", "第一条"),
                Entry("command", "ctest", {"exit_code": 0, "output": "通过\n"}),
            ],
        )

    def test_file_is_utf8_one_json_per_line(self) -> None:
        self.journal.append(Entry("note", "中文\n第二行"))
        self.journal.append(Entry("note", "第二条"))
        raw = self.journal.path.read_bytes().decode("utf-8")
        lines = raw.splitlines()
        self.assertEqual(len(lines), 2)  # 文字里的换行被 JSON 转义了，不会把一条记录拆成两行
        self.assertIn("中文", lines[0])  # 中文按原样保存

    def test_append_never_changes_earlier_lines(self) -> None:
        self.journal.append(Entry("note", "第一条"))
        before = self.journal.path.read_bytes()
        self.journal.append(Entry("note", "第二条"))
        after = self.journal.path.read_bytes()
        self.assertTrue(after.startswith(before))

    def test_main_note_run_show(self) -> None:
        self.assertEqual(main(["note", "今天学了", "字典"], self.journal), 0)
        self.assertEqual(main(["run"] + PYTHON + ["-c", "print(6 * 7)"], self.journal), 0)
        self.assertEqual(main(["run", "没有这个程序"], self.journal), 0)
        self.assertEqual(self.printed.getvalue(), "42\n找不到程序：没有这个程序\n")

        entries = self.journal.entries()
        self.assertEqual(entries[0], Entry("note", "今天学了 字典"))
        self.assertEqual(entries[1].detail["output"].strip(), "42")
        self.assertEqual(format_entry(1, entries[0]), "1. [笔记] 今天学了 字典")
        self.assertTrue(format_entry(2, entries[1]).endswith("→ 退出码 0"))
        self.assertEqual(format_entry(3, entries[2]), "3. [命令] 没有这个程序 → 找不到程序：没有这个程序")

    def test_main_rejects_unknown_arguments(self) -> None:
        self.assertEqual(main(["别的"], self.journal), 2)
        self.assertEqual(main([], self.journal), 2)
        self.assertEqual(self.journal.entries(), [])
        self.assertIn("用法", self.printed.getvalue())

    def test_main_show(self) -> None:
        main(["note", "第一条"], self.journal)
        main(["note", "第二条"], self.journal)
        self.assertEqual(main(["show"], self.journal), 0)
        self.assertEqual(self.printed.getvalue(), "1. [笔记] 第一条\n2. [笔记] 第二条\n")

    def test_main_run_with_no_output(self) -> None:
        self.assertEqual(main(["run"] + PYTHON + ["-c", "pass"], self.journal), 0)
        self.assertEqual(self.journal.entries()[0].detail, {"exit_code": 0, "output": ""})


if __name__ == "__main__":
    unittest.main()
