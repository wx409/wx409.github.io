# -*- coding: utf-8 -*-
import json

p = r'D:\wx409.github.io\data\vocal_measurements.json'
d = json.load(open(p, encoding='utf-8'))
rows = [r for r in d['rows'] if r.get('layer') == 'studio_album']
print('n =', len(rows))
for i, r in enumerate(rows, 1):
    m = r.get('metrics') or {}
    print('{:02d}\t{}\t{}\t{}\t{}\t{}'.format(
        i, r.get('album'), r.get('song'), m.get('low_note'),
        m.get('low_hz'), r.get('version')))
