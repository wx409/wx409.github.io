# -*- coding: utf-8 -*-
import glob
import json
import os

CTL = r'D:\wx409.github.io\_work\ctl'
for p in sorted(glob.glob(os.path.join(CTL, '*_gap10.json'))):
    d = json.load(open(p, encoding='utf-8'))
    ts = d['touches']
    conn = [t for t in ts if t['connected_in'] or t['connected_out']]
    if not conn:
        continue
    print('===', os.path.basename(p), 'n=%d conn=%d' % (len(ts), len(conn)))
    for t in conn:
        print('  t=%.2f med=%.1f pre=%s post=%s jump_in=%s jump_out=%s chain=%d/%d hi=%d/%d tight=%s'
              % (t['t_start'], t['median_hz'], t['pre_f0'], t['post_f0'],
                 t['jump_in_semi'], t['jump_out_semi'], t['chain_in'], t['chain_out'],
                 t['hi_run_in'], t['hi_run_out'],
                 t['connected_in_tight'] or t['connected_out_tight']))
