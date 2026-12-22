'''
船坞与舰船部件汉化（由 main.py 在 --game-root 启用时调用）。

船坞界面使用游戏原生的单字节位图字体（Media/Fnt/*.fnt），无法用 {animation} 贴图显示中文。
做法：把常用中文词组绘制为单个字形（思源黑体），占用位字体 0x80-0xFE 的空闲码位；
对话中船坞键的行按“词组→码位字节”重写，并同步重写对应 .fnt 字形度量与 Fnt2 图集。

注意：--game-root 必须指向未应用船坞汉化的游戏副本——本模块以游戏内的原始字形区域
为“原版字形”基准，在已打补丁的副本上重建会把旧词组当作原始字形拷贝，损坏 ASCII 文字。

方法来源：@IliaryLS
'''

import json
import re
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
KEYS_FILE = HERE / 'files' / 'dock_keys.json'       #船坞键名清单

PAGE = 4096                               #船坞图集边长
START_Y = 800                             #Fnt2 顶部预留给 vcr_30/40/14 原有字形
TILE_W = 1016                             #单个字体条带宽度
TILE_GAP = 6
CELL_GAP = 3
MIN_SIZE = 8                              #词组缩放的下限字号
MAX_CELL = 196                            #说明字体词组 cell 最大宽度
VANILLA_MAX_RECT = 512                    #原版字形区域的最大边长（用于重复打补丁检测）

#船坞界面使用的游戏字体 -> 首选中文字高（过高时自动缩小）
FONTS = {
    "dinpro_30_black": 27, "dinpro_20_black": 20, "dinpro_14_med": 14,
    "vcr_12": 14, "vcr_16": 15, "vcr_21": 19, "dinpro_18_black": 17,
    "dinpro_16_med": 15, "dinpro_14_reg": 14, "dinpro_14_bold": 14,
    "flash_large_shadow": 12, "flash_large_shadow_special": 12, "vcr_14": 13,
    "flash_large": 12, "dinpro_10_med": 11, "myriad_10": 11,
}
CARD_FONTS = {"dinpro_14_med", "vcr_12"}             #部件说明使用的两套字体
UI_STATS = {
    "TWR_STAT", "LOW_THRUST_STAT", "NO_FUEL_STAT", "ARMLESS_STAT",
    "COMBAT_TIME_STAT", "IR_SIGN_STAT", "RD_SIGN_STAT", "CHANCE_LABLE",
    "ARMAMENT_STAT", "MASS_MISC_STAT", "MASS_SYSTEMS_STAT", "MASS_WEAPON_STAT",
    "CONSUMPTION_STAT", "SIZE_STAT", "SENSORS_STAT",
}
SLOTS = [b for b in range(128, 255) if b not in (0x91, 0xC3, 0xA0, 0xAD)]
#控制符、按键图标、型号前缀和缩进沿用原来的 ASCII 字节
SPLIT = re.compile(r"(\{[^}]+\}|@[0-9]*|\s+|^L-01 |^06 |^- |-|!)")
TAGS = re.compile(rb"\{[^{}]*\}|<[^<>]*>|%[-+\d.]*[A-Za-z]|@\d*")


def load_key_set():
    #读取船坞键名清单；文件缺失时返回 None
    if not KEYS_FILE.exists():
        return None
    with open(KEYS_FILE, encoding='utf-8') as f:
        return set(json.load(f))


def font_path(fontName, px):
    #思源黑体权重映射：大标题用 Heavy，粗体键名或小字号用 Bold，其余 Regular
    if fontName == 'dinpro_30_black':
        return HERE / 'fonts/sourceHansHeavy.ttf'
    if 'black' in fontName or 'bold' in fontName or px <= 14:
        return HERE / 'fonts/sourceHansBold.ttf'
    return HERE / 'fonts/sourceHansRegular.ttf'


def load_words(lines, keys):
    #从对话源（chinese_e.txt 的行）收集船坞键的中文值
    words = {}
    for line in lines:
        head, sep, value = line.partition('\t')
        if sep and head.startswith('#') and head[1:] in keys:
            words[head[1:]] = value
    missing = keys - set(words)
    if missing:
        sys.exit(f'错误：chinese_e.txt 缺少船坞文本键 {sorted(missing)}')
    if words.get('MDL_JAMMER_01_DESC') != words.get('MDL_JAMMER_01_01_DESC'):
        sys.exit('错误：干扰站的两个说明键（MDL_JAMMER_01_DESC / MDL_JAMMER_01_01_DESC）应使用相同译文')
    return words


def codebooks(words):
    #共用词优先分配相同码位；其余码位按实际使用字体分给说明和界面
    common, descriptions, labels = {}, {}, {}
    for key, value in words.items():
        if not value.strip() or any(ord(c) < 32 or ord(c) == 127 for c in value):
            sys.exit(f'错误：{key} 为空或含非法控制字符')
        if key.endswith('_DESC'):
            group = descriptions
        elif key in UI_STATS or key.endswith('_CLASS') or key.startswith(('ITEM_', 'EDITOR_', 'TRADE_')):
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
        sys.exit(f'错误：船坞词组需 {needed} 个码位，只有 {len(SLOTS)} 个，请精简或复用词组')
    same = dict(zip(shared, SLOTS))
    return same | dict(zip(card_only, reversed(free))), same | dict(zip(ui_only, free))


def encode(value, book):
    return b''.join(part.encode('ascii') if part.isascii() else bytes([book[part]])
                    for part in SPLIT.split(value))


def encode_line(key, value, cards, ui):
    #船坞键行 → 词组码位字节（含说明行 @ 换行校验）
    data = encode(value, cards if key.endswith('_DESC') else ui)
    tags = TAGS.findall(data)
    if key.endswith('_DESC') and tags not in ([], [b'@']):
        sys.exit(f'错误：{key} 部件说明最多允许插入一个 @ 换行')
    return data


def render_cell(text, px, fontPath, lineHeight, shadow):
    #渲染一个词组字形 cell：自动裁边、按行高垂直居中、放不下则逐级缩小字号
    for size in range(px, MIN_SIZE - 1, -1):
        font = ImageFont.truetype(fontPath, size)
        probeW = max(640, 20 + (size + 3) * len(text))
        probeH = max(90, size * 2 + 12)
        probe = Image.new('RGBA', (probeW, probeH), (0, 0, 0, 0))
        d = ImageDraw.Draw(probe)
        d.fontmode = 'L'
        d.text((4, 4), text, font=font, fill=(255, 255, 255, 255))
        alpha = probe.getchannel('A').point(lambda a: 255 if a > 4 else 0)
        box = alpha.getbbox()
        if box is None:
            sys.exit(f"错误：词组 '{text}' 未绘制出可见内容")
        if box[2] == probeW or box[3] == probeH:
            sys.exit(f"错误：词组 '{text}' 超出绘制区域，请缩短译文")
        inkW, inkH = box[2] - box[0], box[3] - box[1]
        spare = lineHeight - inkH - (1 if shadow else 0)
        if spare < 0:
            continue                    #放不下，缩小字号重试
        pad = spare // 2
        cell = Image.new('RGBA', (inkW + 2, lineHeight), (0, 0, 0, 0))
        glyph = probe.crop(box)
        if shadow:
            sh = Image.new('RGBA', glyph.size, (0, 0, 0, 0))
            sh.putalpha(glyph.getchannel('A').point(lambda a: a * 3 // 4))
            cell.paste(sh, (2, pad + 1), sh)
        cell.paste(glyph, (1, pad), glyph)
        return cell
    sys.exit(f"错误：词组 '{text}' 超出行高 {lineHeight}px，请缩短译文")


def build_fonts(gameRoot, words, cards, ui, buildRoot):
    #读取游戏原生位图字体并生成船坞补丁：新 Fnt2 图集、补 .fnt 度量、搬移 res
    resText = {i: (gameRoot / f'Media/Tex/Fnt{i}.res').read_text('ascii') for i in (1, 2)}
    fnt1 = Image.open(gameRoot / 'Media/Tex/Fnt1.png').convert('RGBA')
    fnt2 = Image.open(gameRoot / 'Media/Tex/Fnt2.png').convert('RGBA')
    if fnt2.width > PAGE or fnt2.height > PAGE:
        sys.exit('错误：原 Fnt2.png 超过图集尺寸')
    atlas = Image.new('RGBA', (PAGE, PAGE), (0, 0, 0, 0))
    atlas.paste(fnt2, (0, 0))

    metrics = {}      #font -> {code: 'x,y,w,h,0,0'}
    boxes = {}        #font -> (left, top, width, height)
    left, top, bottom = 4, START_Y, START_Y
    for font, px in FONTS.items():
        raw = (gameRoot / f'Media/Fnt/{font}.fnt').read_bytes()
        m = re.search(rb'Char="A",\d+,\d+,\d+,(\d+)', raw)
        if not m:
            sys.exit(f'错误：{font}.fnt 中找不到 Char="A" 行高，游戏字体版本可能不符')
        lineHeight = int(m.group(1))
        found = None
        for i in (1, 2):
            r = re.search(rf'Animation {font}\s*\{{[^}}]*rect = ([\d,]+)', resText[i])
            if r:
                found = (i, tuple(int(v) for v in r.group(1).split(',')))
                break
        if not found:
            sys.exit(f'错误：字体 {font} 未在 Fnt1/Fnt2.res 中注册')
        page, (rx, ry, rw, rh) = found
        if rw > VANILLA_MAX_RECT or rh > VANILLA_MAX_RECT:
            sys.exit(f'错误：{font} 在游戏中的字形区域为 {rw}x{rh}，超出原版尺寸（不超过 {VANILLA_MAX_RECT}）——'
                     '该副本已应用过船坞字体补丁，在其上重建会把旧词组当作原始字形拷贝，损坏 ASCII 文字。\n'
                     '请改用未应用船坞汉化的游戏副本（重装游戏或用 Steam 校验文件可恢复原版字体）。')
        source = fnt1 if page == 1 else fnt2
        book = cards if font in CARD_FONTS else ui
        if font == 'dinpro_30_black':   #只有新舰级标题使用大字
            book = {p: c for p, c in ui.items()
                    if p in SPLIT.split(words['EDITOR_SAVE_DESIGN']) and not p.isascii()}
        width = max(TILE_W, rw)
        if 4 + width >= PAGE:
            sys.exit(f'错误：{font} 条带超过图集宽度')
        if left + width >= PAGE:
            left = 4
            top = bottom + TILE_GAP
        atlas.paste(source.crop((rx, ry, rx + rw, ry + rh)), (left, top))
        fontPath = font_path(font, px)
        shadow = 'shadow' in font
        x, y = 2, rh + 4
        met = {}
        used = set()
        for token, code in book.items():
            if code in used:
                sys.exit(f'错误：{font} 码位 {code:02X} 重复')
            used.add(code)
            cell = render_cell(token, px, fontPath, lineHeight, shadow)
            if 2 + cell.width + CELL_GAP >= width:
                sys.exit(f'错误：{font} 词组超过条带宽度：{token}')
            if x + cell.width + CELL_GAP >= width:
                x = 2
                y += lineHeight + CELL_GAP
            if top + y + lineHeight + CELL_GAP >= PAGE:
                sys.exit(f'错误：{font} 条带超出图集高度')
            atlas.paste(cell, (left + x, top + y))
            met[f'{code:02X}'] = f'{x},{y},{cell.width},{cell.height},0,0'
            x += cell.width + CELL_GAP
        if font in CARD_FONTS:
            wide = [t for t, c in book.items() if int(met[f'{c:02X}'].split(',')[2]) > MAX_CELL]
            if wide:
                sys.exit(f'错误：{font} 词组过宽，请缩短译文 {wide}')
        boxes[font] = (left, top, width, y + lineHeight + CELL_GAP)
        bottom = max(bottom, top + boxes[font][3])
        metrics[font] = met
        left += width + TILE_GAP
    print(f'船坞图集高度占用：{bottom}/{PAGE}')

    #补 .fnt：仅替换分配码位的 Char 行（ASCII 与其他行原样保留）
    (buildRoot / 'Media/Fnt').mkdir(parents=True, exist_ok=True)
    for font in FONTS:
        raw = (gameRoot / f'Media/Fnt/{font}.fnt').read_bytes()
        met = metrics[font]

        def patch_line(m, met=met):
            code = m.group(1).decode('ascii')
            if code in met:
                return b'Char=' + m.group(1) + b',' + met[code].encode('ascii')
            return m.group(0)

        data = re.sub(rb'Char=([0-9A-F]{2}),[^\r\n]+', patch_line, raw)
        for code, metric in met.items():
            if f'Char={code},{metric}'.encode('ascii') not in data:
                sys.exit(f'错误：{font} 缺少码位 {code}')
        (buildRoot / f'Media/Fnt/{font}.fnt').write_bytes(data)

    #纹理和对应 Animation 必须在同一份 .res 中：改 rect 并把 Fnt2 块搬入 Fnt2.res
    def replaceBlock(m):
        name = m.group(1)
        if name not in boxes:
            return m.group(0)
        bx, by, bw, bh = boxes[name]
        block = re.sub(r'texture = Fnt[12]', 'texture = Fnt2', m.group(0))
        block = re.sub(r'rect = [\d, ]+', f'rect = {bx},{by},{bw},{bh}', block)
        return re.sub(r'hotspot = [\d, ]+', f'hotspot = {bw // 2},{bh // 2}', block)

    for i in (1, 2):
        resText[i] = re.sub(r'Animation (\w+)\s*\{[^}]*\}', replaceBlock, resText[i])
    for block in re.findall(r'Animation \w+\s*\{[^}]*texture = Fnt2[^}]*\}', resText[1]):
        resText[1] = resText[1].replace(block, '')
        resText[2] += '\n' + block + '\n'
    (buildRoot / 'Media/Tex').mkdir(parents=True, exist_ok=True)
    for i in (1, 2):
        (buildRoot / f'Media/Tex/Fnt{i}.res').write_bytes(resText[i].replace('\n', '\r\n').encode('ascii'))
    atlas.save(buildRoot / 'Media/Tex/Fnt2.png')
