# Battlegrounds Companion

一个专注于炉石传说酒馆战棋的本地助手：实时读取 `Power.log`，记录本局见过的随从，浏览当前数据版本的卡池，并使用透明、可复现的本地蒙特卡洛模拟估算战斗胜率。

> 这是受 [HearthSim/HSTracker](https://github.com/HearthSim/HSTracker) 启发的独立实现，不是 fork，也不包含 HSTracker 或 BobsBuddy 二进制。项目只使用炉石写入本机的日志，不注入游戏、不读取进程内存、不上传账户或对局数据。

## 当前功能

- 自动寻找 `/Applications/Hearthstone/Logs/Hearthstone_*/Power.log` 并持续读取新增内容；
- 解析 `CREATE_GAME`、`FULL_ENTITY`、`SHOW_ENTITY`、`CHANGE_ENTITY` 和 `TAG_CHANGE`；
- 显示本方场面、动态攻击/生命、关键词和本局已见池内随从；
- 展示 Hearthstone build `248348` 的 273 张池内随从，可按名称、卡牌 ID、等级和种族搜索；
- 将日志识别的场面复制到胜率模拟器；
- 对 Skipper 强制重连产生的新 `CREATE_GAME` 快照做原子化重建，不复用旧实体 ID；
- 本地运行带固定随机种子的蒙特卡洛模拟，输出胜/平/负、迭代次数、机制覆盖率和未支持卡牌；
- 只监听 `127.0.0.1`，运行时不依赖网络服务。

## 快速开始

要求 macOS 和 Python 3.11 或更高版本，不需要 Xcode、Node、Qt 或 Clash。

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

内置卡池由 [`HearthSim/hsdata`](https://github.com/HearthSim/hsdata) 的 `CardDefs.xml` build `248348` 机械筛选生成，具体来源提交记录在 [`data/source.json`](data/source.json)。仓库不包含卡图。

重新生成卡池：

```bash
git clone --filter=blob:none --no-checkout https://github.com/HearthSim/hsdata.git /tmp/hsdata
git -C /tmp/hsdata checkout 248348 -- CardDefs.xml
python3 tools/build_card_pool.py /tmp/hsdata/CardDefs.xml data/battlegrounds_cards.json
```

用户还建议了以下候选数据源：

- [GamerHub 酒馆战棋卡牌](https://battlegrounds.gamerhub.cn/cards)：中文卡牌、英雄、饰品和机制资料；
- [HSReplay Battlegrounds](https://hsreplay.net/zh-hans/battlegrounds/)：英雄、阵容和分段环境统计。

当前仓库没有访问或抓取这两个站点，因为本次开发的网络范围被限定为 GitHub。未来接入前还需要检查其服务条款、版权、公开接口、缓存许可和订阅权限。若合法接入，网站环境统计必须单独标注来源、采样时间、地区、分段和样本量，不能与本地战斗模拟的“胜率”混为一谈，也不会绕过登录或付费限制。

## 隐私和安全

- 默认只绑定本机回环地址 `127.0.0.1`；
- 不上传 `Power.log`；
- 不调用 HSReplay、GamerHub 或其他远程 API；
- 不保存 Battle.net 账户 ID；网页 API 只输出解析后的战棋状态；
- 不修改炉石、不注入进程，也不控制网络连接。

## 与 HearthStone-Skipper 兼容

本项目按与 [`an-stu/hearthstone_skipper`](https://github.com/an-stu/hearthstone_skipper) 同时运行设计，并在发布前做兼容回归：

- Skipper 读取 `GameNetLogger.log` 来识别真实对局 socket；本项目只读取 `Power.log` 来重建战棋实体，两者不争抢同一个文件状态；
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
web/            # 无框架网页仪表盘
data/           # 精简卡池与来源信息
tools/          # 数据生成工具
tests/          # 解析与模拟测试
```

## 路线图

1. 保存多局历史、英雄、名次和每轮对手快照；
2. 为常见池内随从逐张实现战斗脚本并增加黄金版本；
3. 增加战斗录像回放和模拟差异验证；
4. 提供签名、公证的原生 macOS `.app` 包；
5. 在获得明确许可后增加可选的中文资料或环境统计适配器。

## 许可证与声明

源代码使用 MIT License。第三方来源和版权说明见 [`THIRD_PARTY.md`](THIRD_PARTY.md)。Hearthstone 及其卡牌名称、描述和游戏数据归 Blizzard Entertainment 所有。本项目与 Blizzard、HearthSim、HSTracker 和 HSReplay.net 均无隶属或认可关系。
