"""Bounded validation of existing, authorized local audio files; never generates music."""
import argparse, hashlib, json, math, pathlib, re, subprocess, sys
MAX_BYTES = 600_000_000
MAX_SECONDS = 1200
TIMEOUT = 90
EXPECTED_SECONDS = 900
class AuditError(Exception): pass
def check_local(path):
    p = pathlib.Path(path)
    if p.is_symlink() or not p.is_file():
        raise AuditError("regular local file required")
    if p.suffix.lower() not in (".wav", ".mp3"):
        raise AuditError("only WAV/MP3 input")
    if not 0 < p.stat().st_size <= MAX_BYTES:
        raise AuditError("file size out of bounds")
    return p.resolve()
def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()
def run(args):
    try:
        r = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AuditError("tool unavailable or timeout") from e
    if r.returncode != 0:
        raise AuditError("media tool rejected input")
    return r
def probe(p):
    kind = p.suffix.lower()[1:]
    r = run(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-f",kind,"-show_streams","-show_format","-of","json",str(p)])
    try:
        d = json.loads(r.stdout); streams=d["streams"]; fmt=d["format"]
        if len(streams)!=1 or streams[0]["codec_type"]!="audio":
            raise AuditError("one audio-only stream required")
        s=streams[0]; duration=float(fmt["duration"]); sample_rate=int(s["sample_rate"]); channels=int(s["channels"])
        if not math.isfinite(duration) or not 0 < duration <= MAX_SECONDS or not 1 <= channels <= 2 or not 8000 <= sample_rate <= 192000:
            raise AuditError("duration, channels or sample-rate bound")
        return {"format":kind,"duration_s":duration,"codec":s["codec_name"],"sample_rate_hz":sample_rate,"channels":channels,
                "bit_rate_bps":int(s.get("bit_rate") or fmt.get("bit_rate") or 0),
                "bits_per_sample":int(s.get("bits_per_raw_sample") or s.get("bits_per_sample") or 0)}
    except (KeyError,ValueError,TypeError,json.JSONDecodeError) as e:
        raise AuditError("invalid metadata") from e
def goal_status(m, target=EXPECTED_SECONDS):
    problems=[]
    if abs(m["duration_s"]-target)>2:problems.append("duration outside ±2 s")
    if m["format"]=="mp3":
        if m["codec"]!="mp3" or m["bit_rate_bps"]!=320000:problems.append("MP3 not 320 kbps")
    elif m["format"]=="wav":
        if m["sample_rate_hz"]!=48000 or m["bits_per_sample"]!=24 or m["codec"] not in ("pcm_s24le","pcm_s24be"):
            problems.append("WAV not 48 kHz 24-bit integer PCM")
    return problems
def metrics_from_log(log):
    def last(pattern):
        hits=re.findall(pattern,log,re.M)
        return float(hits[-1]) if hits else None
    # Final EBU summary and overall astats peak (not a proof of clipping).
    integrated=last(r"^\s*I:\s*([-+]?\d+(?:\.\d+)?)\s*LUFS")
    true_peak=last(r"^\s*Peak:\s*([-+]?\d+(?:\.\d+)?)\s*dBFS")
    sample_peak=last(r"Peak level dB:\s*([-+]?\d+(?:\.\d+)?)")
    silence=[float(x) for x in re.findall(r"silence_duration:\s*(\d+(?:\.\d+)?)",log)]
    return {"integrated_lufs":integrated,"true_peak_dbtp":true_peak,"sample_peak_dbfs":sample_peak,
            "silences_at_least_2s":len(silence),"longest_silence_s":max(silence,default=0.0),
            "near_full_scale":sample_peak is not None and sample_peak>=-0.1}
def audit(path):
    p=check_local(path); m=probe(p)
    # No output audio; the filters only inspect the authorized recording.
    r=run(["ffmpeg","-nostdin","-hide_banner","-nostats","-v","info","-protocol_whitelist","file,pipe",
           "-f",m["format"],"-i",str(p),"-map","0:a:0",
           "-af","ebur128=peak=true,silencedetect=noise=-60dB:d=2,astats=metadata=0:reset=0","-f","null","-"])
    metrics=metrics_from_log(r.stderr.decode("utf-8",errors="replace"))
    issues=goal_status(m)
    if any(metrics[k] is None for k in ("integrated_lufs","true_peak_dbtp","sample_peak_dbfs")):
        issues.append("incomplete loudness/peak measurements")
    if metrics["near_full_scale"] or (metrics["true_peak_dbtp"] is not None and metrics["true_peak_dbtp"]>=0):
        issues.append("possible clipping/true-peak overload; inspect")
    if metrics["longest_silence_s"]>=2:issues.append("silence requires human review")
    return {"sha256":sha256(p),"bytes":p.stat().st_size,"metadata":m,"metrics":metrics,
            "technical_flags":issues,"target_profile_pass":not issues,"full_decode":True,"human_review_required":True,
            "release_authorized":False,"scope":"technical inspection, not artistic or rights certification"}
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("file"); a.add_argument("--authorized-local-source",action="store_true",required=True)
    a.add_argument("--require-target-profile",action="store_true")
    args=a.parse_args()
    try:
        result=audit(args.file)
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        if args.require_target_profile and not result["target_profile_pass"]:return 3
    except AuditError as e:print(str(e),file=sys.stderr);return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
