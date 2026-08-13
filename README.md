# Battlegrounds Companion

一个专注于炉石传说酒馆战棋的本地记牌器：在 Hearthstone 游戏窗口两侧显示点击穿透的局内覆盖层，实时读取 `Power.log`，记录本局见过的随从，并保留版本卡池浏览和可复现的本地近似胜率模拟。

> 这是受 [HearthSim/HSTracker](https://github.com/HearthSim/HSTracker) 启发的独立实现，不是 fork，也不包含 BobsBuddy。场面来自 `Power.log`；“本局可用种族”通过 HSTracker 使用的 HearthMirror 框架只读获取。项目不注入或修改游戏，不上传账户或对局数据。

## 当前功能

- Hearthstone 位于前台时自动显示透明、置顶、点击穿透的局内覆盖层；
- 覆盖层自动跟随游戏窗口的位置、大小、显示器和全屏空间；
- 局内右侧按 1–6 本切换本局单人随从池，读取失败时保持上一局卡池，顶部显示当前战斗近似胜/平/负；
- 鼠标悬停游戏左侧其他玩家头像时，顶部显示该玩家最近一次可见场面；
- 随从池使用横向卡图，悬停池内或对手随从时同时展示普通卡面，以及由金色实体原画、HSTracker premium 边框/属性层和准确金色数值本地合成的金色随从；
- 自动寻找 `/Applications/Hearthstone/Logs/Hearthstone_*/Power.log` 并持续读取新增内容；
- 解析 `CREATE_GAME`、`FULL_ENTITY`、`SHOW_ENTITY`、`CHANGE_ENTITY` 和 `TAG_CHANGE`；
- 显示本方场面、动态攻击/生命、关键词和本局已见池内随从；
- 展示 Hearthstone build `248348` 加当前 tag overrides 后的 272 张池内随从（单人界面排除 28 张双打专属牌），可按名称、卡牌 ID、等级和种族搜索；
- 将日志识别的场面复制到胜率模拟器；
- 对 Skipper 强制重连产生的新 `CREATE_GAME` 快照做原子化重建，不复用旧实体 ID；
- 本地运行带固定随机种子的蒙特卡洛模拟，输出胜/平/负、迭代次数、机制覆盖率和未支持卡牌；
- 只监听 `127.0.0.1`，运行时不依赖网络服务。

## 快速开始

### 直接安装 App（推荐）

1. 在 [Releases](https://github.com/an-stu/battlegrounds_companion/releases) 下载最新的 `macos-arm64.zip`；
2. 解压后将 `Battlegrounds Companion.app` 拖入 `/Applications`；
3. 双击“酒馆战棋助手”。应用会自动打开原生窗口并读取最新的 `Power.log`；
4. 启动 Hearthstone 并进入酒馆战棋。游戏位于前台时，记牌覆盖层会自动显示在窗口两侧。

主覆盖层不会接收鼠标事件，不会挡住游戏点击。把鼠标移到右侧 `1本–6本` 标签上即可换页；右栏左侧中部的 `›` 小按钮是唯一会接收点击的位置，用于收起右栏，收起后用贴在游戏右边缘的 `‹` 按钮重新展开。收起状态会自动记忆。移到左侧玩家头像可查看其最近一次交战时可见的场面。没有交战过的对手不会凭空显示隐藏信息。切换到其他 App 时覆盖层自动隐藏；关闭助手主窗口不会停止记牌。可在菜单栏“酒馆战棋助手 → 显示局内覆盖层”中随时开关，也可按 `⌘2` 切换。

本应用不申请辅助功能、屏幕录制或管理员权限，正常使用不会要求输入系统密码。首次启动时 macOS 可能只会针对未公证应用显示一次安全确认。

Release 内置当前单人卡池的 244 份缩略图、普通卡面和金色实体原画，共 732 份卡牌资源，另内置 premium 边框、属性与关键字叠层，局内首次显示不需要联网。版本更新后缺失的新卡仍可按需从 HearthstoneJSON 下载到 `~/Library/Caches/Battlegrounds Companion/card-images/`。

发布包内置 Python 运行时，不需要安装 Python、Xcode、Node、Qt 或 Clash。当前包支持 Apple Silicon（M1/M2/M3/M4 等），最低 macOS 13。

当前使用 ad-hoc 签名而非 Apple Developer ID 公证。若 macOS 第一次阻止打开，请进入“系统设置 → 隐私与安全”确认打开；或在 Finder 中按住 Control 点击应用，选择“打开”。

诊断日志位于：

```text
~/Library/Logs/Battlegrounds Companion/app.log
```

### 从源码运行

源码模式要求 Python 3.11 或更高版本：

```bash
git clone https://github.com/an-stu/battlegrounds_companion.git
cd battlegrounds_companion
python3 -m bg_companion.cli serve
```

浏览器会打开 [http://127.0.0.1:8765](http://127.0.0.1:8765)。建议在启动炉石前运行，已经开局时启动也会从当前日志头部重建状态。

如未找到日志，确认以下配置存在：

```text
~/Library/Preferences/Blizzard/Hearthstone/log.config
```

至少需要：

```ini
[Power]
LogLevel=1
FilePrinting=true
ConsolePrinting=false
ScreenPrinting=false
Verbose=true
```

其他命令：

```bash
# 将最新 Power.log 解析为 JSON
python3 -m bg_companion.cli inspect

# 搜索当前卡池
python3 -m bg_companion.cli cards 地卜师 --tier 1

# 指定日志或端口
python3 -m bg_companion.cli serve --log /path/to/Power.log --port 8765

# 运行测试
python3 -m unittest discover -s tests -v

# 构建自包含 macOS App（维护者；需要 Apple Silicon Homebrew Python 3.14）
./tools/build_macos_app.sh
```

## 胜率代表什么

胜率页计算的是本地战斗模拟结果，不是 HSReplay 的历史环境统计，也不是 BobsBuddy 的完整实现。

当前引擎支持：

- 基础攻击顺序和随机目标；
- 嘲讽；
- 圣盾；
- 剧毒/烈毒；
- 风怒/超级风怒；
- 复生。

亡语召唤、战斗开始时效果、复仇、相邻攻击、复杂英雄技能、饰品和具体卡牌脚本仍需逐张实现。输入包含这些效果时，界面会显示“近似结果”、机制覆盖率以及未支持卡牌。完整 BobsBuddy 引擎并不在 HSTracker GitHub 仓库源码中，而是构建时下载的预编译组件，因此本项目不会声称与其数值等价。

## 卡牌与环境数据

内置卡池由 [`HearthSim/hsdata`](https://github.com/HearthSim/hsdata) 的 `CardDefs.xml` build `248348` 机械筛选，并应用 HSReplay 公共 `tag_overrides` 端点的当前热修（`囤食土狼`移出、`火花破坏机`改为 5 本）。具体来源记录在 [`data/source.json`](data/source.json)。源码仓库不提交图片二进制，Release App 内置当前单人卡池图片。

重新生成卡池：

```bash
git clone --filter=blob:none --no-checkout https://github.com/HearthSim/hsdata.git /tmp/hsdata
git -C /tmp/hsdata checkout 248348 -- CardDefs.xml
curl -o /tmp/tag_overrides.json https://hsreplay.net/api/v1/battlegrounds/tag_overrides/
python3 tools/build_card_pool.py /tmp/hsdata/CardDefs.xml data/battlegrounds_cards.json --overrides /tmp/tag_overrides.json
python3 tools/download_card_images.py
```

用户还建议了以下候选数据源：

- [GamerHub 酒馆战棋卡牌](https://battlegrounds.gamerhub.cn/cards)：中文卡牌、英雄、饰品和机制资料；
- [HSReplay Battlegrounds](https://hsreplay.net/zh-hans/battlegrounds/)：英雄、阵容和分段环境统计。

当前只使用 HSReplay 的公开卡牌标签热修端点，不读取订阅统计；GamerHub 仅用于人工交叉核对。未来接入环境统计前仍需检查服务条款、缓存许可和订阅权限；网站统计必须单独标注来源和样本，不能与本地战斗模拟混为一谈。

## 隐私和安全

- 默认只绑定本机回环地址 `127.0.0.1`；
- 不上传 `Power.log`；
- Release 卡图已内置；只在新版本图片缺失时请求 HearthstoneJSON，并可读取 HSReplay 公共卡牌标签热修；
- 不保存 Battle.net 账户 ID；网页 API 只输出解析后的战棋状态；
- HearthMirror 只读获取本局 5 个可用种族并写入本地上一局缓存；读取失败不弹密码，继续显示上一局；
- 不修改或注入炉石，也不控制游戏网络连接。

## 与 HearthStone-Skipper 兼容

本项目按与 [`an-stu/hearthstone_skipper`](https://github.com/an-stu/hearthstone_skipper) 同时运行设计，并在发布前做兼容回归：

- Skipper 读取 `GameNetLogger.log` 来识别真实对局 socket；本项目读取 `Power.log` 重建实体，并通过 HearthMirror 只读获取种族，两者不争抢文件状态；
- 本项目以只读、短生命周期文件句柄读取日志，不截断、不重命名、不写入 Hearthstone 日志目录；
- 本项目不调用 `pfctl`、不启动特权 helper、不修改 socket，也不占用 Skipper 的任何 IPC；
- Web 服务只绑定 `127.0.0.1:8765`，与游戏、Battle.net 和 Skipper 无网络路径重叠；
- Skipper 拔线重连后，炉石会在 `Power.log` 输出新的完整 `PowerTaskList CREATE_GAME` 快照。本项目丢弃旧实体并从新快照重建，避免沿用失效的 `playerEntity`；
- 同一批新日志在状态锁内完成解析，网页不会在清空和重建之间读取半更新的 Python 状态。

兼容只意味着两个程序不会互相干扰，并能从日志层面恢复；它不能改变炉石自身偶发的 30 秒重连退避，也不能保证其他第三方跟踪器在强制重连后正确恢复。

日志本身可能包含玩家名和 Battle.net 数字标识。提交 issue 前请只提供最小复现片段并自行脱敏。

## 项目结构

```text
bg_companion/
  powerlog.py   # 日志状态机
  tracker.py    # 实时文件跟踪
  card_db.py    # 本地卡池索引
  simulator.py  # 可复现的近似战斗模拟
  server.py     # 仅本机 HTTP API
macos/          # 原生 AppKit 启动器和游戏窗口跟随覆盖层
web/            # 主仪表盘与点击穿透局内覆盖层
data/           # 精简卡池与来源信息
tools/          # 数据生成工具
tests/          # 解析与模拟测试
```

## 路线图

1. 保存多局历史、英雄、名次和每轮对手快照；
2. 为常见池内随从逐张实现战斗脚本并增加黄金版本；
3. 增加战斗录像回放和模拟差异验证；
4. 提供 Developer ID 签名与公证版本；
5. 在获得明确许可后增加可选的中文资料或环境统计适配器。

## 许可证与声明

源代码使用 MIT License。第三方来源和版权说明见 [`THIRD_PARTY.md`](THIRD_PARTY.md)。Hearthstone 及其卡牌名称、描述和游戏数据归 Blizzard Entertainment 所有。本项目与 Blizzard、HearthSim、HSTracker 和 HSReplay.net 均无隶属或认可关系。
