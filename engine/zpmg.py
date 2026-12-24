"""ZPMG ST01: one exact G marker, one bounded local test. No repo-writing or music generation."""
import argparse,fcntl,hashlib,json,os,pathlib,random,secrets,stat,subprocess,sys
from fractions import Fraction
SIZE=1317
CORE_SHA="94163fabec72c246048dac1c330f6d8d2e95c929c4c7ed34d8875eacfc20166a"
BLOB_SHA="592fe64bd5be2d785df035249272f3e1dc52dad5"
MAX_BYTES=20_000_000
SCOPED_BRANCH="um-omega-st01"
STATE=".um-omega-st01"
RESERVED={".git",".github",STATE,"core","engine","tests","generated","reports"}
THEMES=("Blue Tide","Violet Orbit","Aurora Passage")
class Rejected(Exception):pass
def digest(b):return hashlib.sha256(b).hexdigest()
def bounded_read(p,maximum):
    if p.is_symlink() or not p.is_file():raise Rejected("unsafe input or size")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size>maximum:raise Rejected("unsafe input or size")
        b=f.read(maximum+1)
    if len(b)>maximum:raise Rejected("input too large")
    return b
def valid_core(b):return len(b)==SIZE and digest(b)==CORE_SHA and hashlib.sha1(b"blob 1317\0"+b).hexdigest()==BLOB_SHA
def request_path(root,name,kind):
    if type(name)!=str or not name or len(name.encode("utf-8"))>240 or any(ord(c)<32 or ord(c)==127 or c=="\\" for c in name):
        raise Rejected("unsafe filename")
    bits=name.split("/")
    if any(x in ("",".","..") for x in bits) or bits[0] in RESERVED or any(x==".git" for x in bits):
        raise Rejected("reserved or traversal path")
    if pathlib.PurePosixPath(name).suffix.lower()!="."+kind:raise Rejected("wrong suffix")
    p=root
    for x in bits:
        p=p/x
        if p.is_symlink():raise Rejected("symlink")
    if not p.is_file():raise Rejected("regular existing request file required")
    return p
def plan(seed,kind):
    if type(seed)!=int or not 0<=seed<2**64:raise Rejected("invalid seed")
    rng=random.Random(seed)
    if kind=="mp3":
        return {"kind":"mp3","scope":"blocked_no_authorized_sound_generator"}
    v=rng.randrange(len(THEMES));d=rng.choice((8,10,12))
    return {"kind":"mp4","variant":v,"theme":THEMES[v],"duration_seconds":d,"fps":30,"width":1920,"height":1080,"audio":"none","scope":"silent visual test only"}
def atomic_json(p,v):
    tmp=p.with_name(p.name+".new")
    if tmp.exists() or tmp.is_symlink():raise Rejected("stale temporary record")
    with tmp.open("x",encoding="utf8") as f:
        json.dump(v,f,ensure_ascii=False,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
    os.replace(tmp,p)
def validate_silent(p,plan):
    b=bounded_read(p,MAX_BYTES)
    d=json.loads(subprocess.check_output(["ffprobe","-v","error","-protocol_whitelist","file,pipe","-f","mov","-count_frames","-show_streams","-show_format","-of","json",str(p)],timeout=45))
    streams=d["streams"]
    if len(streams)!=1:raise Rejected("expected one silent video track")
    s=streams[0]
    if s["codec_type"]!="video" or s["codec_name"]!="h264" or s["pix_fmt"]!="yuv420p" or (s["width"],s["height"])!=(1920,1080) or Fraction(s["avg_frame_rate"])!=30 or int(s["nb_read_frames"])!=plan["duration_seconds"]*30 or abs(float(d["format"]["duration"])-plan["duration_seconds"])>=.04:
        raise Rejected("video validation failed")
    subprocess.run(["ffmpeg","-nostdin","-v","error","-xerror","-protocol_whitelist","file,pipe","-f","mov","-i",str(p),"-f","null","-"],check=True,timeout=45)
    return {"sha256":digest(b),"bytes":len(b),"frames":int(s["nb_read_frames"]),"duration_seconds":plan["duration_seconds"],"audio_streams":0,"full_decode":True}
def process(root,name,kind,*,test_write=False):
    root=pathlib.Path(root).resolve()
    if not root.is_dir() or kind not in ("mp3","mp4"):raise Rejected("invalid scope")
    path=request_path(root,name,kind)
    core=root/"core"/"G-Omega.sh"
    if core.parent.is_symlink():raise Rejected("core path symlink")
    b=bounded_read(core,SIZE)
    if not valid_core(b):raise Rejected("canonical core invalid")
    state=root/STATE
    if state.is_symlink():raise Rejected("state symlink")
    state.mkdir(exist_ok=True)
    lock=state/"lock"
    lockfd=os.open(lock,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    with os.fdopen(lockfd,"a+b") as fd:
        if not stat.S_ISREG(os.fstat(fd.fileno()).st_mode):raise Rejected("unsafe lock")
        fcntl.flock(fd.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        rid=digest((kind+"\0"+name+"\0"+CORE_SHA).encode())
        rec=state/rid
        if rec.exists() or rec.is_symlink():
            # Never trust existing metadata as authorization; no retry or replacement.
            raise Rejected("duplicate or incomplete prior request; manual inspection needed")
        marker=bounded_read(path,SIZE)
        if marker!=b:raise Rejected("request must be exact G bytes; marker is never executed")
        rec.mkdir()
        (rec/"original-G.sh").write_bytes(marker)
        seed=secrets.randbits(64); params=plan(seed,kind)
        record={"request_id":rid,"path":name,"canonical_sha256":CORE_SHA,"original_sha256":digest(marker),"seed":seed,
                "plan":params,"status":"PENDING","test_only":True,"automatic_remote_write":False,"retry_limit":0}
        atomic_json(rec/"request.json",record)
        if kind=="mp3":
            record["status"]="BLOCKED_SOUND_UNAVAILABLE";atomic_json(rec/"request.json",record);return record
        if not test_write:
            record["status"]="PLANNED_ONLY";atomic_json(rec/"request.json",record);return record
        try:
            staged=rec/"staged.mp4"
            renderer=pathlib.Path(__file__).resolve().with_name("zpmg_visual.py")
            rendered=subprocess.run([sys.executable,str(renderer),str(seed),str(params["duration_seconds"]),str(params["variant"]),str(staged)],capture_output=True,check=True,timeout=150)
            (rec/"renderer.log").write_bytes(rendered.stdout+rendered.stderr)
            record["validation"]=validate_silent(staged,params)
            if bounded_read(path,SIZE)!=marker:raise Rejected("request changed before replacement")
            # Same local authorized test path, atomic rename only after validation.
            os.replace(staged,path)
            record["status"]="VERIFIED_SILENT_TEST"
            atomic_json(rec/"request.json",record)
            return record
        except Exception as e:
            record["status"]="FAILED_STOP";record["error_type"]=type(e).__name__
            atomic_json(rec/"request.json",record)
            raise
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=("mp3","mp4"));p.add_argument("name");p.add_argument("--root",required=True,type=pathlib.Path)
    p.add_argument("--test-write",action="store_true",help="explicit local sandbox test; never enables remote writes")
    a=p.parse_args()
    try:print(json.dumps(process(a.root,a.name,a.kind,test_write=a.test_write),ensure_ascii=False,indent=2))
    except (Rejected, OSError, subprocess.SubprocessError, ValueError) as e:
        print(str(e),file=sys.stderr);return 2
    return 0
if __name__=="__main__":raise SystemExit(main())
