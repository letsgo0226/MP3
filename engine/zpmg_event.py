"""Read-only branch push detector. No remote writing, no execution of marker content."""
import json,pathlib,re,subprocess,sys,tempfile
from zpmg import Rejected, request_path, bounded_read, valid_core, process, SIZE
def run(repo,event,kind):
    repo=pathlib.Path(repo).resolve()
    if event.get("ref")!="refs/heads/um-omega-st01" or event.get("deleted"):
        return {"status":"SKIP_SCOPE"}
    before,after=event.get("before"),event.get("after")
    if not all(type(v)==str and re.fullmatch("[0-9a-f]{40}",v) and v!="0"*40 for v in (before,after)):
        return {"status":"SKIP_UNVERIFIED_COMMIT_RANGE"}
    def git(*a):
        return subprocess.check_output(["git","-C",str(repo),*a],timeout=10)
    if git("rev-parse","HEAD").decode().strip()!=after:raise Rejected("checkout/event head mismatch")
    try:
        raw=git("diff","--no-ext-diff","--no-textconv","--no-renames","--name-only","--diff-filter=A","-z",before,after,"--")
    except subprocess.CalledProcessError:
        return {"status":"SKIP_UNAVAILABLE_COMMIT_RANGE"}
    names=raw.split(b"\0");names=[x.decode("utf8") for x in names if x]
    if len(names)>64:raise Rejected("changed-path bound")
    valid=[]
    for name in names:
        if pathlib.PurePosixPath(name).suffix.lower()!="."+kind:continue
        try:
            q=request_path(repo,name,kind)
            if valid_core(bounded_read(q,SIZE)):valid.append((name,q))
        except Rejected:continue
    if len(valid)!=1:return {"status":"SKIP_CANDIDATE_COUNT","count":len(valid)}
    name,q=valid[0]
    # Existing durable archive is a stop condition, even if a path is re-added.
    import hashlib
    from zpmg import CORE_SHA,STATE
    rid=hashlib.sha256((kind+"\0"+name+"\0"+CORE_SHA).encode()).hexdigest()
    if (repo/STATE/rid).exists():return {"status":"SKIP_ARCHIVED_REQUEST"}
    with tempfile.TemporaryDirectory(prefix="zpmg-event-") as t:
        r=pathlib.Path(t);(r/"core").mkdir()
        (r/"core/G-Omega.sh").write_bytes(bounded_read(repo/"core/G-Omega.sh",SIZE))
        target=r/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(bounded_read(q,SIZE))
        result=process(r,name,kind,test_write=True)
        result["event_head"]=after;result["remote_write_performed"]=False
        return result
if __name__=="__main__":
    if len(sys.argv)!=4 or sys.argv[1] not in ("mp3","mp4"):raise SystemExit("kind repo event-json")
    try:
        event=json.loads(pathlib.Path(sys.argv[3]).read_text())
        print(json.dumps(run(sys.argv[2],event,sys.argv[1]),ensure_ascii=False,indent=2))
    except (Rejected,OSError,ValueError,subprocess.SubprocessError) as e:
        print(str(e),file=sys.stderr);raise SystemExit(2)
