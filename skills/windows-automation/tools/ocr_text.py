# -*- coding: utf-8 -*-
"""通用屏幕区域 OCR 读文本（裁剪目标区域，避免混入其他数据）。

用途（跨场景通用，供检查节点/组件表「文本显示读值」）：
  - 检查节点：读输入框值、文件名框、状态文本，验证是否达到预期。
  - 组件表「文本显示（读值）」：坐标 OCR 读值。
关键：只 OCR 目标区域（用户经验：区域太大其他数据混入），放大 2x 提升小字识别率。

用法:
  uv run --with pillow --with winrt-runtime --with winrt-Windows.Foundation \
    --with winrt-Windows.Globalization --with winrt-Windows.Media.Ocr \
    --with winrt-Windows.Graphics.Imaging --with winrt-Windows.Storage.Streams \
    python ocr_text.py <x> <y> [--w 90] [--h 24] [--lang zh-CN] [--digits]
  # x,y = 目标中心屏幕坐标; --w/--h = 裁剪宽高(默认 90x24, 可放大)
  # --digits: 只输出数字(读数值框时用, 去除非数字字符)

输出: 读到的文本(一行)；--digits 时仅数字。
"""
import sys, io, asyncio, argparse


def ocr_region(img_bytes, lang="zh-CN"):
    """OCR 一帧 PNG 字节 → 文本(逐行)。与场景 ocr_progress.ocr_region 同逻辑。"""
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.storage.streams import InMemoryRandomAccessStream, DataWriter
    from winrt.windows.graphics.imaging import BitmapDecoder

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(img_bytes)
    writer.store_async()
    writer.flush_async()
    writer.detach_stream()
    stream.seek(0)

    decoder = BitmapDecoder.create_async(stream)
    bitmap = decoder.get_software_bitmap_async()
    engine = OcrEngine.try_create_from_language(Language(lang))
    if engine is None:
        return "[OCR] 无 %s 识别引擎" % lang
    result = engine.recognize_async(bitmap)
    lines = []
    for line in result.lines:
        lines.append(" ".join(w.text for w in line.words))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="屏幕区域 OCR 读文本")
    ap.add_argument("x", type=int)
    ap.add_argument("y", type=int)
    ap.add_argument("--w", type=int, default=90, help="裁剪宽(默认90, 读数值框可放大)")
    ap.add_argument("--h", type=int, default=24, help="裁剪高(默认24)")
    ap.add_argument("--lang", default="zh-CN")
    ap.add_argument("--digits", action="store_true", help="只输出数字")
    ap.add_argument("--scale", type=int, default=2, help="放大倍数(默认2x, 提升小字识别)")
    a = ap.parse_args()

    from PIL import ImageGrab
    x, y = a.x, a.y
    bbox = (x - a.w // 2, y - a.h // 2, x + a.w // 2, y + a.h // 2)
    img = ImageGrab.grab(bbox=bbox).convert("RGB")
    if a.scale != 1:
        img = img.resize((img.width * a.scale, img.height * a.scale))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    text = asyncio.run(ocr_region(buf.getvalue(), a.lang))
    if a.digits:
        text = "".join(ch for ch in text if ch.isdigit())
    print(text)


if __name__ == "__main__":
    main()
