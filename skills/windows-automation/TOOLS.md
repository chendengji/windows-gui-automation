# 工具登记表（单一事实来源）

> **agent 不知道该用什么工具时查这里**。全部工具**统一装在技能目录 `tools/`**（单一副本，随技能包分发；别在 `~/.pi/agent/scripts/` 或其他地方再放一份）。SKILL.md 只讲"何时用哪路"，工具的位置/调用/用途看本表。

## 一、通用工具（`tools/`，跨场景通用，参数化）

均 `uv run --with pillow [--with pywin32] python <工具> ...`（OCR 另加 winrt 系列，见 §四）。

| 工具 | 调用 | 干什么 |
|------|------|--------|
| `win_input.py` | `<cmd> [参数]` | 鼠标/键盘/输入。cmd：`click dblclick rclick move type typekeys key hotkey paste setfield setfieldkeys setclear focus minimize minimize_terminal ensure_focus ensure_focus_proc is_foreground is_foreground_proc ime_off typeu user_active wait_user_idle check_user_busy` |
| `checkbox.py` | `<x> <y> [阈值]` | 读勾选框状态（像素亮度）→ `checked`/`unchecked` |
| `ocr_text.py` | `<x> <y> [--w N] [--h N] [--lang L] [--digits] [--scale N]` | 区域 OCR 读文本（裁剪+放大，读输入框值/文件名） |
| `winprobe.py` | `<popups\|dismiss\|probe> [进程名]` | 枚举窗口/检测弹窗/关弹窗（按进程名） |

> **中文输入**：优先 `win_input.py paste`（剪贴板 Ctrl+V），**别用 `typeu`/SendInput Unicode**——自绘编辑器常不认 Unicode 键入（实测 DS5）。`typeu` 仅用于纯 ASCII。

## 二、界面提醒（`tools/screen_reminder.py`）

```bash
python screen_reminder.py start                 # 任务开始启动常驻 daemon（一次）
python screen_reminder.py set "正在点击「保存」"  # 每步一句，零输出，4s 自动淡出
python screen_reminder.py set "正在导出" --hold   # 保持不淡出
python screen_reminder.py set "将点击确定" --lead 3  # 提前 3s：徽章先亮，调用阻塞 3s 再返回
python screen_reminder.py status / stop
```

- 优先用 agent 工具 `screen_reminder`（`start`/`set`/`status`/`stop`），零输出零等待；脚本化时才走命令行。
- `set` **零输出零等待**，勿解析其 stdout；daemon 自管生命周期。
- **将动窗口/鼠标/键盘前先 `--lead 3`**（工具参数 `lead: 3`）：徽章先亮、调用阻塞 3 秒再返回，用户来得及让开，避免抢焦点/抢输入。**不传则仍是原「零输出零等待」行为**，`hold` 优先于 `lead`。
- 显示面板只有一行操作文字，无固定副标题。
- 依赖 `wmcp_reminder/`（同目录）；pi 扩展 `extensions/screen-reminder.ts` 以 `__dirname` **相对自身**定位本目录（不硬编码 `$HOME`），技能搬家/改布局无需改扩展。**包目录只放 loader，不放 python 实现**。
- 详见 SKILL.md §六。

## 三、主动靶（`tools/gui_calibrate.py`，路 C 核心）

```bash
uv run --with numpy --with pillow python gui_calibrate.py <子命令>
```

| 子命令 | 干什么 |
|--------|--------|
| `probe <x> <y>` | 放红点→截图→定位红点（实测坐标映射） |
| `calibrate --cols 3 --rows 3 [--out tf.json]` | 虚拟桌面布 9 个纯红圆点，色掩码求质心+仿射拟合；输出 scale/rotation/残差。`scale≈1.0`→DPI 100%，`1.25`→125% 缩放；残差 <0.1px 映射可靠 |
| `transform <u> <v> --load tf.json` | OCR 给的图像像素框 → 映射成屏幕坐标用于点击 |
| `click-check <x> <y> --load tf.json` | 点击前 dry-run 带真值复核：红点放到打算点击处，回投量偏差。误差 0=正中；>2px 坐标映射没做对 |
| `draw <x> <y> [--hold N]` | 在指定处画红点显示 N 秒 |
| `locate <文字> [--verify] [--region X Y W H]` | 按文字找按钮 → transform 到屏幕坐标 → 红点复核 click_error（`--region` 限目标区域，中文识别更准） |
| `scan [--region X Y W H]` | 全屏/区域 OCR 列文字+坐标（LLM 读 JSON） |

**要点**：
- **agent 读结果统一加 `--json-out <file>`**：写 UTF-8 JSON 到文件，用 `read` 工具读（免 git-bash 码页乱码）；stdout 只回 `OK -> file`。每个子命令都支持。
- **找红点用色掩码，不用 OCR**（纯红 R≥200/G≤70/B≤70，求质心，微秒级）；OCR 只读红点**旁**的文字。
- **红点窗口复用 `wmcp_reminder/flash_overlay` 原语**（穿透+置顶+不抢焦点）；未设 `WDA_EXCLUDEFROMCAPTURE`，所以红点会被截图捕获——正是标定需要的。
- **失效域**：UAC 同意框不允许自动点击、独占全屏软件可能不渲染叠层窗，标定不适用。
- **标定帧与点击帧分离**：红点会污染目标，probe/calibrate 在截图后即销毁红点，再真正点击。
- **中文 OCR 必须 `--region` 限定区域**：全屏 rapidocr 中文识别会乱码（本次实测 `scan` 全屏 102 行中文乱码；`locate`/`scan --region` 后 "工作流程/流程/待办流程" 均 score>0.99 且 `--verify` PASS）。**禁止用全屏 OCR 结果定位中文按钮**；`locate` 不传 `--region` 默认全屏，中文会丢。
- **`locate --verify` 是定位自绘控件的标准路径**：红点复核输出 `click_error_px`/`verdict` 数值判据（本次三次定位均 PASS、误差 <1px），**无需人眼读像素**。
- **路 C 工作流**：`scan`（探界面有什么）→ `locate`（定位按钮）→ `click-check`（红点复核）→ 执行；若需重放，把动作固化成 click-recorder 宏（SKILL.md §五）存入列表。

## 四、click-recorder（`tools/click-recorder/`，路 B/C）

统一用启动器（不依赖当前目录）：`bash tools/click-recorder/launcher <子命令>`。它按
`CLICK_RECORDER_HOME` → **默认 `$HOME/.pi/agent/packages/windows-gui-automation/skills/windows-automation/tools/click-recorder`** 解析项目根；搬家只改这一个环境变量。

```bash
alias cr='bash tools/click-recorder/launcher'      # 建议设别名

cr record --software WPS --scene 导出pdf    # 路B 录制入库（左键+键盘都被录，F9 结束）
cr list                                       # 列出脚本库全部条目
cr search 导出                                # ★ 先检索既有脚本
cr show WPS/导出pdf                            # 查看步骤与流程叙述
cr play WPS/导出pdf --dry-run                  # 预览（首跑必做）
cr play WPS/导出pdf --param user=bob
cr upgrade WPS/导出pdf                          # 固化成 .py 入库
cr run WPS/导出pdf --dry-run                    # 路C 运行已固化脚本（用项目自带 uv.lock）
cr rebase WPS/导出pdf                           # 坐标改造（换显示器前）
```

**OCR 依赖**（`ocr_text.py`/`gui_calibrate.py scan`/`locate` 需要）：
`--with winrt-runtime --with winrt-Windows.Foundation --with winrt-Windows.Globalization --with winrt-Windows.Media.Ocr --with winrt-Windows.Graphics.Imaging --with winrt-Windows.Storage.Streams`
`gui_calibrate.py scan`/`locate` 用 **rapidocr_onnxruntime**（不是 winrt）：`uv run --with numpy --with pillow --with rapidocr_onnxruntime python gui_calibrate.py …`；红点复核（`--verify`）需 `wmcp_reminder`（与 `gui_calibrate.py` 同目录，Python 自动解析，无需 sys.path 注入）。

## 五、MCP 工具（windows-computer-use，服务端，路 A）

参数格式**以工具 schema 为准**，别背清单。实测：多数高频工具需嵌套 `{"request":{...}}`。报 `Validation failed` 先查是否漏包/多包 `request` 层；`ElementNotFound`/wrapper 报错**先排查修复，不要回退成坐标点击**（`automation_elements` 元素点击抗窗口移动，优于 `automation_mouse` 坐标——本次曾因 wrapper 报错回退坐标，属"有工具没用对"）。具体用法现查社区文档，不在本技能。

## 六、场景配套工具（**不进本表**）

跟宏一起放宏库场景目录 `~/.pi/gui-macros/<软件>/<场景>/`（如 DS5 的 `ds5_win.py`/`shot.py`/`ocr_progress.py`）。**只放场景特定逻辑**；跨场景通用的能力必须提升到本技能 `tools/`。

## 七、场景固化产物清单

见 `SCENES.md`；机器可读索引 `~/.pi/gui-macros/index.json`（`cr list` / `cr search <词>`）。