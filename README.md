# windows-gui-automation — Windows GUI 自动化 pi 包

> Pi 包：决策层技能 + 落地工具 + pi 扩展，作为一个整体分发（符合 pi 包规范：`package.json` 声明 `pi.skills` + `pi.extensions`）。

## 包内容（全部工具统一在技能目录 `tools/`）

| 组件 | 作用 |
|------|------|
| `skills/windows-automation/SKILL.md` | **决策主干**：三路决策（元素树 MCP / 用户交互录制 / agent 自主主动靶）+ 一般步骤 + 组件处理 + 检查节点 + 红线 |
| `skills/windows-automation/TOOLS.md` | 工具登记表（单一事实来源） |
| `skills/windows-automation/tools/` | **统一工具目录**：`win_input/checkbox/ocr_text/winprobe` + `click-recorder/` + `gui-calibrate/` + `screen-reminder/` |
| `skills/windows-automation/tools/click-recorder/launcher` | 与目录无关的启动器（`CLICK_RECORDER_HOME` 覆盖项目根） |
| `extensions/screen-reminder.ts` | pi 扩展：注册 `screen_reminder` 工具（start/set/stop/status） |

## 工具一览（`skills/windows-automation/tools/`）

| 工具 | 干什么 |
|------|--------|
| `win_input.py` | 鼠标/键盘/输入（click/type/paste/setfield/...） |
| `checkbox.py` | 读勾选框状态（像素亮度） |
| `ocr_text.py` | 区域 OCR 读文本 |
| `winprobe.py` | 枚举窗口/检测/关闭弹窗 |
| `click-recorder/` | 路 B 录制采集真值 → 固化脚本；路 C 重放 |
| `gui-calibrate/` | 坐标标定（红点靶 + 色掩码 + 仿射） |
| `screen-reminder/` | 界面提醒实现（扩展 SCRIPT 指向此） |

## 安装

- 作为 pi 包：`pi install git:github.com/chendengji/windows-gui-automation`（或本地 `~/.pi/agent/packages/`）。
- pi 从 `package.json` 的 `pi.skills` 自动发现技能、`pi.extensions` 自动加载扩展。

## 命令

```bash
cr record --software WPS --scene 导出pdf     # 录制入库
cr search 导出                               # 检索既有脚本
cr show WPS/导出pdf                          # 查看步骤与流程叙述
cr play WPS/导出pdf --dry-run                # 预览（首跑必做）
cr upgrade WPS/导出pdf                       # 固化成 .py 入库
cr rebase WPS/导出pdf                        # 坐标改造（换显示器前）
```

`cr` = `bash <技能目录>/tools/click-recorder/launcher`（相对技能目录：`tools/click-recorder/launcher`）。

## 实例（`examples/`）

| 实例 | 说明 |
|------|------|
| `examples/ds5-playback/` | **DS5 声发射数据回放**：105 步点击宏（设置 15 参数 → 另存为 → 勾滤波通道 → 回放）+ 宏内自动重启软件 + 结束弹窗（按进程名定位、前置后截图再点确定）+ 检查点/进度 OCR + 三条红线与结束判据。已跑通 20 个试样（S0/S25/S50/S100 各 5 个，单份 1h～7h） |

## 设计边界

- 本包**不实现** GUI 操作底层（不做点击注入、不做 OCR）；那些是社区成熟项目的活。
- 分支 A（UI 可探测）走 `windows-computer-use` MCP，工具用法现查其文档，本包只记决策与红线。
- 密码/密钥不落盘：宏参数用 `env:VAR` 引用，运行时取环境变量。

## 许可

MIT
