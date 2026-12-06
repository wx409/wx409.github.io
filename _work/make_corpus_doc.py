# -*- coding: utf-8 -*-
"""把 corpus72.csv 渲染成正式文档。"""
import csv
from collections import Counter

CSV = r'D:\wx409.github.io\_work\corpus72.csv'
OUT = r'D:\wx409.github.io\_work\语料定义_低音对照_20261206.md'

rows = list(csv.DictReader(open(CSV, encoding='utf-8-sig')))
c = Counter(r['status'] for r in rows)
subj = Counter(r['subject'] for r in rows)
voc = Counter((r['subject'], r['vocals']) for r in rows)

b1 = [r for r in rows if r['low_note'] == 'B1']
b1_wang = [r for r in b1 if r['subject'] == '王晰']
b1_zhao = [r for r in b1 if r['subject'] == '赵鹏']
below_c2 = [r for r in rows if r['low_hz'] and float(r['low_hz']) < 65.4]
below_c2_wang = [r for r in below_c2 if r['subject'] == '王晰']

L = []
L.append('# 语料定义与干净清单（低音对照，2026-12-06）')
L.append('')
L.append('> 回答两个问题：主对照用哪套语料；那套语料里哪些能用、哪些要剔除。')
L.append('> 数据源：`data/vocal_measurements.json` 的 `studio_album` 层。')
L.append('')
L.append('## 一、结论')
L.append('')
L.append(f'- 主对照用 **72 行录音室层**，不用 97 首线索表。')
L.append(f'- 72 行 = **王晰 {subj["王晰"]} 行 + 赵鹏 {subj["赵鹏"]} 行**；赵鹏是参照歌手，不是王晰。')
L.append(f'- 判定：keep {c["keep"]}｜dup {c["dup"]}｜drop {c["drop"]}。')
L.append(f'- 王晰 {subj["王晰"]} 行里，`vocals.wav` 可用 {voc[("王晰","有")]} 行、缺 {voc[("王晰","缺")]} 行。')
L.append('')
L.append('## 二、两套语料，用哪套')
L.append('')
L.append('| 语料 | 实际位置 | 构成 | 用途 |')
L.append('|---|---|---|---|')
L.append('| 97 首线索表 | `E:\\wx\\lunwen_studio\\sep\\htdemucs`（97 个 stem） | 88 单曲/OST + 8《不说》 + 9《X自选集》位置轨；含 **18 首 Live** | `studio_recheck_crepe.py` 的输入；只找 <70Hz、≥0.2s 事件，**没有连通判据** → 线索表，不是对照数据 |')
L.append('| 72 行录音室层 | `data/vocal_measurements.json` 的 `studio_album` | 48 王晰 + 24 赵鹏 | **主对照语料**；有逐曲 metrics，vocals 可解析 |')
L.append('')
L.append('选 72 行这一层的理由：主对照只允许录音室专辑曲目，97 首里混了单曲、OST 与 18 首 Live，会污染分布。')
L.append('')
L.append('但 72 行不是「72 首王晰」：其中 24 行是赵鹏（《Low C的诱惑》12 + 《Low C的诱惑Ⅱ》12）。王晰本体 48 行。')
L.append('')
L.append('## 三、三列清单')
L.append('')
L.append('| # | 专辑 | 曲目 | 主体 | 判定 | 理由 | vocals |')
L.append('|---|---|---|---|---|---|---|')
for i, r in enumerate(rows, 1):
    L.append('| %d | %s | %s | %s | %s | %s | %s |' % (
        i, r['album'], r['song'], r['subject'], r['status'], r['reason'], r['vocals']))
L.append('')
L.append('## 四、三个核查项的结果')
L.append('')
L.append('**1. 是不是王晰主导**')
L.append('')
L.append(f'- 48 行按专辑归属判为王晰；24 行赵鹏整段剔除。')
L.append('- 赵鹏侧含 5 首跨层同名（南屏晚钟/再回首/叶塞尼亚/乌兰巴托的夜晚/贝加尔湖畔），是同一歌手的单曲层版本，不是王晰的重复。')
L.append('- `X自选集` 9 首在专辑内按位置命名（`01 曲目 1`…），曲名映射**未逐条核实**，标「身份待核」。')
L.append('- 72 行内未见合唱标记；但没有逐首听辨，「王晰主导」目前是**专辑归属级**证据，不是听辨级。')
L.append('')
L.append('**2. 有没有重复版本**')
L.append('')
L.append('- 72 行内**同曲重复 0 首**。')
L.append('- 97 首线索表与 72 行有 17 首重叠（8《不说》+ 9《X自选集》），是同一录音的两个入口，不是两个版本；主对照只用 72 行这一份。')
L.append('')
L.append('**3. 是不是现场**')
L.append('')
L.append('- 72 行全部是「录音室《专辑》」，现场 0 行。')
L.append('- 97 首线索表里有 18 首 Live（`(Live)` 或「现场」），已排除在主对照之外。')
L.append('')
L.append('## 五、分离可用性')
L.append('')
L.append(f'- 王晰 48 行：vocals 可用 {voc[("王晰","有")]} 行；缺 {voc[("王晰","缺")]} 行，全部在《重游往昔》（本地只有 mp3）。')
L.append(f'- 赵鹏 24 行：vocals 可用 {voc[("赵鹏","有")]} 行；缺 {voc[("赵鹏","缺")]} 行（《至少还有你》）。')
L.append('- 《重游往昔》8 首要补分离后才能进主对照。其中《静止了的夜晚》是 B1 61.5 的出处，**必须补**，否则主对照会漏掉最关键的一首。')
L.append('')
L.append('## 六、对现有口径的影响（先不改，等作者确认）')
L.append('')
L.append(f'- 文档与页面里的「72 首录音室」，如果指的是本层，应改为「王晰 48 首 + 赵鹏 24 首（参照）」。')
L.append(f'- B1（`low_note == B1`）在 72 行里有 {len(b1)} 首：' + '、'.join(
    f'{r["song"]}（{r["subject"]}）' for r in b1) + '。')
L.append(f'  其中王晰本体 {len(b1_wang)} 首，赵鹏 {len(b1_zhao)} 首。')
L.append(f'- 低于 C2（<65.4Hz）在 72 行里有 {len(below_c2)} 首，其中王晰本体 {len(below_c2_wang)} 首。')
L.append('- 这与 `AGENTS.md` 的「B1 曲目：17 曲层 3 首；72 曲全量 4 首」对得上：第 4 首是赵鹏《渔光曲》。')
L.append('  但「72 曲全量」这个说法把赵鹏算进了王晰，**对外引用前必须改口径**。')
L.append('- 本节只指出语料构成，不重开 B1 的三层问题（有没有 / 是不是这个周期 / 是不是他唱的）。')
L.append('')
L.append('## 七、主对照的语料边界（据此执行）')
L.append('')
L.append('- 主体：王晰 48 行里 vocals 可用的 40 行；《重游往昔》8 首补分离后再加。')
L.append('- 参照：赵鹏 24 行里 vocals 可用的 23 行。')
L.append('- 不进主对照：97 首线索表、单曲/OST 层、18 首 Live、赵鹏的跨层同名单曲。')
L.append('- 指标：`jump_in_semi` 主，`min_hz` 辅，原始混音 alpha ratio 作协变量；报中位/IQR/效应量，不报单曲结论。')
L.append('')

open(OUT, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
print('wrote', OUT, 'rows', len(rows), dict(c), dict(subj), dict(voc))
print('B1', [(r['song'], r['subject']) for r in b1])
print('below C2', len(below_c2), 'wang', len(below_c2_wang))
