# 实例：DS5 声发射数据回放（AE_DS5 软件）

本目录是一个**用 `click-recorder` 录制的真实回放宏**及其配套工具，可直接改造复用到其它"设置参数 → 另存为 → 点回放 → 等结束弹窗"的 GUI 批处理场景。

> 已跑通 20 个试样的批量回放（S0/S25/S50/S100 各 5 个），单试样回放时长 1h～7h 不等，全程无需人工干预。

## 文件

| 文件 | 作用 |
|------|------|
| `回放.py` | **回放宏本体**（105 步）。打开波形 → 设置 15 参数 → 另存为 → 确定 → 勾滤波通道 → 点回放。运行前**自动重启 AE_DS5**（内置调 `restart_ds5.py`），并修正副作用（光标移离 (0,0) 避开 fail-safe、轮询等主窗口稳定） |
| `回放.json` | 录制真值（步数/坐标/等待条件）。**步数与坐标一律以 `cr show` 输出的 index.json 为准，不要手写坐标** |
| `restart_ds5.py` | 关闭并重新打开 AE_DS5（EXE `D:\DS5AE20240316aEXE\AE_DS5.exe`，回退 `桌面\AE_DS5.lnk`）。`--timeout` / `--win-wait` 可调 |
| `ds5_win.py` | 窗口操作：`find` / `focus` / `probe` / `dismiss` / `shot_end`。结束弹窗**按进程名**定位（标题会变，勿硬编码），过滤 0×0 幽灵窗口，前置后截图再点确定 |
| `verify_checkpoint.py` | 检查点：`settings`（15 参数 + 勾选像素）/ `filename <名>` / `replay`（读**工作时间**，单调递增） |
| `ocr_progress.py` | 进度 OCR（注意：系统 Python 3.12 缺 `winrt`，须经 `uv run --with winrt-*` 跑，否则 `ModuleNotFoundError`） |
| `shot.py` | 过程截图 |

## 三条红线（踩坑固化）

1. **回放未结束前只等待，不干预。** 不因速率慢、看错、或播放时间"倒退"（跨次采样的假象）就重启软件。
2. **原始数据只移动、不删改，中转目录任何时刻只放一份。** 移动前后必须校验文件数一致。
3. **点击/输入前** `ensure_focus_proc <进程>` + 查 `user_active`；用户忙则 `wait_user_idle`，连续 3 次失败暂停本轮。

## 结束判据

- **结束 = "提取声发射参数：N个，滤除小幅信号：M个" 弹窗 + `.par` 大小 > 0**（不是"回放结束"字样的窗口标题）。
- `.par` **阶段性写入**（0 → 30MB → 60MB → 终值），回放中渐增是正常现象，不能用它判断结束。
- **工作时间**（电脑耗时，单调递增）是有效进度信号；**播放时间**是数据时长（有全长），倍率随数据密度波动，属正常。
- 弹窗出现后：**先置前 → 截图 → 再点确定**（弹窗常被 PFC2D 等窗口压在后面，直接点会点空）。

## 建议流程

```bash
# 1. 数据就位（中转目录只放一份）
mv "<试样>/DS*文件夹" /d/DS5_DATA/

# 2. 跑宏（宏内已自动重启软件，不要手动重启——重复重启是常见错误）
bash ~/.pi/agent/scripts/click-recorder run AE_DS5/回放 --param sample=<试样名>

# 3. 每轮巡检（工作时间推进 + 结束弹窗）
python win_input.py ensure_focus_proc AE_DS5
python verify_checkpoint.py replay

# 4. 结束：置前→截图→点确定
python ds5_win.py shot_end <试样名>
python ds5_win.py dismiss AE_DS5

# 5. 数据移回原目录，校验文件数
```

## 已知工具坑

- `win_input.py minimize` 收的是**窗口标题子串**，不是进程名。
- 主窗口会周期性变 ICONIC/隐藏（0×0、vis=False），此时 OCR 全失败但**回放不受影响**；用 `ShowWindow(5/9)` + `ensure_focus_proc` 恢复。
- git-bash 会打乱中文 stdout → 工具结果用 `--json-out` 落文件再 `read`。
