<h1 align="center">游戏王大师决斗统计助手</h1>

<p align="center">
  <strong>MDTracker</strong> · Windows x64 · 简体中文 / <a href="README.en.md">English</a>
</p>

<p align="center">
  <a href="https://github.com/SaberElixis/MDTracker/releases/download/v0.3.7/MDTracker-Setup-v0.3.7-x64.exe"><strong>下载安装版</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/SaberElixis/MDTracker/releases/download/v0.3.7/MDTracker-Portable-v0.3.7-x64.exe"><strong>下载免安装版</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/SaberElixis/MDTracker/releases/tag/v0.3.7">v0.3.7 更新说明与校验文件</a>
</p>

MDTracker 从《游戏王：大师决斗》的游戏画面中识别硬币输赢、实际先后手、比赛模式和对局结果。打完一轮排位，你可以单独看今天的排名赛，比较先手和后手各打了多少局、赢了多少局。

![v0.3.7 主界面，近 7 天共 13 局，先手 5 胜 7 局、后手 3 胜 5 局，还有 1 局正在进行](docs/preview.png)

*本文截图使用演示战绩。首次启动时记录为空，识别默认关闭。*

## 开始第一局

1. **选择一个版本。** 安装版提供开始菜单入口、可选桌面快捷方式和卸载程序。免安装版双击即可运行。两者都包含 Python、MaaFramework 和识别模型，升级前请先退出旧版。
2. **在匹配前点击「开始识别」。** 打开 Steam 版游戏，进入要玩的模式详情页。首次加载模型需要一点时间，等「本局追踪」显示「窗口捕获」或「前台截图」再开始匹配。
3. **照常对局。** 助手识别到硬币或先后手后会新增一条「待结算」记录，识别到结果后更新同一行。结算画面停留两三秒有助于识别短暂提示。
4. **结束时点击「暂停识别」。** 切到浏览器会隐藏悬浮框，后台仍可能继续识别。观战或看回放前也建议暂停。

推荐 Windows 10/11 x64、16∶9 窗口或无边框窗口，分辨率至少 1280 × 720。点击主窗口或安装向导顶部的 **English** 可切换语言，助手会记住选择。界面语言可以和游戏语言不同。

## 在游戏里看战绩

| 平时显示紧凑条 | 按住 <kbd>Alt</kbd> 展开 |
| :---: | :---: |
| ![紧凑条显示标准排名、3 胜、2 负](docs/strip.png) | ![展开后显示本次运行的硬币、先后手胜率及胜负平场数](docs/overlay.png) |
| 鼠标靠近时隐去，点击可穿透到游戏。 | 查看场数和胜率，拖动面板，或开始、暂停识别。松开即收起。 |

悬浮框只在游戏位于前台时出现。它优先停靠在游戏窗口外的空白处，空间不足时贴近游戏上边缘。按住 <kbd>Alt</kbd> 拖动后，它会跟随游戏窗口移动。点击 × 会停用悬浮框，可在主窗口点击「启用悬浮框」恢复。

**悬浮框只统计本次启动以来的对局。** 暂停、切换窗口或更改筛选都不会清零。重启助手后，本次计数从零开始，历史记录仍在。

## 复盘一段时间的对局

主窗口默认显示含今天在内的近 7 个自然日。要看**本月的标准排名**，先在「战绩概览」点「本月」，再点「对局记录」表头的 **模式 ▾ → 标准排名**。概览、最近 10 局和记录列表会一起更新。选择「全部模式」即可取消模式筛选。

- **模式识别**支持标准排名、活动比赛和休闲比赛。助手会读取赛前页面的标题、赛季段位和赛事信息，开局时确定模式。旧战绩、跳过匹配页面或缺少明确依据的对局归入「未分类」，列表中显示「—」。
- **自选日期**时点一天查看单日，再点另一天选定区间，最后点击「应用」。日期按电脑本地时间计算，跨午夜结算的对局归到首次记录那天。
- **导出 CSV** 会导出全部历史，包含时间、硬币、顺序、结果和模式五列。导出语言跟随当前界面，日期和模式筛选只影响屏幕显示。

<details>
<summary>查看日期选择界面</summary>

![日期筛选窗口，可跨月选择开始和结束日期](docs/dates.png)

</details>

### 为什么有 13 局，胜率只按 12 局算？

顶部截图中有 8 胜、4 负和 1 局待结算。最后一局已经知道硬币赢了，比赛结果还没出来，所以硬币统计先更新。

| 指标 | 计算方式 | 截图中的结果 |
| --- | --- | ---: |
| 总胜率 | 胜局 ÷ 已结算对局 | 8 / 12 = 66.7% |
| 硬币胜率 | 硬币赢 ÷ 已知硬币结果 | 7 / 13 = 53.8% |
| 先手胜率 | 先手胜局 ÷ 已结算先手局 | 5 / 7 = 71.4% |
| 后手胜率 | 后手胜局 ÷ 已结算后手局 | 3 / 5 = 60.0% |

平局计入已结算场数。缺少硬币或顺序信息只影响对应指标。例如，赢得硬币后选择后手并获胜，会计入一次硬币赢和一次后手胜。助手记录实际行动顺序，无法区分主动选择和超时默认选择。

## 保存、备份与换电脑

战绩保存在本机。**点击「数据目录」就能打开正在使用的数据库文件夹。** 安装版和免安装版共用当前 Windows 账户的战绩与设置。更改程序安装目录不会移动战绩，卸载安装版也会保留战绩。

| 文件 | 默认位置 |
| --- | --- |
| 战绩数据库 | `%LOCALAPPDATA%\MDTracker\战绩.db` |
| 存储位置设置 | `%LOCALAPPDATA%\MDTracker\战绩目录.txt` |
| 语言偏好 | `%LOCALAPPDATA%\MDTracker\language.txt` |
| 识别诊断日志 | `%LOCALAPPDATA%\MDTracker\识别诊断.log` |

<details>
<summary>把战绩迁到其他磁盘</summary>

![存储设置示例，选择与当前目录不同的新目录](docs/storage.png)

选择「存储设置 → 选择文件夹 → 保存更改」。助手会复制并校验全部记录，再切换到新目录。原库保留为备份，之后的对局只写入新库。日志和偏好设置留在默认目录。

如果目标位置已有战绩库，确认后会先将它另存为带时间戳的备份。**两份战绩不会自动合并。** 如果自定义磁盘断开，请先重新连接，或在启动提示中选择已有数据库所在的目录。

</details>

<details>
<summary>备份、换电脑或从旧文件夹版升级</summary>

1. 在原电脑打开「数据目录」，记下位置。旧文件夹版的数据库也可能在启动脚本旁。
2. 在新电脑运行一次助手，打开「数据目录」，然后完全退出两边的助手。
3. 分别备份两边的数据库，再将原来的 `战绩.db` 复制到新电脑的数据目录。无需复制旧电脑的路径设置。
4. 重新打开助手，选择「全部」和「全部模式」，核对历史记录。

</details>

## 识别与排查

助手用 MaaFramework 在本机处理游戏窗口画面，不保存自动截图，不读取游戏进程内存，也不发送游戏操作。识别模式时复用已有画面。正常对局的目标采样间隔约为 0.64 秒，开局、结算和投降确认附近会短暂加快。详见[性能与测试记录](docs/performance.md)。

| 遇到的情况 | 可以怎么做 |
| --- | --- |
| 看不到悬浮框 | 确认已启用并切回游戏。移开鼠标或按住 Alt。独占全屏可能遮住悬浮框，可改用无边框窗口。 |
| 找不到某一局 | 先清除日期和模式筛选。若在开局加载失败后连续确认退回大厅，助手会撤销未成立的开局及其统计。 |
| 快速投降后结果不确定 | 助手会核对结算文字、确认按钮点击和返回大厅的画面。仅打开菜单或取消投降不会记负。相关点击位置只在内存中短暂保留。 |
| 仍然显示待结算 | 已经进场但没有可靠结算信号时，助手会保留原记录。可以在原行「补结果」，避免重复新增。 |
| 某个提示经常漏识别 | 用「检测截图」检查完整游戏截图，单图检测不会写入战绩。短暂提示、遮挡和游戏更新都可能影响识别。 |

反馈问题可到 [Issues](https://github.com/SaberElixis/MDTracker/issues) 提供助手版本、游戏语言、分辨率和出现问题的步骤。附截图或日志前，请遮住玩家名、ID 和个人路径。

## 从源码运行

使用 Windows x64 和带 Tcl/Tk 的 Python 3.12 x64。在仓库根目录打开 PowerShell，运行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

<details>
<summary>运行测试、构建 EXE 和发布</summary>

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe app.py --self-test
.\.venv\Scripts\python.exe build.py
.\.venv\Scripts\python.exe installer\build_setup.py
```

构建脚本会校验资源、打包并自检。安装包还需要 Python 3.12 的 `msilib` 和 .NET Framework 4.x 的 C# 编译器。输出在 `dist\`。发行文件未做代码签名，可运行 `Get-FileHash -Algorithm SHA256 -LiteralPath .\MDTracker-Setup-v0.3.7-x64.exe`，与同一版本的 `SHA256SUMS.txt` 对照。

在 [Build Windows EXE](https://github.com/SaberElixis/MDTracker/actions/workflows/windows.yml) 手动运行只生成构建产物。原仓库推送与程序版本一致的正式版本标签时，工作流会在测试、构建和校验通过后发布 Release。

</details>

## 许可与致谢

项目代码采用 [Apache License 2.0](LICENSE)。感谢 [MaaFramework](https://github.com/MaaXYZ/MaaFramework)、MaaCommonAssets、PaddleOCR 和 MasterDuelCoin。组件、模型、模板与图标的来源和许可见[第三方声明](licenses/NOTICE.md)。

本项目为非官方工具，与 KONAMI 无关联。游戏名称、商标和原始美术归相应权利人所有。
