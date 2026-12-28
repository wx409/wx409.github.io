# 王晰数字图书馆 — 项目上下文

> 每次会话先读本文件（&lt;150 行）。它替代「每次重新解释背景」。
> 站点：https://wx409.github.io ｜ 仓库：D:\wx409.github.io ｜ 事实源入口：`E:\wx\论文素材_王晰作传\原始材料总索引_v1.md`
>
> **当前交接：`docs\交接_20261206_当晚.md`**（2026-12-06 晚）。先读它，再读本文件。

## 一、项目是什么

王晰（华语流行男低音 / Bass-baritone）的 **AI 可读知识库 + 传记素材库**。

他不红、没有媒体吹、没有权威人士表扬，现成材料少。所以站的职责是四件事：
**从零挖掘素材 → 实测挖能力 → 把复杂数据翻译给普通人 → 让 AI 可引用**，最终为传记提供可验证骨架。

**价值判断的唯一尺子：可信、可查、可引用。不是"好看"。**

### 三套数据 × 三类声音素材（交叉 = 传记三条主线）

| 数据层 | 回答 | 状态 |
|---|---|---|
| 声学实测 | 他能做到什么 | 核心已建成（72 曲录音室全量 + 现场双层 + 动态范围第一批） |
| QQ音乐指数 | 他被市场怎么对待 | 1,350 天数据在，**尚未与声学交叉** |
| 微博文本 | 他是什么状态、怎么表达 | 个人微博已有；**少城 800 帖已于 2026-11-15 入库** |

声音素材：**全链路已完成**（下载 **157 件 / 1.16 GB**｜转写 **157 篇 / 171,098 字 / 926.1 分钟**｜
11 系列覆盖 2016–2026｜并入知识库 + 站内呈现 + 主题/情感/时间线分析）
｜巡演 Talk（六巡广州已做；一巡待指定场次）｜杂志采访（散乱待建索引）

传记三条主线：**能力-市场线**（唱得好，市场看见了吗？）｜**市场-情绪线**（他如何面对被看见/不被看见）｜**情绪-能力线**（状态如何影响声音）

## 二、核心原则（不可违背）

1. **不写死数字**：动态数值由脚本计算注入；禁止手写统计数字进 HTML/JSON/llms.txt。
2. **口径缺了就报错，不许兜底**（uild_compact.py 的 cal() 已改为严格模式：口径登记表缺项直接 SystemExit，禁止用旧数字生成页面）。
3. **单一事实源**：`dashboard/dashboard_data.json` 是数据出口；基线以 `compute_baseline_v1.py` 为准；
   音域以 `generate_vocal.py` 为准；`data/calibers.md` 是数字字典（引用前必查，当前 86 项口径，以 `calibers.json` 的 count 为准）。
4. **完整档案页是内容源，不删内容、不删表格**。它们不占主导航位，但**仍对外可见、仍被收录、仍推送**。
4. **诚实披露**：缺失标「待补」，不确定标「待核」，**绝不伪造**。外部读数标来源与方法状态。
5. **过程稿不上线**：全站不得出现「旧口径/已作废/结论修正/瞬时最低」，版本谱系只留 JSON-LD `isBasedOn`。
6. 遇到不确定：**暂停并询问，不自行猜测**。

7. **曲名统一（防统计漏算）**：一切曲名匹配/统计先过 `project_b/song_names.py` 的 `canon()`；
   规范名与别名表见 `data/song_aliases.json`（`canonical` 段优先，如 `Bésame Mucho`）。
   同一首歌的多写法（`(Live)` 后缀、重音、大小写、空格）会拆散统计 → 新增数据后跑 **操作中心 197** 统一、**196** 审计。
   **只改曲名字段/键/实体 ID；不改微博正文、证据引用与文件名镜像。**

## 三、仓库结构

- **全平台语料库（本地全文搜索）**：`data/corpus/corpus.db`（去重 **6,616 条**：微博 5,644 含少城 800 / 百家号 619 / 抖音 183 / 小红书 129 / 快手 40 / 声音节目 1）；
  建库 `project_b\corpus_build.py`、检索 `corpus_search.py`、转写 `corpus_transcribe.py`（本地 faster-whisper，**唱段必须关 VAD**）
- **GEO 内容层**：`/quotes.html`（278 条金句，198 带时间码）、`data/tavern_citable.json`、106 期小酒馆实体页（金句+时间码+可引用结论）
- **本地数据地图**：`docs/本地数据地图.md`（换会话先读）

- **对外主入口 8 个公开页**：`index.html` `works.html` `live.html` `vocal.html` `history.html`
  `research.html` `community.html`（精简版 7 页）+ `qa.html`（问答库 102 条实质问答，**已按方案 A 扶正为第 8 个公开页**）
- **完整档案页 26 个**：`index,follow`、在 sitemap、推送 IndexNow，**只在底部全站索引有入口**
  （`voice/stage/skill/academic/dashboard/live-reviews/discography/songs/timeline/…`）
- **私密/实验区（noindex，不推送）**：`archive-index.html`（完整档案索引）、`kb-semantic.html`、
  `debate/`（争议案例）、`search.html`（工具页）
- **查询与问答只有一个入口**：`search.html`（搜索 + 问答助手 + 数据集直查）。问答引擎 `qa_engine.js`
  在页面内自备 `<div id="qaInline">` 时**内嵌渲染、不再生成右下角浮动窗**；其余页面一律不挂助手，
  统一走底部「🔎 查询与问答」链接。改生成器后按顺序 **先生成页面、最后跑 `build_nav.py`**，否则导航区块会被覆盖成空。
- **喂爬虫：Sitemaps 与 IndexNow 分工（2026-12-05）**：
  - Bing Webmaster 的 **Sitemaps 栏只提交 `https://wx409.github.io/sitemap.xml`**；**单个 HTML 页面绝不能作为 sitemap 提交**（Bing 会报 `feed was empty`）。
  - 页面更新只走 **IndexNow / URL Submission**，且只提交**本次变更页 + 枢纽页**；禁止每日把 sitemap 里的 300 页全量重提。
  - `Not yet crawled` 是 Bing 的抓取队列状态，不是站点故障；解法是减少重复提交，不是改 robots 或反复 resubmit。
  - `deploy_all.py` 的推送清单 = 变更页 + 枢纽页；`sitemap.xml` 只负责让引擎发现全站，不参与每日 IndexNow 刷量。
- `data/`：JSON 数据层（见 `docs/DATA-SCHEMA.md`）｜`tools/`：脚本 ｜ `project_b/`：生成器与审计
- `docs/`：本项目的规则与档案（见下）


## 三之二、素材路径速查（换窗口必看）

> 站点仓库只放「数据/页面/脚本」；**原始素材全在 `E:\wx`，不在仓库里**。
> 更全的清单：`docs/本地数据地图.md`。

| 素材 | 位置 | 规模 |
|---|---|---|
| 王晰本人微博存档 | `E:\wx\私有工具\weibo_archive` | 40 帖（平台上限） |
| 工作室微博存档 | `E:\wx\私有工具\weibo_archive_studio` | 2,220 帖 / 9.4 GB |
| 少城微博 | `E:\wx\私有工具\weibo_shaocheng_archive` | 800 帖 |
| 微博合并稿（图/文/视频） | `E:\wx\私有工具\weibo_merged` | 合并 / 微博 / 工作室微博 / 百家号 |
| 小红书 | `E:\wx\私有工具\xhs_archive\官方账号\王晰` | 129 条 |
| 抖音 | `E:\wx\论文素材_王晰作传\抖音` | 183 条 mp4 + `awemes.json` |
| 快手 | `E:\wx\论文素材_王晰作传\快手` | 主页 20 条 + 节目《晰望你听见》20 期（音+视频，480p）；约 497 MB；`project_b\kuaishou_sync.py` |
| 评论语料（受众） | `E:\wx\私有\王晰语料库\comments.db` | 12.8 万条（私有） |
| 声学分析 | `E:\wx\论文素材_王晰作传\音域分析` | 约 298 GB |
| 曲谱（网友扒谱） | `E:\wx\论文素材_王晰作传\曲谱_网友扒谱` | 110 条 |
| 指数原始库 | `E:\wx\指数数据库` | 1,353 天口径 |
| 文本挖掘产物 | `E:\wx\wx_textmine_out` | 长表/事件/报告 |
| 私有全文库 | `E:\wx\私有\王晰全文库` | 679 文件 |
| Cookie（严禁入 git） | `E:\wx\index_records\wb.txt` 等 | — |

> **2026-11-29 存储变更（重大，先读这段）**
> 本机存储结构做过一次大迁移，**完整记录见 `docs/存储迁移与清理_20261129.md`**（含全部改动、验证结果、回滚方法）。
>
> - 全部 `htdemucs`（demucs 人声分离产物，**1,862 个目录 / 135.83 GB**）已迁移至 **`F:\wx_htdemucs\`**（镜像 `E:\wx\` 相对路径），
>   原位置改为**目录联接（junction）**。**路径不变、脚本无需修改**，读写照常；新写入自动落 F 盘。
> - `E:\wx\王晰巡演_视频源`（26.32 GB）真实文件在 **`F:\wx_cold\王晰巡演_视频源\`**，E 盘原位置同样是**目录联接**。
> - 因此 `E:\wx` 下这些目录是 `0 字节联接点`，**统计时不要当成真实占用**；
>   但 Python 的 `os.walk` 会跟随 junction，扫描时会看到 F 盘内容（`disk_hygiene.py` 的体积预算虚高即由此而来）。
> - **F 盘是依赖**：F 盘不可用时这些联接全部失效。已固化的测量结果不受影响
>   （`分析结果_*\*_f0.csv`、`data\vocal_measurements.json` 都在原处），重跑 demucs 可重建。

**采集命令**：微博本人 `weibo_proxy.py fetch`；工作室 `weibo_proxy_studio.py fetch --all`；
小红书 `fetch_xhs_user.py`；抖音 `python -X utf8 project_b\douyin_sync.py`；
快手 `python -X utf8 project_b\kuaishou_sync.py`（cookie：`E:\wx\index_records\kuaishou.txt`）。

## 三之三、热点雷达与本地视频索引（2026-11-21）

- **热点雷达**：`project_b\trend_watch.py`（计划任务 `wx409_trend_watch`，每 10 分钟）
  微博/抖音/B站热榜 + 桥接词（音乐剧/男低音/OST/央视/新疆/苏州/音乐现场/音乐Live/巡演…）+ 710 首歌名；
  命中写 `notifications.html` 与 `data/trend_alerts.json`；**零 token**，失败自动冷却 30 分钟。
- **本地视频索引**：`project_b\build_video_index.py` → `E:\wx\私有工具\video_index.json`
  （1304 条 / 20.55 GB；字段含 path/platform/date/city/show/songs/duration/width/height；
  反查 by_song / by_show / by_platform）；公开汇总 `data/video_index_summary.json`（无本地路径）。
- **演出次日链路**：`project_b\show_feedback_daily.py`（每天 10:30）读 `activity_master` 近 3 天演出 →
  B站补收（强制含「王晰」）→ 自动建专场页 → `feedback_week --no-collect` 入库/分析/push；
  `live-reviews.html` 的 `AUTO-SHOWS` 区块随活动表自动更新。
- **官方发布日扫**：09:30 微博/小红书、09:40 抖音、09:50 快手、09:55 B站空间。
- **微博评论日采**：`comment_harvest_daily.py`（11:30）→ 私有 `comments.db` + `comments_all.jsonl`。

## 四、声学数据铁律（三级读数制度）

| 级别 | 定义 | 可否引用 |
|---|---|---|
| **稳定音（能力口径）** | 过复核门槛：音符本身 ≥0.2s、HNR ≥5dB、强度 ≥中位−25dB，并经谐波列/CREPE 交叉校验 | ✅ 可作能力结论、可进标题与对外引用句 |
| **触达音** | 实际到过的最低 F0，未满足门槛 | ❌ 展示但不作能力依据，不进汇总、不进标题 |
| **低音带读数** | 归属未确认（人声/乐器/念诵） | ❌ 仅供参考；三不许：不进汇总、不进统计、不进对外引用句 |

- 测量管线：`demucs htdemucs 人声分离 → 自研 numpy YIN 逐帧 F0（fmin 55/fmax 1100/frame 2048/hop 512/sr 22050）
  → 音符切分（≥80ms、抖动 <0.6 半音）→ 稳健过滤`；低音读数另做**原始混音谐波列**判定。
- **A1 类读数不列、不提、不引用**（未过复核门槛）。
- **《向着太阳》最低稳定音 = G2 97.8Hz**（2026-09-09 CREPE 复核；不是 D#2）。

## 五、关键数据锚点（引用前请核对 `data/calibers.md`，当前 86 项）

- **单曲补充实测**（voice.html 已披露）：苏幕遮 **3.13 八度**（C#2 71.0→D#5 621.3）、爱于此生 **3.19 八度**（D2 73.3→E5 668.2，保守值）
  · **不计入**：55.3Hz（伴奏低音）、A5 882Hz（待核）、《无荒》（与谭维维合唱，归属未定）、谱面 D6（实录未见）

- 最低稳定音 **B1 61.5Hz**《静止了的夜晚》（72 首录音室曲目全量实测）
- 低音主区 **B1–D2（61.5–75.5Hz）**，全部低于男低音下限 E2（82.4Hz）
- 跨度中位 **2.23 个八度**｜音符内稳定性中位 **7 音分**｜颤音 **4.89–5.12Hz / 86 音分**
- B1 曲目：17 曲层 **3 首**；72 曲全量 **4 首**（两个口径不同，不可混读）
- 巡演 **59 场（全站有歌单 66 场 = 巡演 59 + 签唱会 5 + 其他 2）/ 22 城**｜指数覆盖 **1,353 天**
- 现场 vs 他人主导舞台最低稳定音**差异不显著（全样本 p_all=0.8461、仅独唱敏感性 p_solo=0.8898；Mann–Whitney U 双侧；不显著≠证明完全相同，也不等同等效性检验通过）**

## 六、技术约束

- **禁用 Jekyll**（根目录有 `.nojekyll`）：不用 `_includes`、不用 `{% include %}`，复用的文本块逐页复制。
- 本机二进制受限：`numba/llvmlite.dll` 与 `sphn` 的 `.pyd` 被应用控制策略阻止
  → 不用 `librosa.pyin`、不用 `python -m demucs`；用 `sphn` 桩 + `demucs.api.Separator` + `HF_HUB_OFFLINE=1`。
  CJK 路径会让 demucs/ffmpeg 子进程失败，须先转 ASCII 名。
- **合规边界**：音视频仅用于个人研究，**不二次分发、不入库、不嵌入页面**，只发布方法与结果数据；
  敏感文件（cookie/.env/secrets/音频/qqmusic.txt）绝不入 git；公开 JSON 不得含本地绝对路径。
- 中位数一律用 `statistics.median`，禁止 `sorted(x)[len(x)//2]`。

## 七、当前阶段

| 批次 | 内容 | 状态 |
|---|---|---|
| 第一批 | 网站修补：sitemap 全量、archive-index 瘦身、llms.txt 一致性 | ✅ 完成 |
| 第二批 | 项目上下文文件（AGENTS.md + docs/）、qa 抽查 | ✅ 完成 |
| 第三批 | 多平台采集：微博本人/工作室/**少城 800**、百家号 619、**抖音 182**、**小红书 125** | ✅ 完成 |
| 第四批 | **GEO 内容层**：106 期金句时间码、`/quotes.html`、问答 102 条、三向互链、Bing API 接入 | ✅ 完成 |
| 第五批 | **全平台语料库 + 全文搜索**（6,570 条，本地 Whisper 转写 877 条） | ✅ 完成 |
| 第六批 | **单曲声学补充**（苏幕遮 3.13 / 爱于此生 3.19 八度）、网友曲谱库 110 条 | ✅ 完成 |
| 第七批 | 交叉分析 + 传记工程：F0 × 指数、时间轴对齐、三条主线、biography/ | ✅ 完成 |
| 第八批 | **声学分析收口**：低音触点 85 处（下限）/ 主口径 10 处 / 音区换配置 −12.27 dB（合成对照）/ B&P 49-65 / 方差 5.7-26.0-68.2 → **进第五章** | ← 当前 |

## 八、文档索引（按需读，别全读）

- `docs/本地数据地图.md` — **全平台数据本地绝对路径 + 规模 + 取数顺序（换会话先读这个）**
- `E:\wx\论文素材_王晰作传\音域分析\README_低音测量方法与结论_20261206.md`
  — **最低音数字的出处、方法、坑；任何低音结论先读这份**
- `E:\wx\论文素材_王晰作传\音域分析\README_频谱形状指标_20261206.md`
  — SPR / alpha / 歌手共振峰 / B&P / 半能量：定义、文献、实测与两条口径警示
  （**与音高是两条线，别混**；低音声部的歌手共振峰中心约 2420Hz，不是 2.8–3.2k）
- `E:\wx\论文素材_王晰作传\传记材料\_交接_低音测量_20261206.md`
  — 低音测量交接：15 个坑、复现命令、撤销了什么、还没结论的部分
- `docs\声学方法_频谱形状与音区_20261209.md`
  — **频谱形状（SPR）、音区效应、合成对照、方差拆解的方法与置信边界；
    写论文方法节直接引这份**
  配套明细：`docs\SPR_65首_mixedlm_20261207.md`、`docs\SPR_音区_vs_算术_20261207.md`、
  `docs\低音触点_收尾判断_20261209.md`

- `docs/PROJECT.md` — 项目目标、历史决策、第一性原理
- `docs/DATA-SCHEMA.md` — `data/` 下每个 JSON 的用途与字段
- `docs/CALIBER.md` — 三级读数制度完整定义 + 引用前检查清单
- `docs/CHANGELOG.md` — 重大变更
- `docs/链接登记.md` — 全部链接（本地留存，含收录/推送状态）
- `docs/qa抽查_20260913.md` — qa.html 抽查结论（**方案 A 已执行**：16 条实质问答 + 歌曲×场次索引表）
- `docs/计划外页面清单_20260913.md` — 8 个边界页面报告
- `temp/运维备忘_20260907.md` — 逐日运维备忘（2611 行，**重大操作前查最近章节**）
- `操作中心.bat` — 298 项运维命令（GBK 编码；含 Y 组平台目录/互动快照/百科，2026-12-18）

## 九、遇到不确定时

**停下来问。** 尤其是：数字口径、页面该不该动、外部素材能否引用。
宁可少做一步，不要写进一个无法回溯的数字。

## 十、操作中心全图（说人话也能对上号）

- **298 项菜单**（A 采集 / B 演出反馈 / C 转写加工 / D 页面 / E 档案 / F 部署 / G 档案一键 / H 音域 / S 声学自动化 / T 直播 / U 证据链 / V 词句库 / W 本地转写 / X 热点与索引 / Y 平台目录与百科快照）
- 完整「编号 → 标签 → 脚本」表：docs/操作中心全图.md（由 project_b/dump_ops_map.py 从 bat 自动生成，改完 bat 要重跑）
- **新增素材三种入口**：一条链接 **259**、一段文字 **260**、一批视频 **249**（详见 docs/采编规范.md）
- 转写体系与成本：docs/转写与字幕校正说明.md（音频转写 3–8 分钟 vs 硬字幕 OCR 约 20 分钟）
- 小酒馆播放：Cookie 唯一来源 E:\wx\index_records\qqmusic.txt；查状态 **258**，没跑就 **257**
## 归类规则（2026-11-30 用户确认）

**非巡演活动的归类，先查 `E:\wx\index_records\王晰演出活动.xlsx`，再查巡演长表。**

顺序与口径：
1. **非巡演**（音乐节 / 晚会 / 颁奖 / 生日会 / 见面会 / 座谈 / 赛事 / 商演）→
   先查 `王晰演出活动.xlsx`（214 条，字段：演出名称 / 时间 / 地点 / 备注 / 演唱曲目），
   用其中的**演出名称**做目录名，格式 `_非巡演\<YYYYMMDD>_<城市>_<演出名称>\`
2. **巡演场次** → 查 `王晰巡演歌单长表_单一事实源.xlsx`，目录 `<巡次>\<YYYYMMDD>_<城市>\`
3. 两个表都查不到 → 保持 `未标注/`，并在 `data/未知归位报告.json` 记录，不猜
4. 外部证据优先级：长表/活动表 > B站投稿日（±60 天）> 文件名日期 > 曲目唯一匹配

## 14. llms.txt 与 IndexNow 的硬规则（2026-12-05）

1. **llms.txt 禁止手写数字**：由 `E:\wx\论文素材_王晰作传\基线口径\generate_llms.py` 从
   `data/calibers.json`（SSOT）派生；calibers 由 `build_calibers.py` 从数据计算。改数字 = 改数据源，不是改文本。
2. **场次口径**：`shows_tour`(59) 与 `setlist_shows`(66 = 巡演 59 + 签唱会 5 + 其他 2) 必须成对出现；
   「其他 2」= 2019-04-14 忆声有你生日见面会、2021-12-18 重庆新歌分享会。
   `activity_dates` 以 `data/activity_master.json` 当前活动登记中去重日期实算（不含只作关联证据的宣传帖），**与 setlist_shows 严格分开，永不合用**。
   **禁止**再用「64 场」「65 场」当对外全站口径。
3. **指数覆盖天数**：按 `E:\wx\wx_textmine_out\music_index_long.csv` 唯一日期派生（当前 1370，2022-12-31 至 2026-12-04）。
   若对外采用其他数字（如 1353），必须在 `calibers.json` 的 note 里写清剔除规则与来源，禁止口头改数。
4. **IndexNow 只提交变更页 + 枢纽页**，`--all` 仅限首次接入/结构大修；
   每次提交前按页面内容 sha256 去重（`temp/indexnow_state.json`），单次上限 40 条。
5. **Bing Sitemaps 栏只放根 sitemap.xml**；任何单个 HTML 页面不得作为 sitemap 提交。
6. 每次改完都要跑一次 dry-run 确认目标条数，再提交。

## 15. 低音/音高数据的引用规则（2026-12-06）

1. **任何“最低音”数字必须带三件事**：版本（QQ 无损 / MV / 现场）、时间点、测量方法。缺一不可。
2. **测量方法固定为**：demucs 分离人声 → torchcrepe（fmin=45, fmax=400, viterbi, return_periodicity=True）→ periodicity>0.55、连续 ≥0.2s。
3. **禁止**直接用 pyin/YIN/parselmouth 的最低值下结论：55–62Hz 附近有严重的次谐波/下限伪影（2026-12-06 已实测）。
4. 低音事件要画 40–300Hz 频谱，确认 2f0/3f0 谐波成组；不成组的一律标“待复核”。
5. 不同母带时长不同（QQ 246.5s / MV 240s / 本地 228s），**禁止跨版本比较时间点或音高**。
6. 现状：B1 仅确认存在于《多听有益》QQ 无损版（160.1s、205.2s）与官方 MV（153.0s、198.2s）；现场未测，不得写“现场也有”。
7. 详细交接与踩坑见 `E:\wx\论文素材_王晰作传\传记材料\_交接_低音测量_20261206.md`。

## 16. 多平台歌曲目录与每日互动快照（2026-12-18）

1. **不要用“全网播放量”混算**：QQ 的 `index/rank/listeners`、网易云的 `popularity/comment_total`、汽水的 `count_collected/count_comment/count_shared` 是不同官方口径；只能平台内比较，不能跨平台相加。酷狗目前无公开每日指标。
2. **脚本位置**（全部在 `project_b/`）：
   - `collect_platform_catalog.py`：QQ/网易云/酷狗/汽水目录；汽水只有 `data/qishui_seed_ids.json` 的已知 song_id，不是全量。
   - `collect_platform_metrics.py`：每日网易云/汽水官方互动快照。
   - `monthly_platform_refresh.py`：月度目录采集→重生成 `songs.html`→审计→提交推送。
   - `daily_platform_metrics.py`：每日指标采集→重生成 `songs.html`→审计→提交推送。
   - `fetch_encyclopedia.py` / `fetch_wiki_github.py`：百度移动页快照 / GitHub Actions 维基快照。
3. **数据出口**：`data/platform_catalog.json`（目录）、`data/platform_metrics_latest.json`、`data/platform_metrics/YYYY-MM-DD.json`；页面入口 `songs.html`。
4. **计划任务**：`wx409_platform_catalog_monthly`（每月 1 日 10:25）、`wx409_platform_metrics_daily`（每日 22:30）；均为 Interactive only，机器未登录时不保证执行。
5. **每日全量本地档案**：`E:\wx\index_records\平台数据档案\daily\YYYY-MM-DD.json` 与 `.csv`（全部采集行，不截断 Top10）；`manifest.json` 记录每日行数/采集时间。`collect_platform_metrics.py` 每次采集自动写入，2026-12-18 起已回填。
6. **大屏专辑/OST榜**：在原有全曲前10之外增加“王晰专辑/OST · 前10”；规则为 `version_type=studio`、排除 Live/伴奏/纯音乐，独唱、双人、三人合唱均可（须含王晰），排除群星/4人及以上大合唱。
7. **数据展板城市曲线**：`dashboard/analysis-board.html` 的“多次举办城市 · 按巡次曲线”按个人巡演 ≥2 场自动选城（上海/北京/广州/杭州/重庆）；城市场景里的截断地名按 scene 归一化。
8. **场次 × 歌曲多平台关系**：`project_b/platform_event_effects.py` 每日随平台指标任务运行，读取全量本地档案，按演出后 T+1~T+7 vs 演出前 T-21~T-7 计算网易云/汽水事件窗（平台内、不跨平台、不与 QQ 指数相加）；目前只有 2026-12-18 起快照，历史场次标 `insufficient_history`，不伪造回算。

## 17. 看板/平台数据/本地留存路径速查（2026-12-19）

> 新会话先读 `docs/平台数据与看板_路径速查_20261219.md`；它列出本轮所有新增路径、锚点与口径。`docs/` 被 gitignore，只存本地，换机器需单独备份。

1. **大屏三层总览**：`dashboard/index.html` 的 `#overviewMerged` 分 A/B/C：A `#qqOverviewPart`（QQ音乐单平台：`#listenPulseBar` 最近有效日收听态势 + `#daily-duo` + `#monthlyCard` 当月榜单）；B `#platformCoveragePart`（`#pdCoverage` 四平台曲库覆盖，不是热度）；C `#platformDataSection`（`#pdBody` 平台互动快照：网易云/汽水当前前10 + 专辑/OST前10）；`#microTrendBox` 紧随。生成器 `E:\wx\QQ音乐大屏生成器_GEO优化版_源码.py` 与 `project_b` 镜像同步维护，改后重启 daemon。
2. **平台数据脚本**（全在 `project_b/`）：`collect_platform_catalog.py`、`collect_platform_metrics.py`、`build_platform_metrics_changes.py`、`daily_platform_metrics.py`、`monthly_platform_refresh.py`、`platform_event_effects.py`。数据出口：`data/platform_catalog.json`、`data/platform_metrics_latest.json`、`data/platform_metrics/YYYY-MM-DD.json`、`data/platform_metrics_changes.json`、`data/platform_event_effects.json`。
3. **本地全量档案（不是前 10）**：`E:\wx\index_records\平台数据档案\daily\YYYY-MM-DD.json` 与 `.csv`、`manifest.json`；每次采集写全部 `all_rows`，2026-12-18/19 已留存；页面只显示 Top10。Kugou 无公开每日指标，QQ 指数走独立链路。
4. **排序/筛选**：网易云按 `popularity` 降序、汽水按 `count_collected` 降序；C 区 `#pdChanges` 显示平台内日变化（前一日）与期间变化（最早→最新）：`build_platform_metrics_changes.py` → `data/platform_metrics_changes.json`，只平台内、不跨平台；专辑/OST 榜排除 Live/伴奏/纯音乐，独唱、双人、三人合唱均可（须含王晰），排除群星/4 人及以上（《巨浪的交响》不算）。不跨平台相加，不与 QQ 指数混算。
5. **数据展板** `dashboard/analysis-board.html`（静态、无生成器）：`#heatBox` 合并 QQ 官方日表与网易云/汽水互动快照；`#cityCurvesBox` 展示个人巡演≥2 场城市（上海/北京/广州/杭州/重庆）按巡次曲线；`auto_deploy` 已设 `protected={"analysis-board.html"}`，禁止旧产物覆盖。
6. **本地其他快照**：顺义政协名单原始 HTML/DOC/TXT/manifest 与三张发布图片在 `E:\wx\外部百科快照\shunyi_cppcc_7th_20261218\`；公开元数据 `data/external/shunyi_cppcc_7th_20261218.json`（王欣=王晰本名，文艺、体育、新闻出版界别）。
7. **预设**：生效文件是 `D:\DSH\_presets-bundle\cordis.patch.yml`；`md-wx409`（MarkItDown转换+王晰档案维护）与 `wx409-maintainer` 的 persona 已同步本路径速查。旧 `D:\DSH\.dsh\.agent-presets\` 已归档，不生效。
8. **文档同步**：`docs/本地数据地图.md`、`docs/DATA-SCHEMA.md`、`docs/CHANGELOG.md`、`docs/修补钩子.md`、`README.md` 与本文件同步更新；不要再次新建会话后说这些路径不存在。
9. **回归审计**：`project_b/audit_dashboard_regression.py` 检查 A/B/C 三层、B/C 拆分、展板 `heatBox`/`cityCurvesBox`、生成器 protected、母版与镜像一致、预设路径块、旧口径；`project_b/deploy_all.py` 已将它挂为关键步骤（失败即红灯）。
10. **活动勘误（2026-12-19）**：2027-02-27 北京《长城长》系误登记（不参演，实际赴上海），已从 `E:\wx\index_records\王晰演出活动.xlsx`、`data/activity_master.json`、`data/timeline.json`、`data/activity_credits.json`、`data/dongyan_projects.json`、`data/upcoming.json`、`data/notifications.json`、`data/kb/`、`data/music-index.*`、`dongyan.html`、`live.html`、`history.html`、`dashboard/` 及本地 2027 年度档案中删除；保留 **2027-02-27 上海《有故事的歌音乐会》**。2027-02-26、2027-02-28 北京《长城长》暂保留待后续确认；改活动以 xlsx 为源，重跑 `build_activity_master.py` → `build_upcoming.py` → `build_dongyan_page.py`，并重建 KB/大屏。

## 18. SEO / GEO 治理（2026-12-20）

1. **`llms.txt`（v2）**：生成器 `E:\wx\论文素材_王晰作传\基线口径\generate_llms.py` 顶部增加动态元数据（生成时间、数据快照、KB/语义/口径计数版本、主要事实源、口径与政策链接）、L1/L2/L3 页面分级、Citation Policy 与数据解释边界；末尾生成时间改为 `sem_at`。不要手改计数。
2. **BreadcrumbList**：`project_b/inject_breadcrumbs.py` 给核心档案页幂等注入 BreadcrumbList JSON-LD（已有 `about.html`/`jazz.html` 保留）；已挂入 `deploy_all.py` 为关键步骤（`redact_local_paths.py` 之后、`audit_nav.py` 之前）。`project_b/audit_jsonld.py` 对核心页强制检查 BreadcrumbList。
3. **政策页**：`policy.html` 为公开的来源分级/引用规范/自动化转写/隐私版权/勘误渠道页；已在 `about.html`、底部全站索引（`build_nav.py`）、`llms.txt` 与 `sitemap.xml` 挂接。Google Search Console 验证文件 `google*.html` 是纯文本验证文件，不计入导航/站点地图（`build_nav.py`、`site_fix.py` 已跳过）。
4. **审计**：`audit_jsonld.py`、`audit_nav.py`、`audit_caliber.py`、`audit_dashboard_regression.py` 必须通过；`audit_pipeline.py` 目前仍有 22 项既有历史漂移（计划任务/登记表），不属于本轮 SEO 改动；新增的 `inject_breadcrumbs.py` 与 `audit_dashboard_regression.py` 已登记入 `project_b/pipeline_registry.json`。
5. **未做/暂缓**：一级导航 7→5 是偏主观且影响面大的重构，暂不擅自改；GPT 诊断中的“60+/64 场、六巡进行中、sitemap/robots 缺失”为旧快照误报，`Your Man` 2026-08-23 两行是带 note 的同一现场两次演唱，不是导入重复。（Lighthouse 实测已在下方 §19 补齐。）

## 19. P0–P2：Fact Card、性能/无障碍实测、AI 引用质量（2026-12-20）

1. **P0 Fact Card（3 个代表页，未全站铺开）**：
   - `project_b/build_fact_cards.py` 从现有 JSON 派生 `data/fact_cards.json`；数字全部来源：`data/timeline.json`、`data/calibers.json`、`data/songs_shows_index.json`、`data/archive_vocal_albums.json`。
   - `project_b/inject_fact_cards.py` 幂等注入 `history.html`、`live/setlists.html`、`vocal.html`，位于全站索引之前；卡片统一字段：事实名称、数据值、统计口径、数据时间范围、来源、证据等级、研究局限、更新日期。
   - 语义表格：`table` + `caption` + `th scope`，窄屏横向滚动容器有 `tabindex=0`；CSS 自包含。
   - `audit_fact_cards.py` 强制检查 3 页字段完整、来源/数字已渲染、无本机绝对路径；已挂入 `deploy_all.py` 关键步骤，并登记 `pipeline_registry.json`。
2. **P1 性能与无障碍实测（真实执行，lab 口径）**：
   - Lighthouse 13.9.1 + Playwright Chromium（本地静态站、mobile 默认配置）：`index.html` perf 98 / a11y 89 / LCP 0.8s / CLS 0.045 / TBT 170ms；`live/setlists.html` 88 / 90 / 1.5s / 0 / 450ms；`vocal.html` 94 / 94 / 0.9s / 0 / 290ms；`search.html` 67 / 94 / **25.5s** / 0 / 300ms；`dashboard/index.html` 58 / 93 / 3.7s / 0 / 1,100ms。INP 无 CrUX 字段样本，不伪造数值。
   - Playwright + axe-core（WCAG 2.0/2.1/2.2 A+AA）：修复大屏 3 个 `<select>` 缺可访问名称（含动态创建 select）；修复后无 critical，剩余 10 个 serious（color-contrast / link-in-text-block / scrollable-region-focusable / target-size），明细见 `docs/性能与无障碍实测_20261220.md`。
   - 产物：`data/lighthouse_audit_20261220.json`、`data/perf_audit_20261220.json`、`project_b/lighthouse_audit.py`、`project_b/perf_audit.py`、`docs/Lighthouse实测_20261220.md`、`docs/性能与无障碍实测_20261220.md`（docs 本地被 gitignore）。
   - 重要发现：`search.html` 首屏加载 KB 图/语义 docs/echarts 等约 4.6MB，LCP 25.5s；`dashboard/index.html` 首屏约 2.9MB，perf 58。属于下一步性能优化项，尚未改造成按需加载。
3. **P2 AI 引用质量测试（20 题）**：
   - `tests/ai_citation_20.json` + `project_b/audit_ai_citations.py`；20/20 通过（页面 20/20、数据源 20/20；llms 命中 9/20、QA 命中 7/20，说明 llms/QA 还不是所有细粒度事实的覆盖层）。
   - 产物：`data/ai_citation_audit.json`、`docs/AI引用质量测试_20261220.md`；这是站内页面+数据源可引用性自动核验，不等同于第三方大模型黑盒实测。
4. **未做**：一级导航重构、全站 Fact Card 铺开、audit_pipeline 22 项历史债务；这些均按用户意见暂缓或留待下一阶段。

## 20. P3：性能优化、无障碍整改与 AI 证据边界（2026-12-20）

1. **P3-A1/A2 搜索页按需加载**：`search.html` 首屏不再加载 `kb_semantic.js`、`qa_engine.js`、ECharts 与 `dashboard_lite.json`；QA 点击/键盘展开时加载，搜索输入时才加载 `site_search_index.json`，直接数据查询只在用户滚动到区块或操作控件后加载。Lighthouse（3 轮中位）：Performance **97**、LCP **1.20s**、TBT **185ms**（基线 67 / 25.5s）。
2. **P3-A3 大屏按需与性能**：生成器模板（E 盘母版 + `project_b` 镜像）与 `dashboard/index.html`：ECharts 改为统一懒初始化代理（首屏附近图表才立即渲染，其余进入视口再建；统一 `animation:false` 与 DPR 1；失败重试由原 CDN 回退链负责），平台目录/互动变化/数字档案脚本与数据在对应区块进入视口时执行，预加载错误资源已去掉。Lighthouse 最终 3 轮中位：Performance **78**（3 轮 80/77/78；最佳单轮 81，基线 58 左右）、TBT **236ms**、LCP **3.57s**（LCP 仍是同步加载 `dashboard_view.json` 所限，未达 ≤2.5s 的目标，如实记录）。**改大屏生成器后必须重启 daemon（操作中心 47）**；本次已同步 E 盘与 project_b 镜像。
3. **P3-B 无障碍**：新增 `project_b/a11y_audit.py`、`a11y_manual_check.py`、`inject_a11y.py`（挂入 `deploy_all.py` 关键步骤与 `pipeline_registry.json`）；修复对比度、链接下划线、导航触控尺寸、可滚动表格键盘焦点与动态滚动区。axe-core 5 页修复前 10 serious → 修复后 **0 violations**；320/375/390px 无整页溢出；键盘焦点与 QA 键盘懒加载通过。台账 `docs/P3无障碍整改台账_20261220.md`，数据 `data/perf_p3_a11y_before.json` / `_after.json` / `data/perf_p3_keyboard_touch.json`。
4. **P3-C AI 知识服务**：新增 `project_b/build_fact_registry.py`（20 条稳定事实 ID，`data/fact_registry.json`）→ `data/ai_citation_map.json`（20 题页面/QA/KB 三层映射，QA 覆盖 9/20，KB 20/20）；`build_qa_citations.py` 为 8 条高频题补 `fact_ids`/`citations`（QA 总数 110，已重建 qa.html 与 llms.txt）；`audit_fact_registry.py` 校验来源/页面/ID 引用。新增 `tests/ai_adversarial_10.json` + `project_b/audit_ai_adversarial.py`：10/10 参考回答通过必要限定语/禁止性断言/事实 ID/权威页面检查（站内证据边界测试，不是第三方模型实测）。报告 `data/ai_adversarial_audit.json` 与 `docs/AI证据边界对抗测试.md`。
5. **口径发现与 P4 勘误**：旧页面/模板的 p 值曾因样本版本漂移（历史版本已登记在 `data/statistical_value_history.json`）；当前唯一对外主记录为 `data/statistical_claims.json`（claim `STATS-ARCHIVE-LOW-STABLE-001`）：全样本 p_all=0.8461、仅独唱敏感性 p_solo=0.8898（Mann–Whitney U 双侧；不显著≠证明完全相同，也不等同等效性检验通过）。P4-1 已修复生成器与页面旧字面量，旧值仅允许出现在历史/勘误记录中。
6. **回归**：`audit_fact_cards` / `audit_fact_registry` / `audit_ai_citations` / `audit_ai_adversarial` / `audit_jsonld` / `audit_nav` / `audit_caliber` / `audit_dashboard_regression` 必须通过；P3 结果 `data/perf_p3_before.json`、`data/perf_p3_after.json`、`data/perf_p3_after_dashboard.json`。

## 21. P4：统计事实版本治理、限定语结构化与 Dashboard 首屏拆分（2026-12-20）

1. **P4-1 统计口径受控勘误**：新增 `project_b/build_statistical_claims.py` → `data/statistical_claims.json`（唯一对外主记录 `STATS-ARCHIVE-LOW-STABLE-001`，当前 p_all=0.8461、p_solo=0.8898、Mann–Whitney U 双侧，n=243/33）；`data/statistical_value_history.json` 登记 5 个可追溯版本（含 commit c895dc6e3 / f28db675b / 040f6cc19 / 3a8b49af2）；`data/statistical_errata.json` 14 条勘误记录（0.1973/0.1834 已追溯为 040f6cc19 的 2026-10-24 数据版本，不是当前值）；`project_b/stat_ref.py` 作为生成器统一读取入口；`audit_statistical_claims.py` + `audit_caliber.py` 检测当前值、历史值与公开旧值残留；页面/模板/llms/卡片旧 p 值已修复。
2. **P4-2 限定语结构化**：新增 `data/claim_constraints.json`（10 条稳定约束、41 个限定语概念，关联 fact_ids/页面/QA/对抗题）；`build_claim_constraints.py`、`inject_claim_constraints.py`（仅 7 个适用页面在 H1 标题后注入紧凑证据边界块）、`audit_claim_constraints.py`；`fact_registry.json` 增 `constraint_ids` 与边界文本，QA 带 `constraint_ids` 且回答正文带出适用限定语；审计结果 **证据直接命中 41/41、QA 关联 8/8 且正文带出 8/8、页面适用 18/18 且位于首屏附近 18/18**；对抗题 10/10。
3. **P4-3 Dashboard 首屏拆分与异步门**：新增 `data/dashboard_summary_fields.json`、`dashboard/dashboard_summary.json`（8 字段、约 8.9KB，完整数据 1.3%）、`project_b/dashboard_transform.py`、`build_dashboard_summary.py`、`audit_dashboard_summary.py`；生成器母版/镜像与当前页接入 `dash-data-loader` 异步 Promise 门（先摘要、完整 `dashboard_view.json` 异步加载、失败回退 `dashboard_data.json`；依赖 dashboardData 的脚本用 `data-after-dash` 按原顺序执行）；E 盘母版与 project_b 镜像一致。
4. **Lighthouse（P4-3 三轮）**：Performance **86/86/85（中位 86）**、LCP **1.53s（中位）**、TBT 约 **536ms**（把主线程工作移到 FCP 之后，TBT 较 P3 的 236ms 上升，如实记录）；达到 Performance≥80 与 LCP≤2.5s 目标；结果 `data/perf_p4_dashboard.json`。
5. **回归**：`audit_statistical_claims` / `audit_claim_constraints` / `audit_fact_registry` / `audit_ai_citations` / `audit_ai_adversarial` / `audit_fact_cards` / `audit_jsonld` / `audit_nav` / `audit_dashboard_regression` / `audit_dashboard_summary` / `audit_caliber` / `a11y_audit` 全部通过；`audit_live` 推送后执行。P4 不关闭第三方模型黑盒验证与外部传播观察（见 GPT 方案与 `docs/P4_change_log.md`）。
