import hashlib, pathlib, secrets, random, subprocess, json
p=pathlib.Path("core/G-Omega.sh")
b=p.read_bytes()
assert len(b)==1317
assert hashlib.sha1(b"blob 1317\0"+b).hexdigest()=="592fe64bd5be2d785df035249272f3e1dc52dad5"
seed=secrets.randbits(64)
r=random.Random(seed ^ int.from_bytes(hashlib.sha256(b).digest(),"big"))
kind=__import__("sys").argv[1]
assert kind in ("mp3","mp4")
out=pathlib.Path("generated")/("1317-Hz-"+str(seed)+"."+kind)
out.parent.mkdir(exist_ok=True)
freq=r.choice([220,262,294,330,392,440,523,1317])
args=["ffmpeg","-nostdin","-v","error","-y"]
if kind=="mp4":
 args+=["-f","lavfi","-i",f"testsrc2=size=640x360:rate=24,hue=h={r.randrange(360)}"]
args+=["-f","lavfi","-i",f"sine=frequency={freq}:sample_rate=48000","-t","10"]
args+=["-c:a","libmp3lame","-b:a","192k"] if kind=="mp3" else ["-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac"]
subprocess.run(args+[str(out)],check=True,timeout=120)
subprocess.run(["ffmpeg","-v","error","-i",str(out),"-f","null","-"],check=True,timeout=120)
out.with_suffix(".json").write_text(json.dumps({"seed":seed,"frequency":freq,"core_sha256":hashlib.sha256(b).hexdigest(),"media_sha256":hashlib.sha256(out.read_bytes()).hexdigest(),"duration":10,"format":kind},indent=2))
