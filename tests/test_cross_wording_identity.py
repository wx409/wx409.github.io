import unittest,importlib.util,json,pathlib
ROOT=pathlib.Path(__file__).resolve().parents[1]; HERE=pathlib.Path(__file__).with_name('build_cross_wording.py'); MOD=HERE if HERE.exists() else ROOT/'project_b'/'build_cross_wording.py';spec=importlib.util.spec_from_file_location('crossword',MOD);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
D=ROOT/'data' if (ROOT/'data'/'activity_master.json').exists() else pathlib.Path(r'D:\wx409.github.io\data')
def event(dt,city='上海',tour='二巡'):return {'date':dt,'city':city,'tour':tour,'key':dt,'songs':[],'venue':''}
class CrossTests(unittest.TestCase):
 def test_multi_no_date_unresolved(self):self.assertIsNone(m.choose({'source':'二巡上海', 'part_title':'talk'},[event('2021-03-07'),event('2021-03-08')])[0])
 def test_explicit_source_date(self):self.assertEqual(m.choose({'source':'一巡北京收官20200102_p14.m4a'},[event('2019-08-16'),event('2020-01-02')])[0]['date'],'2020-01-02')
 def test_part_title_dates_split(self):
  cs=[event('2021-03-07'),event('2021-03-08')]
  for d in (7,8):self.assertEqual(m.choose({'source':'二巡上海2021_全程','part_title':f'talk 3.{d}'},cs)[0]['date'],f'2021-03-0{d}')
 def test_conflict_and_missing_dates_fail_closed(self):
  cs=[event('2021-03-07'),event('2021-03-08')]
  self.assertIsNone(m.choose({'source':'二巡上海20210307','part_title':'talk 3.8'},cs)[0]);self.assertIsNone(m.choose({'source':'二巡上海20210309','part_title':'talk'},cs)[0]);self.assertIsNone(m.choose({'source':'二巡上海','part_title':'talk 3.9'},cs)[0])
 def test_unique_city_only_candidate(self):self.assertEqual(m.choose({'source':'一巡上海','part_title':'talk'},[event('2021-03-07')])[1],'unique_tour_city_candidate')
 def test_activity_join_conflicts(self):
  e=event('2021-03-07');rows=[{'date':e['date'],'city':'北京','kind':'巡演/音乐会','title':'另场','note':'长表命中=2021-03-07 北京'}, {'date':e['date'],'city':'上海','kind':'巡演/音乐会','title':'错日期','note':'长表命中=2021-03-08 上海'}, {'date':e['date'],'city':'上海','kind':'巡演/音乐会','title':'上海站彩排','note':'长表命中=2021-03-07 上海'}, {'date':e['date'],'city':'上海','kind':'巡演/音乐会','title':'待核','note':'长表命中=nan'}, {'date':e['date'],'city':'上海','kind':'巡演/音乐会','title':'本场','note':'长表命中=2021-03-07 上海'}]; a=m.act_join(e,rows);self.assertEqual(a['matched_titles'],['本场']);self.assertEqual(a['same_date_city_pending'],['待核']);self.assertEqual(sum(a['excluded_counts'].values()),3)
 def test_actual_sources_and_no_public_quotes(self):
  res=m.build(*[m.read(D/f) for f in ('activity_master.json','tour_talks_sentences.json','setlists.json','song_aliases.json')]);by={e['date']:e for e in res['events']};self.assertEqual(len(by),12);self.assertNotIn('2019-08-16',by);self.assertNotIn('2023-12-31',by);self.assertEqual(by['2020-01-02']['talk_layer']['n_sent'],214);self.assertEqual(by['2024-04-06']['talk_layer']['n_sent'],52);self.assertEqual((by['2021-03-07']['talk_layer']['n_sent'],by['2021-03-08']['talk_layer']['n_sent']),(37,45));self.assertEqual(by['2021-03-07']['act_layer']['n_rows'],0);self.assertEqual(by['2026-08-23']['act_layer']['n_rows'],1);self.assertEqual(res['layer_counts']['date_supported_sentences'],754);self.assertEqual(res['layer_counts']['candidate_sentences'],705);self.assertEqual(res['layer_counts']['talk_sentences'],1459);self.assertTrue(all(not e['talk_layer']['sample'] for e in by.values()));self.assertNotIn('基本一致，无明确冲突',json.dumps(res,ensure_ascii=False));self.assertEqual(sum(len(e['talk_layer']['parts']) for e in by.values()),67)
if __name__=='__main__':unittest.main(verbosity=2)
