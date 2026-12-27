# 低处的微光｜王晰人物资料馆 · Wang Xi / Elvis Wang Digital Archive

**在线站点：https://wx409.github.io**

本馆是独立的非官方数字档案，围绕华语流行男低音歌手王晰（Wang Xi / Elvis Wang），整理作品、演出、访谈和有来源的听赏线索。从一首歌走向听得见、查得到、可纠错的艺术生涯记录。公开资料与编辑判断分开，来源及引用边界可查。

Independent, unofficial reference archive for Chinese bass-voice pop singer Wang Xi (Elvis Wang), with concert setlists, discography, contextual sources and listening notes. See the source and correction policy before quoting.

## 先看这几页

| 页面 | 内容 |
|---|---|
| [首页](https://wx409.github.io/) | 低处的微光：人物资料馆正式入口 |
| [作品](https://wx409.github.io/discography.html) | 发行作品、版本与官方渠道 |
| [现场与巡演](https://wx409.github.io/vnext/career.html) | 进入六轮巡演的逐场记录 |
| [完整歌单索引](https://wx409.github.io/live/setlists.html) | 66场有歌单活动：59场巡演、5场签唱会、2场其他活动；题录及现场备注须区分 |
| [听赏栏目](https://wx409.github.io/listen.html) | 从具体作品着手，明确证据和未复听边界 |
| [研究索引](https://wx409.github.io/research.html) | 文献与数据证据 |
| [听众之声](https://wx409.github.io/voices.html) | 听众评论语料，不作专业共识 |
| [现场实录](https://wx409.github.io/live-reviews.html) | 逐场反馈与出处索引 |
| [声学 v1.0 严格限用版](https://wx409.github.io/acoustic-v1.html) | 两项短时音高候选事件；旧极值与聚合指标已撤回或冻结，不构成完整音域测定 |
| [引用与数据政策](https://wx409.github.io/policy.html) | 口径、资料边界、纠错规则 |

## 数据与方法

- 公开数据层：`data/`（音域、现场、指数基线、口径登记表、llms.txt）
- 口径字典：`data/calibers.md`（引用任何数字前先查）
- 现行声学证据：torchcrepe 基于分离人声检测；仅收录两项短时候选，不确认最低/最高音、最高稳定音或现场音域极值。详见 [v1.0严格限用版](https://wx409.github.io/acoustic-v1.html) 与 `data/acoustic_usable_v1.json`；旧YIN管线仅历史，不作现行证据。
- 站内搜索与问答：`/search.html`

## 更新方式

- 每日：指数大屏、官方发布扫描、观众反馈、评论补采、热点雷达
- 每日 22:30：网易云/汽水平台官方互动快照（`project_b/daily_platform_metrics.py`）
- 每月 1 日 10:25：四平台歌曲目录刷新（`project_b/monthly_platform_refresh.py`）
- 大屏总览区：`#overviewMerged` 分 A QQ收听与当月榜单 / B 多平台曲库覆盖（不是热度）/ C 平台互动快照；展板 `dashboard/analysis-board.html` 为静态页并受 `auto_deploy` 保护
- 本地全量档案：全部采集行（非 Top10）；维护者路径速查见 `docs/平台数据与看板_路径速查_20261219.md` 与 `AGENTS.md` §16–§17
- 回归审计：`project_b/audit_dashboard_regression.py` 已挂入 `deploy_all.py` 关键步骤， protects A/B/C layout / static board / generator protection / old caveat cleanup
- 每次部署：导航/口径/结构化数据/线上核验自动跑
- 运维命令：`操作中心.bat`（GBK 编码；Y 组含平台目录、每日/月度快照、百科抓取）

## 注意事项

- `.env` / `secrets.bat` / cookie / 音频文件不入 git
- 公开 JSON 不含本地绝对路径
- 音视频仅本地研究，不二次分发
