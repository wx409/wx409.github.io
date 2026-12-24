from pathlib import Path
import json
root=Path(__file__).resolve().parents[1]/'data'
def get(f):return json.loads((root/f).read_text(encoding='utf8'))
def test_night():
    early,late=get('vnext/night_versions.json')['versions']
    assert early['work_id']!=late['work_id'] and 'qq' not in early
    for v in [early,late]:
        rows=[r for r in get('platform_catalog.json')['rows'] if r['platform']=='kugou' and r['platform_song_id']==v['kugou']]
        assert len(rows)==1 and rows[0]['title']=='夜' and rows[0]['release_date']==v['release']
    assert get('credits_full.json')['songs']['夜']['mid']==late['qq']
    assert get('songs_meta.json')['songs']['夜']['mid'].split(':')[-1]==late['qq']
    assert early['credits']['composer']!=late['credits']['composer']
if __name__=='__main__':test_night()
