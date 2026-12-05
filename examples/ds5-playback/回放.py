#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""自动生成 — 宏 '回放' 的参数化编排脚本。

库内 key：AE_DS5/回放
来源：click-recorder upgrade（宏 JSON：C:\Users\hello\.pi\gui-macros\AE_DS5\回放\回放.json）
窗口：'DS5-8A/B系列声发射信号分析软件'（）  坐标模式：relative

三段链路：录制采集真值（JSON）→ 人工叙述流程线路与逻辑 → agent 固化成此脚本入库。
循环/步级重试/参数替换/条件等待/坐标换算由 click_recorder.player 运行时承担，不要在此重复实现。

==== 流程线路与逻辑（人工叙述，固化脚本的主要依据）====
AE_DS5 声发射数据回放工作流(分支B 纯坐标)。
# 前置(agent/cron 负责, 不在宏内): ①把 <试样>\<DS文件夹> 移入 D:\DS5_DATA(仅此一份); ②宏运行前会自动重启 AE_DS5(restart_ds5.py) 重置设置状态(见文末修复说明, 宏内每步 auto_focus 会置前)。
# 宏内步骤: 波形文件→选条目→打开; 设置→填15参数(CH1-8门限=50, 最小峰=63, PDT/HDT/HLT=150/150/300, 带通=20000/400000Hz, 滤波门限=33); 勾滤波通道CH1-8+零相位; ⚠️设置页勾选勿混淆左右列: 左侧=门限通道(各通道阈值勾选), 右侧=滤波通道(带通滤波); 本宏 ensure_check 只勾【右侧】滤波通道CH01-08+零相位, 左侧门限通道由参数默认, 不点; 关键截图4张(01波形打开前/02波形文件弹窗/03设置参数好/04另存为命名好,存PICTURE); 保存→另存为填${sample}→保存(S)→设置确定; 勾滤波→点回放。
# 后置(agent/cron 负责, 不在宏内): 等待回放结束弹窗(数小时)→先 ds5_win.py shot_end <试样名> 存 05回放结束弹窗 过程记录→点确定→把 D:\DS5_DATA\<DS文件夹> 移回原目录→下一份。
# 关键: 原始数据只移动不删改; 另存为需在父目录 D:\DS5_DATA_SendWave\(勿建<试样名>子文件夹, 与.par同名会bug); 过程截图存 D:\DS5_DATA_SendWave\PICTURE\。 ♻️恢复(卡住时最彻底): 若执行遇问题无法推进(弹窗异常/勾选不上/状态错乱), 用本宏目录 restart_ds5.py 关闭并重启 AE_DS5(桌面 AE_DS5.lnk / EXE D:\DS5AE20240316aEXE\AE_DS5.exe; 主动靶 gui_calibrate 可定位关闭按钮/图标), 回到干净初始状态后重跑本宏。⚠️会中断当前回放, 仅在确认卡住无法推进时使用。
"""
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.environ.get("CLICK_RECORDER_HOME", r"C:\Users\hello\.agents\skills\windows-automation\tools\click-recorder"))   # click-recorder 项目根（可用环境变量覆盖）

from click_recorder.model import Macro
from click_recorder.player import replay


# ---- 参数（${name} 占位替换源）----
# 敏感值用 env: 前缀，运行时取环境变量，**不要硬编码密码**
PARAMS = {
    "sample": 'S0-5',
    "filter": 'on',   # on=勾滤波通道/零相位/滤波(原始数据回放); off=跳过全部滤波勾选(去噪数据已含带通滤波,不再二次滤波)
}

MACRO_PATH = r"C:\Users\hello\.pi\gui-macros\AE_DS5\回放\回放.json"


# ---- 一次性预置步骤（已在 JSON 的 pre_actions，运行时自动执行一次）----
    # (无预置步骤)


# ---- 主步骤清单（仅注释，便于升级时对照；实际执行由 player 从 JSON 读取）----
    #  1: 截图 '${sample}_01波形打开前' -> D:\DS5_DATA_SendWave\PICTURE   # ${sample}_01波形打开前
    #  2: 点击 '波形文件' @(0,0) 相对=(169,64) left   # 点工具栏「波形文件」打开回放文件信息读取
    #  3: 等待[window] '回放文件信息读取' (6.0s)   # 等待「回放文件信息读取」弹窗出现
    #  4: 截图 '${sample}_02波形文件弹窗' -> D:\DS5_DATA_SendWave\PICTURE   # ${sample}_02波形文件弹窗
    #  5: 双击 '双击数据条目' @(0,0) 相对=(791,331) left   # 双击条目(直接加载)
    #  6: 点击 '打开' @(0,0) 相对=(1157,326) left   # 点「打开」加载波形
    #  7: 等待[window_gone] '回放文件信息读取' (8.0s)   # 等待波形弹窗关闭(波形已加载)
    #  8: 点击 '设置' @(0,0) 相对=(300,64) left   # 点工具栏「设置」打开回放设置
    #  9: 等待[window] '回放设置' (6.0s)   # 等待「回放设置」弹窗出现
    # 10: 点击 'CH1框' @(0,0) 相对=(474,433) left   # 点击 CH1 输入框
    # 11: 按键 end   # End 光标到末尾
    # 12: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 13: 键入 '50'   # CH1 键入 50
    # 14: 按键 enter   # CH1 回车提交
    # 15: 点击 'CH2框' @(0,0) 相对=(565,432) left   # 点击 CH2 输入框
    # 16: 按键 end   # End 光标到末尾
    # 17: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 18: 键入 '50'   # CH2 键入 50
    # 19: 按键 enter   # CH2 回车提交
    # 20: 点击 'CH3框' @(0,0) 相对=(660,432) left   # 点击 CH3 输入框
    # 21: 按键 end   # End 光标到末尾
    # 22: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 23: 键入 '50'   # CH3 键入 50
    # 24: 按键 enter   # CH3 回车提交
    # 25: 点击 'CH4框' @(0,0) 相对=(751,433) left   # 点击 CH4 输入框
    # 26: 按键 end   # End 光标到末尾
    # 27: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 28: 键入 '50'   # CH4 键入 50
    # 29: 按键 enter   # CH4 回车提交
    # 30: 点击 'CH5框' @(0,0) 相对=(475,457) left   # 点击 CH5 输入框
    # 31: 按键 end   # End 光标到末尾
    # 32: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 33: 键入 '50'   # CH5 键入 50
    # 34: 按键 enter   # CH5 回车提交
    # 35: 点击 'CH6框' @(0,0) 相对=(566,457) left   # 点击 CH6 输入框
    # 36: 按键 end   # End 光标到末尾
    # 37: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 38: 键入 '50'   # CH6 键入 50
    # 39: 按键 enter   # CH6 回车提交
    # 40: 点击 'CH7框' @(0,0) 相对=(659,456) left   # 点击 CH7 输入框
    # 41: 按键 end   # End 光标到末尾
    # 42: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 43: 键入 '50'   # CH7 键入 50
    # 44: 按键 enter   # CH7 回车提交
    # 45: 点击 'CH8框' @(0,0) 相对=(752,457) left   # 点击 CH8 输入框
    # 46: 按键 end   # End 光标到末尾
    # 47: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 48: 键入 '50'   # CH8 键入 50
    # 49: 按键 enter   # CH8 回车提交
    # 50: 点击 '最小峰值框' @(0,0) 相对=(845,494) left   # 点击 最小峰值 输入框
    # 51: 按键 end   # End 光标到末尾
    # 52: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 53: 键入 '63'   # 最小峰值 键入 63
    # 54: 按键 enter   # 最小峰值 回车提交
    # 55: 点击 'PDT框' @(0,0) 相对=(838,571) left   # 点击 PDT 输入框
    # 56: 按键 end   # End 光标到末尾
    # 57: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 58: 键入 '150'   # PDT 键入 150
    # 59: 按键 enter   # PDT 回车提交
    # 60: 点击 'HDT框' @(0,0) 相对=(835,620) left   # 点击 HDT 输入框
    # 61: 按键 end   # End 光标到末尾
    # 62: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 63: 键入 '150'   # HDT 键入 150
    # 64: 按键 enter   # HDT 回车提交
    # 65: 点击 'HLT框' @(0,0) 相对=(837,665) left   # 点击 HLT 输入框
    # 66: 按键 end   # End 光标到末尾
    # 67: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 68: 键入 '300'   # HLT 键入 300
    # 69: 按键 enter   # HLT 回车提交
    # 70: 点击 '下限频率框' @(0,0) 相对=(1196,410) left   # 点击 下限频率 输入框
    # 71: 按键 end   # End 光标到末尾
    # 72: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 73: 键入 '20000'   # 下限频率 键入 20000
    # 74: 按键 enter   # 下限频率 回车提交
    # 75: 点击 '上限频率框' @(0,0) 相对=(1199,436) left   # 点击 上限频率 输入框
    # 76: 按键 end   # End 光标到末尾
    # 77: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 78: 键入 '400000'   # 上限频率 键入 400000
    # 79: 按键 enter   # 上限频率 回车提交
    # 80: 点击 '滤波门限框' @(0,0) 相对=(1194,458) left   # 点击 滤波门限 输入框
    # 81: 按键 end   # End 光标到末尾
    # 82: 按键 backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace+backspace   # Backspace x10 清空默认值
    # 83: 键入 '33'   # 滤波门限 键入 33
    # 84: 按键 enter   # 滤波门限 回车提交
    # 85: 勾选 '滤波通道CH01' @(0,0) 相对=(1110,586) left   # 勾选滤波通道 CH01 [ensure_check]
    # 86: 勾选 '滤波通道CH02' @(0,0) 相对=(1110,599) left   # 勾选滤波通道 CH02 [ensure_check]
    # 87: 勾选 '滤波通道CH03' @(0,0) 相对=(1110,612) left   # 勾选滤波通道 CH03 [ensure_check]
    # 88: 勾选 '滤波通道CH04' @(0,0) 相对=(1110,625) left   # 勾选滤波通道 CH04 [ensure_check]
    # 89: 勾选 '滤波通道CH05' @(0,0) 相对=(1110,638) left   # 勾选滤波通道 CH05 [ensure_check]
    # 90: 勾选 '滤波通道CH06' @(0,0) 相对=(1110,651) left   # 勾选滤波通道 CH06 [ensure_check]
    # 91: 勾选 '滤波通道CH07' @(0,0) 相对=(1110,664) left   # 勾选滤波通道 CH07 [ensure_check]
    # 92: 勾选 '滤波通道CH08' @(0,0) 相对=(1110,677) left   # 勾选滤波通道 CH08 [ensure_check]
    # 93: 勾选 '零相位滤波' @(0,0) 相对=(1118,485) left   # 勾选零相位延迟滤波器 [ensure_check]
    # 94: 截图 '${sample}_03设置参数好' -> D:\DS5_DATA_SendWave\PICTURE   # ${sample}_03设置参数好
    # 95: 点击 '保存' @(0,0) 相对=(1436,417) left   # 点设置页「保存」按钮(按坐标,非勾选)
    # 96: 等待[window] '另存为' (6.0s)   # 等待「另存为」弹窗出现
    # 97: 点击 '点文件名框' @(0,0) 相对=(680,654) left   # 点另存为文件名框(坐标,用户量)
    # 98: 按键 ctrl+a   # Ctrl+A 全选文件名框
    # 99: 键入 '${sample}'   # 键入试样名
    # 100: 截图 '${sample}_04另存为命名好' -> D:\DS5_DATA_SendWave\PICTURE   # ${sample}_04另存为命名好
    # 101: 按键 enter   # Enter 保存 .par
    # 102: 等待[window] '回放设置' (4.0s)   # wait_for 回放设置 置前设置对话框
    # 103: 点击 '设置确定' @(0,0) 相对=(1474,694) left   # 点设置页「确定」关闭设置
    # 104: 勾选 '滤波' @(0,0) 相对=(709,65) left   # 勾选工具栏「滤波」复选框 [ensure_check]
    # 105: 点击 '回放' @(0,0) 相对=(375,65) left   # 点「回放」启动回放


def main():
    ap = argparse.ArgumentParser(description="重放宏 '回放'")
    ap.add_argument("--dry-run", action="store_true", help="只打印步骤不实际点击")
    ap.add_argument("--speed", type=float, default=1.0, help="速度倍率")
    ap.add_argument("--param", action="append", default=[], metavar="K=V", help="运行时覆盖参数")
    ap.add_argument("--loop", type=int, default=1, help="主循环次数")
    ap.add_argument("--retry", type=int, default=1, help="整体重试次数")
    args = ap.parse_args()

    overrides = {}
    for kv in args.param:
        k, _, v = kv.partition("=")
        overrides[k] = v

    with open(MACRO_PATH, "r", encoding="utf-8") as f:
        macro = Macro.from_dict(json.load(f))
    macro.params = {**macro.params, **PARAMS, **overrides}
    if args.loop > 0:
        macro.loop_count = args.loop
    macro.retry = max(macro.retry, args.retry)

    # ★ filter=off：去噪数据已含带通滤波(20k~400kHz)，回放不再勾滤波框(滤波通道CH01-08/零相位滤波/滤波)，
    #   只剔除 ensure_check 勾选步骤；频率/门限字段保留(无勾选时惰性，不影响)。数值结果与原始回放流程一致。
    if str(macro.params.get("filter", "on")).lower() in ("off", "0", "false"):
        before = len(macro.steps)
        macro.steps = [s for s in macro.steps
                       if not (s.label.startswith("滤波通道") or s.label == "零相位滤波" or s.label == "滤波")]
        print(f"[filter=off] 已剔除 {before - len(macro.steps)} 个滤波勾选步骤(滤波通道/零相位/滤波)，"
              f"剩余 {len(macro.steps)} 步(频率/门限字段保留)")

    # ★ agent 升级点：在此补条件分支 / 数据源 / 失败判定
    #   例：先读 CSV 得到参数填进 overrides；或在 pre_actions 前插入 wait_for；
    #       或失败后切换备用流程（改 macro 再 replay）。

    # ★ 每次宏运行前先重启 AE_DS5（用户要求，2026-12-01）：
    #   软件不重启时，设置页滤波通道勾选框会保留上次状态，加上 ensure_check 坐标偏下
    #   恒读“未勾选”导致每次点击都翻转，出现“间隔试样才勾选”的错误。重启后设置全清，
    #   勾选框回到确定初始态，宏内 ensure_check（已修正到勾选框中心 1116,578-669）可靠勾选。
    #   注意：重启会中断当前回放，仅应在确认上一样回放已结束、数据已就位后调用（cron 流程天然满足）。
    if not args.dry_run:
        restart = os.path.join(os.path.dirname(os.path.abspath(__file__)), "restart_ds5.py")
        print("[重启] 每次宏运行前重启 AE_DS5 ...")
        rc = subprocess.run([sys.executable, restart], capture_output=True, text=True)
        print(rc.stdout.strip())
        if rc.stderr.strip():
            print(rc.stderr.strip())
        if rc.returncode != 0:
            print(f"[重启] restart_ds5.py 返回 {rc.returncode}，可能未完全启动，继续重放")
        # ★ 重启副作用修复：重启/启动会留下鼠标在屏幕角(0,0)，触发 PyAutoGUI fail-safe；
        #   且新窗口标题在过渡期(短标题→完整标题)会导致窗口解析失败。
        #   这里把光标移到非角落，并轮询等主窗口稳定(面积>0、有标题)后再让宏点击。
        import ctypes
        from ctypes import wintypes as _wt
        user32 = ctypes.windll.user32
        # 1) 光标移离角落(0,0)
        user32.SetCursorPos(400, 300)
        print(f"[重启] 光标已移至 (400,300)，避免 fail-safe")
        # 2) 等主窗口稳定
        from ds5_win import find_ds5_window
        for _ in range(12):
            hwnd = find_ds5_window()
            if hwnd:
                r = _wt.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(r))
                if (r.right - r.left) > 100 and (r.bottom - r.top) > 100:
                    print(f"[重启] 主窗口稳定 hwnd={hwnd} ({r.left},{r.top},{r.right},{r.bottom})")
                    break
            time.sleep(1)
        else:
            print("[重启] 警告：等待主窗口稳定超时，继续")

    try:
        replay(macro, dry_run=args.dry_run, speed=args.speed, params=overrides or None)
    except Exception as e:
        print(f"[失败] {e}")
        sys.exit(2)


if __name__ == "__main__":
    main()
