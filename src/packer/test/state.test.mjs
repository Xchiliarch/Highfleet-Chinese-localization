import { test } from 'node:test';
import assert from 'node:assert/strict';
import { copyFile, unlink } from 'node:fs/promises';
import { pathsFor, assetPath, detectState, detectVariant } from '../install.mjs';
import { makeTempFixture } from '../testing/helpers.mjs';

test('全新 fixture：未安装', async () => {
  const root = await makeTempFixture();
  const st = await detectState(pathsFor(root));
  assert.deepEqual(st, { loc: false, locAnomaly: false, bonus: false });
});

test('创建备份后：已安装（含瞄准线）', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  await copyFile(P.dialogMain, P.dialogBak);
  await copyFile(P.bonusMain, P.bonusBak);
  const st = await detectState(P);
  assert.equal(st.loc, true);
  assert.equal(st.bonus, true);
  assert.equal(st.locAnomaly, false);
});

test('主文件缺失：异常已安装', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  await copyFile(P.dialogMain, P.dialogBak);
  await unlink(P.dialogMain);
  const st = await detectState(P);
  assert.equal(st.loc, true);
  assert.equal(st.locAnomaly, true);
});

test('detectVariant 识别当前安装的变体', async () => {
  const root = await makeTempFixture();
  const P = pathsFor(root);
  assert.equal(await detectVariant(P), null);
  await copyFile(assetPath('files', 'Data/Dialogs/english_p.seria_enc'), P.dialogMain);
  assert.equal(await detectVariant(P), 'p');
  await copyFile(assetPath('files', 'Data/Dialogs/english_e.seria_enc'), P.dialogMain);
  assert.equal(await detectVariant(P), 'e');
});
