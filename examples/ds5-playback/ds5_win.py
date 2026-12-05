# -*- coding: utf-8 -*-
"""AE_DS5 场景配套工具: 定位/置前 DS5 主窗、关闭 DS5 modal 提示框。

只用于 AE_DS5 回放场景; 通用 Windows 输入/窗口/用户检测/IME 在
windows-automation/tools/win_input.py (按用户架构原则, tools/ 只放通用工具)。

用法(作为模块或命令行):
  python ds5_win.py find [进程名]     # 找 DS5 主窗
  python ds5_win.py focus [进程名]    # 置前 DS5 主窗
  python ds5_win.py dismiss [进程名]  # 关闭 DS5 modal 弹窗(先置前弹窗再点关键词按钮)
  python ds5_win.py shot_end <试样名> # 存「回放结束」弹窗过程记录(05号)到 PICTURE(先置前弹窗再整屏抓)
"""
import sys, os, time, ctypes, ctypes.wintypes

# 导入通用 win_input (绝对路径, 避免 cwd 影响)
_TOOLS = r"C:\Users\hello\.agents\skills\windows-automation\tools"
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
import win_input as wi

user32 = ctypes.windll.user32


def find_ds5_window(process_name="AE_DS5"):
    """按进程名找到 DS5 主窗口(可见、有标题、非工具窗), 取面积最大者(避免弹窗被误当主窗)。"""
    return wi.find_proc_window(process_name)


def focus_ds5(process_name="AE_DS5"):
    """置前 DS5 主窗口(按进程名定位, 不依赖标题), 返回是否成功。"""
    hwnd = find_ds5_window(process_name)
    if not hwnd:
        return False
    ok = wi.focus_hwnd(hwnd)
    print("focus_ds5", "ok" if ok else "FAIL", process_name)
    return ok


def _find_ds5_popups(process_name="AE_DS5"):
    """该进程所有可见顶层弹窗(排除主窗)。按进程名定位, 不硬编码窗口标题(标题会变)。"""
    pids = set(wi._get_pid_by_process_name(process_name))
    if not pids:
        return []
    tops = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @WNDENUMPROC
    def cb(hwnd, lparam):
        if wi._get_window_pid(hwnd) in pids and user32.IsWindowVisible(hwnd):
            tops.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    main_hwnd = find_ds5_window(process_name)
    out = []
    for h in tops:
        if h == main_hwnd:
            continue
        r = ctypes.wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        if (r.right - r.left) > 0 and (r.bottom - r.top) > 0:   # 过滤 0×0 幽灵窗(ICONIC)
            out.append(h)
    return out


def _bring_to_front(hwnd):
    """把窗口置前(还原+前台+激活), 按句柄操作, 不依赖标题。返回是否成功。"""
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)          # SW_RESTORE(还原最小化)
    user32.SetForegroundWindow(hwnd)
    user32.SetActiveWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    time.sleep(0.3)
    return bool(user32.GetForegroundWindow() == hwnd)


def dismiss_ds5_popup(process_name="AE_DS5", keywords=("OK", "确定", "是", "Yes")):
    """关闭 AE_DS5 弹出的 modal 提示框(如"请先选择要回放的文件""请选择定位通道")。
    先置前弹窗(避免被其他窗口覆盖导致点击落空), 再按进程名找该进程的顶层弹窗(排除主窗),
    枚举其子按钮, 点中关键词按钮中心。不依赖弹窗标题(常为进程名或空), 避免手量坐标。
    返回是否成功点击。"""
    popups = _find_ds5_popups(process_name)
    if not popups:
        print("dismiss_ds5_popup: no popup found")
        return False
    # 枚举每个弹窗的子窗口按钮, 找关键词; 点击前先置前弹窗(不写死标题, 标题会变)
    for ph in popups:
        _bring_to_front(ph)
        btns = []
        CHILDPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        @CHILDPROC
        def child_cb(ch, lparam):
            cls = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(ch, cls, 64)
            if "Button" in cls.value:
                txt = ctypes.create_unicode_buffer(64)
                user32.GetWindowTextW(ch, txt, 64)
                btns.append((ch, txt.value))
            return True

        user32.EnumChildWindows(ph, child_cb, 0)
        # 优先点关键词按钮
        target = None
        for ch, txt in btns:
            if txt.strip() in keywords:
                target = ch
                break
        if target is None and btns:
            target = btns[0][0]   # 兜底点第一个按钮
        if target:
            rect = ctypes.wintypes.RECT()
            user32.GetWindowRect(target, ctypes.byref(rect))
            cx = (rect.left + rect.right) // 2
            cy = (rect.top + rect.bottom) // 2
            wi.click(cx, cy)
            print("dismiss_ds5_popup: clicked button at", cx, cy)
            time.sleep(0.4)
            return True
    print("dismiss_ds5_popup: no button found in popups")
    return False


def probe_state(sample=None, par_dir=r"D:\\DS5_DATA_SendWave", process_name="AE_DS5"):
    """状态探测(宏 run 前强制调用): 枚举 AE_DS5 窗口 + 读 .par → 判定当前阶段。

    返回 dict: phase 为以下之一
      no_window      —— DS5 主窗未找到(进程未开) → 需开 DS5
      replay_end     —— 检测到回放结束弹窗 → 点确定 + 移回数据
      settings_open  —— 设置对话框开着/主窗禁用(残留) → 清理(点取消)后重跑
      par_written    —— .par 已写入且主窗可用 → 可 --start 从设置确定继续
      clean          —— 主窗可用、无弹窗、无有效 .par → 从头宏 run
      unknown        —— 需人工检查
    """
    u = user32
    main = find_ds5_window(process_name)
    st = {"main_hwnd": main, "main_enabled": None, "settings_open": False,
          "replay_end": False, "popups": [], "par_path": None, "par_size": 0,
          "phase": "unknown", "notes": []}
    if main:
        st["main_enabled"] = bool(u.IsWindowEnabled(main))
    pids = set(wi._get_pid_by_process_name(process_name))
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    @WNDENUMPROC
    def cb(hwnd, lp):
        if wi._get_window_pid(hwnd) in pids and u.IsWindowVisible(hwnd) and hwnd != main:
            r = ctypes.wintypes.RECT()
            u.GetWindowRect(hwnd, ctypes.byref(r))
            if r.right - r.left > 60 and r.bottom - r.top > 60:
                t = ctypes.create_unicode_buffer(128)
                u.GetWindowTextW(hwnd, t, 128)
                st["popups"].append((hwnd, t.value))
        return True

    u.EnumWindows(cb, 0)
    for hwnd, title in st["popups"]:
        if "回放结束" in title:
            st["replay_end"] = True
        if "回放设置" in title or "回放文件信息" in title:
            st["settings_open"] = True
    if sample:
        p = os.path.join(par_dir, sample + ".par")
        st["par_path"] = p
        st["par_size"] = os.path.getsize(p) if os.path.exists(p) else 0
    # 阶段判定(settings_open 以主窗禁用为主导——弹窗句柄可能残留 visible=1 但主窗已恢复可用)
    if not main:
        st["phase"] = "no_window"; st["notes"].append("DS5 主窗未找到(进程未开)")
    elif st["replay_end"]:
        st["phase"] = "replay_end"; st["notes"].append("检测到回放结束弹窗")
    elif st["settings_open"] and not st["main_enabled"]:
        st["phase"] = "settings_open"; st["notes"].append("设置对话框开着且主窗禁用(模态残留)——清理后重跑")
    elif st["par_size"] > 0 and st["main_enabled"]:
        st["phase"] = "par_written"; st["notes"].append(".par 已写入且主窗可用——可 --start 从设置确定继续")
    elif st["par_size"] > 0 and not st["main_enabled"]:
        st["phase"] = "settings_open"; st["notes"].append(".par 已写但主窗禁用——设置残留需清理")
    elif st["main_enabled"]:
        st["phase"] = "clean"; st["notes"].append("主窗可用、无有效 .par——可从头宏 run(残留弹窗句柄已忽略)")
    else:
        st["phase"] = "settings_open"; st["notes"].append("主窗禁用(模态残留)——需清理后重跑")
    return st


def save_end_shot(sample, par_dir=r"D:\DS5_DATA_SendWave", process_name="AE_DS5"):
    """回放结束弹窗过程记录截图 -> PICTURE\\<试样名>_05回放结束弹窗.png。

    回放结束后弹出的「回放结束」弹窗由 cron 探测到后: 先置前弹窗(不写死标题), 再整屏抓取(确保弹窗在最上层被拍到),
    最后点确定(05 号记录)。PIL 懒加载, 使 find/focus/dismiss/probe 无需 pillow 也能跑。
    """
    import PIL.ImageGrab as ImageGrab
    for ph in _find_ds5_popups(process_name):
        _bring_to_front(ph)
        break  # 置前一个弹窗即可
    pic = os.path.join(par_dir, "PICTURE")
    os.makedirs(pic, exist_ok=True)
    out = os.path.join(pic, f"{sample}_05回放结束弹窗.png")
    ImageGrab.grab().convert("RGB").save(out)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0]
    if cmd == "find":
        print("main window:", hex(find_ds5_window(a[1] if len(a) > 1 else "AE_DS5") or 0))
    elif cmd == "focus":
        focus_ds5(a[1] if len(a) > 1 else "AE_DS5")
    elif cmd == "dismiss":
        dismiss_ds5_popup(a[1] if len(a) > 1 else "AE_DS5")
    elif cmd == "probe":
        import json
        st = probe_state(a[1] if len(a) > 1 else None)
        print(json.dumps(st, ensure_ascii=False, indent=2, default=str))
    elif cmd == "shot_end":
        sample = a[1] if len(a) > 1 else "S0-4"
        print("saved", save_end_shot(sample))
    else:
        print("usage: ds5_win.py <find|focus|dismiss|probe|shot_end> [试样名]")
