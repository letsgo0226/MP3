import pathlib,subprocess,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"engine"))
from zpmg_event import run
from zpmg import Rejected,STATE
CORE=pathlib.Path(__file__).resolve().parents[1]/"core/G-Omega.sh"
class Event(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.r=pathlib.Path(self.t.name)
        self.git("init","-q");self.git("config","user.name","Test");self.git("config","user.email","test@example.invalid")
        (self.r/"core").mkdir();(self.r/"core/G-Omega.sh").write_bytes(CORE.read_bytes())
        self.commit("base");self.before=self.head()
    def tearDown(self):self.t.cleanup()
    def git(self,*a):return subprocess.check_output(["git","-C",str(self.r),*a],stderr=subprocess.DEVNULL,timeout=10)
    def commit(self,m):self.git("add",".");self.git("commit","-qm",m)
    def head(self):return self.git("rev-parse","HEAD").decode().strip()
    def event(self,b=None):return {"ref":"refs/heads/um-omega-st01","before":b or self.before,"after":self.head()}
    def marker(self,name): (self.r/name).write_bytes(CORE.read_bytes())
    def test_new_exact_file(self):
        self.marker("測試 新歌.mp3");self.commit("marker");r=run(self.r,self.event(),"mp3")
        self.assertEqual(r["status"],"BLOCKED_SOUND_UNAVAILABLE");self.assertFalse(r["remote_write_performed"])
        self.assertEqual((self.r/"測試 新歌.mp3").read_bytes(),CORE.read_bytes())
    def test_modified_not_new(self):
        self.marker("a.mp3");self.commit("marker");b=self.head()
        (self.r/"a.mp3").write_bytes(CORE.read_bytes()+b"\n");self.commit("modified")
        self.assertEqual(run(self.r,self.event(b),"mp3")["count"],0)
    def test_two_markers(self):
        self.marker("a.mp3");self.marker("b.mp3");self.commit("two")
        self.assertEqual(run(self.r,self.event(),"mp3"),{"status":"SKIP_CANDIDATE_COUNT","count":2})
    def test_archived(self):
        self.marker("a.mp3");self.commit("one");r=run(self.r,self.event(),"mp3")
        (self.r/STATE/r["request_id"]).mkdir(parents=True)
        self.assertEqual(run(self.r,self.event(),"mp3")["status"],"SKIP_ARCHIVED_REQUEST")
    def test_wrong_scope(self):
        e=self.event();e["ref"]="refs/heads/main"
        self.assertEqual(run(self.r,e,"mp3")["status"],"SKIP_SCOPE")
    def test_head_mismatch(self):
        self.marker("a.mp3");self.commit("one");e=self.event();e["after"]=self.before
        with self.assertRaises(Rejected):run(self.r,e,"mp3")
if __name__=="__main__":unittest.main()
