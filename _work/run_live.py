# -*- coding: utf-8 -*-
"""8 对同曲现场：touch_map + 逐对并列。"""
import csv
import json
import sys
from pathlib import Path

PROJ = r'D:\wx409.github.io\project_b'
sys.path.insert(0, PROJ)
import touch_map  # noqa: E402

touch_map.GAP_TOL = 10
touch_map.HIGH_HOLD_FRAMES = 15

LIVE = Path(r'D:\wx409.github.io\_work\live')
LOG = LIVE / 'pairs.log'
LOG.write_text('', encoding='utf-8')

SONGS = ['莫斯科郊外的晚上', '如愿', '晚风', '乌兰巴托的夜晚',
         '叶塞尼亚', '一生守候', '月亮代表我的心', '这世界那么多人']


def pick(res):
    ts = res['touches']
    if not ts:
        return None
    main = [t for t in ts if t['tier'] == 'main']
    pool = main if main else ts
    return min(pool, key=lambda t: t['median_hz'])


rows = []
for i, song in enumerate(SONGS, 1):
    rec = dict(song=song)
    for side in ('wang', 'zhao'):
        f = LIVE / ('p%02d_%s_voc16.wav' % (i, side))
        if not f.exists():
            rec[side] = None
            print('MISSING', f, flush=True)
            continue
        res = touch_map.analyze(f, 'viterbi', LOG, device='cuda')
        (LIVE / ('p%02d_%s.json' % (i, side))).write_text(
            json.dumps(res, ensure_ascii=False, indent=2), encoding='utf-8')
        rec[side] = pick(res)
        t = rec[side]
        print('%s %s: n=%d pick=%s' % (
            song, side, res['n_touches'],
            ('%.2fs %.2fs %.1fHz jump=%s %s' % (t['t_start'], t['dur_s'],
             t['median_hz'], t['jump_in_semi'], t['entry_type'])) if t else 'none'),
            flush=True)
    rows.append(rec)

with open(LIVE / 'pairs.csv', 'w', newline='', encoding='utf-8-sig') as f:
    w = csv.writer(f)
    w.writerow(['song', 'wang_t', 'wang_dur', 'wang_hz', 'wang_jump', 'wang_entry',
                'zhao_t', 'zhao_dur', 'zhao_hz', 'zhao_jump', 'zhao_entry'])
    for r in rows:
        a, b = r.get('wang'), r.get('zhao')
        w.writerow([r['song']] + ([a['t_start'], a['dur_s'], a['median_hz'],
                                   a['jump_in_semi'], a['entry_type']] if a else [''] * 5) +
                   ([b['t_start'], b['dur_s'], b['median_hz'],
                     b['jump_in_semi'], b['entry_type']] if b else [''] * 5))

print('DONE', len(rows), flush=True)
