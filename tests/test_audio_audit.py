import pathlib, sys, tempfile, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"engine"))
from audio_audit import AuditError, check_local, goal_status, metrics_from_log
class TestAudit(unittest.TestCase):
    def test_mp3_target(self):
        self.assertEqual(goal_status({"duration_s":900,"format":"mp3","codec":"mp3","bit_rate_bps":320000}),[])
    def test_mp3_reject(self):
        self.assertEqual(len(goal_status({"duration_s":179.92,"format":"mp3","codec":"mp3","bit_rate_bps":192000})),2)
    def test_wav_target(self):
        self.assertEqual(goal_status({"duration_s":900,"format":"wav","sample_rate_hz":48000,"bits_per_sample":24,"codec":"pcm_s24le"}),[])
    def test_wav_source_not_master(self):
        self.assertEqual(len(goal_status({"duration_s":900,"format":"wav","sample_rate_hz":48000,"bits_per_sample":16,"codec":"pcm_s16le"})),1)
    def test_parse(self):
        x=metrics_from_log("I: -16.2 LUFS\nPeak: -1.1 dBFS\nPeak level dB: -0.15\nsilence_duration: 2.4")
        self.assertEqual((x["integrated_lufs"],x["true_peak_dbtp"],x["sample_peak_dbfs"],x["longest_silence_s"]),(-16.2,-1.1,-0.15,2.4))
        self.assertFalse(x["near_full_scale"])
    def test_missing_metrics(self):
        self.assertIsNone(metrics_from_log("")["integrated_lufs"])
    def test_near_peak(self):
        self.assertTrue(metrics_from_log("Peak level dB: -0.01")["near_full_scale"])
    def test_invalid_path(self):
        with self.assertRaises(AuditError):check_local("does-not-exist.mp3")
    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"x.wav";p.write_bytes(b"not audio")
            link=pathlib.Path(d)/"link.wav";link.symlink_to(p)
            with self.assertRaises(AuditError):check_local(link)
if __name__=="__main__":unittest.main()
