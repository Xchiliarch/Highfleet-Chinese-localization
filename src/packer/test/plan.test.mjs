import { test } from 'node:test';
import assert from 'node:assert/strict';
import { copyFile, mkdir } from 'node:fs/promises';
import { join } from 'node:path';
import { pathsFor, assetPath, listTexSources, listFntSources, buildInstallPlan, buildUninstallPlan, buildSwitchPlan, buildBonusPlan } from '../install.mjs';
import { makeTempFixture } from '../testing/helpers.mjs';

test('全新安装 p+瞄准线：动作序列与数量', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources(); // 26
  const fnt = await listFntSources(); // 16
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: true });
  // 2(Dialogs) + 1(mkdir Tex) + 26*2(Tex) + 1(mkdir Fnt) + 16*2(Fnt) + 2(bonus) = 90
  assert.equal(acts.length, 90);
  assert.equal(acts[0].kind, 'backup');
  assert.equal(acts[0].to, P.dialogBak);
  assert.equal(acts[1].kind, 'copy');
  assert.equal(acts[1].to, P.dialogMain);
  assert.ok(acts[1].from.endsWith('english_p.seria_enc'));
  assert.equal(acts[2].kind, 'mkdir');
  assert.equal(acts[2].to, P.texBackupDir);
  assert.equal(acts[3].kind, 'backup');
  assert.equal(acts[55].kind, 'mkdir');
  assert.equal(acts[55].to, P.fntBackupDir);
  assert.equal(acts[56].kind, 'backup');
  assert.equal(acts[56].to, join(P.fntBackupDir, fnt[0]));
  assert.ok(acts[57].from.includes('Media/Fnt') || acts[57].from.includes('Media\\Fnt'));
  const kinds = acts.map((a) => a.kind);
  assert.ok(!kinds.includes('restore') && !kinds.includes('delete'));
  const bonusIdx = acts.findIndex((a) => a.to === P.bonusBak);
  assert.ok(bonusIdx > 0);
  assert.equal(acts[bonusIdx + 1].kind, 'copy');
  assert.ok(acts[bonusIdx + 1].from.includes('Bonus Track'));
});

test('R2：bonus 已装+仍想装 → 无 bonus 动作；已有 .bak 的 Tex 跳过备份', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  await copyFile(P.bonusMain, P.bonusBak); // 瞄准线已装
  const firstTexBak = join(P.texBackupDir, tex[0]);
  await mkdir(P.texBackupDir, { recursive: true });
  await copyFile(join(P.texDir, tex[0]), firstTexBak);
  const fnt = await listFntSources();
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'e', bonusWant: true });
  assert.ok(!acts.some((a) => a.to === P.bonusBak || a.from?.includes('Bonus Track')));
  assert.ok(!acts.some((a) => a.kind === 'backup' && a.to === firstTexBak), '已存在的 bak 不重复备份');
  assert.ok(acts.some((a) => a.kind === 'copy' && a.to === join(P.texDir, tex[0])));
});

test('已装瞄准线但 bonusWant=false → 还原+删除 bak', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  await copyFile(P.bonusMain, P.bonusBak);
  const fnt = await listFntSources();
  const acts = await buildInstallPlan(P, tex, fnt, { variant: 'p', bonusWant: false });
  const bi = acts.findIndex((a) => a.to === P.bonusMain && a.kind === 'restore');
  assert.ok(bi > 0);
  assert.equal(acts[bi + 1].kind, 'delete');
  assert.equal(acts[bi + 1].to, P.bonusBak);
});

test('卸载计划：还原备份、删 Backup、删新增文件、不触碰瞄准线(R1)', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  // 模拟"已安装"状态：Dialogs bak + Tex Backup 24 个 bak（缺 2 个新增文件）+ Fnt Backup 16 个 bak + 瞄准线 bak
  await copyFile(P.dialogMain, P.dialogBak);
  await mkdir(P.texBackupDir, { recursive: true });
  for (const name of tex) {
    if (name === 'Static11.png' || name === 'Static12.png') {
      await copyFile(assetPath('files', 'Media', 'Tex', name), join(P.texDir, name)); // 新增文件已装入
    } else {
      await copyFile(join(P.texDir, name), join(P.texBackupDir, name));
    }
  }
  const fnt = await listFntSources();
  await mkdir(P.fntBackupDir, { recursive: true });
  for (const name of fnt) {
    await copyFile(join(P.fntDir, name), join(P.fntBackupDir, name));
  }
  await copyFile(P.bonusMain, P.bonusBak);
  const acts = await buildUninstallPlan(P, tex);
  assert.ok(!acts.some((a) => (a.to === P.bonusBak || a.to === P.bonusMain || a.from === P.bonusBak)), 'R1: 不得触碰 Midground2.res');
  assert.equal(acts[0].kind, 'restore');
  assert.equal(acts[0].to, P.dialogMain);
  assert.equal(acts[1].kind, 'delete');
  assert.equal(acts[1].to, P.dialogBak);
  const restores = acts.filter((a) => a.kind === 'restore');
  assert.equal(restores.length, 41); // Dialogs 1 + Tex 24 + Fnt 16
  assert.ok(restores.some((a) => a.to === join(P.fntDir, 'dinpro_30_black.fnt')));
  const deletes = acts.filter((a) => a.kind === 'delete');
  // dialogBak + 24 tex bak + Backup 目录 + 16 fnt bak + Fnt Backup 目录 + 2 个新增文件 = 45
  assert.equal(deletes.length, 45);
  assert.ok(deletes.some((a) => a.to === join(P.texDir, 'Static11.png')));
  assert.ok(deletes.some((a) => a.to === join(P.texDir, 'Static12.png')));
  assert.ok(deletes.some((a) => a.to === P.texBackupDir));
  assert.ok(deletes.some((a) => a.to === P.fntBackupDir));
});

test('切换计划：仅一个 copy 且不改备份', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const acts = buildSwitchPlan(P, 'e');
  assert.equal(acts.length, 1);
  assert.equal(acts[0].kind, 'copy');
  assert.ok(acts[0].from.endsWith('english_e.seria_enc'));
  assert.equal(acts[0].to, P.dialogMain);
  assert.match(acts[0].note, /不改动原版备份/);
});

test('半安装态卸载：未覆盖的原版文件不被误删（判据=字节比对）', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const tex = await listTexSources();
  // 模拟半安装中断：Dialogs 已备份；仅 tex[0] 已备份进 Backup（其 copy 尚未执行）
  await copyFile(P.dialogMain, P.dialogBak);
  await mkdir(P.texBackupDir, { recursive: true });
  await copyFile(join(P.texDir, tex[0]), join(P.texBackupDir, tex[0]));
  const acts = await buildUninstallPlan(P, tex);
  // 期望 deletes 恰为 3：dialogBak + tex[0] bak + Backup 目录；sweep 不得删除任何原版文件
  const deletes = acts.filter((a) => a.kind === 'delete');
  assert.equal(deletes.length, 3);
  assert.ok(!acts.some((a) => a.kind === 'delete' && a.to === join(P.texDir, tex[1])));
  assert.ok(!acts.some((a) => a.kind === 'delete' && a.to.startsWith(P.fntDir)), '船坞字体不参与删除 sweep');
  assert.ok(acts.every((a) => !a.to.endsWith('Midground2.res'))); // R1 不变
});

test('卸载不删除无备份的船坞字体（即使字节与素材一致）', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const fnt = await listFntSources();
  await copyFile(P.dialogMain, P.dialogBak);
  // 模拟"未经安装器装入的船坞字体"（如直接运行汉化管线）：Media/Fnt 内容=素材字节，无任何备份
  for (const name of fnt) {
    await copyFile(assetPath('files', 'Media', 'Fnt', name), join(P.fntDir, name));
  }
  const acts = await buildUninstallPlan(P, await listTexSources());
  const fntActs = acts.filter((a) => a.to.startsWith(P.fntDir) || (a.from && a.from.startsWith(P.fntDir)));
  assert.equal(fntActs.length, 0);
  assert.equal(acts[0].kind, 'restore'); // Dialogs 还原照常
});

test('瞄准线独立计划：安装/卸载', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  const up = await buildBonusPlan(P, 'install');
  assert.deepEqual(up.map((a) => a.kind), ['backup', 'copy']);
  const down = await buildBonusPlan(P, 'uninstall');
  assert.deepEqual(down.map((a) => a.kind), ['restore', 'delete']);
});
