# -*- coding: utf-8 -*-
"""AE_DS5 卡住时的最彻底恢复: 关闭软件并重新启动。

用途: 宏执行过程中遇到过不去的问题(弹窗异常/状态错乱/勾选不上等)时,
      "重启软件"是最彻底的办法 —— 关掉 AE_DS5 重新打开, 回到干净初始状态,
      再重跑一遍宏即可。软件在桌面(AE_DS5.lnk) / EXE 在 D:\\DS5AE20240316aEXE\\AE_DS5.exe。

关闭方式(优先优雅, 兜底强杀):
  1) 先对主窗口发 WM_CLOSE(等价点标题栏 X, 主动靶定位关闭按钮的落点);  等进程退出
  2) 超时仍未退出 -> taskkill /IM AE_DS5.exe /F 强杀
  3) 等全部 AE_DS5 进程消失
启动: os.startfile(EXE 或桌面 lnk), 再等主窗口出现(find_ds5_window)。

用法:
  python restart_ds5.py            # 关闭并重启 AE_DS5, 等主窗口出现
  python restart_ds5.py --close    # 只关闭不重启
  python restart_ds5.py --launch   # 只启动不关闭(需已退出)
  python restart_ds5.py --timeout 15 --win-wait 40
"""
import sys, os, time, subprocess, ctypes, ctypes.wintypes

_HERE = os.path.dirname(os.path.abspath(__file__))
_TOOLS = r"C:\Users\hello\.agents\skills\windows-automation\tools"
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
import win_input as wi
from ds5_win import find_ds5_window

PROC = "AE_DS5.exe"
EXE = r"D:\DS5AE20240316aEXE\AE_DS5.exe"
LNK = r"C:\Users\hello\Desktop\AE_DS5.lnk"
user32 = ctypes.windll.user32
WM_CLOSE = 0x0010


def _procs():
    """返回 AE_DS5 进程 PID 列表。"""
    try:
        out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {PROC}", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
        pids = []
        for line in out.splitlines():
            parts = line.strip().strip('"').split('","')
            if len(parts) >= 2 and parts[0].lower() == PROC.lower():
                pids.append(int(parts[1]))
        return pids
    except Exception:
        return []


def _close_graceful(timeout=10):
    """对主窗口发 WM_CLOSE(点 X), 等待进程退出。返回 True=优雅关闭成功。"""
    hwnd = find_ds5_window()
    if hwnd:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    t0 = time.time()
    while time.time() - t0 < timeout:
        if not _procs():
            return True
        time.sleep(0.5)
    return False


def _close_force():
    """taskkill 强杀。"""
    subprocess.run(["taskkill", "/IM", PROC, "/F"], capture_output=True)
    t0 = time.time()
    while time.time() - t0 < 10:
        if not _procs():
            return True
        time.sleep(0.5)
    return not _procs()


def close(graceful_timeout=10):
    """关闭 AE_DS5: 优雅(WM_CLOSE)优先, 兜底强杀。返回 True=已全部退出。"""
    if not _procs():
        print("AE_DS5 未在运行, 无需关闭")
        return True
    print(f"关闭 AE_DS5 (优雅 WM_CLOSE, 超时 {graceful_timeout}s)...")
    if _close_graceful(graceful_timeout):
        print("优雅关闭成功")
        return True
    print("优雅关闭超时, 强杀 taskkill /F...")
    if _close_force():
        print("强杀成功")
        return True
    print("仍存在 AE_DS5 进程, 关闭失败")
    return False


def launch(win_wait=40):
    """启动 AE_DS5(桌面 lnk 优先, 兜底 EXE), 等主窗口出现。返回 hwnd 或 0。"""
    print("启动 AE_DS5 ...")
    if os.path.exists(LNK):
        os.startfile(LNK)
    elif os.path.exists(EXE):
        os.startfile(EXE)
    else:
        print(f"未找到 {LNK} 或 {EXE}, 无法启动")
        return 0
    t0 = time.time()
    while time.time() - t0 < win_wait:
        hwnd = find_ds5_window()
        if hwnd:
            print(f"主窗口已出现 hwnd={hwnd} ({(time.time()-t0):.1f}s)")
            return hwnd
        time.sleep(1)
    print(f"等待主窗口超时 ({win_wait}s)")
    return 0


def main():
    a = sys.argv[1:]
    do_close = "--close" not in a
    do_launch = "--launch" not in a
    gt = 10
    ww = 40
    for i, arg in enumerate(a):
        if arg == "--timeout" and i + 1 < len(a):
            gt = int(a[i + 1])
        if arg == "--win-wait" and i + 1 < len(a):
            ww = int(a[i + 1])
    ok = True
    if do_close:
        ok = close(gt) and ok
    if do_launch:
        h = launch(ww)
        ok = ok and bool(h)
    print("RESULT:", "OK" if ok else "FAIL")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
