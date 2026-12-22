import { test } from 'node:test';
import assert from 'node:assert/strict';
import { pathsFor, cleanInput, validateGameRoot, listTexSources, listFntSources } from '../install.mjs';
import { makeTempFixture } from '../testing/helpers.mjs';

test('cleanInput 去除首尾空白与成对引号', () => {
  assert.equal(cleanInput('  D:\\Games\\HighFleet  '), 'D:\\Games\\HighFleet');
  assert.equal(cleanInput('"D:\\Games\\HighFleet"'), 'D:\\Games\\HighFleet');
  assert.equal(cleanInput("'D:\\Games\\HighFleet'"), 'D:\\Games\\HighFleet');
  assert.equal(cleanInput(''), '');
});

test('pathsFor 返回全部关键路径', () => {
  const P = pathsFor('D:\\HF');
  assert.equal(P.root, 'D:\\HF');
  assert.equal(P.exe, 'D:\\HF\\HighFleet.exe');
  assert.equal(P.dialogDir, 'D:\\HF\\Data\\Dialogs');
  assert.equal(P.dialogMain, 'D:\\HF\\Data\\Dialogs\\english.seria_enc');
  assert.equal(P.dialogBak, 'D:\\HF\\Data\\Dialogs\\english.seria_enc.bak');
  assert.equal(P.texDir, 'D:\\HF\\Media\\Tex');
  assert.equal(P.texBackupDir, 'D:\\HF\\Media\\Tex\\Backup');
  assert.equal(P.fntDir, 'D:\\HF\\Media\\Fnt');
  assert.equal(P.fntBackupDir, 'D:\\HF\\Media\\Fnt\\Backup');
  assert.equal(P.bonusMain, 'D:\\HF\\Media\\Tex\\Midground2.res');
  assert.equal(P.bonusBak, 'D:\\HF\\Media\\Tex\\Midground2.res.bak');
});

test('validateGameRoot：有效目录返回 null，缺 exe/不存在分别报错', async () => {
  const root = await makeTempFixture();
  assert.equal(await validateGameRoot(root), null);
  assert.match(await validateGameRoot(root + '-不存在'), /不存在/);
  assert.match(await validateGameRoot(''), /路径为空/);
});

test('listTexSources 枚举 files/Media/Tex 共 26 个且不含 bonus 文件', async () => {
  const names = await listTexSources();
  assert.equal(names.length, 26);
  assert.ok(names.includes('Midground4.res'));
  assert.ok(names.includes('Fnt2.png'));       // 船坞图集随 Tex 组安装
  assert.ok(!names.includes('Midground2.res'));
  assert.deepEqual(names, [...names].sort());
});

test('listFntSources 枚举 files/Media/Fnt 共 16 个且全部为 .fnt', async () => {
  const names = await listFntSources();
  assert.equal(names.length, 16);
  assert.ok(names.every((n) => n.endsWith('.fnt')));
  assert.ok(names.includes('dinpro_30_black.fnt'));
  assert.deepEqual(names, [...names].sort());
});
