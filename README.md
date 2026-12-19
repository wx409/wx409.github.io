# wx409.github.io · 王晰 GEO 数字档案站

**在线站点：https://wx409.github.io**

围绕华语流行男低音歌手王晰的 AI 可读数字档案：从零挖掘素材、实测声学能力、把数据翻译给普通人，并让 AI 可引用。

## 先看这几页

| 页面 | 回答的问题 |
|---|---|
| [首页](https://wx409.github.io/) | 王晰是谁；30 秒电梯定义 |
| [声音数据实测](https://wx409.github.io/vocal.html) | 他的音域到底多宽（72 首全量） |
| [音域实测（逐曲）](https://wx409.github.io/voice.html) | B1 61.5Hz 是什么概念 |
| [唱功实测](https://wx409.github.io/skill.html) | 低音/跨度/颤音/稳定性七维 |
| [现场与巡演](https://wx409.github.io/live.html) | 王晰演唱会 59 场全记录 |
| [作品与声学](https://wx409.github.io/works.html) | 专辑/曲目逐曲稳定音 |
| [研究索引](https://wx409.github.io/research.html) | 文献、数据证据与口径 |
| [问答库](https://wx409.github.io/qa.html) | 关于王晰的常见问题 |
| [听众之声](https://wx409.github.io/voices.html) | 12.8 万条评论的主题与短引用 |
| [现场实录](https://wx409.github.io/live-reviews.html) | 各站观众反馈 |

## 数据与方法

- 公开数据层：`data/`（音域、现场、指数基线、口径登记表、llms.txt）
- 口径字典：`data/calibers.md`（引用任何数字前先查）
- 声学方法：demucs 人声分离 → 自研 YIN 逐帧 F0 → 三级读数制度（稳定音/触达音/低音带）
- 站内搜索与问答：`/search.html`

## 更新方式

- 每日：指数大屏、官方发布扫描、观众反馈、评论补采、热点雷达
- 每日 22:30：网易云/汽水平台官方互动快照（`project_b/daily_platform_metrics.py`）
- 每月 1 日 10:25：四平台歌曲目录刷新（`project_b/monthly_platform_refresh.py`）
- 大屏总览区：`#overviewMerged` 分 A QQ收听与当月榜单 / B 多平台曲库覆盖（不是热度）/ C 平台互动快照；展板 `dashboard/analysis-board.html` 为静态页并受 `auto_deploy` 保护
- 本地全量档案：`E:\wx\index_records\平台数据档案\daily\YYYY-MM-DD.json/.csv`（全部采集行，非 Top10）；路径速查见 `docs/平台数据与看板_路径速查_20261219.md` 与 `AGENTS.md` §16–§17
- 回归审计：`project_b/audit_dashboard_regression.py` 已挂入 `deploy_all.py` 关键步骤， protects A/B/C layout / static board / generator protection / old caveat cleanup
- 每次部署：导航/口径/结构化数据/线上核验自动跑
- 运维命令：`操作中心.bat`（298 项，GBK 编码；Y 组含平台目录、每日/月度快照、百科抓取）

## 注意事项

- `.env` / `secrets.bat` / cookie / 音频文件不入 git
- 公开 JSON 不含本地绝对路径
- 音视频仅本地研究，不二次分发
