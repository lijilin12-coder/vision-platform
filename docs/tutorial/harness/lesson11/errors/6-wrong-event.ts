// 事件的名字写错了、听众的参数不对。第 7 课里这两种错都要到运行时才（不）发现。
import { Events } from "../events.ts";

const events = new Events();
events.on("step/dnoe", (step) => console.log(step));
events.on("turn/done", (result: number) => console.log(result));
events.emit("turn/start");
