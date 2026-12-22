'''
HF Chinese Localization
2026.12.22

Credits:
Huge thanks to stopnoanime for decrypting the dialog file of Highfleet , localization would never be possible without your work.
感谢 Homobanana,Iansniper,Commie-Spy,Rogo921,BI-XY,Xchiliarch,Eistin-Yite,OpaqueArc,KagaJiankui,Suesun-1132,xlmzg,LeberechtSchorner 参与汉化工作。
感谢所有参与提交汉化问题的群友。

'''
version = "2.5.0"

import re
import sys
import os
from math import ceil, sqrt
from json import load
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib.ttFont import TTFont
from rectpack import newPacker
import argparse
import shipyard

HERE = Path(__file__).resolve().parent   #脚本所在目录（所有相对路径基于它，任意工作目录均可运行）
default_font = 'SH20_SAND'               #确定默认字体
tex_name = 'Static11'                    #主图集名称（首个贴图槽位）
atlas_size = 4096                        #图集边长（游戏原生贴图尺寸）
overflow_prefix = 'HFCN'                 #溢出图集命名前缀：HFCN2、HFCN3……
font_file = HERE / 'fonts/fonts.json'    #字体参数
translation_file = HERE / 'chinese_e.txt'        #汉化文件（完整对话源）
telegram_file = HERE / 'files' / 'localized_telegram.txt'  #拼音电报差量（#RADIO_* 行；e 变体保留英文原文，p 变体替换为此文件内容）
bonus_base = HERE / 'files' / 'Midground2.res'      #延长瞄准线 res 基座（src/files，sign_arrow* 块位置由本管线重写）
pic_file = HERE / 'pics/pics.json'       #额外贴图参数
build_dir = HERE / 'build'               #产物输出目录（游戏目录结构镜像）


def checkChar(ch, fontT):
    found = False
    table = fontT['cmap'].tables[0].ttFont.getBestCmap()
    if ord(ch) in table:
        found = True
    return found


def makeDefaultFont(fontsConfig, fontSize):
    return [ImageFont.truetype(HERE / 'fonts' / f"{fontsConfig[default_font]['font']}.ttf", fontSize),
            fontsConfig[default_font]]


def shiftPositions(positions, dx, dy):
    return [(x + dx, y + dy) for x, y in positions]


#按位置表绘制字符（positions 与 res 中的 rect 一一对应，为唯一事实源）
def drawchar(draw, text, positions, color, font, defaultFont, fontT, cellSize, bleeding, opts):
    rectX, rectY = cellSize
    canNotDraw = ''
    for char, (x, y) in zip(text, positions):
        tempy = y - ceil(bleeding / (1000 // rectY))
        if checkChar(char, fontT):
            draw.text((x, tempy), char, font=font, fill=color)
        else:
            canNotDraw += ' ' + char
            if opts['debug']:
                draw.text((x, tempy), '■', font=font, fill="#ff0000")
            elif opts['fallback'] or opts['forceFallback']:
                temppy = tempy - ceil((defaultFont[1].get("bleeding") - bleeding) / (1000 // rectY))
                fill = "#ff0000" if opts['fallback'] else color
                draw.text((x, temppy), char, font=defaultFont[0], fill=fill)
    return canNotDraw


#检测字体获取对应信息绘制
def fontRenderer(fontsConfig, fontName, text, draw, positions, opts):
    config = fontsConfig[fontName]
    color = config["color"]
    font_path = HERE / 'fonts' / f"{config['font']}.ttf"
    bleeding = config["bleeding"]
    cellSize = (config["rectX"], config["rectY"])
    fontSize = config["fontSize"]
    fontT = TTFont(font_path)
    FX = config.get("postFX")               #[type,color,width(stroke)/dis(shadow)]
    if FX is not None:
        if FX[0] == 'stroke':               #描边
            w = FX[2]
            font = ImageFont.truetype(font_path, fontSize - w - 2)
            defaultFont = makeDefaultFont(fontsConfig, fontSize - w - 2)
            drawchar(draw, text, shiftPositions(positions, 0, 2 * w), FX[1], font, defaultFont, fontT, cellSize, bleeding, opts)
            drawchar(draw, text, shiftPositions(positions, 2 * w, 2 * w), FX[1], font, defaultFont, fontT, cellSize, bleeding, opts)
            drawchar(draw, text, shiftPositions(positions, w, w), FX[1], font, defaultFont, fontT, cellSize, bleeding, opts)
            drawchar(draw, text, shiftPositions(positions, w, 3 * w), FX[1], font, defaultFont, fontT, cellSize, bleeding, opts)
            return drawchar(draw, text, shiftPositions(positions, w, 2 * w), color, font, defaultFont, fontT, cellSize, bleeding, opts)
        if FX[0] == 'shadow':               #投影
            w = FX[2]
            font = ImageFont.truetype(font_path, fontSize - w // 2)
            defaultFont = makeDefaultFont(fontsConfig, fontSize - w // 2)
            drawchar(draw, text, shiftPositions(positions, w // 2 - w / 2, w / 4 + w / 2), FX[1], font, defaultFont, fontT, cellSize, bleeding, opts)
            return drawchar(draw, text, shiftPositions(positions, w // 2, w / 4), color, font, defaultFont, fontT, cellSize, bleeding, opts)
        if FX[0] == 'pixel':                #像素字体加粗
            dx, dy = ceil(fontSize / 10), ceil(fontSize / 20)
            font = ImageFont.truetype(font_path, fontSize + 1)
            defaultFont = makeDefaultFont(fontsConfig, fontSize + 1)
            drawchar(draw, text, shiftPositions(positions, dx - 1, dy - 1), color, font, defaultFont, fontT, cellSize, bleeding, opts)
            font = ImageFont.truetype(font_path, fontSize)
            defaultFont = makeDefaultFont(fontsConfig, fontSize)
            return drawchar(draw, text, shiftPositions(positions, dx, dy), color, font, defaultFont, fontT, cellSize, bleeding, opts)
    font = ImageFont.truetype(font_path, fontSize)
    defaultFont = makeDefaultFont(fontsConfig, fontSize)
    return drawchar(draw, text, positions, color, font, defaultFont, fontT, cellSize, bleeding, opts)


def replaceWithRes(text):
    res = ''
    pattern = r'\$(.*?)\*(.*?)\*'
    toReplace = re.match(pattern, text.group(0))
    font = toReplace.group(1)
    for char in toReplace.group(2):
        if (ord(char) > 3000 or ord(char) == 183):
            res += "{"
            res += f"animation={font}_{ord(char)}"
            res += "}"
        else:
            res += char
    return res


def replaceWithDefault(text):
    res = ''
    for char in text.group(0):
        if (ord(char) > 3000 or ord(char) == 183):
            res += "{"
            res += f"animation={default_font}_{ord(char)}"
            res += "}"
        else:
            res += char
    return res


#装箱规划：按实际字数为每个字体块/额外贴图自动分配图集内位置，装不下时自动拆分到下一张图集
def planLayout(fontChars, fontsConfig, picsConfig):
    items = []       #(w, h, rid)
    describe = {}    #rid -> 人可读描述（报错用）
    blockCols = {}   #fontName -> 块列数
    for fontName, chars in fontChars.items():
        cfg = fontsConfig[fontName]
        n = len(chars)
        if n == 0:
            print(f"提示：字体 {fontName} 无需绘制的字符，已跳过")
            continue
        cols = int(cfg.get('cols') or ceil(sqrt(n)))    #近似方形；可在 fonts.json 中用 cols 手动固定行宽
        cols = max(1, min(cols, atlas_size // cfg['rectX']))
        rows = ceil(n / cols)
        w, h = cols * cfg['rectX'], rows * cfg['rectY']
        items.append((w, h, fontName))
        blockCols[fontName] = cols
        describe[fontName] = f"字体块 {fontName} {w}x{h}（{n} 字 × {cfg['rectX']}x{cfg['rectY']} 格，{cols} 列 {rows} 行）"
    for picName, cfg in picsConfig.items():
        items.append((cfg['rectX'], cfg['rectY'], picName))
        describe[picName] = f"贴图 {picName} {cfg['rectX']}x{cfg['rectY']}"

    layout = {}      #rid -> {'tex': 图集名, 'x':.., 'y':..(, 'cols':.. 仅字体)}
    usedTex = []     #按启用顺序记录图集名
    remaining = list(items)
    slotIndex = 0
    while remaining:
        tex = tex_name if slotIndex == 0 else f"{overflow_prefix}{slotIndex + 1}"
        packer = newPacker(rotation=False)              #禁用旋转，保证字形/贴图方向不变
        packer.add_bin(atlas_size, atlas_size)
        for w, h, rid in remaining:
            packer.add_rect(w, h, rid=rid)
        packer.pack()
        placedRids = set()
        for bin_ in packer:
            for r in bin_:
                placedRids.add(r.rid)
                entry = {'tex': tex, 'x': int(r.x), 'y': int(r.y)}
                if r.rid in blockCols:
                    entry['cols'] = blockCols[r.rid]
                layout[r.rid] = entry
        if not placedRids:
            #空白图集都放不下 → 单个块超出图集尺寸
            detail = '\n'.join('  ' + describe[rid] for _, _, rid in remaining)
            sys.exit(f"错误：以下内容即使放入空白的 {atlas_size}x{atlas_size} 图集也无法放置：\n{detail}\n"
                     f"请精简字符集或增大 fonts.json 中对应字体的 cols。")
        usedTex.append(tex)
        remaining = [it for it in remaining if it[2] not in placedRids]
        if remaining:
            nextTex = f"{overflow_prefix}{slotIndex + 2}"
            print(f"⚠️ 警告：图集 {tex} 已无法容纳全部内容（字库溢出），剩余 {len(remaining)} 个块将写入 {nextTex}！"
                  f"发布安装包时必须一并包含所有生成的 png/res 文件。")
        slotIndex += 1
    return layout, usedTex


def main():
    os.makedirs(build_dir, exist_ok=True)

    parser = argparse.ArgumentParser(description=f'highfleet汉化项目 版本{version}')
    group1 = parser.add_mutually_exclusive_group()
    group1.add_argument('-d', '--debug', action="store_true", default=False, help="开启此参数后，\
                        贴图中中将以红色方块标识(若字体可绘制该方块)无法绘制的字符，供检查及补绘")
    group1.add_argument('-f', '--fallback', action="store_true", default=False, help="开启此参数后，\
                        贴图中将以红色默认字体(若字体可绘制该字符)绘制无法绘制的字符，供检查及补绘 ")
    group1.add_argument('-ff', '--forceFallback', action="store_true", default=False, help="开启此参数后，\
                        贴图中将以默认字体及目标颜色(若字体可绘制该字符)绘制无法绘制的字符 ⚠️该选项Fallback\
                        的字体可能并不会匹配于原网格上，请尽量手动绘制")
    parser.add_argument('--game-root', dest='game_root', type=str, default=None,
                        help='游戏根目录（启用船坞与舰船部件汉化；只读取其 Media/Fnt 与 Fnt1/Fnt2 字体文件，'
                             '必须指向未应用船坞汉化的副本）')
    parser.add_argument('--no-dock', dest='no_dock', action='store_true', default=False,
                        help='禁用船坞与舰船部件汉化')
    args = parser.parse_args()
    opts = {'debug': args.debug, 'fallback': args.fallback, 'forceFallback': args.forceFallback}

    f = open(translation_file, encoding='utf-8')
    rawText = f.read()          #打开文本
    f.close()

    f = open(telegram_file, encoding='utf-8')
    telegramMap = {}
    for line in f.read().split('\n'):
        head, sep, _value = line.partition('\t')
        if sep and head.startswith('#'):
            telegramMap[head[1:]] = line
    f.close()
    if not telegramMap:
        sys.exit(f'错误：{telegram_file.name} 中没有可用的电报行（#RADIO_*），无法生成拼音电报变体')

    f = open(font_file, 'r')
    fontsConfig = load(f)       #读取字体参数
    f.close()

    f = open(pic_file, 'r')
    picsConfig = load(f)        #读取额外贴图参数
    f.close()
    rawLines = rawText.split('\n')
    #拼音电报变体：仅 RADIO 行替换为 localized_telegram 内容，其余行与 e 变体完全一致
    pLines = []
    for line in rawLines:
        head, sep, _value = line.partition('\t')
        key = head[1:] if sep and head.startswith('#') else None
        repl = telegramMap.get(key) if key else None
        if repl is not None:
            line = repl.rstrip('\r') + ('\r' if line.endswith('\r') else '')
        pLines.append(line)

    #船坞汉化开关与数据（逻辑在 shipyard.py）
    dockEnabled = False
    dockWords = cards = ui = None
    gameRoot = None
    if args.no_dock:
        print('提示：已按 --no-dock 禁用船坞与舰船部件汉化')
    elif args.game_root is None:
        print('提示：未提供 --game-root，跳过船坞字体生成；船坞文本行将回退为 {animation} 贴图编码')
    else:
        dockKeys = shipyard.load_key_set()
        if dockKeys is None:
            sys.exit('错误：启用船坞汉化需要 dock_keys.json 键名清单')
        dockWords = shipyard.load_words(rawLines, dockKeys)
        cards, ui = shipyard.codebooks(dockWords)
        gameRoot = Path(args.game_root)
        if not (gameRoot / 'Media/Fnt').is_dir():
            sys.exit(f'错误：{gameRoot} 下找不到 Media/Fnt，请确认 --game-root 指向游戏根目录')
        dockEnabled = True
        print(f'船坞汉化已启用：{len(dockWords)} 个文本键、{len(shipyard.FONTS)} 套字体\n')

    #1.收集各字体使用的字符（船坞键行走词组字形，不进入贴图字库）
    fontChars = {}
    for fontName in fontsConfig:
        if fontName != default_font:
            pattern = rf'(?<=\${fontName}\*)(.*?)(?=\*)'    #提取 $指定字体*字符* 中字符
            texts = re.findall(pattern, rawText, re.S)
        else:
            texts = []
            for line in rawLines:
                head, sep, _value = line.partition('\t')
                if dockEnabled and sep and head.startswith('#') and head[1:] in dockWords:
                    continue
                texts.append(line)
        chars = []
        for text in texts:
            for char in text:
                if (ord(char) > 3000 or ord(char) == 183) and (char not in chars):
                    chars.append(char)                      #检测·及汉字区域字符
        fontChars[fontName] = sorted(chars)
    print('获取字符信息完成\n')

    #2.装箱规划所有字形块与额外贴图的位置
    layout, usedTex = planLayout(fontChars, fontsConfig, picsConfig)
    print('图集布局规划完成\n')

    #3.绘制字库图
    images = {tex: Image.new("RGBA", (atlas_size, atlas_size), color=(255, 0, 0, 0)) for tex in usedTex}    #RGBA
    draws = {tex: ImageDraw.Draw(images[tex]) for tex in usedTex}
    for tex in usedTex:
        draws[tex].fontmode = 'L'   #抗锯齿

    for fontName in fontsConfig:
        chars = fontChars.get(fontName, [])
        if not chars:
            continue
        L = layout[fontName]
        cfg = fontsConfig[fontName]
        positions = [(L['x'] + (i % L['cols']) * cfg['rectX'],
                      L['y'] + (i // L['cols']) * cfg['rectY']) for i in range(len(chars))]
        canNotDraw = fontRenderer(fontsConfig, fontName, chars, draws[L['tex']], positions, opts)
        if canNotDraw != '':
            print(f"{fontName} \' {canNotDraw} \'绘制失败")
    #绘制字体

    (build_dir / 'Media/Tex').mkdir(parents=True, exist_ok=True)
    for pic in picsConfig:
        L = layout[pic]
        images[L['tex']].paste(Image.open(HERE / 'pics' / f'{pic}.png'), (L['x'], L['y']))
    #绘制图片

    for tex in usedTex:
        images[tex].save(build_dir / 'Media/Tex' / f'{tex}.png')
    print('生成字库图完成\n')

    #4.生成字库对应res
    res = ''
    for tex in usedTex:
        res += (f'Texture {tex}\n'
                '{\n'
                f'filename = Media/Tex/{tex}.png\n'
                'resgroup = 0\n'
                '}\n')
    for pic in picsConfig:
        L = layout[pic]
        cfg = picsConfig[pic]
        res += (f"\nAnimation {pic}\n"
                "{"
                f"\n texture = {L['tex']}\n"
                f" rect = {L['x']},{L['y']},{cfg['rectX']},{cfg['rectY']}\n"
                f" hotspot = {cfg['centerX']},{cfg['centerY']}\n"
                f" zorder = 0.000000\n"
                f" resgroup = 0\n"
                f" frame = 1\n"
                "}\n")
    for fontName in fontsConfig:
        chars = fontChars.get(fontName, [])
        if not chars:
            continue
        L = layout[fontName]
        cfg = fontsConfig[fontName]
        for i, char in enumerate(chars):
            cx = L['x'] + (i % L['cols']) * cfg['rectX']
            cy = L['y'] + (i // L['cols']) * cfg['rectY']
            res += (f"\nAnimation {fontName}_{ord(char)}\n"
                    "{"
                    f"\n texture = {L['tex']}\n"
                    f" rect = {cx},{cy},{cfg['rectX']},{cfg['rectY']}\n"
                    f" hotspot = {cfg['rectX'] // 2},{cfg['rectY'] // 2}\n"
                    f" zorder = 0.000000\n"
                    f" resgroup = 0\n"
                    f" frame = 1\n"
                    "}\n")
    #生成 字体res 并合并

    f = open(build_dir / 'Media/Tex' / f'{tex_name}.res', 'w', encoding='utf-8')
    f.write(res)
    f.close()
    print('生成字库res完成')

    #4.5.生成延长瞄准线res（以 src/files/Midground2.res 为基座，
    #    sign_arrow* 各块的 rect/hotspot/frame 按本次装箱结果重写，其余内容逐行保留）
    if not bonus_base.exists():
        sys.exit(f'错误：找不到瞄准线res基座 {bonus_base}')
    bonusPics = {name: cfg for name, cfg in picsConfig.items() if name.startswith('sign_arrow')}
    bonusLines = bonus_base.read_text(encoding='utf-8').split('\n')
    curAnim = None
    bonusOut = []
    for line in bonusLines:
        m = re.match(r'\s*Animation\s+(\S+)\s*$', line)
        if m:
            curAnim = m.group(1)
        elif curAnim in bonusPics:
            cfg = bonusPics[curAnim]
            L = layout[curAnim]
            if re.match(r'\s*texture\s*=', line):
                line = f" texture = {L['tex']}"
            elif re.match(r'\s*rect\s*=', line):
                line = f" rect = {L['x']},{L['y']},{cfg['rectX']},{cfg['rectY']}"
            elif re.match(r'\s*hotspot\s*=', line):
                line = f" hotspot = {cfg['centerX']},{cfg['centerY']}"
            elif re.match(r'\s*frames?s?\s*=', line):
                line = ' frame = 1'
        elif re.match(r'\s*framess\s*=', line):
            line = ' frame = 1'     #修正基座中的 framess 拼写错误
        bonusOut.append(line)
    (build_dir / 'Bonus Track').mkdir(parents=True, exist_ok=True)
    (build_dir / 'Bonus Track' / 'Midground2.res').write_text('\n'.join(bonusOut), encoding='utf-8')
    rects = '；'.join(f"{n}→{layout[n]['tex']}({layout[n]['x']},{layout[n]['y']})" for n in bonusPics)
    print(f'生成瞄准线res完成（{len(bonusPics)} 块位置对齐：{rects}）')

    #5.生成编码后文本（逐行：船坞键行 → 词组码位字节；其余行 → {animation} 贴图编码）
    def encode_dialog(lines):
        encLines = []
        for line in lines:
            head, sep, _value = line.partition('\t')
            key = head[1:] if sep and head.startswith('#') else None
            if dockEnabled and key in dockWords:
                data = shipyard.encode_line(key, dockWords[key], cards, ui)
                encLines.append(head.encode('ascii') + sep.encode('ascii') + data)
            else:
                text = line
                for fontName in fontsConfig:
                    if fontName == default_font:
                        continue
                    text = re.sub(rf'(\${fontName}\*.*?\*)', replaceWithRes, text)
                text = re.sub(r'[\u00b7\u0bb9-\U0010ffff]', replaceWithDefault, text)
                #将剩余未标记汉字以default_font替换
                encLines.append(text.encode('utf-8'))
        return b'\n'.join(encLines)

    #6.生成enc文件（同时输出不汉化电报 english_e 与拼音电报 english_p 两个变体）
    def write_enc(payload, name):
        b = 2531011
        out = bytearray()
        for item in payload:
            if item == 13:   #ignore '\r'
                continue
            a = ((b ^ (b >> 15) ^ item) & 0xff)     #加密源代码来自https://github.com/stopnoanime/highfleet-dialog
            out.append(a)
            b += 214013
        with open(build_dir / 'Data/Dialogs' / name, 'wb') as f:
            f.write(out)

    (build_dir / 'Data/Dialogs').mkdir(parents=True, exist_ok=True)
    write_enc(encode_dialog(rawLines), 'english_e.seria_enc')
    write_enc(encode_dialog(pLines), 'english_p.seria_enc')
    print('生成enc完成（english_e + english_p 双变体）')

    #7.生成船坞字体补丁（需要 --game-root）
    if dockEnabled:
        shipyard.build_fonts(gameRoot, dockWords, cards, ui, build_dir)
        print('生成船坞字体完成')

    #8.清理过期产物并输出文件清单
    expected = {f'Media/Tex/{tex}.png' for tex in usedTex}
    expected |= {f'Media/Tex/{tex_name}.res',
                 'Data/Dialogs/english_e.seria_enc', 'Data/Dialogs/english_p.seria_enc',
                 'Bonus Track/Midground2.res'}
    if dockEnabled:
        expected |= {f'Media/Fnt/{font}.fnt' for font in shipyard.FONTS}
        expected |= {'Media/Tex/Fnt1.res', 'Media/Tex/Fnt2.res', 'Media/Tex/Fnt2.png'}
    for root, _dirs, files in os.walk(build_dir):
        for name in files:
            rel = os.path.relpath(os.path.join(root, name), build_dir).replace('\\', '/')
            if rel in expected:
                continue
            if rel.startswith(('Media/', 'Data/')) \
                    or re.match(r'^(Static|HFCN).*\.(png|res)$', name) \
                    or name == 'english.seria_enc':
                os.remove(os.path.join(root, name))
    print('本次生成文件：' + ', '.join(sorted(expected)))


if __name__ == '__main__':
    main()
