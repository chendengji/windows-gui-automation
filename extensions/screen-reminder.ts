import { type ExtensionAPI } from "@earendil-works/pi-coding-agent";
import { Type } from "typebox";
import { spawn } from "node:child_process";
import * as path from "node:path";
import * as os from "node:os";
import * as fs from "node:fs";

// 屏幕悬浮界面提醒脚本（四边呼吸发光边框 + 顶部居中面板；不抢焦点 / 鼠标穿透 / 自动淡出）
// 实现代码已归一到 windows-automation 技能文件夹（单一副本，勿在 packages/ 下再放一份）
// 定位：优先相对扩展自身（技能随包分发时成立）→ 回退本机安装路径（扩展单独安装时成立）
// 这样改 tools/ 布局或换安装位置都不需改本文件
const REL = path.join(__dirname, "..", "skills", "windows-automation", "tools", "screen_reminder.py");
const FALLBACK = path.join(os.homedir(), ".agents", "skills", "windows-automation", "tools", "screen_reminder.py");
const SCRIPT = fs.existsSync(REL) ? REL : FALLBACK;
// 本机可能没有系统 python，优先使用 uv 创建的专用 venv（含 pywin32 + pillow）
const VENV_PY = path.join(os.homedir(), ".pi", "agent", "venvs", "screen-reminder", "Scripts", "python.exe");

// 自动感知已由守护进程承担（screen_reminder.py 自行监控 pi session，
// 检测 automation_* 工具调用并自动变换提示文字）——扩展只负责：
//   ① init 时确保守护常驻；② 注册显式工具 screen_reminder。

function runScript(args: string[]) {
  // fire-and-forget：detach + unref，零输出零等待
  const trySpawn = (cmd: string) =>
    spawn(cmd, [SCRIPT, ...args], { detached: true, stdio: "ignore", windowsHide: true }).unref();
  try {
    trySpawn(VENV_PY);
  } catch {
    try {
      trySpawn("python");
    } catch {
      try {
        trySpawn("py");
      } catch {
        try {
          trySpawn("python3");
        } catch {
          /* ignore */
        }
      }
    }
  }
}

export default function (pi: ExtensionAPI) {
  // 启动时确保常驻守护在跑（幂等：已运行则直接复用）
  runScript(["start"]);

  // ① 注册可显式调用的工具（agent 可手动 start/set/stop/status）
  pi.registerTool({
    name: "screen_reminder",
    label: "Screen Reminder",
    description:
      "屏幕悬浮界面提醒（四边呼吸发光边框 + 顶部居中面板；不抢焦点、鼠标点击穿透、自动淡出）。" +
      "action: start 启动常驻守护；set \"文本\" 更新提醒（fire-and-forget 零输出，默认 4 秒自动淡出，" +
      "hold=true 则保持显示；lead=秒数 则先亮徽章并阻塞该秒数后再返回，用于「提前 3 秒告知用户即将操作」）；stop 停止；status 查询。用于 agent 做 Windows GUI 自动化时提示当前操作。",
    promptSnippet: "Show a corner reminder badge on screen",
    promptGuidelines: [
      "Use screen_reminder when starting a Windows GUI automation task to show a corner badge, and stop when done.",
    ],
    parameters: Type.Object({
      action: Type.String({ description: "start | set | stop | status" }),
      text: Type.Optional(Type.String({ description: "提醒文本（action=set 时必填）" })),
      hold: Type.Optional(Type.Boolean({ description: "set 时保持显示不自动淡出" })),
      lead: Type.Optional(Type.Number({ description: "set 时提前显示的秒数（如 3）：徽章先亮、本次调用阻塞该秒数后再返回，保证「提前 N 秒告知用户不要动鼠标键盘」" })),
    }),
    async execute(_toolCallId, params) {
      const action = params.action;
      if (action === "set") {
        const t = (params.text || "").trim();
        if (!t) return { content: [{ type: "text", text: "text required" }], details: {} };
        const args = ["set", t];
        if (params.hold) args.push("--hold");
        if (typeof params.lead === "number" && params.lead > 0) {
          args.push("--lead", String(params.lead));
          runScript(args);
          // 徽章已亮 → 阻塞该秒数再返回，使「提前 N 秒」由工具自身强制，
          // agent 无需记着在 set 与点击之间 sleep（避免抢焦点/抢输入）
          await new Promise((r) => setTimeout(r, Math.round(params.lead * 1000)));
          return { content: [{ type: "text", text: "" }], details: {} };
        }
        runScript(args);
        return { content: [{ type: "text", text: "" }], details: {} };
      }
      runScript([action]);
      return { content: [{ type: "text", text: "" }], details: {} };
    },
  });

  // ② 自动感知由守护进程自行监控 session 承担，无需在此触发
  // （保留占位注释：若需扩展级快速触发可在此加 pi.on("tool_call")）
}
