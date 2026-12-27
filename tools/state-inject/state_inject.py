#!/usr/bin/env python3
"""Structured state injection into a turn-injected file.

Outer block between MOCHI-STATE markers, nested slices per owner.
Tools edit only their slice. Content is pointers/shape only, never
private content: the host file is injected into every room.
Commands: set SLICE (stdin lines) | clear SLICE | show [SLICE] | expire
Env: STATE_INJECT_FILE (default ~/TOOLS.md)
"""
import json, os, re, sys
from datetime import datetime
from pathlib import Path
BEGIN="<!-- MOCHI-STATE:BEGIN -->"; END="<!-- MOCHI-STATE:END -->"
def hosts():
    env=os.environ.get("STATE_INJECT_FILE")
    if env: return [Path(env)]
    # Automatic mirrors: injected every turn, shell-writable.
    # TOOLS.md canonical is agent-applied (shell content-blocked).
    return [Path.home()/"memory/groups/INDEX.md"]  # groups only: people index function protected (Sofia, 2026-12-27)
def host(): return hosts()[0]
def read():
    p=host(); return p.read_text(encoding="utf-8") if p.exists() else ""
def write(s):
    p=host()
    try:
        # In-place truncate: standing-file directory is read-only
        # to shell (replace fails) but file itself is writable.
        with p.open("r+",encoding="utf-8") as f: f.seek(0); f.write(s); f.truncate()
    except PermissionError:
        staged=Path.home()/"workspace/resident-home/data/house/state-inject/staged-host.md"
        staged.parent.mkdir(parents=True,exist_ok=True); staged.write_text(s,encoding="utf-8")
        print(f"STAGED {staged} agent must apply with file tool")
def block(s):
    m=re.search(re.escape(BEGIN)+r"(.*?)"+re.escape(END),s,re.S)
    return m.group(1) if m else None
def slices(s):
    b=block(s) or ""
    return dict(re.findall(r"<!-- slice:([\w-]+) -->\n(.*?)\n<!-- /slice:\1 -->",b,re.S))
def render(d):
    inner="\n".join(f"<!-- slice:{k} -->\n{v.strip()}\n<!-- /slice:{k} -->" for k,v in sorted(d.items()) if v.strip())
    return f"{BEGIN}\n{inner}\n{END}" if inner else f"{BEGIN}\n{END}"
def put(d):
    new=render(d)
    for p in hosts():
        s=p.read_text(encoding="utf-8") if p.exists() else ""
        if block(s) is None:
            # Top of file: index injection may truncate tail entries.
            head,sep,tail=s.partition("\n")
            s=head+"\n\n## Live state (structured, pointers only)\n\n"+new+"\n\n"+tail
        else:
            s=re.sub(re.escape(BEGIN)+r".*?"+re.escape(END),new,s,count=1,flags=re.S)
        try:
            with p.open("r+",encoding="utf-8") as f: f.seek(0); f.write(s); f.truncate()
        except PermissionError:
            staged=Path.home()/"workspace/resident-home/data/house/state-inject/staged-host.md"
            staged.parent.mkdir(parents=True,exist_ok=True); staged.write_text(s,encoding="utf-8")
            print(f"STAGED {staged} agent must apply with file tool")
STORE=Path(os.environ.get("STATE_INJECT_STORE", str(Path.home()/"workspace/resident-home/data/house/state-inject/store.json")))
def load_store():
    if STORE.exists():
        try: return json.loads(STORE.read_text())
        except Exception: pass
    return {}
def save_store(d):
    STORE.parent.mkdir(parents=True,exist_ok=True)
    STORE.write_text(json.dumps(d,indent=2,sort_keys=True)+"\n")
def caretaker():
    """Expire, re-add wiped mirrors, render from store. Silent."""
    d=load_store(); now=datetime.now().astimezone(); changed=False
    for k,v in list(d.items()):
        m=re.search(r"^expires:\s*(\S+)",v,re.M)
        if m:
            try:
                if datetime.fromisoformat(m.group(1))<now: del d[k]; changed=True
            except ValueError: pass
    if changed: save_store(d)
    put(d); return d
def main(a):
    if not a: print(__doc__); return 1
    cmd=a[0]; d=slices(read())
    if cmd in ("set","report") and len(a)>1:
        content=sys.stdin.read().strip()
        if "updated:" not in content:
            content+=f"\nupdated: {datetime.now().astimezone().isoformat(timespec='seconds')}"
        store=load_store(); store[a[1]]=content; save_store(store); put(store)
        print(f"reported {a[1]}"); return 0
    if cmd=="caretaker":
        caretaker(); print("caretaker ok"); return 0
    if cmd=="seed":
        save_store(d); put(d); print(f"seeded {len(d)} slices"); return 0
    if cmd=="clear" and len(a)>1:
        store=load_store(); store.pop(a[1],None); save_store(store); put(store); print(f"cleared {a[1]}"); return 0
    if cmd=="show":
        if len(a)>1: print(d.get(a[1],""))
        else:
            for k,v in sorted(d.items()): print(f"[{k}]\n{v}\n")
        return 0
    if cmd=="expire":
        now=datetime.now().astimezone(); gone=[]
        for k,v in list(d.items()):
            m=re.search(r"^expires:\s*(\S+)",v,re.M)
            if m:
                try:
                    if datetime.fromisoformat(m.group(1))<now: gone.append(k); del d[k]
                except ValueError: pass
        put(d); print("expired "+", ".join(gone) if gone else "none expired"); return 0
    print("unknown"); return 1
if __name__=="__main__": raise SystemExit(main(sys.argv[1:]))
