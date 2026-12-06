# -*- coding: utf-8 -*-
import glob
import json
import os

CTL = r'D:\wx409.github.io\_work\ctl'
for p in sorted(glob.glob(os.path.join(CTL, 's*.json'))):
    if 'viterbi' in p:
        continue
    d = json.load(open(p, encoding='utf-8'))
    ts = d['touches']
    n = len(ts)
    pre = sum(1 for t in ts if t['pre_f0'] is not None)
    post = sum(1 for t in ts if t['post_f0'] is not None)
    cin = sum(1 for t in ts if t['chain_in'] > 0)
    cout = sum(1 for t in ts if t['chain_out'] > 0)
    jump = [t['jump_in_semi'] for t in ts if t['jump_in_semi'] is not None]
    hi = [max(t['hi_run_in'], t['hi_run_out']) for t in ts]
    print('%-22s n=%3d pre=%3d post=%3d chain_in=%3d chain_out=%3d maxjump=%s maxhi=%s'
          % (os.path.basename(p), n, pre, post, cin, cout,
             ('%.1f' % max(jump)) if jump else '-', max(hi) if hi else '-'))
