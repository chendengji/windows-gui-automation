# -*- coding: utf-8 -*-
"""通用勾选框状态读取（像素亮度检查）——跨场景通用。

用途（供组件表「勾选框」与检查节点）：
  - 组件表：点击勾选框前查当前状态（已勾选则不点，避免 toggle 反转取消）。
  - 检查节点：验证某勾选框是否已勾选。
原理（与 click-recorder player 的 ensure_check 同逻辑）：
  取 (x,y) 周围 5x5 像素平均亮度；勾选=暗(<阈值)，未勾选=亮(>=阈值)。

用法:
  uv run --with pillow python checkbox.py <x> <y> [--threshold 690]
输出: checked / unchecked / error
"""
import sys, argparse


def read_check(x, y, threshold=690):
    """返回 True=已勾选, False=未勾选, None=读取失败。"""
    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(bbox=(x - 2, y - 2, x + 3, y + 3)).convert("RGB")
        data = list(img.getdata())
        lum = sum(sum(p) for p in data) // len(data)
        return (lum < threshold, lum)
    except Exception as e:
        print(f"checkbox: 读取像素失败: {e}")
        return (None, None)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="读勾选框状态(像素亮度)")
    ap.add_argument("x", type=int)
    ap.add_argument("y", type=int)
    ap.add_argument("--threshold", type=int, default=690, help="亮度阈值(默认690): <阈值=已勾选")
    a = ap.parse_args()
    checked, lum = read_check(a.x, a.y, a.threshold)
    if checked is None:
        print("error")
    elif checked:
        print(f"checked (lum={lum})")
    else:
        print(f"unchecked (lum={lum})")
