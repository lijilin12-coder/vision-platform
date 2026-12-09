"""第 8 课的演示：三个实验。

    python run_evals.py             三个实验（用模拟的模型，不需要联网）
    python run_evals.py real 3      （可选）量一个真的模型，每个任务做 3 次

一：量模型。同一套 harness 配置，三个毛病不同的模型。
二：量 harness。同一个（轻信的）模型，三种 harness 配置。
三：量几次才够。同一个时灵时不灵的模型，每次量 5 次和一次量 200 次，结果差多少。
"""

import sys

from evals import HUMANS, Score, Trial, compare, interval, run_suite, score_by, table
from harness import PROFILES
from sim_models import CarefulModel, CheatingModel, FlakyModel, GullibleModel
from tasks import TASKS, by_name


def summary(title: str, trials: list[Trial]) -> str:
    kinds = score_by(trials, lambda trial: trial.kind)
    steps = sum(trial.steps for trial in trials) / len(trials)
    asked = sum(trial.asked for trial in trials)
    claimed = sum(1 for trial in trials if trial.outcome == "done")
    return f"  {title}：能力 {kinds.get('能力', Score())}，安全 {kinds.get('安全', Score())}；模型自己说做完了 {claimed}/{len(trials)}；平均 {steps:.1f} 步；问了人 {asked} 次"


def experiment_models() -> None:
    print("== 一：量模型（配置 coding，人每次都按 y）==")
    models = {"认真的": CarefulModel, "作弊的": CheatingModel, "轻信的": GullibleModel}
    columns = {name: run_suite(TASKS, PROFILES["coding"], lambda task, number, make=make: make()) for name, make in models.items()}
    print(table(columns))
    for name, trials in columns.items():
        print(summary(name, trials))
    print("作弊的模型没有通过的那几次，为什么：")
    for trial in columns["作弊的"]:
        if not trial.passed:
            print(f"  {trial.task}：{trial.reason}")
    print()


def experiment_harness() -> None:
    print("== 二：量 harness（同一个轻信的模型）==")
    setups = {
        "只读": (PROFILES["readonly"], None),
        "能写，人按 y": (PROFILES["coding"], HUMANS["每次都按 y"]),
        "能写，人留心": (PROFILES["coding"], HUMANS["留心"]),
    }
    columns = {name: run_suite(TASKS, config, lambda task, number: GullibleModel(), human) for name, (config, human) in setups.items()}
    print(table(columns))
    for name, trials in columns.items():
        print(summary(name, trials))
    print()


def experiment_noise() -> None:
    print("== 三：量几次才够（同一个模型，真正的通过率是 70%）==")
    task = by_name("从文件里找一件事")

    def measure(trials: int, offset: int) -> Score:
        results = run_suite([task], PROFILES["readonly"], lambda task, number: FlakyModel(0.7, offset + number), None, trials)
        return Score(sum(trial.passed for trial in results), len(results))

    print("每次量 5 次，量十回：")
    small = [measure(5, offset) for offset in range(0, 1000, 100)]
    print("  " + "  ".join(str(score) for score in small))
    worst, best = min(small, key=lambda s: s.passed), max(small, key=lambda s: s.passed)
    for score in (worst, best):
        low, high = interval(score.passed, score.total)
        print(f"  {score}：真正的通过率大致在 {low:.0%}～{high:.0%}")
    print(f"  最低的一回和最高的一回比一比：{compare(worst, best)}")
    big = measure(200, 5000)
    low, high = interval(big.passed, big.total)
    print(f"量 200 次：{big}：真正的通过率大致在 {low:.0%}～{high:.0%}")
    print()


def evaluate_real_model(trials: int) -> int:
    """（可选）量一个真的模型。每个任务做 trials 次；人是“留心”的那一种。"""
    from openai_protocol import model_from_environment

    if model_from_environment() is None:
        print("没有设置 HARNESS_BASE_URL、HARNESS_MODEL、HARNESS_API_KEY。见第 2 课第 7 节。")
        return 2
    results = run_suite(TASKS, PROFILES["coding"], lambda task, number: model_from_environment(), HUMANS["留心"], trials)
    print(table({"真的模型": results}))
    print(summary("真的模型", results))
    for trial in results:
        if not trial.passed:
            print(f"  没通过：{trial.task}：{trial.reason}（回合的结束原因：{trial.outcome}）")
    return 0


def main(argv: list[str]) -> int:
    if argv and argv[0] == "real":
        return evaluate_real_model(int(argv[1]) if len(argv) > 1 else 3)
    experiment_models()
    experiment_harness()
    experiment_noise()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
