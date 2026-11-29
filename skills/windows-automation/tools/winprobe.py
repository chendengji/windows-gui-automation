# -*- coding: utf-8 -*-
"""通用窗口枚举 / 弹窗检测 / 弹窗关闭（按进程名，跨场景通用）。

用途（供 §2.6 突发情况处理 与 检查节点）：
  - popups <进程名>: 枚举该进程顶层可见小窗(排除主窗) → 判定异常/模态弹窗。
  - dismiss <进程名>: 点弹窗关键词按钮(确定/是/OK)关闭 modal 提示框。
  - probe <进程名> <主窗最小宽>: 状态探测(主窗启用 + 弹窗列表)。
泛化自 AE_DS5 场景 ds5_win.py 的 dismiss_ds5_popup / probe_state——按进程名参数化, 任何进程可用。

用法(需 pywin32 + pillow):
  uv run --with pywin32 --with pillow python winprobe.py popups <进程名>
  uv run --with pywin32 --with pillow python winprobe.py dismiss <进程名>
  uv run --with pywin32 --with pillow python winprobe.py probe <进程名> [minw]
"""
import sys, os, ctypes, ctypes.wintypes, json

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import win_input as wi

user32 = ctypes.windll.user32


def _proc_top_windows(process_name):
    """该进程所有可见顶层窗口句柄列表。"""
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
    return tops


def list_popups(process_name, min_w=60, min_h=60):
    """返回 [(hwnd, title, w, h)] 弹窗列表（排除主窗，取非零尺寸小窗）。"""
    main = wi.find_proc_window(process_name)
    tops = _proc_top_windows(process_name)
    out = []
    for h in tops:
        if h == main:
            continue
        r = ctypes.wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(r))
        w, hh = r.right - r.left, r.bottom - r.top
        if w >= min_w and hh >= min_h:
            t = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(h, t, 128)
            out.append((h, t.value, w, hh))
    return out


def dismiss_popup(process_name, keywords=("OK", "确定", "是", "Yes")):
    """点弹窗关键词按钮关闭 modal 提示框。返回是否成功点击。"""
    popups = list_popups(process_name)
    if not popups:
        print("dismiss_popup: no popup found")
        return False
    for ph, title, w, h in popups:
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
            cx, cy = (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
            wi.click(cx, cy)
            print("dismiss_popup: clicked button at", cx, cy)
            return True
    print("dismiss_popup: no button found in popups")
    return False


def probe_state(process_name):
    """状态探测: 主窗句柄/是否启用 + 弹窗列表。供检查节点用。"""
    main = wi.find_proc_window(process_name)
    st = {"main_hwnd": main, "main_enabled": None, "popups": []}
    if main:
        st["main_enabled"] = bool(user32.IsWindowEnabled(main))
    st["popups"] = list_popups(process_name)
    return st


if __name__ == "__main__":
    a = sys.argv[1:]
    cmd = a[0] if a else "popups"
    proc = a[1] if len(a) > 1 else "AE_DS5"
    if cmd == "popups":
        for h, t, w, hh in list_popups(proc):
            print(f"  {hex(h)} '{t}' {w}x{hh}")
    elif cmd == "dismiss":
        dismiss_popup(proc)
    elif cmd == "probe":
        print(json.dumps(probe_state(proc), ensure_ascii=False, indent=2, default=str))
    else:
        print("usage: winprobe.py <popups|dismiss|probe> [进程名]")
