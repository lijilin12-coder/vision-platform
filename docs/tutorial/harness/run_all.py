"""运行整套教程的全部测试。自动构建也用这个脚本。

用法（在任意目录下）：

    python docs/tutorial/harness/run_all.py

每一课是一个文件夹（lesson01、lesson02……）。这里逐课运行：每一课在自己的文件夹里、用单独的进程跑，
所以不同的课可以有同名的文件（例如每一课都有自己的 model.py）而互不干扰。

  - 第 1～8 课是 Python：有 test_*.py，用 python -m unittest 运行；
  - 第 9～11 课是 JavaScript / TypeScript：有 *.test.mjs 或 *.test.ts，用 node --test 运行。
    需要 Node.js 22.18 或更新的版本。没有装 Node.js 又只想跑 Python 的部分，加上 --skip-node。
"""

import shutil
import subprocess
import sys
from pathlib import Path


def node_version(node: str) -> tuple[int, ...]:
    text = subprocess.run([node, "--version"], capture_output=True, text=True).stdout.strip()  # 形如 v22.18.0
    return tuple(int(part) for part in text.lstrip("v").split(".")[:2])


def main() -> int:
    # 输出里有中文。输出被重定向到文件或管道时，Windows 上默认不是 UTF-8，这里明确指定
    sys.stdout.reconfigure(encoding="utf-8")

    if sys.version_info < (3, 10):
        print(f"需要 Python 3.10 或更新的版本，现在是 {sys.version.split()[0]}")
        return 1

    skip_node = "--skip-node" in sys.argv[1:]
    node = shutil.which("node")
    if not skip_node:
        if node is None:
            print("找不到 node。第 9～11 课需要 Node.js（安装见第 9 课）；只想跑 Python 的部分就加上 --skip-node")
            return 1
        if node_version(node) < (22, 18):
            print(f"Node.js 的版本太旧：需要 22.18 或更新的，现在是 {'.'.join(map(str, node_version(node)))}")
            return 1

    here = Path(__file__).parent
    failed = []
    count = 0
    skipped = []
    for lesson in sorted(here.glob("lesson*")):
        node_tests = sorted(path.name for pattern in ("*.test.mjs", "*.test.ts") for path in lesson.glob(pattern))
        if any(lesson.glob("test_*.py")):
            command = [sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-v"]
        elif node_tests:
            if skip_node:
                skipped.append(lesson.name)
                continue
            command = [node, "--test"] + node_tests
        else:
            continue  # 这一课没有代码（例如第 0 课）
        print(f"==== {lesson.name} ====", flush=True)
        count += 1
        if subprocess.run(command, cwd=lesson).returncode != 0:
            failed.append(lesson.name)

    print()
    if skipped:
        print("跳过了（--skip-node）：" + "、".join(skipped))
    if failed:
        print("有测试失败：" + "、".join(failed))
        return 1
    print(f"全部通过（{count} 课）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
