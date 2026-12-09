"""第 13 课：把 dsh 的插件清单，按“对应这套教程的哪一课”分个类。

    python plugin_map.py                    用这个文件夹里存好的清单（dsh 0.2.3-alpha.4 的 headless 配置）
    python plugin_map.py ~/dsh-lesson/dump.yml    用你自己机器上 dsh --dump-config 的输出

dsh 的版本一变，插件就会增减。清单里出现了下面的表里没有的插件时，这个脚本会把它们单独列出来。
"""

import re
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).parent
SAVED = HERE / "plugins-headless-0.2.3-alpha.4.tsv"


@dataclass
class Plugin:
    id: str
    name: str
    state: str = ""  # ""：启用；"disabled"：停用；"conditional"：按条件


def read_dump(text: str) -> list[Plugin]:
    """从 dsh --dump-config 的输出里读出插件。

    那份输出是 YAML。标准库没有 YAML 的解析器，但我们要的东西格式很固定，用几条正则就够了：
        - id: tool-bash                         一个插件开始
          name: '@deepseek-ai/dsh-tool-bash'    它的包名
          disabled: true                        停用（也可能是一个 !!js 表达式：按条件）
    """
    plugins: list[Plugin] = []
    for line in text.splitlines():
        if match := re.match(r"- id: (\S+)", line):
            plugins.append(Plugin(match.group(1), ""))
        elif plugins and (match := re.match(r"  name: '?([^']+?)'?\s*$", line)):
            plugins[-1].name = match.group(1)
        elif plugins and (match := re.match(r"  disabled: (.+)", line)):
            plugins[-1].state = "disabled" if match.group(1).strip() == "true" else "conditional"
    return plugins


def read_saved(text: str) -> list[Plugin]:
    plugins = []
    for line in text.splitlines():
        if line and not line.startswith("#"):
            parts = line.split("\t")
            plugins.append(Plugin(parts[0], parts[1], parts[2] if len(parts) > 2 else ""))
    return plugins


# 每一类：标题，这一类里有哪些插件（按 id）
CATEGORIES: list[tuple[str, list[str]]] = [
    ("第 2 课 · 模型", ["llm", "llm-pi-ai", "llm-deepseek", "llm-deepseek-account", "llm-retry", "deepseek-llm-api-extensions", "agent-default-model"]),
    (
        "第 3 课 · 工具",
        ["tools", "tool-registry-native", "tool-registry-ptc", "system-prompt", "tool-fs", "tool-fs-search", "tool-bash", "tool-pwsh",
         "tool-web", "web", "web-search-deepseek", "web-deepseek-api", "web-fetch-http", "tool-todo", "tool-jobs", "jobs", "subprocess", "shell-env"],
    ),
    ("第 4 课 · 循环", ["agent", "agent-loop", "repeat-tool-reminder", "timeout-policy", "headless-startup", "headless-runner"]),
    (
        "第 5 课 · 日志与上下文",
        ["session", "session-log-deepseek", "session-persistence-jsonl", "session-data-persisted", "session-projection", "session-projection-cache",
         "session-query-sqlite", "session-checkpoint-policy", "compaction-basic", "command-compact", "tool-result-pruner", "image-offload",
         "spill-local", "spill-policy", "token-meter", "attachment-local", "storage", "storage-json", "storage-domain", "working-directory"],
    ),
    ("第 6 课 · 审批与沙箱", ["approval", "permission", "sandbox", "sandbox-policy", "bash-sandbox", "pwsh-sandbox", "fs-sandbox", "fs-observation-policy", "credentials", "authorization"]),
    ("第 7 课 · 插件与配置", ["plugin-manager", "tool-plugin-manager", "hmr", "timer", "config-editor", "settings", "plugin-package-inventory-deepseek", "agent-preset-registry"]),
    ("没讲到 · 子智能体和团队", ["subagent", "agent-team", "tool-agent-team", "subagent-spawn-in-process", "subagent-fork-in-process", "tool-subagent-control", "tool-subagent", "tool-subagent-fork"]),
    ("没讲到 · 技能和项目说明", ["skill", "skill-filesystem", "tool-skill", "upstream-skills", "agent-instructions"]),
    ("没讲到 · 目标和计划", ["goal", "goal-round-driver", "command-goal", "tool-goal", "plan-mode"]),
    ("没讲到 · 给人用的命令", ["commands", "command-feedback", "user-questions"]),
    ("没讲到 · 让模型写代码来调用工具", ["ptc-runtime", "workflow-ptc", "tool-workflow"]),
    ("没讲到 · 远程接口和账号", ["typert", "typert-loader", "typert-gateway", "remote-access", "deepseek-account", "deepseek-auth", "cli-account"]),
    ("没讲到 · 遥测", ["otel", "session-telemetry-otel"]),
    ("没讲到 · 其他", ["session-title", "session-title-llm", "mcp-resources"]),
]


def classify(plugins: list[Plugin]) -> tuple[dict[str, list[Plugin]], list[Plugin], list[str]]:
    """分类。返回：每一类里实际有的插件；表里没有的插件（新出现的）；表里有但清单里没有的 id（消失了的）。"""
    by_id = {plugin.id: plugin for plugin in plugins}
    grouped: dict[str, list[Plugin]] = {}
    known: set[str] = set()
    missing: list[str] = []
    for title, ids in CATEGORIES:
        known.update(ids)
        grouped[title] = [by_id[plugin_id] for plugin_id in ids if plugin_id in by_id]
        missing.extend(plugin_id for plugin_id in ids if plugin_id not in by_id)
    unknown = [plugin for plugin in plugins if plugin.id not in known]
    return grouped, unknown, missing


def report(plugins: list[Plugin]) -> str:
    grouped, unknown, missing = classify(plugins)
    lines = [f"一共 {len(plugins)} 个插件"]
    taught = sum(len(found) for title, found in grouped.items() if title.startswith("第"))
    lines.append(f"其中 {taught} 个对应前八课讲过的部件，{len(plugins) - taught - len(unknown)} 个是这套教程没有讲到的")
    for title, found in grouped.items():
        if not found:
            continue
        lines.append("")
        lines.append(f"{title}（{len(found)} 个）")
        marks = {"": "", "disabled": "（停用）", "conditional": "（按条件）"}
        lines.append("  " + "、".join(plugin.id + marks[plugin.state] for plugin in found))
    if unknown:
        lines.append("")
        lines.append(f"表里没有的插件（{len(unknown)} 个）——你用的 dsh 版本和这一课不一样：")
        lines.append("  " + "、".join(plugin.id for plugin in unknown))
    if missing:
        lines.append("")
        lines.append(f"这一课的表里有、你的清单里没有的（{len(missing)} 个）：" + "、".join(missing))
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) > 1:
        print("用法：python plugin_map.py [dsh --dump-config 的输出文件]")
        return 2
    if argv:
        plugins = read_dump(Path(argv[0]).read_text(encoding="utf-8"))
    else:
        plugins = read_saved(SAVED.read_text(encoding="utf-8"))
    print(report(plugins))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
