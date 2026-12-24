import json,pathlib,sys,tempfile,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"engine"))
from zpmg import *
CORE=pathlib.Path(__file__).resolve().parents[1]/"core"/"G-Omega.sh"
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.r=pathlib.Path(self.temp.name);(self.r/"core").mkdir()
        self.b=CORE.read_bytes();(self.r/"core/G-Omega.sh").write_bytes(self.b)
    def tearDown(self):self.temp.cleanup()
    def marker(self,n,b=None):
        p=self.r/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(self.b if b is None else b);return p
    def test_exact(self):self.assertTrue(valid_core(self.b))
    def test_append_lf(self):self.assertFalse(valid_core(self.b+b"\n"))
    def test_plan(self):
        for i in range(100):
            a=plan(i,"mp4");self.assertEqual(a,plan(i,"mp4"));self.assertIn(a["duration_seconds"],(8,10,12));self.assertIn(a["theme"],THEMES)
    def test_unicode_block(self):
        p=self.marker("宇宙 愛.MP3");r=process(self.r,"宇宙 愛.MP3","mp3",test_write=True)
        self.assertEqual(r["status"],"BLOCKED_SOUND_UNAVAILABLE");self.assertEqual(p.read_bytes(),self.b)
        rec=self.r/STATE/r["request_id"];self.assertEqual((rec/"original-G.sh").read_bytes(),self.b);self.assertEqual(json.loads((rec/"request.json").read_text())["seed"],r["seed"])
    def test_duplicate(self):
        self.marker("A.mp3");process(self.r,"A.mp3","mp3")
        with self.assertRaises(Rejected):process(self.r,"A.mp3","mp3")
    def test_invalid(self):
        p=self.marker("bad.mp4",b'echo unauthorized')
        with self.assertRaises(Rejected):process(self.r,"bad.mp4","mp4",test_write=True)
        self.assertEqual(p.read_bytes(),b'echo unauthorized')
    def test_wrong_extension(self):
        self.marker("a.mp4")
        with self.assertRaises(Rejected):process(self.r,"a.mp4","mp3")
    def test_legal_nested(self):
        p=self.marker("songs/有空 間.mp4");r=process(self.r,"songs/有空 間.mp4","mp4")
        self.assertEqual(r["status"],"PLANNED_ONLY");self.assertEqual(p.read_bytes(),self.b)
    def test_traversal(self):
        for path in ["../x.mp4","/a.mp4","core/x.mp4","a/../x.mp4",".git/x.mp4","a//x.mp4","a\\x.mp4","a\nx.mp4"]:
            with self.assertRaises(Rejected):request_path(self.r,path,"mp4")
    def test_symlinks(self):
        marker=self.marker("real.mp4");(self.r/"link.mp4").symlink_to(marker)
        with self.assertRaises(Rejected):process(self.r,"link.mp4","mp4")
        folder=self.r/"folder";folder.mkdir();(folder/"x.mp4").write_bytes(self.b);(self.r/"s").symlink_to(folder)
        with self.assertRaises(Rejected):process(self.r,"s/x.mp4","mp4")
    def test_core_corrupt(self):
        (self.r/"core/G-Omega.sh").write_bytes(self.b+b"\n");self.marker("a.mp4")
        with self.assertRaises(Rejected):process(self.r,"a.mp4","mp4")
    def test_marker_lf(self):
        p=self.marker("a.mp4",self.b+b"\n")
        with self.assertRaises(Rejected):process(self.r,"a.mp4","mp4")
        self.assertEqual(p.read_bytes(),self.b+b"\n")
    def test_scope_state_symlink(self):
        self.marker("a.mp4");(self.r/STATE).symlink_to(self.r/"core")
        with self.assertRaises(Rejected):process(self.r,"a.mp4","mp4")
    def test_stale_pending(self):
        self.marker("a.mp4");r=process(self.r,"a.mp4","mp4");rec=self.r/STATE/r["request_id"]/"request.json"
        d=json.loads(rec.read_text());d["status"]="PENDING";rec.write_text(json.dumps(d))
        with self.assertRaises(Rejected):process(self.r,"a.mp4","mp4",test_write=True)
if __name__=="__main__":unittest.main()
