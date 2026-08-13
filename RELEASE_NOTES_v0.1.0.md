# Battlegrounds Companion v0.1.0

首个可直接安装的 Apple Silicon macOS 测试版。

## 功能

- 原生 AppKit + WebKit 窗口，双击即可启动；
- 游戏位于前台时自动显示透明、置顶、点击穿透的局内记牌覆盖层；
- 覆盖层跟随 Hearthstone 窗口和显示器，切换到其他 App 后自动隐藏；
- 局内右侧显示按 1–6 本切换的本局单人随从池；HearthMirror 读取失败时保持上一局卡池；
- 顶部显示当前战斗近似胜/平/负，悬停左侧玩家头像时显示其最近一次可见场面；
- 无需辅助功能、屏幕录制或管理员权限；
- 安装包内置 Python 运行时，无需用户安装 Python 或使用终端；
- 自动读取最新 Hearthstone `Power.log`；
- 显示当前本方场面、本局已见随从和应用当前热修后的 272 张中文版本卡池；
- 内置当前单人卡池 732 份图片资源，局内卡图无需临时下载；
- 提供带随机种子、机制覆盖率和未支持卡牌提示的本地近似胜率模拟；
- 强制重连后根据新的 `CREATE_GAME` 完整快照重建战局状态；
- 与 HearthStone-Skipper 并行运行：不使用 PF、不控制 socket、不写入炉石日志。

## 系统要求

- Apple Silicon（arm64）Mac；
- macOS 13 或更高版本；
- 当前采用 ad-hoc 签名，尚未进行 Apple Developer ID 公证。

## 已知限制

- 当前胜率引擎支持基础攻击、嘲讽、圣盾、剧毒/烈毒、风怒/超级风怒和复生；复杂卡牌脚本仍会标记为近似结果；
- 当前不接入 GamerHub 或 HSReplay 在线数据；
- 部分 36.2 新金卡尚无 HearthstoneJSON 完整卡面时使用官方金色原画；
- 对手面板只显示实际交战时日志可见的最近场面，不读取未公开信息；
- 仅构建 Apple Silicon 版本。
