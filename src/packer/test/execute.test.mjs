import { test } from 'node:test';
import assert from 'node:assert/strict';
import { access, copyFile, mkdir, readdir, readFile, rm, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { pathsFor, assetPath, listTexSources, listFntSources, buildInstallPlan, buildUninstallPlan, buildSwitchPlan, buildBonusPlan, formatAction, executePlan, exists } from '../install.mjs';
import { makeTempFixture, snapshot } from '../testing/helpers.mjs';
import { dummyContent } from '../tools/make-fixture.mjs';

const quietLog = () => {};

test('formatAction 前缀参数化', () => {
  assert.equal(formatAction({ kind: 'copy', from: 'A', to: 'B', note: '原版' }, '[DRY-RUN] '), '[DRY-RUN] 复制(原版) A → B');
  assert.equal(formatAction({ kind: 'delete', to: 'X' }), '删除 X');
});

test('dry-run：打印全部动作且不改动文件系统', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  const fnt = await listFntSources();
  const before = await snapshot(root);
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true });
  const lines = [];
  const res = await executePlan(acts, { dryRun: true, log: (m) => lines.push(m) });
  assert.deepEqual(res, { done: 0, skipped: 0, failed: null });
  assert.equal(lines.length, acts.length);
  assert.ok(lines.every((l) => l.startsWith('[DRY-RUN]')));
  assert.deepEqual(await snapshot(root), before);
});

test('真实安装链路：字节落地与跳过计数', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  const fnt = await listFntSources();
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true });
  const res = await executePlan(acts, { dryRun: false, log: quietLog });
  assert.deepEqual(res, { done: 88, skipped: 2, failed: null }); // 2 = 两个新增 png 无原版可备份
  const pSrc = await readFile(assetPath('files', 'Data/Dialogs/english_p.seria_enc'));
  assert.ok((await readFile(P.dialogMain)).equals(pSrc));
  assert.equal((await readdir(P.texBackupDir)).length, 24);
  assert.equal((await readdir(P.fntBackupDir)).length, 16);
  const fntSrc = await readFile(assetPath('files', 'Media', 'Fnt', fnt[0]));
  assert.ok((await readFile(join(P.fntDir, fnt[0]))).equals(fntSrc));
  assert.ok(await exists(P.bonusBak));
  const bonusSrc = await readFile(assetPath('files', 'Bonus Track', 'Midground2.res'));
  assert.ok((await readFile(P.bonusMain)).equals(bonusSrc));
  const pngSrc = await readFile(assetPath('files', 'Media/Tex', 'Static11.png'));
  assert.ok((await readFile(join(P.texDir, 'Static11.png'))).equals(pngSrc));
});

test('R2 执行器层：已有备份绝不覆盖', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  const fnt = await listFntSources();
  const sentinel = Buffer.from('ORIGINAL-SENTINEL');
  await writeFile(P.dialogBak, sentinel);
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true });
  const res = await executePlan(acts, { dryRun: false, log: quietLog });
  assert.equal(res.skipped, 3); // dialog bak(预置) + 2 png(无来源)
  assert.ok((await readFile(P.dialogBak)).equals(sentinel));
  assert.ok((await readFile(P.dialogMain)).equals(await readFile(assetPath('files', 'Data/Dialogs/english_p.seria_enc'))));
});

test('真实卸载链路：还原、清备份、删新增、R1 存活', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  const fnt = await listFntSources();
  await executePlan(await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true }), { dryRun: false, log: quietLog });
  const res = await executePlan(await buildUninstallPlan(P, tex), { dryRun: false, log: quietLog });
  assert.equal(res.failed, null);
  assert.ok((await readFile(P.dialogMain)).equals(dummyContent('english.seria_enc')));
  assert.equal(await exists(P.dialogBak), false);
  assert.equal(await exists(P.texBackupDir), false);
  assert.equal(await exists(P.fntBackupDir), false);
  assert.ok((await readFile(join(P.fntDir, fnt[0]))).equals(dummyContent(fnt[0]))); // 字体还原原版
  assert.equal(await exists(join(P.texDir, 'Static11.png')), false);
  assert.equal(await exists(join(P.texDir, 'Static12.png')), false);
  assert.equal(await exists(P.bonusBak), true); // R1：瞄准线保留
  assert.equal(await exists(P.bonusMain), true);
});

test('真实切换链路：仅 Dialogs 变体变化、原版备份未动', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  const fnt = await listFntSources();
  await executePlan(await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true }), { dryRun: false, log: quietLog });
  const before = await snapshot(root);
  const res = await executePlan(buildSwitchPlan(P, 'e'), { dryRun: false, log: quietLog });
  assert.equal(res.failed, null);
  assert.ok((await readFile(P.dialogMain)).equals(await readFile(assetPath('files', 'Data/Dialogs/english_e.seria_enc'))));
  assert.ok((await readFile(P.dialogBak)).equals(dummyContent('english.seria_enc')));
  const after = await snapshot(root);
  assert.equal(Object.keys(after).length, Object.keys(before).length);
});

test('瞄准线往返：真实安装与卸载还原', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const up = await executePlan(await buildBonusPlan(P, 'install'), { dryRun: false, log: quietLog });
  assert.equal(up.failed, null);
  assert.ok((await readFile(P.bonusMain)).equals(await readFile(assetPath('files', 'Bonus Track', 'Midground2.res'))));
  const down = await executePlan(await buildBonusPlan(P, 'uninstall'), { dryRun: false, log: quietLog });
  assert.equal(down.failed, null);
  assert.ok((await readFile(P.bonusMain)).equals(dummyContent('Midground2.res')));
  assert.equal(await exists(P.bonusBak), false);
});

test('失败注入：EACCES 停止后续并返回结构化 failed，半安装态可自愈', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  const fnt = await listFntSources();
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true });
  const boomTarget = join(P.texDir, tex[0]);
  const fsImpl = {
    exists: (p) => access(p).then(() => true, () => false),
    copyFile: async (from, to) => {
      if (to === boomTarget) {
        throw Object.assign(new Error('EACCES: permission denied'), { code: 'EACCES' });
      }
      return copyFile(from, to);
    },
    mkdir: (t) => mkdir(t, { recursive: true }),
    rm: (t) => rm(t, { recursive: true, force: true }),
  };
  const res = await executePlan(acts, { dryRun: false, log: quietLog, fsImpl });
  assert.equal(res.done, 4); // dialog backup+copy、mkdir、tex[0] backup
  assert.equal(res.skipped, 0);
  assert.equal(res.failed.action.kind, 'copy');
  assert.equal(res.failed.action.to, boomTarget);
  assert.match(res.failed.message, /管理员/);
  assert.ok(res.done + res.skipped < acts.length); // 失败即停
  // 半安装态自愈：真实卸载不误删原版（依赖字节判据）
  const res2 = await executePlan(await buildUninstallPlan(P, tex), { dryRun: false, log: quietLog });
  assert.equal(res2.failed, null);
  assert.ok((await readFile(P.dialogMain)).equals(dummyContent('english.seria_enc')));
  assert.equal(await exists(join(P.texDir, 'Static11.png')), false); // 从未装上
  assert.ok((await readFile(join(P.texDir, tex[1]))).equals(dummyContent(tex[1])));
});
