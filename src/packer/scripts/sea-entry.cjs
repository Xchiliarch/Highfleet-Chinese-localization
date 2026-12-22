// scripts/sea-entry.cjs —— SEA 单文件 exe 的启动入口（构建时与 install.mjs 一同打包）
// 注意：本文件仅被 esbuild 打包使用，不直接运行。
'use strict';
const { main, prepareSeaAssets } = require('../install.mjs');

(async () => {
  try {
    await prepareSeaAssets(); // SEA 模式：物化内嵌素材到临时目录；源码模式为空操作
    await main();
  } catch (err) {
    console.error('发生错误：' + (err && err.message ? err.message : err));
    process.exit(1);
  }
})();
