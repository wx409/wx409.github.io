from pathlib import Path
import json, re
root=Path(__file__).resolve().parents[1]
def read(name):return (root/name).read_text('utf8')
def test_awards():
    pr=json.loads(read('data/vnext/public_relations.json'))
    assert pr==json.loads(read('vnext/data/public_relations.json'))
    assert pr==json.loads(read('vnext/data/vnext_data.js').split('window.VNEXT = ',1)[1].strip().rstrip(';'))['pr']
    timeline=json.loads(read('data/timeline.json'))
    sources={s['id']:s for s in pr['sources']}
    for key,year,award in [('jinzhong','2011','第八届中国音乐金钟奖流行音乐大赛男子组金奖'),('competition','2013','第十五届青歌赛流行唱法总冠军'),('junwenhui','2014','第十届全军文艺汇演声乐表演个人一等奖')]:
        node,=[n for n in pr['nodes'] if n['id']=='milestone:'+key]
        edge,=[r for r in pr['relations'] if r['id']=='person:'+key]
        assert edge['to']==node['id'] and node['date']==edge['date']==year
        assert node['public_summary']==edge['public_summary'] and award in node['public_summary']
        assert node['source_ids']==edge['source_ids']
        assert timeline[int(sources['time-'+key]['pointer'][1:])]['date']==year
        assert node.get('award_ceremony_date')==('2011-09-10' if year=='2011' else None)
        for f in ['vnext/index.html','vnext/career.html']:
            s=read(f)
            assert award in s and '年表登记的生涯起点之一' not in s
            assert sources['award14east' if year=='2014' else 'award'+year[-2:]]['url'] in s
    for f in ['index.html','vnext/index.html']:
        assert '2011 · 金钟奖<br>2013 · 青歌赛<br>2014 · 全军文艺汇演' in read(f)
if __name__=='__main__':test_awards()
