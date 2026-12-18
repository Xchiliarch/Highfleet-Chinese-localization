"""从已安装 1.2.1 汉化的 HighFleet 1.163 副本生成独立的船坞补丁。"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIALOG = "Data/Dialogs/english.seria_enc"
# 表中顺序同时决定图集的排布。数值是首选的中文字高，过高时由绘制器缩小。
FONTS = {
    "dinpro_30_black": 27, "dinpro_20_black": 20, "dinpro_14_med": 14,
    "vcr_12": 14, "vcr_16": 15, "vcr_21": 19, "dinpro_18_black": 17,
    "dinpro_16_med": 15, "dinpro_14_reg": 14, "dinpro_14_bold": 14,
    "flash_large_shadow": 12, "flash_large_shadow_special": 12, "vcr_14": 13,
    "flash_large": 12, "dinpro_10_med": 11, "myriad_10": 11,
}
CARD_FONTS = {"dinpro_14_med", "vcr_12"}
# 1.2.1 对话中已出现 91、C3，另跳过不换行空格、软连字符和 FF。
SLOTS = [b for b in range(128, 255) if b not in (0x91, 0xC3, 0xA0, 0xAD)]
UI_STATS = {
    "TWR_STAT", "LOW_THRUST_STAT", "NO_FUEL_STAT", "ARMLESS_STAT",
    "COMBAT_TIME_STAT", "IR_SIGN_STAT", "RD_SIGN_STAT", "CHANCE_LABLE",
    "ARMAMENT_STAT", "MASS_MISC_STAT", "MASS_SYSTEMS_STAT", "MASS_WEAPON_STAT",
    "CONSUMPTION_STAT", "SIZE_STAT", "SENSORS_STAT",
}
# 控制符、按键图标、型号前缀和缩进沿用原来的 ASCII 字节。
SPLIT = re.compile(r"(\{[^}]+\}|@[0-9]*|\s+|^L-01 |^06 |^- |-|!)")
TAGS = re.compile(rb"\{[^{}]*\}|<[^<>]*>|%[-+\d.]*[A-Za-z]|@\d*")


def check_base(base):
    # 按相对路径排序后，依次拼接 21 项 SHA-256 二进制摘要再取 SHA-256。
    paths = [DIALOG] + [f"Media/Fnt/{name}.fnt" for name in FONTS]
    paths += [f"Media/Tex/Fnt{i}.{ext}" for i in (1, 2) for ext in ("png", "res")]
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(hashlib.sha256((base / path).read_bytes()).digest())
    if digest.hexdigest() != "bf43c2e89d4fb6ba0f3b8c61d2e2233101e09f5629800f74eed1734efe3c9392":
        raise ValueError("输入版本不匹配。请使用 HighFleet 1.163 加 1.2.1 英文槽汉化，"
                         "且尚未应用船坞补丁的副本。")


def transform(blob):
    """与上级目录 main.py 相同的对话格式，保留已有换行和未改动的字节。"""
    offsets = range(2531011, 2531011 + len(blob) * 214013, 214013)
    return bytes((byte ^ i ^ (i >> 15)) & 255 for byte, i in zip(blob, offsets))


def codebooks(words):
    """优先给共用词分配相同码位。其余码位按实际使用字体分给说明和界面。"""
    common, descriptions, labels = {}, {}, {}
    for key, value in words.items():
        if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError(f"{key} 为空或含非法控制字符")
        if key.endswith("_DESC"):
            group = descriptions
        elif (key in UI_STATS or key.endswith("_CLASS")
              or key.startswith(("ITEM_", "EDITOR_", "TRADE_"))):
            group = labels
        else:
            group = common
        for token in SPLIT.split(value):
            if not token.isascii():
                group[token] = None

    shared = common | {s: None for s in descriptions if s in labels}
    free = SLOTS[len(shared):]
    card_only = [p for p in descriptions if p not in shared]
    ui_only = [p for p in labels if p not in shared]
    needed = len(shared) + max(len(card_only), len(ui_only))
    if needed > len(SLOTS):
        raise ValueError(f"需 {needed} 个码位，只有 {len(SLOTS)} 个，请复用已有词组")
    same = dict(zip(shared, SLOTS))
    return same | dict(zip(card_only, reversed(free))), same | dict(zip(ui_only, free))


def encode(key, value, cards, ui):
    book = cards if key.endswith("_DESC") else ui
    return b"".join(part.encode("ascii") if part.isascii() else bytes([book[part]])
                    for part in SPLIT.split(value))


def patch_dialog(source, words, cards, ui):
    alias, original = "MDL_JAMMER_01_DESC", "MDL_JAMMER_01_01_DESC"
    if words[alias] != words[original]:
        raise ValueError("干扰站的两个说明键应使用相同译文")
    seen = set()
    rows = []
    for line in transform(source).split(b"\n"):
        name, sep, old = line.partition(b"\t")
        key = name[1:].decode("ascii") if sep and name.startswith(b"#") else None
        if key not in words:
            rows.append(line)
            continue
        seen.add(key)
        value = encode(key, words[key], cards, ui)
        tags = TAGS.findall(value)
        if key.endswith("_DESC"):
            if TAGS.findall(old) or tags not in ([], [b"@"]):
                raise ValueError(f"{key} 部件说明最多允许插入一个 @ 换行")
        elif tags != TAGS.findall(old):
            raise ValueError(f"{key} 控制标签与原文不符")
        rows.append(name + sep + value)
        if key == original:  # 1.163 中该键多了一段编号，保留它并补上标准写法。
            rows.append(b"#MDL_JAMMER_01_DESC\t" + value)
            seen.add(alias)
    if seen != words.keys():
        raise ValueError(f"缺少文本键 {words.keys() - seen}")
    return transform(b"\n".join(rows))


def layout(base, resources, cards, ui, words):
    lines = []
    books = {}
    for font, px in FONTS.items():
        raw = (base / f"Media/Fnt/{font}.fnt").read_bytes()
        height = re.search(rb'Char="A",\d+,\d+,\d+,(\d+)', raw)[1].decode("ascii")
        for page, text in resources.items():
            rect = re.search(rf"Animation {font}\s*{{[^}}]*rect = ([\d,]+)", text)
            if rect:
                break
        else:
            raise ValueError(f"字体未注册 {font}")
        book = cards if font in CARD_FONTS else ui
        if font == "dinpro_30_black":  # 只有新舰级标题使用大字
            book = {part: ui[part] for part in SPLIT.split(words["EDITOR_SAVE_DESIGN"])
                    if not part.isascii()}
        books[font] = book
        fields = [font, *rect[1].split(","), height, str(px), str(page)]
        fields.extend(f"{code:02X}{word}" for word, code in book.items())
        lines.append("\t".join(fields))
    return books, "\n".join(lines)


def render(base, work, spec):
    framework = Path(os.environ["SystemRoot"]) / "Microsoft.NET"
    compilers = [framework / f"{d}/v4.0.30319/csc.exe" for d in ("Framework64", "Framework")]
    compiler = next((c for c in compilers if c.is_file()), None)
    if not compiler:
        raise FileNotFoundError("找不到 .NET Framework 4.x 的 csc.exe")
    exe = work / "DockFont.exe"
    (work / "layout.tsv").write_bytes(spec.encode("utf-8"))
    subprocess.run([compiler, "/nologo", "/optimize+", "/reference:System.Drawing.dll",
                    f"/out:{exe}", HERE / "DockFont.cs"], cwd=work, check=True)
    subprocess.run([exe, base, work], cwd=work, check=True)
    metrics = defaultdict(dict)
    for line in (work / "metrics.tsv").read_text("utf-8").splitlines():
        font, code, values = line.split("\t")
        metrics[font][code] = values
    return metrics


def patch_font(source, font, book, metrics):
    def replace(match):
        key = match[1].decode("ascii")
        if key not in metrics:
            return match[0]
        return b"Char=" + match[1] + b"," + metrics[key].encode("ascii")

    data = re.sub(rb"Char=([0-9A-F]{2}),[^\r\n]+", replace, source)
    for text, code in book.items():
        metric = metrics[f"{code:02X}"]
        if f"Char={code:02X},{metric}".encode("ascii") not in data:
            raise ValueError(f"{font} 缺少码位 {code:02X}")
        if font in CARD_FONTS and int(metric.split(",")[2]) > 196:
            raise ValueError(f"{font} 词组过宽，请缩短译文 {text}")
    return data


def move_fonts(resources, metrics):
    # 纹理和对应 Animation 必须在同一份 .res 中，不能只改 texture。
    def replace(match):
        name = match[1]
        if name not in metrics:
            return match[0]
        box = metrics[name]["BOX"]
        _, _, w, h = map(int, box.split(","))
        block = re.sub(r"texture = Fnt[12]", "texture = Fnt2", match[0])
        block = re.sub(r"rect = [\d, ]+", "rect = " + box, block)
        return re.sub(r"hotspot = [\d, ]+", f"hotspot = {w // 2},{h // 2}", block)

    for page in resources:
        resources[page] = re.sub(r"Animation (\w+)\s*\{[^}]*\}", replace, resources[page])
    for block in re.findall(r"Animation \w+\s*\{[^}]*texture = Fnt2[^}]*\}", resources[1]):
        resources[1] = resources[1].replace(block, "")
        resources[2] += "\n" + block + "\n"


def build(base, output):
    if output.exists() or output.is_relative_to(base):
        raise ValueError("输出目录必须尚不存在，且位于游戏目录之外")
    check_base(base)
    words = json.loads((HERE / "translations.json").read_text("utf-8"))
    cards, ui = codebooks(words)
    dialog = patch_dialog((base / DIALOG).read_bytes(), words, cards, ui)
    res = {i: (base / f"Media/Tex/Fnt{i}.res").read_text("ascii") for i in (1, 2)}
    books, spec = layout(base, res, cards, ui, words)

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        metrics = render(base, work, spec)
        pack = work / "pack"
        for folder in ("Data/Dialogs", "Media/Fnt", "Media/Tex"):
            (pack / folder).mkdir(parents=True)
        for name, book in books.items():
            rel = f"Media/Fnt/{name}.fnt"
            (pack / rel).write_bytes(patch_font((base / rel).read_bytes(), name, book, metrics[name]))
        move_fonts(res, metrics)
        for page, text in res.items():
            (pack / f"Media/Tex/Fnt{page}.res").write_bytes(text.replace("\n", "\r\n").encode("ascii"))
        (work / "HFCnDock.png").rename(pack / "Media/Tex/Fnt2.png")
        (pack / DIALOG).write_bytes(dialog)
        pack.rename(output)
    print(f"已生成 {len(words)} 个文本键和 {len(books)} 套字体，输出至 {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path, help="已有汉化的游戏副本")
    parser.add_argument("output", type=Path, help="新建的补丁目录")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("需要 Windows 和 .NET Framework 4.x")
    try:
        build(args.base.resolve(), args.output.resolve())
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"构建失败，{error}\n")
