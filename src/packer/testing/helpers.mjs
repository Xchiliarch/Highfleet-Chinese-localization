import { mkdir, mkdtemp, readdir, readFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { writeFakeGame } from '../tools/make-fixture.mjs';

/** 在系统临时目录生成唯一的假游戏目录，返回其根路径 */
export async function makeTempFixture() {
  const base = await mkdtemp(join(tmpdir(), 'hf-test-'));
  const game = join(base, 'HighFleet');
  await mkdir(game, { recursive: true });
  await writeFakeGame(game);
  return game;
}

/** 递归快照：相对路径 → "字节数"，用于校验 dry-run 未改动文件系统 */
export async function snapshot(root) {
  const out = {};
  async function walk(dir) {
    for (const e of await readdir(dir, { withFileTypes: true })) {
      const f = join(dir, e.name);
      if (e.isDirectory()) await walk(f);
      else out[join(dir, e.name).slice(root.length)] = String((await readFile(f)).length);
    }
  }
  await walk(root);
  return out;
}
