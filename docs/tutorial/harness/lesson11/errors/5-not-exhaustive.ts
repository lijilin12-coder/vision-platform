// 给 Outcome 加了一种情况，却忘了在这里处理。靠 never 让编译器提醒。
type Outcome = "done" | "max_steps" | "model_error" | "cancelled" | "timeout";

export function explain(outcome: Outcome): string {
  switch (outcome) {
    case "done":
      return "做完了";
    case "max_steps":
      return "步数用完了";
    case "model_error":
      return "调用模型出错";
    case "cancelled":
      return "用户取消了";
    default: {
      const impossible: never = outcome;
      return impossible;
    }
  }
}
