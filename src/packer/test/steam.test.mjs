import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { parseRegQueryOutput, parseLibraryPaths, detectSteamGameRoots } from '../install.mjs';

test('parseRegQueryOutput 提取 SteamPath', () => {
  const out = '\nHKEY_CURRENT_USER\\Software\\Valve\\Steam\n    SteamPath    REG_SZ    D:\\Steam\\';
  assert.equal(parseRegQueryOutput(out), 'D:\\Steam\\');
  assert.equal(parseRegQueryOutput('no match'), null);
});

test('parseLibraryPaths 解析全部库路径并还原反斜杠', () => {
  const vdf = `"libraryfolders"
{
  "0"  { "path"  "C:\\\\Program Files (x86)\\\\Steam" }
  "1"  { "path"  "D:\\\\SteamLibrary" }
}`;
  assert.deepEqual(parseLibraryPaths(vdf), ['C:\\Program Files (x86)\\Steam', 'D:\\SteamLibrary']);
  assert.deepEqual(parseLibraryPaths(''), []);
});

test('detectSteamGameRoots：汇总各库并按 exe 校验过滤', async () => {
  // 检测校验的是 <lib>\steamapps\common\HighFleet\HighFleet.exe，因此临时目录须按此嵌套构造
  const base = await mkdtemp(join(tmpdir(), 'hf-steam-'));
  const gameRoot = join(base, 'steamapps', 'common', 'HighFleet');
  await mkdir(gameRoot, { recursive: true });
  await writeFile(join(gameRoot, 'HighFleet.exe'), 'fake');
  const esc = base.replaceAll('\\', '\\\\');
  const vdf = `{ "path"  "${esc}" }`;
  const fakeExec = async (_cmd, args) => {
    if (args.includes('HKCU\\Software\\Valve\\Steam')) throw new Error('no hkcu');
    return `InstallPath    REG_SZ    ${base}`;
  };
  const fakeRead = async (p) => {
    if (p.endsWith('libraryfolders.vdf')) return vdf;
    throw new Error('enoent');
  };
  const roots = await detectSteamGameRoots({ execFile: fakeExec, readFile: fakeRead });
  assert.deepEqual(roots, [gameRoot]);
});

test('detectSteamGameRoots：注册表不可用 → 空数组', async () => {
  const roots = await detectSteamGameRoots({ execFile: async () => { throw new Error('reg fail'); } });
  assert.deepEqual(roots, []);
});
