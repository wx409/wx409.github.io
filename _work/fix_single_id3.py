# -*- coding: utf-8 -*-
"""single 层按 ID3 artist 更正：赵鹏 4 首；龙源/大江东去 是王晰；赵鹏目录是群星；_赵鹏 是杨洪基。"""
import csv
import os

OUT = r'D:\wx409.github.io\_work\corpus_single_id3.csv'
BASE = r'E:\wx\论文素材_王晰作传\音域分析\分离_专辑'

ROWS = [
    # source_ref, song, id3_artist, id3_title, low_note, low_hz
    ('低音共鸣', '乌兰巴托的夜晚', '赵鹏', '乌兰巴托的夜晚', 'D2', 71.8),
    ('震撼2020', '贝加尔湖畔', '赵鹏', '贝加尔湖畔', 'D#2', 77.7),
    ('闪亮的日子 (赵鹏人声低音炮1)', '南屏晚钟', '赵鹏', '南屏晚钟', 'D2', 74.0),
    ('月光森林 (赵鹏人声低音炮2)', '再回首', '赵鹏', '再回首', 'D2', 75.1),
    ('龙源之声', '002Y5kqS2ZL5XH', '王晰', '鸿雁', 'F2', 86.5),
    ('大江东去', '大江东去', '王晰', '大江东去', 'F2', 87.2),
    ('赵鹏', '叶塞尼亚', '中唱群星', '赵鹏 - 我的神话叶', 'C#2', 70.8),
    ('_赵鹏', '002UOJKJ1hHHPB', '杨洪基', '滚滚长江东逝水', 'E2', 82.7),
]

out = []
for src, song, artist, title, note, hz in ROWS:
    p = os.path.join(BASE, src, song, 'htdemucs', 'input_ascii', 'vocals.wav')
    if artist == '赵鹏':
        status, reason = 'reference', 'ID3 artist=赵鹏；录音室参照，个案描述'
    elif artist == '王晰':
        status, reason = 'keep', 'ID3 artist=王晰；非专辑层，不进主对照'
    else:
        status, reason = 'other', 'ID3 artist=%s；非赵鹏独唱' % artist
    out.append(dict(album=src, song=song, version='single 层', low_note=note,
                    low_hz=hz, subject=artist, status=status, reason=reason,
                    identity='ID3', vocals=('有' if os.path.exists(p) else '缺'),
                    vocals_path=(p if os.path.exists(p) else ''),
                    id3_artist=artist, id3_title=title,
                    other_layers='', dup_in_layer=False))

with open(OUT, 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
    w.writeheader(); w.writerows(out)

for r in out:
    print('%-12s | %-28s | %-6s | %s | vocals=%s' % (
        r['song'], r['album'], r['subject'], r['status'], r['vocals']))
print('rows', len(out), '赵鹏', sum(1 for r in out if r['subject'] == '赵鹏'))
