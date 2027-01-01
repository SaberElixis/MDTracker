# 第三方组件与素材

应用与 KONAMI 无关联。游戏名称、商标及原始画面归相应权利人所有。未包含对局录像、音乐、游戏客户端或测试用实战截图。

| 组件 | 来源与说明 |
| --- | --- |
| MaaFramework 6.0.0 | [上游源代码](https://github.com/MaaXYZ/MaaFramework/tree/v6.0.0) · [PyPI 发行包](https://pypi.org/project/MaaFw/6.0.0/) · LGPL v3，原始 DLL 动态加载。许可见 maafw 目录及 GPL-3.0.txt。 |
| PP-OCRv5 中文移动模型 | [MaaCommonAssets](https://github.com/MaaXYZ/MaaCommonAssets/tree/main/OCR/ppocr_v5/zh_cn) 的 det.onnx、rec.onnx 和 keys.txt。上游 [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)。 |
| 硬币模板 | [MasterDuelCoin](https://github.com/konipabai/MasterDuelCoin) 的 headCoin.png 与 tailCoin.png。项目版权声明见 Coin-LICENSE.txt。 |
| Python、Tcl/Tk、NumPy、OpenCV、Pillow、StrEnum、ONNX Runtime、PyInstaller | 许可证和第三方声明见本目录下各组件文件。 |

在应用内点击「数据目录」，可在 licenses 子目录中查看随本版本分发的声明。要替换 MaaFramework，可以在源码构建环境中替换该包或 maa/bin 下的兼容 DLL，再执行 python build.py 重新打包。应用未限制对这些库的修改或为调试相关修改而进行的逆向工程。

应用图标使用「元素－英雄 闪耀新宇翼人」卡图，保留原画并进行缩放、圆角裁切及格式转换。[角色资料](https://www.db.yugioh-card.com/yugiohdb/card_search.action?cid=17443&ope=2&request_locale=cn) · [图像来源](https://www.zerochan.net/3777385)。角色与原始美术的权利归相应权利人。

