# -*- coding: utf-8 -*-
"""用 Windows 内置 OCR 从屏幕提取 DS5 回放进度文本，减少人工看图。
用法: uv run --with winrt-runtime --with winrt-Windows.Foundation --with winrt-Windows.Globalization --with winrt-Windows.Media.Ocr --with winrt-Windows.Graphics.Imaging --with winrt-Windows.Storage.Streams --with pillow python ocr_progress.py [x1 y1 x2 y2] [lang]
默认裁剪"回放信息列表"区域(右上), 提取"工作时间/数据长度/序号"等文本。
"""
import sys, asyncio, io, re
from PIL import ImageGrab

# 回放信息列表区域(屏幕像素, 主窗口 1920x1032 位于 0,0)
DEFAULT_BOX = (958, 75, 1912, 292)


async def ocr_region(img_bytes, lang="zh-CN"):
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.globalization import Language
    from winrt.windows.storage.streams import InMemoryRandomAccessStream, DataWriter
    from winrt.windows.graphics.imaging import BitmapDecoder

    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(img_bytes)
    await writer.store_async()
    await writer.flush_async()
    writer.detach_stream()
    stream.seek(0)

    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    engine = OcrEngine.try_create_from_language(Language(lang))
    if engine is None:
        return "[OCR] 无 %s 识别引擎" % lang
    result = await engine.recognize_async(bitmap)
    # 逐行拼接(保留行结构便于人读)
    lines = []
    for line in result.lines:
        lines.append(" ".join(w.text for w in line.words))
    return "\n".join(lines)


def extract_worktime(text):
    """从 OCR 全文提取'工作时间'秒数：取含'工'行中'工'之后的第一个数字(容错北→4)。找不到返回 None。"""
    for line in text.splitlines():
        if '工' in line and ('时' in line):
            idx = line.find('工')
            seg = (line[idx:] if idx >= 0 else line).replace('北', '4')
            nums = re.findall(r'\d+', seg)
            if nums:
                return nums[0]
    return None


def extract_playtime(text):
    """从 OCR 全文提取'播放时间'(墙钟, 已播放秒数)。容错小数点丢失。
    找不到返回 None。"""
    for line in text.splitlines():
        if '播放' in line and '时间' in line:
            # 播放时间 可能是 'x.x' 秒(带小数)
            nums = re.findall(r'\d+(?:\.\d+)?', line)
            if nums:
                try:
                    return float(nums[-1])
                except Exception:
                    return None
    return None


def extract_total_duration(text):
    """从 OCR 全文提取'全长'/'总数据时长'(秒), 如 '全长 1904.913 秒'。找不到返回 None。"""
    for line in text.splitlines():
        if '全长' in line or '总数据时长' in line:
            nums = re.findall(r'\d+(?:\.\d+)?', line)
            if nums:
                try:
                    return float(nums[0])
                except Exception:
                    return None
    return None


def main():
    args = sys.argv[1:]
    lang = "zh-CN"
    mode = "full"
    if args and args[0] in ("--worktime", "--full", "--playtime"):
        mode = args.pop(0)
    if args and args[-1] in ("zh-CN", "zh-Hans", "en-US"):
        lang = args.pop()
    if len(args) >= 4:
        box = tuple(int(a) for a in args[:4])
    else:
        box = DEFAULT_BOX
    img = ImageGrab.grab().convert("RGB").crop(box)
    scale = 2  # 放大提高小字识别率(绿色背景小字)
    if scale > 1:
        img = img.resize((img.width * scale, img.height * scale))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    text = asyncio.run(ocr_region(buf.getvalue(), lang))
    if mode == "--worktime":
        wt = extract_worktime(text)
        print("worktime=", wt if wt else "?")
    elif mode == "--playtime":
        pt = extract_playtime(text)
        total = extract_total_duration(text)
        if pt is not None and total:
            pct = round(pt / total * 100, 1) if total else 0
            print(f"playtime={pt}s total={total}s progress={pct}%")
        elif pt is not None:
            print(f"playtime={pt}s total=? progress=?%")
        else:
            print("playtime= ?")
    else:
        print(text)


if __name__ == "__main__":
    main()
