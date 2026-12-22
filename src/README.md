## 依赖

python>=3.14

pillow ([PIL Fork](https://pillow.readthedocs.io/en/stable/installation.html)) ，[fontTools](https://fonttools.readthedocs.io/en/latest/)

[rectpack](https://github.com/secnot/rectpack) （矩形装箱库，v2.3.0 起用于自动规划字库贴图布局）



## 使用方法

按照下述流程将字体改名并放于fonts文件夹内，运行即可。

默认运行：

```
python main.py
```

该模式只生成基础汉化，不包含船坞（shipworks界面）汉化

若发现输出中提示某些字符无法被指定字体绘制时，

![debug2](../Screenshots/debug2.png)

可执行带命令的运行。

```
python main.py --debug
```

以--debug 或 -d 执行，其中所有的无法被绘制的字符都将以红色方块标识（若字体支持），以便于查看字符位置及修改。字符位置按从上至下从左至右排序输出。



![debug1](../Screenshots/debug1.png)



```
python main.py --fallback
```

以--fallback 或 -f 执行，所有的无法被绘制的字符都将以红色默认字体（若字体支持），以便于查看字符位置及修改。字符位置按从上至下从左至右排序输出。

⚠️**该选项Fallback 的字体可能并不会匹配于原网格上，请尽量手动绘制。**

![fallback](../Screenshots/fallback.png)

```
python main.py --forceFallback
```

以--forceFallback 或 -ff 执行，所有的无法被绘制的字符都将以默认字体（若字体支持）绘制，字符位置按从上至下从左至右排序输出。

⚠️**该选项Fallback 的字体可能并不会匹配于原网格上，请尽量手动绘制。**

![forceFallback](../Screenshots/forceFallback.png)

上述三种参数互斥，只能选择其一运行。



```
python main.py --game-root "游戏根目录"
```

该模式生成完全汉化，包含基础汉化以及船坞（shipworks界面）汉化。具体请见[船坞与舰船部件](#船坞与舰船部件)

## 各文件含义

```
src
├───chinese_e.txt  					汉化文本（完整对话源，RADIO 电报行保留英文原文），由于本人并非文本翻译全权所有者，故不提供文本。如有需要请发送issue
├───main.py      					汉化脚本
├───shipyard.py  					船坞汉化模块（分类/码本/词组字形渲染/.fnt 补丁，由 main.py 调用）
├───README.md
│
├───files							静态依赖资产（基座/清单/差量）
│    ├───Midground2.res				延长瞄准线 res 基座（sign_arrow* 块位置由管线按装箱结果重写）
│    ├───dock_keys.json  			船坞键名清单（259 键，配合 --game-root 使用）
│    └───localized_telegram.txt		拼音电报差量（仅 #RADIO_* 行；p 变体构建时替换对应行）
│
├───UI_textures						外部完成的 UI 汉化贴图（21 个；构建安装器素材时由 prep 脚本合入 build/Media/Tex）
│
├───pics							图片文件夹，额外贴图存放位置
│    └──┬───pics.json				额外贴图参数
│      	├───Chinese_logo.png		下为额外贴图
│       ├───credits_Xchiliarch.png	
│       ├───sign_arrow.png			
│       ├───sign_arrow_ap.png
│       ├───sign_arrow_ap_low.png
│       ├───sign_arrow_lg.png
│       ├───favicon.ico
│       └───sign_arrow_lg_low.png 	 
├───build 							生成文件
|
├───packer							汉化安装器（Node CLI 交互程序，可打包为单文件 exe 或 exe+files 分离分发）
│    ├───install.mjs				安装器源码：安装/卸载/切换电报变体/装卸延长瞄准线（@clack/prompts 中文交互，Steam 目录自动检测）
│    ├───package.json				pnpm 工程；脚本：npm test（测试）/ build:exe（内嵌单文件）/ build:exe:sep（分离分发）
│    ├───scripts
│    │    ├───assemble-assets.mjs	素材合成 prep：UI_textures 合入 build/Media/Tex，并由 build 重建暂存素材（构建与测试自动调用）
│    │    ├───build-exe.mjs			单文件 exe 打包：esbuild + Node SEA（--sep 为分离模式），产物输出至 dist/
│    │    ├───inject-sea.ps1		SEA blob 注入器（Win32 UpdateResource 写入 NODE_SEA_BLOB + fuse 翻转）
│    │    ├───inject-icon.ps1		exe 图标替换器（写入 pics/favicon.ico，须在 UPX 压缩前执行）
│    │    └───dump-pe-res.mjs / dump-res.ps1		PE 资源诊断工具
│    ├───tools/make-fixture.mjs		生成模拟游戏目录（仅开发测试用）
│    └───test + testing				node:test 单元测试（29 个，npm test 自动先跑素材合成）
|
└───fonts 							字体文件夹，所需字体存储位置,请自行向其中添加所需字体。如需要构建原版汉化，请放入下述字体
     └──────fonts.json  			字体参数（格尺寸/字号/颜色/字体/bleeding/postFX，可选 cols；图集内位置由装箱自动规划）
```

vonwaonBitmap.ttf ---[凤凰点阵体16px](https://timothyqiu.itch.io/vonwaon-bitmap)

huiWenMinCho.ttf---[匯文明朝體](https://zhuanlan.zhihu.com/p/344103391)



[思源黑体](https://github.com/adobe-fonts/source-han-sans/releases/download/2.004R/SourceHanSansCN.zip)

sourceHansHeavy.ttf---思源黑体Heavy

sourceHansBold.ttf---思源黑体Bold

sourceHansRegular.ttf ---思源黑体Regular 

## json参数

![fonts](../Screenshots/fonts.png)

> **自 v2.3.0 起，字库贴图布局由 [rectpack](https://github.com/secnot/rectpack) 装箱自动规划，fonts.json / pics.json 中不再需要提供 coorX/coorY 坐标。**

fonts.json 每个字体可用字段：

| 字段 | 含义 |
| --- | --- |
| rectX / rectY | 单个字符在图集中占据的格子尺寸（px） |
| fontSize | 字体渲染字号 |
| color | 字体颜色 |
| font | fonts 文件夹内的 ttf 文件名（不含扩展名） |
| bleeding | 字形在格内的垂直上移补偿（按原公式换算） |
| postFX | 可选，描边/投影/像素加粗等后处理 |
| cols | 可选，手动固定该字体块的每行字符数；不填则按 ceil(√n) 自动取近似方形 |

pics.json 每张贴图字段：rectX / rectY（贴图尺寸）与 centerX / centerY（hotspot 锚点）。

## 溢出与多贴图

所有字体块与额外贴图先装入主图集 Static11；当实际字数增长导致 4096x4096 装不下时，
程序会自动把装不下的块拆分到后续图集（HFCN2.png、HFCN3.png……）并在 Static11.res 中
追加对应的 Texture 块（游戏原生 res 格式即支持单文件多 Texture，参见游戏自带
Media/Tex_Extra/Extra.res）。拆分发生时控制台会打印 ⚠️ 警告，请留意：

* build 目录会多出 HFCN*.png，发布安装包时必须与 Static11.png/Static11.res 一并安装到游戏 Media/Tex 目录；
* 运行结束后会打印本次生成的完整文件清单，请据此核对安装包内容。

## 船坞与舰船部件

船坞（库存、整舰参数、部件清单）界面使用游戏原生的单字节位图字体（`Media/Fnt/*.fnt`），
无法用 `{animation}` 贴图显示中文。自 v2.4.0 起，构建可把常用中文词组绘制为单个字形
（使用项目自带的思源黑体：大标题 Heavy / 粗体键名与小字号 Bold / 其余 Regular），
占用位字体 0x80–0xFE 的空闲码位（共 123 个，共用词优先复用同一码位），并把对话中
船坞键的行改写为“词组→码位字节”，同步重写对应 `.fnt` 字形度量与 Fnt2 图集
（原 vcr_30/40/14 等字形区域原样保留，词组排布在 y=800 以下的空余区域）。

启用方式（在 src 目录下，游戏目录只读）：

```
python main.py --game-root "游戏根目录"
```

* 船坞文本与主翻译同源：直接编辑 `chinese_e.txt` 中对应的键即可，键名清单见 `dock_keys.json`（共 259 键）；
* build 目录即游戏目录结构镜像：`Data/Dialogs/english.seria_enc`、`Media/Tex/Static11.png|res`、
  `Media/Fnt/*.fnt`（16 个）、`Media/Tex/Fnt1.res|Fnt2.res|Fnt2.png`——把 build 内的
  `Data` 与 `Media` 整体覆盖到游戏根目录即完成安装；
* 未提供 `--game-root` 或使用 `--no-dock` 时，船坞文本回退为 `{animation}` 贴图编码
  （enc 仍自洽，但船坞界面的显示效果未经验证）；
* 部件说明字体的词组宽度上限 196px，超限会报错提示缩短译文；新增词组超过码位容量时
  会报错提示精简或复用词组。

实机检查建议：在库存和整舰上分别查看 MR-12 火控雷达与 TC-400 燃料罐，确认名称一致、无方框；
悬停 MK-6-180 与 R-9 SPRINT 检查说明完整、数值未被遮挡；查看左侧整舰参数与底部分类。

## 电报变体与产物（v2.5.0 起）

游戏电报（无线电 UI）使用位图字体渲染，中文需以拼音显示。构建同时输出两个对话变体：

* `english_e.seria_enc`——不汉化电报版（电报保留英文原文）；
* `english_p.seria_enc`——汉化电报版（电报为拼音，内容取自 `localized_telegram.txt` 的
  `#RADIO_*` 差量行，其余与 e 变体逐行一致）。

翻译维护只需 `chinese_e.txt`（RADIO 行写英文原文）与 `localized_telegram.txt`（拼音电报行）两份文件，
不再保留两份全文。两变体的船坞词组编码完全一致。

build 目录结构（启用船坞时）：

```
build
├── Data/Dialogs/english_e.seria_enc	不汉化电报版对话
├── Data/Dialogs/english_p.seria_enc	汉化电报版对话
├── Media/Fnt/*.fnt						船坞字体 16 个
├── Media/Tex/Static11.png|res			主图集
├── Media/Tex/Fnt1.res|Fnt2.res|Fnt2.png	船坞字体图集
└── Bonus Track/Midground2.res			延长瞄准线
```

手动安装：将所选变体重命名为 `english.seria_enc` 后，与 `Media` 整体覆盖到游戏根目录；
如需延长瞄准线，再把 `Bonus Track/Midground2.res` 复制到游戏 `Media/Tex`。
