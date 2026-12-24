"""Verify immutable 1317-byte canonical core without invoking any music function."""
import hashlib, pathlib, subprocess
p=pathlib.Path(__file__).resolve().parents[1]/"core"/"G-Omega.sh"
b=p.read_bytes()
assert len(b)==1317 and b.isascii() and len(b.splitlines())==1 and not b.endswith(b"\n")
assert hashlib.sha256(b).hexdigest()=="94163fabec72c246048dac1c330f6d8d2e95c929c4c7ed34d8875eacfc20166a"
assert hashlib.sha1(b"blob 1317\0"+b).hexdigest()=="592fe64bd5be2d785df035249272f3e1dc52dad5"
def run(*a):return subprocess.check_output(["sh",str(p),*a],timeout=5)
assert run()==run("quine")==run("decode",run("self").decode().strip())==b
assert run("omega")==b"True\n"
print("1317-byte canonical core: SHA-256, Git blob SHA-1, quine, self/decode, omega OK")
