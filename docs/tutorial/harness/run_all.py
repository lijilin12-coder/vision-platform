"""运行整套教程的全部测试。自动构建也用这个脚本。

用法（在任意目录下）：

    python docs/tutorial/harness/run_all.py

每一课是一个文件夹（lesson01、lesson02……），各自有 test_*.py。
这里逐课运行：每一课在自己的文件夹里、用单独的进程跑，
所以不同的课可以有同名的文件（例如每一课都有自己的 model.py）而互不干扰。
"""

import subprocess
import sys
from pathlib import Path


def main() -> int:
    # 输出里有中文。输出被重定向到文件或管道时，Windows 上默认不是 UTF-8，这里明确指定
    sys.stdout.reconfigure(encoding="utf-8")

    if sys.version_info < (3, 10):
        print(f"需要 Python 3.10 或更新的版本，现在是 {sys.version.split()[0]}")
        return 1

    here = Path(__file__).parent
    lessons = sorted(path for path in here.glob("lesson*") if any(path.glob("test_*.py")))
    failed = []
    for lesson in lessons:
        print(f"==== {lesson.name} ====", flush=True)
        finished = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-v"],
            cwd=lesson,
        )
        if finished.returncode != 0:
            failed.append(lesson.name)

    print()
    if failed:
        print("有测试失败：" + "、".join(failed))
        return 1
    print(f"全部通过（{len(lessons)} 课）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
