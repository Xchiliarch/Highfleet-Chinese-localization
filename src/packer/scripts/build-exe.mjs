// scripts/build-exe.mjs —— 构建单文件 exe（Node SEA，官方方案）
// 用法：
//   node scripts/build-exe.mjs          内嵌模式：素材打入 exe（dist/HighFleet汉化安装器.exe，单文件分发）
//   node scripts/build-exe.mjs --sep    分离模式：exe 不含素材，产物为 dist/sep/{exe + files/}（需整体分发）
//   npm run build:exe [-- --sep]
// 产物自包含 Node 运行时 + @clack/prompts；素材以 SEA assets 内嵌（运行时物化到临时目录）
// 或以 exe 旁 files/ 目录读取（sep 模式，运行时 assetPath 指向 exe 所在目录）。
// 注入使用 scripts/inject-sea.ps1（Win32 UpdateResource：.rsrc/RT_RCDATA/NODE_SEA_BLOB + fuse
// 后缀翻转 ":0"→":1"）——postject 的 Windows 资源写入路径对约 34MB blob 实测挂起，故自研等价实现。
// fuse 哨兵：Node ≥22.12 / 23+ 官方二进制使用 fce680ab2cc467b6e072b8b5df1996b2（旧 UUID 式已废弃）。
import { execFileSync } from 'node:child_process';
import { cpSync, existsSync, copyFileSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { readdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';

const sep = process.argv.includes('--sep');
const root = fileURLToPath(new URL('..', import.meta.url));
const buildDir = join(root, 'dist', 'build'); // 中间产物（app.cjs/blob/config/manifest）
const outDir = sep ? join(root, 'dist', 'sep') : join(root, 'dist'); // exe 输出目录；sep 模式 exe 与 files/ 同级
const exeName = 'HighFleet汉化安装器.exe';
const exe = join(outDir, exeName);
const blob = join(buildDir, 'sea-prep.blob');
const SENTINEL = 'NODE_SEA_FUSE_fce680ab2cc467b6e072b8b5df1996b2';

// 无 shell 直调（绕开 cmd.exe 的编码/引号问题；参数由 Node 负责转义）
const run = (cmd, args, opts = {}) => {
  console.log('> ' + [cmd, ...args].join(' '));
  execFileSync(cmd, args, { stdio: 'inherit', cwd: root, ...opts });
};

// 母版校验：本机构建机的 Node 运行时必须含未翻转的 fuse 标记（"<fuse>:0"）
if (readFileSync(process.execPath).indexOf(Buffer.from(SENTINEL + ':0')) < 0) {
  throw new Error(`当前 Node 运行时 ${process.execPath} 不含 SEA fuse 标记 ${SENTINEL}:0，无法作为注入母版`);
}

// 1. 清理输出目录（中间产物必清；输出目录仅清 exe 自身，避免误删另一模式的产物）
rmSync(buildDir, { recursive: true, force: true });
mkdirSync(buildDir, { recursive: true });
mkdirSync(outDir, { recursive: true });
if (existsSync(exe)) rmSync(exe);

// 1.5 素材合成：UI_textures 合入 src/build 并重建 files/ 暂存树（见 scripts/assemble-assets.mjs）
run(process.execPath, [join(root, 'scripts', 'assemble-assets.mjs')]);

// 2. esbuild 打包：sea-entry(CJS) + install.mjs(ESM) + @clack/prompts → 单 CJS
run(process.execPath, [
  join(root, 'node_modules', 'esbuild', 'bin', 'esbuild'),
  'scripts/sea-entry.cjs',
  '--bundle', '--platform=node', '--format=cjs',
  `--outfile=${join(buildDir, 'app.cjs')}`, '--log-level=warning',
]);

// 3. 生成素材清单与 assets 映射
//    内嵌模式：files/ 全部文件入 assets，manifest 记录 key 列表（运行时物化到临时目录）
//    分离模式：仅内嵌 manifest 标记 {"mode":"sep"}，运行时 assetPath 指向 exe 旁的 files/
async function walk(dir, prefix, keys) {
  for (const e of await readdir(dir, { withFileTypes: true })) {
    const p = join(dir, e.name);
    const key = prefix ? `${prefix}/${e.name}` : e.name;
    if (e.isDirectory()) await walk(p, key, keys);
    else keys.push({ key, path: p });
  }
}
const manifestPath = join(buildDir, 'assets-manifest.json');
let assets;
if (sep) {
  writeFileSync(manifestPath, JSON.stringify({ mode: 'sep' }, null, 2));
  assets = { 'assets-manifest.json': manifestPath };
} else {
  const assetEntries = [{ key: 'assets-manifest.json', path: manifestPath }];
  await walk(join(root, 'files'), 'files', assetEntries);
  writeFileSync(manifestPath, JSON.stringify({ mode: 'embedded', keys: assetEntries.slice(1).map((a) => a.key) }, null, 2));
  assets = Object.fromEntries(assetEntries.map((a) => [a.key, a.path]));
}

// 4. sea-config.json（main/output 相对 cwd=root）
const seaConfig = {
  main: join(buildDir, 'app.cjs'),
  output: blob,
  disableExperimentalSEAWarning: true,
  assets,
};
writeFileSync(join(buildDir, 'sea-config.json'), JSON.stringify(seaConfig, null, 2));

// 5. 生成 SEA blob（用本机运行时生成，保证 blob 版本与运行时兼容）
run(process.execPath, ['--experimental-sea-config', join(buildDir, 'sea-config.json')]);

// 6. 复制母版作为 exe
copyFileSync(process.execPath, exe);
console.log(`> 母版复制完成：${exe} (${(readFileSync(exe).length / 1048576).toFixed(1)} MB)`);

// 7. 注入 blob（Win32 UpdateResource + fuse 后缀翻转，见 scripts/inject-sea.ps1）
run('powershell.exe', [
  '-NoProfile', '-ExecutionPolicy', 'Bypass',
  '-File', join(root, 'scripts', 'inject-sea.ps1'),
  '-ExePath', exe,
  '-BlobPath', blob,
  '-FuseString', SENTINEL,
]);

// 7.2 替换 exe 图标（源：src/pics/favicon.ico；Win32 UpdateResource，须在 UPX 之前）
run('powershell.exe', [
  '-NoProfile', '-ExecutionPolicy', 'Bypass',
  '-File', join(root, 'scripts', 'inject-icon.ps1'),
  '-ExePath', exe,
  '-IconPath', join(root, '..', 'pics', 'favicon.ico'),
]);

// 7.5 分离模式：复制素材到 exe 旁（分发 = sep 文件夹整体）
if (sep) {
  rmSync(join(outDir, 'files'), { recursive: true, force: true }); // 先清理，避免旧布局残留
  cpSync(join(root, 'files'), join(outDir, 'files'), { recursive: true });
  console.log('> 素材已复制：' + join(outDir, 'files'));
}

// 7.6 UPX 可选压缩（找不到 upx 时跳过并提示；压缩后再自检）
function findUpx() {
  if (process.env.HF_UPX_EXE) return process.env.HF_UPX_EXE;
  for (const dir of (process.env.PATH ?? '').split(';')) {
    if (!dir) continue;
    const p = join(dir, 'upx.exe');
    if (existsSync(p)) return p;
  }
  const winGetRoot = join(process.env.LOCALAPPDATA ?? '', 'Microsoft', 'WinGet', 'Packages');
  if (!existsSync(winGetRoot)) return null;
  for (const d of readdirSync(winGetRoot)) {
    if (!d.startsWith('UPX.UPX')) continue;
    const sub = join(winGetRoot, d);
    for (const e of readdirSync(sub)) {
      const p = join(sub, e, 'upx.exe');
      if (existsSync(p)) return p;
    }
  }
  return null;
}
const upx = findUpx();
if (upx) {
  const before = readFileSync(exe).length;
  run(upx, ['--best', '--lzma', exe]);
  const after = readFileSync(exe).length;
  console.log(`> UPX 压缩：${(before / 1048576).toFixed(1)} MB → ${(after / 1048576).toFixed(1)} MB`);
} else {
  console.log('> 未找到 upx，跳过压缩（可 winget install UPX.UPX 安装，或设置环境变量 HF_UPX_EXE）');
}

// 8. 自检（SEA 模式下应输出 "OK (SEA)"；--check-assets 验证素材读取链路；
//    input:'' + timeout 防止意外 REPL 挂起）
run(exe, ['--check'], { timeout: 60000, input: '' });
run(exe, ['--check-assets'], { timeout: 60000, input: '' });

// 9. 清理中间产物：files/ 暂存树仅在构建期需要（内嵌已入 SEA assets、分离已复制到 dist/sep/files），
//    下次构建/测试时由 assemble-assets.mjs 自动重建
rmSync(join(root, 'files'), { recursive: true, force: true });
console.log('> 中间产物已清理：files/（下次构建或 npm test 时自动重建）');

console.log('=== 构建完成（' + (sep ? '分离模式：dist/sep/ 需整体分发' : '内嵌模式：单文件分发') + '）：' + exe + ' ===');
