// tools/make-fixture.mjs —— 生成模拟游戏目录（仅开发测试用，非安装器功能）
import { existsSync } from 'node:fs';
import { mkdir, readdir, writeFile } from 'node:fs/promises';
import { dirname, join, resolve as resolvePath } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';

/** 按文件名确定性生成哑内容（同名的两次生成字节一致） */
export function dummyContent(name, size = 1536) {
  const h = createHash('sha256').update(name).digest();
  const buf = Buffer.alloc(size);
  for (let i = 0; i < size; i++) buf[i] = h[i % h.length] ^ ((i * 31) & 0xff);
  return buf;
}

/**
 * 在 root 下写出假 HighFleet 目录。
 * 刻意不写 omitTex 中的原版文件（模拟"汉化包新增文件"路径）。
 */
export async function writeFakeGame(root, { omitTex = ['Static11.png', 'Static12.png'] } = {}) {
  const texNames = (await readdir(fileURLToPath(new URL('../files/Media/Tex/', import.meta.url)))).sort();
  // 原版游戏的船坞字体（16 个 .fnt 在 vanilla 中必然存在，安装时会全部获得备份）
  const fntDir = fileURLToPath(new URL('../files/Media/Fnt/', import.meta.url));
  const fntNames = existsSync(fntDir) ? (await readdir(fntDir)).sort() : [];
  const mk = async (rel, content) => {
    const f = join(root, rel);
    await mkdir(dirname(f), { recursive: true });
    await writeFile(f, content);
  };
  await mk('HighFleet.exe', dummyContent('HighFleet.exe'));
  await mk(join('Data', 'Dialogs', 'english.seria_enc'), dummyContent('english.seria_enc'));
  await mk(join('Data', 'Dialogs', 'russian.seria_enc'), dummyContent('russian.seria_enc'));
  await mk(join('Media', 'Tex', 'Midground2.res'), dummyContent('Midground2.res'));
  for (const name of fntNames) {
    await mk(join('Media', 'Fnt', name), dummyContent(name));
  }
  for (const name of texNames) {
    if (!omitTex.includes(name)) await mk(join('Media', 'Tex', name), dummyContent(name));
  }
  return { texNames, fntNames, omitTex: texNames.filter((n) => omitTex.includes(n)) };
}

const invoked = process.argv[1] ? pathToFileURL(resolvePath(process.argv[1])).href : '';
if (import.meta.url === invoked) {
  const root = fileURLToPath(new URL('../fixture/HighFleet/', import.meta.url));
  await mkdir(root, { recursive: true });
  const { texNames, fntNames, omitTex } = await writeFakeGame(root);
  console.log('fixture 已生成：' + root);
  console.log('模拟新增（未写原版）：' + omitTex.join(', '));
  console.log('原版 Tex 文件数：' + (texNames.length - omitTex.length));
  console.log('原版船坞字体数：' + fntNames.length);
}
