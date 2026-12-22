# HighFleet 汉化安装器

将汉化文件安装到 HighFleet 游戏目录，并支持卸载、切换电报变体、装卸延长瞄准线。

安装器采用基于 [@clack/prompts](https://github.com/bombshell-dev/clack/tree/main/packages/prompts) 的中文交互 CLI，面向普通玩家：自动检测 Steam 库中的游戏目录，覆盖前原地备份，卸载可完整还原。

![installer](../../Screenshots/installer.png)

## 功能

| 场景 | 行为 |
|---|---|
| 未安装 | 选择变体（汉化电报版 english_p / 不汉化电报版 english_e）→ 选择是否安装延长瞄准线 → 确认后安装 |
| 已安装 | 卸载汉化（保留瞄准线）/ 安装·卸载延长瞄准线 / 切换电报变体 |

- **备份**：对话文件就地 `.bak`；Media/Tex、Media/Fnt 各建 `Backup/` 文件夹。

- **R1**：卸载永不触碰 `Midground2.res.bak`（瞄准线状态推断依赖它）。

- **R2**：绝不覆盖已存在的 `.bak`（重装/升级时原版备份保持不动）。

- **卸载**：还原全部备份后，仅删除字节与素材一致且无备份的汉化新增文件；船坞字体（.fnt）不参与删除——原版必有该文件，误删会导致缺字体。

- **状态推断**：`english.seria_enc.bak` 存在即视为已安装；瞄准线已装 ⟺ `Midground2.res.bak` 存在。

```mermaid 
flowchart TD

  A["确认安装位置"]
  A -->S["检查安装状态"]
  S -->|"未安装"|Dialog1["检测到未安装汉化"]
  Dialog1 -->B["确认使用的汉化类型\n（汉化电报版/不汉化电报版）"]

  B --> C["确认是否安装bonus track(延长瞄准线)"]
  C --> D["确认安装选项"]
  D --> E["安装汉化"]
  E --> F["退出脚本"]
  
  S -->|"已安装"|Dialog2["检测到已安装汉化"]
  Dialog2 -->K1["询问目的"]
  K1 -->|"卸载汉化"|K2["卸载汉化"]
  K1 -->|"安装/卸载延长瞄准线"|K3["安装/卸载延长瞄准线"]
  K3 -->|"未安装"|K3_1["安装延长瞄准线"]
  K3 -->|"已安装"|K3_2["卸载延长瞄准线"]
  
  K1 -->|"切换汉化类型"|K4["切换汉化类型"]
  K4 -->|"汉化电报版"|K4_1["切换为未汉化版"]
  K4 -->|"未汉化电报版"|K4_2["切换为已汉化版"]
  
  K2 --> F["退出脚本"]
  K3_1 --> F
  K3_2 --> F
  K4_1 --> F
  K4_2 --> F
```

## 使用

```powershell
pnpm install          # 安装依赖
npm test              # 29 个单元测试（自动先跑素材合成，需已存在 src/build）
npm run build:exe     # 内嵌模式 → dist/HighFleet汉化安装器.exe（单文件分发）
npm run build:exe:sep # 分离模式 → dist/sep/{exe + files/}（需整体分发）
```

运行 exe 后按提示操作；直接 `node install.mjs` 亦可（开发调试）。附加参数：

- `--dry-run`：演示模式，逐条打印操作计划，不落盘
- `--check` / `--check-assets`：构建自检（SEA 状态 / 素材计数）

## 构建

```
 assemble-assets.mjs（prep）          build-exe.mjs
 src/build   ─┐                       │ 
              │                       ├─ esbuild 打包 install.mjs + @clack/prompts
 UI_textures ─┴→ files/ (暂存树) ──→  ├─ SEA assets 内嵌（sep 模式改复制到 exe 旁 files/）
                                      ├─ inject-sea.ps1 注入 blob + 翻转 fuse
                                      ├─ inject-icon.ps1 写入 favicon.ico
                                      └─ UPX 压缩 → 自检 → 清理暂存树
```

- prep 每次构建/测试时自动运行：将 `../UI_textures` 的 21 张 UI 汉化贴图合入 `../build/Media/Tex`，再从 `../build`（main.py 产物）重建暂存树；幂等。
- 素材缺失时 prep 会报错并提示先运行汉化管线 `uv run ./src/main.py --game-root <游戏根目录>`。
- exe 图标取自 `../pics/favicon.ico`；未装 UPX 时自动跳过压缩。

## 测试

`npm test` = 素材合成 + `node --test`（29 个）。fixture 由 `tools/make-fixture.mjs` 生成假游戏目录（刻意缺 Static11.png/Static12.png 以覆盖"汉化新增文件"路径）；

