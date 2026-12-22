// scripts/assemble-assets.mjs —— 安装器素材合成（prep）
// 用法：node scripts/assemble-assets.mjs（build-exe.mjs 与 npm test 会自动调用，也可手动运行）
//
// ① 将 src/UI_textures（非本管线完成的 UI 汉化贴图，含 2 个 .psd 设计源，排除）幂等合入
//    src/build/Media/Tex/——分离分发模式的"拷贝到 src\build"；内嵌模式随后同一棵树打入 SEA assets。
// ② 由 src/build（游戏目录结构镜像，含管线生成的 Bonus Track/Midground2.res）重建 packer
//    files/ 暂存树：
//      files/Data/Dialogs/english_e.seria_enc + english_p.seria_enc   （双变体）
//      files/Media/Fnt/*.fnt                                          （船坞字体 16 个）
//      files/Media/Tex/*                                              （管线 5 个 + UI_tex 21 个）
//      files/Bonus Track/Midground2.res                               （延长瞄准线，rect 已对齐当前装箱）
// files/ 为生成暂存目录（.gitignore 忽略），每次运行整体重建。
import { copyFileSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const packerRoot = fileURLToPath(new URL('..', import.meta.url));
const srcRoot = join(packerRoot, '..');
const buildSrc = join(srcRoot, 'build');
const uiTexDir = join(srcRoot, 'UI_textures');
const filesDir = join(packerRoot, 'files');
const runMainHint = '请先运行汉化管线：uv run ./src/main.py --game-root <游戏根目录>';

// 0. 前置校验
const need = [
  join(buildSrc, 'Data', 'Dialogs', 'english_e.seria_enc'),
  join(buildSrc, 'Data', 'Dialogs', 'english_p.seria_enc'),
  join(buildSrc, 'Bonus Track', 'Midground2.res'),
];
for (const p of need) {
  if (!existsSync(p)) {
    console.error('错误：src/build 缺少产物 ' + p.slice(srcRoot.length + 1) + '。' + runMainHint);
    process.exit(1);
  }
}

// 1. UI_textures 幂等合入 build/Media/Tex（内容一致则跳过；排除 .psd 设计源）
let merged = 0;
let uiSkipped = 0;
if (existsSync(uiTexDir)) {
  const texDest = join(buildSrc, 'Media', 'Tex');
  mkdirSync(texDest, { recursive: true });
  for (const name of readdirSync(uiTexDir)) {
    if (name.toLowerCase().endsWith('.psd')) continue;
    const from = join(uiTexDir, name);
    if (!statSync(from).isFile()) continue;
    const to = join(texDest, name);
    if (existsSync(to) && readFileSync(to).equals(readFileSync(from))) { uiSkipped++; continue; }
    copyFileSync(from, to);
    merged++;
  }
} else {
  console.error('错误：找不到 src/UI_textures（外部 UI 汉化贴图目录）。');
  process.exit(1);
}

// 2. 重建 files/ 暂存树（整体镜像 build 产物 + Bonus Track）
rmSync(filesDir, { recursive: true, force: true });
mkdirSync(join(filesDir, 'Data', 'Dialogs'), { recursive: true });
for (const v of ['english_e.seria_enc', 'english_p.seria_enc']) {
  copyFileSync(join(buildSrc, 'Data', 'Dialogs', v), join(filesDir, 'Data', 'Dialogs', v));
}
mkdirSync(join(filesDir, 'Media', 'Tex'), { recursive: true });
const buildTex = readdirSync(join(buildSrc, 'Media', 'Tex'));
for (const name of buildTex) {
  copyFileSync(join(buildSrc, 'Media', 'Tex', name), join(filesDir, 'Media', 'Tex', name));
}
let fntCount = 0;
if (existsSync(join(buildSrc, 'Media', 'Fnt'))) {
  mkdirSync(join(filesDir, 'Media', 'Fnt'), { recursive: true });
  const fnts = readdirSync(join(buildSrc, 'Media', 'Fnt'));
  for (const name of fnts) {
    copyFileSync(join(buildSrc, 'Media', 'Fnt', name), join(filesDir, 'Media', 'Fnt', name));
  }
  fntCount = fnts.length;
} else {
  console.warn('警告：build 缺少 Media/Fnt（--no-dock 构建），本次素材不含船坞字体文件');
}
mkdirSync(join(filesDir, 'Bonus Track'), { recursive: true });
copyFileSync(join(buildSrc, 'Bonus Track', 'Midground2.res'), join(filesDir, 'Bonus Track', 'Midground2.res'));

// 3. 汇总
const texCount = readdirSync(join(filesDir, 'Media', 'Tex')).length;
console.log(`素材合成完成：UI_tex 合入 ${merged}（一致跳过 ${uiSkipped}）| Tex ${texCount} | Fnt ${fntCount} | 对话变体 2 | 瞄准线 1`);
