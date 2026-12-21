'''
HF Chinese Localization
2023.11.20

Credits:
Huge thanks to stopnoanime for decrypting the dialog file of Highfleet , localization would never be possible without your work.
感谢 Homobanana,Iansniper,Commie-Spy,Rogo921,BI-XY,Xchiliarch,Eistin-Yite,OpaqueArc,KagaJiankui,Suesun-1132,xlmzg,LeberechtSchorner 参与汉化工作。
感谢所有参与提交汉化问题的群友。

'''
version = "2.3.0"

import re
import sys
import os
from math import ceil, sqrt
from json import load
from PIL import Image, ImageDraw, ImageFont
from fontTools.ttLib.ttFont import TTFont
from rectpack import newPacker
import argparse

default_font = 'SH20_SAND'               #确定默认字体
tex_name = 'Static11'                    #主图集名称（首个贴图槽位）
atlas_size = 4096                        #图集边长（游戏原生贴图尺寸）
overflow_prefix = 'HFCN'                 #溢出图集命名前缀：HFCN2、HFCN3……
font_file = './fonts/fonts.json'         #字体参数
translation_file = 'chinese_e.txt'       #汉化文件
pic_file = "./pics/pics.json"            #额外贴图参数


#检测字符是否包含于字体中
def checkChar(ch, fontT):
    found = False
    table = fontT['cmap'].tables[0].ttFont.getBestCmap()
    if ord(ch) in table:
        found = True
    return found


def makeDefaultFont(fontsConfig, fontSize):
    return [ImageFont.truetype(f"./fonts/{fontsConfig[default_font]['font']}.ttf", fontSize),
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
    font_path = f"./fonts/{config['font']}.ttf"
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
    os.makedirs('.\\build', exist_ok=True)

    parser = argparse.ArgumentParser(description=f'highfleet汉化项目 版本{version}')
    group1 = parser.add_mutually_exclusive_group()
    group1.add_argument('-d', '--debug', action="store_true", default=False, help="开启此参数后，\
                        贴图中中将以红色方块标识(若字体可绘制该方块)无法绘制的字符，供检查及补绘")
    group1.add_argument('-f', '--fallback', action="store_true", default=False, help="开启此参数后，\
                        贴图中将以红色默认字体(若字体可绘制该字符)绘制无法绘制的字符，供检查及补绘 ")
    group1.add_argument('-ff', '--forceFallback', action="store_true", default=False, help="开启此参数后，\
                        贴图中将以默认字体及目标颜色(若字体可绘制该字符)绘制无法绘制的字符 ⚠️该选项Fallback\
                        的字体可能并不会匹配于原网格上，请尽量手动绘制")
    args = parser.parse_args()
    opts = {'debug': args.debug, 'fallback': args.fallback, 'forceFallback': args.forceFallback}

    f = open(translation_file, encoding='utf-8')
    rawText = f.read()          #打开文本
    f.close()

    f = open(font_file, 'r')
    fontsConfig = load(f)       #读取字体参数
    f.close()

    f = open(pic_file, 'r')
    picsConfig = load(f)        #读取额外贴图参数
    f.close()

    #1.收集各字体使用的字符（default 字体收集全文，其余仅收集 $字体*..* 标记段）
    fontChars = {}
    for fontName in fontsConfig:
        if fontName != default_font:
            pattern = rf'(?<=\${fontName}\*)(.*?)(?=\*)'    #提取 $指定字体*字符* 中字符
            texts = re.findall(pattern, rawText, re.S)
        else:
            texts = rawText.splitlines()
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
            print(f"{fontName} \'{canNotDraw}\'绘制失败")
    #绘制字体

    for pic in picsConfig:
        L = layout[pic]
        images[L['tex']].paste(Image.open(f"./pics/{pic}.png"), (L['x'], L['y']))
    #绘制图片

    for tex in usedTex:
        images[tex].save(f"./build/{tex}.png")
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

    f = open(f'./build/{tex_name}.res', 'w', encoding='utf-8')
    f.write(res)
    f.close()
    print('生成字库res完成')

    #5.生成编码后文本
    splitText = rawText
    for fontName in fontsConfig:
        if fontName == default_font:
            continue
        pattern = rf'(\${fontName}\*.*?\*)'
        splitText = re.sub(pattern, replaceWithRes, splitText)
    #对标记字体的汉字替换为res注册信息

    defaultCharPattern = r'[\u00b7\u0bb9-\U0010ffff]'    # '·'(183) 及所有码位>3000的字符（汉字、全角标点等）
    splitText = re.sub(defaultCharPattern, replaceWithDefault, splitText)
    #将剩余未标记汉字以default_font替换

    #6.生成enc文件
    b = 2531011
    f = open('./build/english.seria_enc', 'wb')
    for item in splitText.encode("utf-8"):
        if item == 13:   #ignore '\r'
            continue
        a = ((b ^ (b >> 15) ^ item) & 0xff)     #生成english.seria_enc 源代码来自https://github.com/stopnoanime/highfleet-dialog
        f.write(a.to_bytes(1, byteorder='little', signed=False))
        b += 214013
    f.close()
    print('生成enc完成')

    #7.清理过期产物并输出文件清单
    expected = {f'{tex}.png' for tex in usedTex} | {f'{tex_name}.res'} | {'english.seria_enc'}
    for name in os.listdir('./build'):
        if re.match(r'^(Static|HFCN).*\.(png|res)$', name) and name not in expected:
            os.remove(os.path.join('./build', name))
    print('本次生成文件：' + ', '.join(sorted(expected)))


if __name__ == '__main__':
    main()
