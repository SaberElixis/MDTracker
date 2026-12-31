## 游戏王大师决斗统计助手 v0.3.5 · Windows x64

### 简体中文与 English

- 主窗口顶部点击 **English** 切换英文，点击 **简体中文** 切回。安装向导也支持语言切换，程序会记住你的选择。
- 悬浮框、日期筛选、记录编辑、存储设置和 CSV 导出同步切换语言。保留原有战绩、当前对局和筛选条件。

### 同步包含 v0.3.4 的快速投降与开局退回修复

- 在游戏前台操作设置和投降弹窗时短暂加快采样，增加对双方投降结果文字的识别。确认按钮点击与连续返回大厅的画面可以辅助判定己方投降。
- 单独打开投降菜单或点击取消不会记负。仅在本机内存中短暂核对相关点击，不保存鼠标位置或截图。
- 选完硬币后遭遇网络异常或游戏无响应，助手会等待恢复。若没有进场证据且连续确认已退回大厅、匹配或标题界面，助手会归档这次未成立的开局，撤销待结算状态及对应统计。
- 保留已结算和用户手动修正的记录。普通对局仍按约 0.64 秒的目标间隔采样。

### 下载与升级

下载 **MDTracker-Setup-v0.3.5-x64.exe** 安装，或选择 **MDTracker-Portable-v0.3.5-x64.exe** 直接运行。两者无需另装 Python 或下载识别模型。程序未签名，可使用 **SHA256SUMS.txt** 核对。请退出旧版再运行新版，安装版和免安装单文件版共用存储设置，默认使用 `%LOCALAPPDATA%\MDTracker\战绩.db`。安装目录默认是 `%LOCALAPPDATA%\Programs\MDTracker`。卸载保留战绩，换电脑需要手动复制数据库。文件夹版用户升级前请备份战绩库，并参照 README 迁移。

每次启动默认关闭识别。开始匹配前点击「开始识别」。切换窗口只控制悬浮框显示，如需停止自动截图请点击「暂停识别」。CSV 导出保留全部历史。

### 已知限制

建议使用 Steam 版游戏，16:9 窗口化或无边框窗口。独占全屏可能遮挡悬浮框。短暂结算提示或界面变化可能导致漏识别，可在原记录点击「补结果」。本版已通过自动化测试和模拟战绩界面检查，尚未验证完整实战准确率。

非官方项目，与 KONAMI 无关联。素材和第三方组件来源见仓库的 `licenses/NOTICE.md`。

---

## Master Duel Tracker v0.3.5 · Windows x64

Choose **MDTracker-Setup-v0.3.5-x64.exe** for installation or **MDTracker-Portable-v0.3.5-x64.exe** to run directly. Both include the OCR models. Close the previous version first. The builds are unsigned. Compare the SHA-256 of your download with **SHA256SUMS.txt**.

- Click **English** at the top of the installer or the main window. Your language choice is shared by both editions. The overlay, date picker, history editor, storage settings and CSV export follow your choice.
- Includes the v0.3.4 fixes for quick surrenders and interrupted openings. The tracker briefly samples faster around surrender confirmation. A failed start is removed from pending totals only after a confirmed return with no evidence of play.
- Tracking starts off. Click **Start** before matchmaking. Use a windowed or borderless 16:9 game for best results. Some transitions can still be missed.

[English guide](https://github.com/SaberElixis/MDTracker/blob/v0.3.5/README.en.md) · Unofficial project, unaffiliated with KONAMI.
