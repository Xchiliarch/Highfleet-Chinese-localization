// install.mjs —— HighFleet 汉化安装器（源码运行 / SEA 单文件 exe 双模式）
import { existsSync } from 'node:fs';
import { execFile as cpExecFile } from 'node:child_process';
import { access, copyFile, mkdir, mkdtemp, readdir, readFile, rm, stat, writeFile } from 'node:fs/promises';
import { dirname, join, resolve as resolvePath } from 'node:path';
import { tmpdir } from 'node:os';
import * as readline from 'node:readline';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { getAsset as seaGetAsset, isSea } from 'node:sea';
import * as clack from '@clack/prompts';

// ── 常量 ──────────────────────────────────────────────
export const VARIANTS = {
  // file 为 files/ 暂存树内的相对路径（素材由 scripts/assemble-assets.mjs 从 src/build 合成）
  p: { file: 'Data/Dialogs/english_p.seria_enc', label: '汉化电报版（拼音电报）' },
  e: { file: 'Data/Dialogs/english_e.seria_enc', label: '不汉化电报版（保留英文电报）' },
};

// ── fs 工具 ───────────────────────────────────────────
export const exists = (p) => access(p).then(() => true, () => false);

/** 字节级相等：size 快路径 + Buffer.equals */
export async function bytesEqual(a, b) {
  const [sa, sb] = await Promise.all([stat(a), stat(b)]);
  if (sa.size !== sb.size) return false;
  const [ba, bb] = await Promise.all([readFile(a), readFile(b)]);
  return ba.equals(bb);
}

// ── SEA 单文件模式：内嵌资产物化 / 分离分发 ──────────
// 内嵌模式（默认）：files/ 全部素材以 SEA assets 内嵌，启动前物化到临时目录。
// 分离模式（构建 --sep）：exe 不含素材，assetPath 指向 exe 所在目录旁的 files/。
let stagedRoot = null;
let stagedMode = null; // 'embedded' | 'sep' | null（源码模式）

/** SEA 模式下准备素材：内嵌物化 / 指向 exe 旁 files/；非 SEA（源码运行）为空操作 */
export async function prepareSeaAssets() {
  if (!isSea()) return;
  const manifest = JSON.parse(Buffer.from(seaGetAsset('assets-manifest.json')).toString('utf8'));
  if (manifest.mode === 'sep') {
    // 分离分发：process.execPath 即 exe 自身，素材在同级 files/
    stagedRoot = dirname(process.execPath);
    stagedMode = 'sep';
    return;
  }
  stagedRoot = await mkdtemp(join(tmpdir(), 'hf-sea-'));
  stagedMode = 'embedded';
  for (const key of manifest.keys) {
    const dest = join(stagedRoot, key);
    await mkdir(dirname(dest), { recursive: true });
    await writeFile(dest, Buffer.from(seaGetAsset(key)));
  }
}

/** 以素材根（源码：install.mjs 所在目录；SEA：物化目录 / exe 所在目录）为基准解析素材路径（不依赖 cwd） */
export function assetPath(...segments) {
  const rel = segments.join('/');
  if (stagedRoot) return join(stagedRoot, rel);
  return fileURLToPath(new URL(rel, import.meta.url));
}

export function pathsFor(gameRoot) {
  return {
    root: gameRoot,
    exe: join(gameRoot, 'HighFleet.exe'),
    dialogDir: join(gameRoot, 'Data', 'Dialogs'),
    dialogMain: join(gameRoot, 'Data', 'Dialogs', 'english.seria_enc'),
    dialogBak: join(gameRoot, 'Data', 'Dialogs', 'english.seria_enc.bak'),
    texDir: join(gameRoot, 'Media', 'Tex'),
    texBackupDir: join(gameRoot, 'Media', 'Tex', 'Backup'),
    fntDir: join(gameRoot, 'Media', 'Fnt'),
    fntBackupDir: join(gameRoot, 'Media', 'Fnt', 'Backup'),
    bonusMain: join(gameRoot, 'Media', 'Tex', 'Midground2.res'),
    bonusBak: join(gameRoot, 'Media', 'Tex', 'Midground2.res.bak'),
  };
}

export function cleanInput(raw) {
  let s = String(raw ?? '').trim();
  if (s.length >= 2 && ((s.startsWith('"') && s.endsWith('"')) || (s.startsWith("'") && s.endsWith("'")))) {
    s = s.slice(1, -1).trim();
  }
  return s;
}

export async function validateGameRoot(dir) {
  if (!dir) return '路径为空';
  if (!(await exists(dir))) return '目录不存在：' + dir;
  if (!(await exists(join(dir, 'HighFleet.exe')))) return '该目录下未找到 HighFleet.exe，请确认游戏根目录';
  return null;
}

// ── Steam 自动检测（仅 Steam）─────────────────────────
export function parseRegQueryOutput(stdout) {
  const m = /(?:SteamPath|InstallPath)\s+REG_SZ\s+(.+)/.exec(stdout || '');
  return m ? m[1].trim() : null;
}

export function parseLibraryPaths(vdf) {
  const out = [];
  for (const m of (vdf || '').matchAll(/"path"\s+"([^"]+)"/g)) out.push(m[1].replaceAll('\\\\', '\\'));
  return out;
}

const defaultExecFile = (cmd, args, opts) =>
  new Promise((resolve, reject) =>
    cpExecFile(cmd, args, opts, (err, stdout) => (err ? reject(err) : resolve(stdout)))
  );
const defaultReadFile = (p) => readFile(p, 'utf8');

export async function detectSteamGameRoots({ execFile = defaultExecFile, readFile: rf = defaultReadFile } = {}) {
  const opts = { timeout: 3000, windowsHide: true };
  const attempts = [
    ['HKCU\\Software\\Valve\\Steam', 'SteamPath'],
    ['HKLM\\SOFTWARE\\WOW6432Node\\Valve\\Steam', 'InstallPath'],
  ];
  let steamPath = null;
  for (const [key, valueName] of attempts) {
    try {
      const found = parseRegQueryOutput(await execFile('reg', ['query', key, '/v', valueName], opts));
      if (found) { steamPath = found; break; }
    } catch { /* 尝试下一个 */ }
  }
  if (!steamPath) return [];
  const libs = [steamPath];
  try {
    libs.push(...parseLibraryPaths(await rf(join(steamPath, 'steamapps', 'libraryfolders.vdf'))));
  } catch { /* 无 libraryfolders.vdf 时仅用主目录 */ }
  const roots = [];
  for (const lib of [...new Set(libs.map((l) => l.trim()))]) {
    const candidate = join(lib, 'steamapps', 'common', 'HighFleet');
    if ((await validateGameRoot(candidate)) === null) roots.push(candidate);
  }
  return roots;
}

export async function listTexSources() {
  return (await readdir(assetPath('files', 'Media', 'Tex'))).sort();
}

/** 船坞字体素材（files/Media/Fnt 下 16 个 .fnt；--no-dock 构建时为空列表） */
export async function listFntSources() {
  const dir = assetPath('files', 'Media', 'Fnt');
  return (await exists(dir)) ? (await readdir(dir)).sort() : [];
}

// ── 状态推断 ──────────────────────────────────────────
export async function detectState(P) {
  const loc = await exists(P.dialogBak);
  return {
    loc,
    locAnomaly: loc && !(await exists(P.dialogMain)),
    bonus: await exists(P.bonusBak),
  };
}

/** 对比 dialogMain 与两个变体素材的字节，识别当前变体 */
export async function detectVariant(P) {
  if (!(await exists(P.dialogMain))) return null;
  const cur = await readFile(P.dialogMain);
  for (const [key, v] of Object.entries(VARIANTS)) {
    const buf = await readFile(assetPath('files', v.file));
    if (cur.equals(buf)) return key;
  }
  return null;
}

// ── 操作计划 ──────────────────────────────────────────
export async function buildInstallPlan(P, texNames, fntNames, { variant, bonusWant }) {
  const acts = [];
  acts.push({ kind: 'backup', from: P.dialogMain, to: P.dialogBak, note: '原版对话文件' });
  acts.push({ kind: 'copy', from: assetPath('files', VARIANTS[variant].file), to: P.dialogMain, note: `${VARIANTS[variant].label} → english.seria_enc` });
  acts.push({ kind: 'mkdir', to: P.texBackupDir });
  const bonusInstalled = await exists(P.bonusBak);
  for (const name of texNames) {
    const dst = join(P.texDir, name);
    const bak = join(P.texBackupDir, name);
    if (!(await exists(bak))) acts.push({ kind: 'backup', from: dst, to: bak, note: '原版 Tex（来源缺失=新增文件）' });
    acts.push({ kind: 'copy', from: assetPath('files', 'Media', 'Tex', name), to: dst });
  }
  // 船坞字体（Fnt1/Fnt2.res/Fnt2.png 属 Tex 组；此处为 Media/Fnt 下的 16 个 .fnt）
  if (fntNames.length > 0) {
    acts.push({ kind: 'mkdir', to: P.fntBackupDir });
    for (const name of fntNames) {
      const dst = join(P.fntDir, name);
      const bak = join(P.fntBackupDir, name);
      if (!(await exists(bak))) acts.push({ kind: 'backup', from: dst, to: bak, note: '原版船坞字体' });
      acts.push({ kind: 'copy', from: assetPath('files', 'Media', 'Fnt', name), to: dst, note: '船坞汉化字体' });
    }
  }
  if (bonusWant && !bonusInstalled) {
    acts.push({ kind: 'backup', from: P.bonusMain, to: P.bonusBak, note: '原版 Midground2.res（就地）' });
    acts.push({ kind: 'copy', from: assetPath('files', 'Bonus Track', 'Midground2.res'), to: P.bonusMain, note: '延长瞄准线' });
  } else if (!bonusWant && bonusInstalled) {
    acts.push({ kind: 'restore', from: P.bonusBak, to: P.bonusMain, note: '卸载瞄准线：还原原版' });
    acts.push({ kind: 'delete', to: P.bonusBak });
  }
  // R2: bonusWant && bonusInstalled → 保持不动，无动作
  return acts;
}

export async function buildUninstallPlan(P, texNames) {
  const acts = [];
  if (await exists(P.dialogBak)) {
    acts.push({ kind: 'restore', from: P.dialogBak, to: P.dialogMain, note: '还原原版对话文件' });
    acts.push({ kind: 'delete', to: P.dialogBak });
  }
  if (await exists(P.texBackupDir)) {
    for (const name of await readdir(P.texBackupDir)) {
      const bak = join(P.texBackupDir, name);
      acts.push({ kind: 'restore', from: bak, to: join(P.texDir, name) });
      acts.push({ kind: 'delete', to: bak });
    }
    acts.push({ kind: 'delete', to: P.texBackupDir, note: '移除 Backup 文件夹' });
  }
  if (await exists(P.fntBackupDir)) {
    for (const name of await readdir(P.fntBackupDir)) {
      const bak = join(P.fntBackupDir, name);
      acts.push({ kind: 'restore', from: bak, to: join(P.fntDir, name) });
      acts.push({ kind: 'delete', to: bak });
    }
    acts.push({ kind: 'delete', to: P.fntBackupDir, note: '移除船坞字体 Backup 文件夹' });
  }
  for (const name of texNames) {
    const hasBak = await exists(join(P.texBackupDir, name));
    const main = join(P.texDir, name);
    if (!hasBak && (await exists(main)) && (await bytesEqual(main, assetPath('files', 'Media', 'Tex', name)))) {
      acts.push({ kind: 'delete', to: main, note: '汉化新增文件（字节与素材一致，无原版备份）' });
    }
  }
  // 注意：船坞字体不参与"无备份即删除"的 sweep——.fnt 原版必然存在，若未经安装器装入（如
  // 直接运行汉化管线）则无备份，删除会导致游戏缺字体；保留无害（补丁只在空闲码位新增字形）。
  // R1: 不产生任何涉及 Midground2.res / Midground2.res.bak 的动作（瞄准线保留）
  return acts;
}

export function buildSwitchPlan(P, variant) {
  return [{
    kind: 'copy',
    from: assetPath('files', VARIANTS[variant].file),
    to: P.dialogMain,
    note: `切换为${VARIANTS[variant].label}（不改动原版备份）`,
  }];
}

export async function buildBonusPlan(P, intent) {
  if (intent === 'install') {
    const acts = [];
    if (!(await exists(P.bonusBak))) acts.push({ kind: 'backup', from: P.bonusMain, to: P.bonusBak, note: '原版 Midground2.res（就地）' });
    acts.push({ kind: 'copy', from: assetPath('files', 'Bonus Track', 'Midground2.res'), to: P.bonusMain, note: '延长瞄准线' });
    return acts;
  }
  return [
    { kind: 'restore', from: P.bonusBak, to: P.bonusMain, note: '还原原版 Midground2.res' },
    { kind: 'delete', to: P.bonusBak },
  ];
}

// ── 执行器（一期仅 dry-run）──────────────────────────
const KIND_ZH = { backup: '备份', copy: '复制', restore: '还原', delete: '删除', mkdir: '建目录' };

export function formatAction(a, prefix = '') {
  const verb = KIND_ZH[a.kind] ?? a.kind;
  const target = a.from ? `${a.from} → ${a.to}` : a.to;
  return `${prefix}${verb}${a.note ? `(${a.note})` : ''} ${target}`;
}

const realFs = {
  exists: (p) => access(p).then(() => true, () => false),
  copyFile: (from, to) => copyFile(from, to),
  mkdir: (to) => mkdir(to, { recursive: true }),
  rm: (to) => rm(to, { recursive: true, force: true }),
};

function humanizeError(err) {
  if (err && (err.code === 'EACCES' || err.code === 'EPERM')) {
    return '写入失败（权限不足）：请尝试以管理员身份运行后重试。已完成的操作已保留，可重新运行本程序并选择"卸载汉化"以还原。';
  }
  return '操作失败：' + (err && err.message ? err.message : String(err));
}

/** 单动作执行；返回 true 表示跳过（不计数为完成） */
async function runAction(a, fs) {
  switch (a.kind) {
    case 'backup': {
      if (await fs.exists(a.to)) return true; // R2：绝不覆盖已有备份
      if (!(await fs.exists(a.from))) return true; // 来源缺失 = 汉化新增文件，无原版可备份
      await fs.copyFile(a.from, a.to);
      return false;
    }
    case 'copy':
    case 'restore':
      await fs.copyFile(a.from, a.to);
      return false;
    case 'mkdir':
      await fs.mkdir(a.to);
      return false;
    case 'delete':
      await fs.rm(a.to);
      return false;
    default:
      throw new Error('未知动作类型：' + a.kind);
  }
}

export async function executePlan(actions, { dryRun, log = console.log, fsImpl = realFs } = {}) {
  if (dryRun) {
    for (const a of actions) log(formatAction(a, '[DRY-RUN] '));
    return { done: 0, skipped: 0, failed: null };
  }
  let done = 0;
  let skipped = 0;
  for (const a of actions) {
    try {
      const wasSkipped = await runAction(a, fsImpl);
      if (wasSkipped) skipped++;
      else done++;
      log(`${formatAction(a)} ${wasSkipped ? '[跳过]' : '[完成]'}`);
    } catch (err) {
      return { done, skipped, failed: { action: a, message: humanizeError(err) } };
    }
  }
  return { done, skipped, failed: null };
}

// ── clack 界面 ────────────────────────────────────────
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * 结束前收尾：交互终端下等待用户按 Enter 再退出（双击 exe 时窗口不会一闪而过）；
 * 非 TTY（--check、脚本化运行、管道）直接退出，避免阻塞。
 */
async function finishExit(code = 0) {
  if (process.stdin.isTTY) {
    const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
    await new Promise((resolve) => rl.question('\n按 Enter 键退出…', () => { rl.close(); resolve(); }));
  }
  process.exit(code);
}

/** 统一处理 clack 取消（Ctrl+C / ESC） */
async function guard(v) {
  if (clack.isCancel(v)) {
    clack.cancel('操作已取消');
    await finishExit(0);
  }
  return v;
}

/** text 提示的同步校验：空值允许（走 defaultValue），非空则必须是含 HighFleet.exe 的目录 */
function rootTextValidator(defaultRoot) {
  return (v) => {
    const c = cleanInput(v);
    if (!c) return defaultRoot ? undefined : '请输入游戏安装目录';
    if (!existsSync(c)) return '目录不存在：' + c;
    if (!existsSync(join(c, 'HighFleet.exe'))) return '该目录下未找到 HighFleet.exe，请确认游戏根目录';
    return undefined;
  };
}

/** A：确认安装位置（静默检测 → 提示 → 输入框缺省回车采用） */
async function pickGameRoot() {
  const roots = await detectSteamGameRoots().catch(() => []);
  let dir;
  if (roots.length === 1) {
    clack.log.info(`已自动检测到 HighFleet：${roots[0]}（留空直接回车即采用）`);
    dir = await guard(await clack.text({
      message: '请确认 HighFleet 安装目录',
      placeholder: roots[0],
      defaultValue: roots[0],
      validate: rootTextValidator(roots[0]),
    }));
  } else if (roots.length > 1) {
    clack.log.info(`已自动检测到 ${roots.length} 个 HighFleet 安装位置`);
    const choice = await guard(await clack.select({
      message: '选择安装位置',
      options: [...roots.map((r) => ({ value: r, label: r })), { value: '__manual__', label: '手动输入路径…' }],
    }));
    dir = choice === '__manual__'
      ? await guard(await clack.text({ message: '请输入 HighFleet 安装目录', validate: rootTextValidator(null) }))
      : choice;
  } else {
    clack.log.warning('未能在 Steam 库中自动检测到 HighFleet，请手动输入');
    dir = await guard(await clack.text({
      message: '请输入 HighFleet 安装目录',
      placeholder: '例如 D:\\Steam\\steamapps\\common\\HighFleet',
      validate: rootTextValidator(null),
    }));
  }
  dir = cleanInput(dir);
  const err = await validateGameRoot(dir);
  if (err) {
    clack.log.error(err);
    await finishExit(1);
  }
  return dir;
}

function summaryLines(P, variant, bonusWant, texCount, fntCount) {
  return [
    `目标目录：${P.root}`,
    `汉化类型：${VARIANTS[variant].label}`,
    `延长瞄准线：${bonusWant ? '安装' : '不安装'}`,
    `涉及文件：Data\\Dialogs 1 个 + Media\\Tex ${texCount} 个 + Media\\Fnt ${fntCount} 个（船坞字体）${bonusWant ? ' + Midground2.res 1 个' : ''}`,
  ];
}

/** 已安装分支 */
async function installedFlow(P, st, texNames, fntNames, dryRun) {
  const cur = await detectVariant(P);
  clack.log.message(
    st.locAnomaly
      ? '检测到已安装汉化（异常：主文件缺失，建议先卸载修复）'   // Dialog2
      : `检测到已安装汉化${cur ? `（当前：${VARIANTS[cur].label}）` : ''}`
  );
  await sleep(1000);
  const purpose = await guard(await clack.select({                   // K1
    message: '请选择要进行的操作',
    options: [
      { value: 'uninstall', label: '卸载汉化（保留已安装的延长瞄准线）' },
      { value: 'bonus', label: st.bonus ? '卸载延长瞄准线' : '安装延长瞄准线' },
      { value: 'switch', label: cur ? `切换汉化类型（当前：${VARIANTS[cur].label}）` : '切换汉化类型' },
    ],
  }));
  let acts;
  if (purpose === 'uninstall') {                               // K2
    acts = await buildUninstallPlan(P, texNames);
  } else if (purpose === 'bonus') {                            // K3
    acts = await buildBonusPlan(P, st.bonus ? 'uninstall' : 'install');
  } else {                                                     // K4
    let target;
    if (cur) {
      const other = cur === 'p' ? 'e' : 'p';
      const yes = await guard(await clack.confirm({
        message: `切换为「${VARIANTS[other].label}」？`,
        initialValue: true,
      }));
      target = yes ? other : null;
    } else {
      target = await guard(await clack.select({
        message: '切换为哪种汉化类型？',
        options: [
          { value: 'p', label: VARIANTS.p.label },
          { value: 'e', label: VARIANTS.e.label },
        ],
      }));
    }
    if (!target) {
      clack.cancel('已取消');
      await finishExit(0);
    }
    acts = buildSwitchPlan(P, target);
  }
  clack.log.info(`共 ${acts.length} 项操作：`);
  await runAndFinish(acts, dryRun);
}

/** 执行计划并按 spec §9 呈现结果；失败时进程退出码 1 */
async function runAndFinish(acts, dryRun) {
  let res;
  if (dryRun) {
    // 演示模式：逐条打印操作清单（交付验收用）
    res = await executePlan(acts, { dryRun, log: (m) => clack.log.step(m) });
  } else {
    // 真实模式：spinner 呈现进度，动作级输出（备份/跳过等）默认静默
    const s = clack.spinner();
    s.start('正在处理文件操作…');
    res = await executePlan(acts, { dryRun, log: (m) => { s.message = m; } });
    s.stop('文件操作完成。');
  }
  if (res.failed) {
    clack.log.error(formatAction(res.failed.action, '[失败] '));
    clack.log.error(res.failed.message);
    clack.outro('操作中止。');
    await finishExit(1);
  }
  clack.outro(dryRun
    ? 'dry-run 完成：以上操作未实际执行。'
    : `操作完成：${res.done} 项执行、${res.skipped} 项跳过。`);
  await finishExit(0);
}

// ── 入口 ──────────────────────────────────────────────
export async function main(argv = process.argv.slice(2)) {
  const dryRun = argv.includes('--dry-run');
  if (argv.includes('--check')) {
    console.log('OK ' + (isSea() ? '(SEA)' : '(source)'));
    return;
  }
  if (argv.includes('--check-assets')) {
    const names = await listTexSources();
    const fntNames = await listFntSources();
    const mode = stagedMode === 'sep' ? '分离分发（exe 旁 files/）' : stagedMode === 'embedded' ? '内嵌（已物化）' : '源码（files/）';
    console.log(`模式: ${mode} | Tex 素材: ${names.length} 个 | 船坞字体: ${fntNames.length} 个 | 对话变体: 2 个`);
    return;
  }
  clack.intro(dryRun ? 'HighFleet 汉化安装器 · dry-run 演示模式' : 'HighFleet 汉化安装器');
  const gameRoot = await pickGameRoot();                       // A
  const P = pathsFor(gameRoot);
  const texNames = await listTexSources();
  const fntNames = await listFntSources();
  const st = await detectState(P);                             // S
  if (!st.loc) {
    clack.log.message('检测到未安装汉化');                      // Dialog1
    await sleep(1000);
    const variant = await guard(await clack.select({           // B
      message: '选择汉化类型',
      options: [
        { value: 'p', label: VARIANTS.p.label },
        { value: 'e', label: VARIANTS.e.label },
      ],
    }));
    let bonusWant;
    if (st.bonus) {
      clack.log.warning('当前已安装延长瞄准线（汉化未装，可能来自上次"卸载保留瞄准线"）');
      bonusWant = await guard(await clack.confirm({            // C（最终意图语义，R2）
        message: '延长瞄准线处理：选择"否"将还原原版并卸载；选择"是"保持现状',
        initialValue: true,
      }));
    } else {
      bonusWant = await guard(await clack.confirm({
        message: '是否安装 bonus track（延长瞄准线）？',
        initialValue: false,
      }));
    }
    const ok = await guard(await clack.confirm({               // D
      message: summaryLines(P, variant, bonusWant, texNames.length, fntNames.length).join('\n') + '\n\n确认安装？',
      initialValue: true,
    }));
    if (!ok) {
      clack.cancel('已取消安装');
      await finishExit(0);
    }
    const acts = await buildInstallPlan(P, texNames, fntNames, { variant, bonusWant }); // E
    clack.log.info(`共 ${acts.length} 项操作：`);
    await runAndFinish(acts, dryRun);
  } else {
    await installedFlow(P, st, texNames, fntNames, dryRun);
  }
}

const invoked = process.argv[1] ? pathToFileURL(resolvePath(process.argv[1])).href : '';
if (import.meta.url === invoked) {
  main().catch(async (err) => {
    console.error('发生错误：' + (err && err.message ? err.message : err));
    await finishExit(1);
  });
}
