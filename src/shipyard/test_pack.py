"""用未打船坞补丁的游戏目录和独立输出目录做只读检查。

本脚本验证文件、文本和字形坐标。字形内容、字体选择和换行仍需实机确认。
"""

import argparse
import json
import re
import struct
import unittest
from itertools import combinations
from pathlib import Path
from zlib import crc32

from build import codebooks, encode, patch_dialog, transform


DIALOG = "Data/Dialogs/english.seria_enc"
ATLAS = "Media/Tex/Fnt2.png"
RESOURCES = ("Media/Tex/Fnt1.res", "Media/Tex/Fnt2.res")
FONTS = set("""
    dinpro_10_med dinpro_14_bold dinpro_14_med dinpro_14_reg dinpro_16_med
    dinpro_18_black dinpro_20_black dinpro_30_black flash_large flash_large_shadow
    flash_large_shadow_special myriad_10 vcr_12 vcr_14 vcr_16 vcr_21
""".split())
CARDS = {"dinpro_14_med", "vcr_12"}
TAGS = re.compile(rb"\{[^{}]*\}|<[^<>]*>|%[-+\d.]*[A-Za-z]|@\d*")


def translations():
    return json.loads(Path(__file__).with_name("translations.json").read_text("utf-8"))


class TextTests(unittest.TestCase):
    """无需游戏和绘图环境，运行 python -m unittest -v 即可。"""

    def test_shared_text(self):
        words = translations()
        cards, ui = codebooks(words)
        decode = {code: token for token, code in cards.items()}
        stats = {"FIREPOWER_STAT", "THRUST_STAT", "HP_STAT", "NEED_LABLE", "PRICE_STAT",
                 "POWER_NEED_STAT", "CREW_NEED_STAT", "FUEL_NEED_STAT", "AMMO_NEED_STAT"}
        for key, word in words.items():
            if key in stats or key.startswith(("MDL_", "CRAFT_")):
                # 同一个名称在库存和已安装部件上可能走不同字体。
                raw = encode(key, word, cards, ui)
                text = "".join(chr(b) if b < 128 else decode[b] for b in raw)
                self.assertEqual(text, word, key)
        self.assertTrue(stats <= words.keys())

    def test_overflow(self):
        with self.assertRaises(ValueError):
            codebooks({str(i): f"词{i}" for i in range(124)})

    def test_control_tags_and_alias(self):
        original = b"#MDL_JAMMER_01_01_DESC\tEWS\n#ITEM\t{animation=key_b}\n#OTHER\tkeep\n"
        words = {"MDL_JAMMER_01_01_DESC": "干扰", "MDL_JAMMER_01_DESC": "干扰",
                 "ITEM": "按 {animation=key_b}"}
        patched = transform(patch_dialog(transform(original), words, *codebooks(words)))
        self.assertEqual(patched.count(b"#MDL_JAMMER_01_DESC\t"), 1)
        self.assertTrue(patched.endswith(b"{animation=key_b}\n#OTHER\tkeep\n"))
        words["ITEM"] = "按 {animation=key_c}"
        with self.assertRaises(ValueError):
            patch_dialog(transform(original), words, *codebooks(words))


def check_dialog(base, pack, words, books):
    old = transform((base / DIALOG).read_bytes())
    new = transform((pack / DIALOG).read_bytes())
    cards, ui = books["vcr_12"], books["flash_large"]
    for book in (cards, ui):
        assert len(book) == len(set(book.values())), "同一字体内的词组码位冲突"
    codes = set(cards.values()) | set(ui.values())
    shared = {code for word, code in ui.items() if cards.get(word) == code}
    assert codes <= set(range(128, 255)) - set(old) - {0xA0, 0xAD}, "覆盖保留码位"
    assert b"\0" not in new

    # 原版干扰站键多了一段编号。仅允许在原行之后新增它的别名。
    alias = "MDL_JAMMER_01_DESC"
    source = "MDL_JAMMER_01_01_DESC"
    assert words[alias] == words[source]
    if b"#MDL_JAMMER_01_DESC\t" not in old:
        old, count = re.subn(rb"^#MDL_JAMMER_01_01_DESC\t(.*)$",
                             rb"\g<0>\n#MDL_JAMMER_01_DESC\t\1", old, flags=re.M)
        assert count == 1, source

    seen = set()
    for line, pair in enumerate(zip(old.split(b"\n"), new.split(b"\n"), strict=True), 1):
        before, after = pair
        head, sep, raw = before.partition(b"\t")
        key = head[1:].decode("ascii") if head.startswith(b"#") and sep else None
        if key not in words:
            assert before == after, f"非目标行发生变化，第 {line} 行"
            continue
        seen.add(key)
        value = encode(key, words[key], cards, ui)
        assert value and after == head + sep + value, key
        assert all(c >= 32 and c != 127 for c in value), key
        used = {c for c in value if c >= 128}
        if key.endswith("_DESC"):  # 说明只允许额外插入一个手动换行
            assert used <= set(cards.values()), key
            assert not TAGS.findall(raw) and TAGS.findall(value) in ([], [b"@"]), key
        else:
            # 库存与已安装部件会使用不同字体，名称必须在两边显示一致。
            assert used <= (shared if key.startswith("MDL_") else set(ui.values())), key
            assert TAGS.findall(raw) == TAGS.findall(value), key
        for font in re.findall(rb"\{font=(\w+)\}", raw):
            assert used <= set(books[font.decode("ascii")].values()), key
    assert seen == words.keys(), words.keys() - seen


def png_size(path):
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"), path
    pos = 8
    while pos < len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        assert crc32(data[pos + 4:end]) == struct.unpack_from(">I", data, end)[0], kind
        pos = end + 4
    assert kind == b"IEND" and pos == len(data), path
    return struct.unpack_from(">II", data, 16)


def check_rects(rects, width, height, top=0):
    for name, (x, y, w, h) in rects.items():
        assert 0 <= x < x + w <= width and top <= y < y + h <= height, name
    for (key, (x, y, w, h)), (other, (a, b, c, d)) in combinations(rects.items(), 2):
        assert x + w <= a or y + h <= b or a + c <= x or b + d <= y, (key, other)


def resources(root):
    result = {}
    for relative in RESOURCES:
        text = (root / relative).read_text("ascii")
        for name, body in re.findall(r"(?:Texture|Animation)\s+(\w+)\s*\{([^}]*)\}", text):
            assert name not in result, name
            result[name] = dict(re.findall(r"(\w+)\s*=\s*(.+)", body))
    return result


def check_fonts(base, pack, books):
    old, new = resources(base), resources(pack)
    assert old.keys() == new.keys()
    assert {name for name in old if old[name] != new[name]} == FONTS
    size = png_size(pack / ATLAS)
    assert size == png_size(base / ATLAS)
    pages = {key: tuple(map(int, info["rect"].split(",")))
             for key, info in new.items() if info.get("texture") == "Fnt2"}
    check_rects(pages, *size)
    for name, book in books.items():
        _, _, w, h = pages[name]
        original_height = int(old[name]["rect"].split(",")[3])
        assert new[name] == dict(old[name], texture="Fnt2", rect=new[name]["rect"],
                                 hotspot=f"{w // 2},{h // 2}"), name
        path = f"Media/Fnt/{name}.fnt"
        before = (base / path).read_bytes().splitlines(keepends=True)
        after = (pack / path).read_bytes().splitlines(keepends=True)
        glyphs = {}
        for a, b in zip(before, after, strict=True):
            if a == b:
                continue
            # 只准替换指定高位字符的度量，保留 ASCII 和其他所有行。
            match = re.fullmatch(rb"Char=([A-F0-9]{2}),(\d+,\d+,\d+,\d+),0,0\r?\n?", b)
            assert match and a.startswith(b"Char=" + match[1] + b","), name
            code = int(match[1], 16)
            assert code not in glyphs, (name, code)
            glyphs[code] = tuple(map(int, match[2].split(b",")))
        assert glyphs.keys() == set(book.values()), name
        check_rects(glyphs, w, h, top=original_height)


def main():
    if not __debug__:
        raise RuntimeError("检查需要启用断言，请去掉 -O 或 -OO")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("pack", type=Path)
    args = parser.parse_args()
    base, pack = args.base, args.pack
    expected = {DIALOG, ATLAS, *RESOURCES} | {f"Media/Fnt/{f}.fnt" for f in FONTS}
    files = {p.relative_to(pack).as_posix() for p in pack.rglob("*") if p.is_file()}
    assert files == expected, files ^ expected
    words = translations()
    cards, ui = codebooks(words)
    books = {name: cards if name in CARDS else ui for name in FONTS}
    title = encode("EDITOR_SAVE_DESIGN", words["EDITOR_SAVE_DESIGN"], cards, ui)
    books["dinpro_30_black"] = {p: code for p, code in ui.items() if code in title}
    check_dialog(base, pack, words, books)
    check_fonts(base, pack, books)
    print(f"静态检查通过，共 {len(files)} 个文件、{len(words)} 个文本键、{len(books)} 套字体。")


if __name__ == "__main__":
    main()
