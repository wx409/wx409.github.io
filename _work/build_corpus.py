# -*- coding: utf-8 -*-
"""建干净语料清单：vocal_measurements.json 的 studio_album 层（72 行）。
只核三件事：是不是王晰主导 / 有没有重复版本 / 是不是现场。
产出 keep / dup / drop + 理由，并解析实际 vocals 路径是否可用。
"""
import csv
import json
import os
from collections import Counter, defaultdict

META = r'D:\wx409.github.io\data\vocal_measurements.json'
OUT_CSV = r'D:\wx409.github.io\_work\corpus72.csv'
OUT_MD = r'D:\wx409.github.io\_work\corpus72.md'

BASE = r'E:\wx\论文素材_王晰作传\音域分析'
ROOTS = [
    (os.path.join(BASE, '分离_专辑'), 'album/song/htdemucs/input_ascii/vocals.wav'),
    (os.path.join(BASE, '网易云重测_分离'), 'album/song/htdemucs/song/vocals.wav'),
    (os.path.join(BASE, '专辑音频'), 'album/song/htdemucs/input_ascii/vocals.wav'),
    (os.path.join(r'E:\wx\lunwen_studio\sep\htdemucs'), 'song/vocals.wav'),
]

ZHAO_ALBUMS = {'Low C的诱惑', 'Low C的诱惑Ⅱ'}
POSITION_ALBUMS = {'X自选集'}  # 专辑内按位置命名，曲名映射未逐条核实


def find_vocals(album, song):
    for root, pat in ROOTS:
        rel = pat.replace('album', album).replace('song', song)
        p = os.path.join(root, rel)
        if os.path.exists(p):
            return p
    # 退一步：在分离_专辑下按 song 名找一层
    p = os.path.join(BASE, '分离_专辑', album, song, 'htdemucs', 'input_ascii', 'vocals.wav')
    return p if os.path.exists(p) else ''


def main():
    d = json.load(open(META, encoding='utf-8'))
    rows = [r for r in d['rows'] if r.get('layer') == 'studio_album']

    by_song = defaultdict(list)
    for r in rows:
        by_song[r.get('song')].append(r)

    # 跨层同名（只作重复提示，不改变 studio_album 内部判定）
    other_layers = defaultdict(list)
    for r in d['rows']:
        if r.get('layer') != 'studio_album':
            other_layers[r.get('song')].append(r.get('layer'))

    out = []
    seen = set()
    for r in rows:
        song = r.get('song')
        album = r.get('album')
        ver = r.get('version') or ''
        m = r.get('metrics') or {}

        status, reason = 'keep', ''
        if album in ZHAO_ALBUMS:
            status, reason = 'drop', '非王晰：赵鹏专辑（参照歌手，不进主分析）'
        elif 'Live' in ver or '现场' in ver:
            status, reason = 'drop', '现场版，不是录音室'
        elif song in seen:
            status, reason = 'dup', '同一首歌在本层重复出现'
        else:
            seen.add(song)
            if album in POSITION_ALBUMS:
                reason = '王晰录音室；曲名映射待核（专辑内按位置命名）'
            elif album == '重游往昔':
                reason = '王晰录音室；分离缺失（本地只有 mp3，主对照需补分离）'
            else:
                reason = '王晰录音室主导（专辑归属）'

        voc = find_vocals(album, song)
        out.append(dict(
            album=album, song=song, version=ver,
            low_note=m.get('low_note'), low_hz=m.get('low_hz'),
            subject=('赵鹏' if album in ZHAO_ALBUMS else '王晰'),
            status=status, reason=reason,
            identity=('待核' if album in POSITION_ALBUMS else '专辑归属'),
            vocals=('有' if voc else '缺'),
            vocals_path=voc,
            other_layers=','.join(sorted(set(other_layers.get(song, [])))),
            dup_in_layer=len(by_song[song]) > 1,
        ))

    with open(OUT_CSV, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)

    c = Counter(x['status'] for x in out)
    subj = Counter(x['subject'] for x in out)
    voc = Counter((x['subject'], x['vocals']) for x in out)

    md = ['# 干净语料清单（studio_album 层，72 行）', '',
          '> 数据源：`data/vocal_measurements.json` 的 `studio_album` 层。',
          '> 只核三件事：王晰主导 / 重复版本 / 现场。时长只作初筛，不作身份判定。', '',
          '## 汇总', '',
          f'- 总行数：{len(out)}',
          f'- 王晰 {subj["王晰"]} 行｜赵鹏 {subj["赵鹏"]} 行（参照歌手）',
          f'- keep {c["keep"]}｜dup {c["dup"]}｜drop {c["drop"]}',
          f'- 王晰侧 vocals 可用：{voc[("王晰","有")]}｜缺失：{voc[("王晰","缺")]}',
          f'- 赵鹏侧 vocals 可用：{voc[("赵鹏","有")]}｜缺失：{voc[("赵鹏","缺")]}', '',
          '## 逐条', '',
          '| # | 专辑 | 曲目 | 主体 | keep/dup/drop | 理由 | 身份 | vocals |',
          '|---|---|---|---|---|---|---|---|']
    for i, x in enumerate(out, 1):
        md.append('| %d | %s | %s | %s | %s | %s | %s | %s |' % (
            i, x['album'], x['song'], x['subject'], x['status'], x['reason'],
            x['identity'], x['vocals']))
    md += ['', '## 口径说明', '',
           '1. **主体判定**按专辑归属：`Low C的诱惑` / `Ⅱ` 是赵鹏专辑，整段剔除。',
           '2. **`X自选集` 9 首**曲名映射未逐条核实（专辑内按 `01 曲目 1` 位置命名），标「待核」。',
           '3. **`重游往昔` 8 首**里有 7 首本地只有 mp3，没有 `vocals.wav`，主对照要补分离。',
           '4. 72 行内**没有**同曲重复；跨层同名（单曲/现场）只在 `other_layers` 里提示。',
           '5. 赵鹏侧有 5 首歌同时存在单曲层版本（南屏晚钟/再回首/叶塞尼亚/乌兰巴托的夜晚/贝加尔湖畔），',
           '   但赵鹏整段不进主分析，不影响。']
    open(OUT_MD, 'w', encoding='utf-8').write('\n'.join(md) + '\n')

    print('rows', len(out), dict(c), dict(subj))
    print('vocals', {str(k): v for k, v in voc.items()})
    print('wrote', OUT_CSV, OUT_MD)


if __name__ == '__main__':
    main()
