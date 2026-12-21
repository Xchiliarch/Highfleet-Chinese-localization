## 依赖

python>=3.8

pillow ([PIL Fork](https://pillow.readthedocs.io/en/stable/installation.html)) ，[fontTools](https://fonttools.readthedocs.io/en/latest/)

[rectpack](https://github.com/secnot/rectpack) （矩形装箱库，v2.3.0 起用于自动规划字库贴图布局）



## 使用方法

按照下述流程将字体改名并放于fonts文件夹内，运行即可。

默认运行：

```
python main.py
```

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



## 各文件含义

```
src
├───chinese.txt  					汉化文本，由于本人并非文本翻译全权所有者，故不提供文本。如有需要请进群了解
├───main.py      					汉化脚本
├───README.md
│
├───pics							图片文件夹，额外贴图存放位置
│    └──┬───pics.json				额外贴图参数
│      	├───Chinese_logo.png		下为额外贴图
│       ├───credits_Xchiliarch.png	
│       ├───sign_arrow.png			
│       ├───sign_arrow_ap.png
│       ├───sign_arrow_ap_low.png
│       ├───sign_arrow_lg.png
│       └───sign_arrow_lg_low.png 	 					
├───build 							生成文件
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

自 v2.3.0 起，字库贴图布局由 [rectpack](https://github.com/secnot/rectpack) 装箱自动规划，fonts.json / pics.json 中不再需要 coorX/coorY 坐标。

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
