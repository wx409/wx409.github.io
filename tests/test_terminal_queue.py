"""Local bare repositories only. No scheduled tasks, network or production paths."""
import datetime as dt,json,os,sys,tempfile,subprocess as sp,unittest
from unittest.mock import patch
from pathlib import Path
import openpyxl
PB=Path(__file__).resolve().parents[1]/'project_b'
sys.path.insert(0,str(PB))
import build_snapshot_from_official as mod
from publish_lock import publish_lock
from publish_guard import push_checked
os.environ['GIT_ALLOW_PROTOCOL']='file'
os.environ['GIT_TERMINAL_PROMPT']='0'
DAY=dt.date(2026,12,25)
class Clock(dt.datetime):
    @classmethod
    def now(cls,tz=None):
        return cls(2026,12,25,23,58,2) if '2358' in sys.argv else cls(2026,12,26,0,10,3)

class Queue(unittest.TestCase):
    def git(self,*args):
        return sp.check_output(['git','-C',str(self.root),*args],text=True).strip()
    def write(self,k,b):
        p=self.root/k
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_bytes(b)
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d=Path(tmp.name)
        self.root=d/'site'
        self.base=d/'inputs'
        self.priv=d/'private'
        self.remote=d/'origin.git'
        self.base.mkdir()
        self.root.mkdir()
        self.git('init','-q','-b','main')
        self.git('config','user.name','fixture')
        self.git('config','user.email','test@localhost')
        self.git('config','core.autocrlf','false')
        self.git('init','-q','--bare',str(self.remote))
        self.git('remote','add','origin',str(self.remote))
        self.lock=str(d/'publish.lock')
        env=patch.dict(os.environ,WX409_PUBLISH_LOCK_PATH=self.lock)
        env.start();self.addCleanup(env.stop)
        self.source=self.base/'2026.12.25.xlsx'
        wb=openpyxl.Workbook()
        wb.active.append(['歌曲名称','演唱者','音乐指数','当前时间','链接','状态'])
        wb.active.append(['测试','王晰',1,'23:30','https://invalid.local/?mid=Ab12','成功'])
        wb.save(self.source)
        ts=dt.datetime(2026,12,25,23,55,44).timestamp()
        os.utime(self.source,(ts,ts))
        for k,b in zip(mod.PATHS,[b'[]',b'{"date":"2026-12-01"}\n',b'{}',b'legacy']):
            self.write(k,b)
        self.cat='data/platform_catalog.json'
        self.write(self.cat,mod.jbytes({'rows':[dict(platform='qqmusic',platform_song_id='Ab12',title='测试')]}))
        self.git('add','--',*mod.PATHS,self.cat)
        self.git('commit','-qm','base')
        self.git('push','-q','origin','main')
        self.head=self.git('rev-parse','HEAD')
    def cli(self,stage='0010',busy=False):
        args=['snapshot','--publish','--root',str(self.root),'--private',str(self.priv),'--source',str(self.base),'--stage',stage]
        with patch.object(sys,'argv',args),patch.object(mod.dt,'datetime',Clock),patch.object(mod,'dashboard_busy',return_value=busy):
            return mod.main()
    def snap(self):return [(self.root/k).read_bytes() for k in mod.PATHS]
    def test_capture_defer_retry_duplicate(self):
        with publish_lock('core'):
            self.assertEqual(self.cli('2358'),0)
            self.assertTrue(list(self.priv.glob('2026-12-25_*.json')))
            self.assertEqual(self.cli(),75)
            self.assertEqual(self.git('rev-parse','HEAD'),self.head)
        self.assertEqual(self.cli('retry'),0)
        tip=self.git('rev-parse','HEAD')
        self.assertEqual(set(self.git('diff','--name-only',self.head,tip).splitlines()),set(mod.PATHS))
        self.assertEqual(self.git('ls-remote','origin','refs/heads/main').split()[0],tip)
        self.assertEqual(self.cli(),0)
        self.assertEqual(self.cli('retry'),0)
        self.assertEqual(self.git('rev-parse','HEAD'),tip)
        self.assertEqual(len(self.snap()[1].splitlines()),2)
    def test_unknown_dirty(self):
        self.write(mod.PATHS[3],b'hand edit')
        before=self.snap()
        self.assertEqual(self.cli(),75)
        self.assertEqual(before,self.snap())
    def test_lock_other_process(self):
        cmd=[sys.executable,'-B','-c','import sys;sys.path.insert(0,sys.argv[1]);from publish_lock import publish_lock\nwith publish_lock("other"):print("held",flush=True);input()',str(PB)]
        with sp.Popen(cmd,stdin=sp.PIPE,stdout=sp.PIPE,text=True) as child:
            try:
                self.assertEqual(child.stdout.readline().strip(),'held')
                self.assertEqual(self.cli('2358'),0)
                self.assertEqual(self.cli(),75)
            finally:child.communicate('\n',timeout=10)
        self.assertEqual(self.cli('retry'),0)
    def test_dashboard(self):
        self.assertEqual(self.cli(busy=True),75)
        self.assertEqual(self.cli('retry'),0)
    def test_newer(self):
        self.write(mod.PATHS[0],b'[{"date":"2026-12-26"}]')
        self.git('commit','-qm','newer','--',mod.PATHS[0])
        self.git('push','-q','origin','main')
        before=self.snap()
        self.assertEqual(self.cli(),75)
        self.assertEqual(before,self.snap())
    def test_remote(self):
        tree=self.git('rev-parse','HEAD^{tree}')
        tip=self.git('commit-tree',tree,'-p',self.head,'-m','independent')
        self.git('push','-q','origin',tip+':refs/heads/main')
        before=self.snap()
        self.assertEqual(self.cli(),75)
        self.assertEqual(self.snap(),before)
    def test_unknown_staged(self):
        self.write('other.txt',b'private')
        self.git('add','--','other.txt')
        self.assertEqual(self.cli(),75)
        self.assertEqual(self.git('diff','--cached','--name-only'),'other.txt')
    def test_mutated_source(self):
        self.assertEqual(self.cli(busy=True),75)
        self.source.write_bytes(b'changed')
        self.assertEqual(self.cli('retry'),75)
        self.assertEqual(self.git('rev-parse','HEAD'),self.head)
    def test_no_publish_wrong_date(self):
        os.utime(self.source,(1,1))
        self.assertEqual(self.cli(),2)
        self.assertEqual(self.git('rev-parse','HEAD'),self.head)
    def test_retry_failed_push(self):
        with patch('publish_guard.push_checked',side_effect=RuntimeError('simulation')):
            self.assertEqual(self.cli(),75)
        h=self.git('rev-parse','HEAD')
        self.assertNotEqual(h,self.head)
        self.assertEqual(self.cli('retry'),0)
        self.assertEqual(self.git('ls-remote','origin','refs/heads/main').split()[0],h)
    def test_wrong_path(self):
        self.write(self.cat,b'{}')
        self.git('commit','-qm','unapproved','--',self.cat)
        with self.assertRaises(RuntimeError):
            push_checked(self.root,self.head,self.git('rev-parse','HEAD'),mod.PATHS)
        self.assertEqual(self.git('ls-remote','origin','refs/heads/main').split()[0],self.head)


    def test_real_cli_fixture_and_slash(self):
        from datetime import datetime
        t=mod.num
        self.assertIsNone(t('/'))
        self.assertIsNone(t('／'))
        self.assertIsNone(t('NaN'))
        self.assertEqual(t('2,171'),2171)
        wb=openpyxl.load_workbook(self.source)
        wb.active.append(['测试','王晰','/','23:35','https://invalid.local/?mid=Ab12','成功'])
        wb.save(self.source)
        ts=datetime(2026,12,25,23,55,44).timestamp()
        os.utime(self.source,(ts,ts))
        args=[sys.executable,'-B','-X','utf8',str(PB/'build_snapshot_from_official.py'),'--stage','0010','--root',str(self.root),'--source',str(self.base),'--private',str(self.priv),'--fixture-now','2026-12-26T00:10:03']
        sp.run(args,check=True,capture_output=True)
        state=json.loads(self.snap()[2])
        self.assertEqual((state['source_rows'],state['observed_rows']),(2,1))
        self.assertEqual(state['expected_data_day'],'2026-12-25')
        self.assertNotEqual(sp.run(args+['--publish'],capture_output=True).returncode,0)
    def test_late_mtime(self):
        ts=dt.datetime(2026,12,26,0,15,1).timestamp()
        os.utime(self.source,(ts,ts))
        self.assertEqual(self.cli(),2)
        self.assertFalse(list(self.priv.glob('publish_pending_v1/*/request.json')))
    def test_duplicate_history(self):
        row=b'{"observation_id":"old","date":"2026-12-01"}\n'
        self.write(mod.PATHS[1],row+row)
        self.git('commit','-qm','bad history','--',mod.PATHS[1])
        self.git('push','-q','origin','main')
        before=self.snap()
        self.assertEqual(self.cli(),75)
        self.assertEqual(before,self.snap())
    def test_private_hash(self):
        self.assertEqual(self.cli(busy=True),75)
        next(self.priv.glob('2026-12-25_*.json')).write_bytes(b'{}')
        self.assertEqual(self.cli('retry'),75)
        self.assertEqual(self.git('rev-parse','HEAD'),self.head)
    def test_owner_whitelist(self):
        import publish_owned as po
        self.write('data/listener_now.json',b'{}')
        self.git('add','--','data/listener_now.json')
        self.git('commit','-qm','listener base')
        self.git('push','-q','origin','main')
        self.write('data/listener_now.json',b'{"fixture":true}')
        self.write(mod.PATHS[3],b'hand')
        with patch.object(po,'ROOT',self.root):
            self.assertEqual(po.publish('listener_now'),0)
        self.assertEqual(self.git('diff','--name-only','HEAD^','HEAD'),'data/listener_now.json')
        self.assertEqual(self.snap()[3],b'hand')
    def test_target_owners_disjoint(self):
        import publish_owned as po
        for paths in po.OWNERS.values():
            self.assertFalse(set(mod.PATHS)&set(paths))
        self.assertFalse(set(mod.PATHS)&set((PB/'core_outputs.txt').read_text('utf8').splitlines()))
    def test_next_scheduled_safe_window(self):
        import publish_owned as po
        for k in po.OWNERS['index_watch']:self.write(k,b'{}')
        self.git('add','--',*po.OWNERS['index_watch'])
        self.git('commit','-qm','index fixture')
        self.git('push','-q','origin','main')
        with publish_lock('other'):
            self.assertEqual(self.cli(),75)
        self.write('data/external_stats.json',b'{"fixture":1}')
        with patch.object(po,'ROOT',self.root),patch.object(mod,'PRIVATE',self.priv),patch.object(mod,'SOURCE',self.base),patch.object(mod,'dashboard_busy',return_value=False):
            self.assertEqual(po.publish('index_watch'),0)
        self.assertEqual(self.git('diff','--name-only','HEAD^','HEAD'),'data/external_stats.json')
        self.assertEqual(set(self.git('diff','--name-only','HEAD^^','HEAD^').splitlines()),set(mod.PATHS))
        self.assertEqual(len(self.snap()[1].splitlines()),2)

    def test_no_public_read_needed_at_capture(self):
        self.write(mod.PATHS[0],b'in-progress json')
        self.write(mod.PATHS[1],b'in-progress history')
        before=self.snap()
        self.assertEqual(self.cli('2358'),0)
        self.assertEqual(self.snap(),before)
        self.assertTrue(list(self.priv.glob('2026-12-25_*.json')))

    def test_temporary_dirty_returns_to_clean(self):
        before=self.snap()
        self.write(mod.PATHS[3],b'building')
        self.assertEqual(self.cli(),75)
        self.assertEqual(self.snap()[3],b'building')
        self.write(mod.PATHS[3],before[3])  # fixture writer completes
        self.assertEqual(self.cli('retry'),0)
        self.assertEqual(len(self.snap()[1].splitlines()),2)

    def test_wrong_branch(self):
        self.git('switch','-q','-c','other')
        self.assertEqual(self.cli(),75)
        self.assertEqual(self.git('rev-parse','HEAD'),self.head)


    def test_missing_then_bad_catalog(self):
        cat=self.root/self.cat
        data=cat.read_bytes()
        cat.unlink()
        self.assertEqual(self.cli("2358"),2)
        rec=next(self.priv.glob("2026-12-25_*.json"))
        raw=rec.read_bytes()
        self.assertEqual(json.loads(raw)["observations"][0]["identity_status"],"catalog_unknown")
        self.assertTrue(json.loads(next(self.priv.glob("*_2358_*.json")).read_bytes())["identity_pending"])
        cat.write_bytes(b"{")
        self.assertEqual(self.cli(),75)
        cat.write_bytes(data)
        self.assertEqual(self.cli("retry"),0)
        self.assertEqual(raw,rec.read_bytes())
        self.assertEqual(json.loads(self.snap()[0])[0]["identity_status"],"catalog_match")

    def test_changed_before_ticket(self):
        cat=self.root/self.cat
        data=cat.read_bytes()
        cat.write_bytes(b"null")
        self.assertEqual(self.cli("2358"),2)
        rec=next(self.priv.glob("2026-12-25_*.json"))
        cap=json.loads(rec.read_bytes())
        cap["observations"][0]["index"]=99
        rec.write_bytes(mod.jbytes(cap))
        cat.write_bytes(data)
        self.assertEqual(self.cli(),75)
        self.assertEqual(self.git("rev-parse","HEAD"),self.head)

    def test_wait_year(self):
        line="2026-12-31 23:56:02,023 - INFO - 等待中... 下次【极速】: 01-01 08:05"
        for when in ("2026-12-31 23:58","2027-01-01 00:10"):
            self.assertTrue(mod.waiting_now(line,dt.datetime.fromisoformat(when)))
        for when in ("2026-01-01 00:10","2027-01-01 08:05","2027-12-31 23:58"):
            self.assertFalse(mod.waiting_now(line,dt.datetime.fromisoformat(when)))

    def test_legacy_lock(self):
        self.priv.mkdir()
        p=self.priv/"terminal_snapshot.lock"
        p.write_bytes(b"unknown")
        with self.assertRaises(OSError),mod.lock(self.priv):pass
        self.assertEqual(p.read_bytes(),b"unknown")

    @unittest.skipUnless(os.name=="nt","Windows delete on close")
    def test_exit_private_lock(self):
        cmd="import sys,os,pathlib;sys.path.insert(0,sys.argv[1]);import build_snapshot_from_official as m\nwith m.lock(pathlib.Path(sys.argv[2])):os._exit(17)"
        self.assertEqual(sp.run([sys.executable,"-B","-c",cmd,str(PB),str(self.priv)]).returncode,17)
        with mod.lock(self.priv):
            with self.assertRaises(OSError):
                os.open(self.priv/"terminal_snapshot.lock",os.O_CREAT|os.O_EXCL|os.O_WRONLY)

    def test_review_only_after_new_receipt(self):
        self.assertEqual(self.cli(busy=True),75)
        q=next(mod.queue_dir(self.priv).glob("*/request.json"))
        newer=self.base/"2026.12.26.xlsx"
        newer.write_bytes(self.source.read_bytes())
        now=dt.datetime(2026,12,26,23,58)
        t=now.timestamp()
        os.utime(newer,(t,t))
        state=mod.make(self.root,self.base,self.priv,now.date(),now,"0010",capture=True)[2]
        later=mod.ticket(self.priv,self.base,state)
        with patch.object(mod,"dashboard_busy",return_value=False):
            tip=mod.deliver(self.root,self.base,self.priv,later)
        before=self.snap()
        self.assertEqual(self.cli("retry"),75)
        self.assertFalse((q.parent/"manual_review.json").exists())
        self.assertTrue((later.parent/"done.json").exists())
        self.assertEqual(self.cli("retry"),75)
        self.assertTrue((q.parent/"manual_review.json").exists())
        self.assertFalse((q.parent/"done.json").exists())
        count=len(list(q.parent.glob("attempt_*")))
        self.assertEqual(self.cli("retry"),0)
        self.assertEqual(count,len(list(q.parent.glob("attempt_*"))))
        self.assertEqual(before,self.snap())

if __name__=='__main__':unittest.main(verbosity=2)
