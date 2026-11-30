"""Extract explicitly named music state groups from a local Wwise generated header."""
import argparse
import json
import re
from pathlib import Path
if __package__:
    from .audio_name_evidence import wwise_id
    from .convert_bgm_allowlist import git_blob_sha1
else:
    from audio_name_evidence import wwise_id
    from convert_bgm_allowlist import git_blob_sha1

GROUPS=("BGM_BATTLE","BGM_CONTEST","BGM_EVENT","BGM_FIELD")
CONST=re.compile(r"static\s+const\s+AkUniqueID\s+(\w+)\s*=\s*(\d+)U\s*;")

def constants(text):
    rows=[dict(name=m.group(1),id=int(m.group(2))) for m in CONST.finditer(text)]
    if any(not 0<=r["id"]<=0xffffffff for r in rows):
        raise ValueError("invalid Wwise ID")
    return rows

def namespace(text, name):
    pattern=r"\bnamespace\s+"+re.escape(name)+r"\s*\{"
    match=re.search(pattern,text)
    if not match:
        raise ValueError("missing namespace: "+name)
    start=match.end()
    depth=1
    for m in re.finditer(r"[{}]",text[start:]):
        depth += 1 if m.group()=="{" else -1
        if depth==0:
            return text[start:start+m.start()]
    raise ValueError("unclosed namespace: "+name)

def parse_header(text):
    root=namespace(text,"AK")
    events=constants(namespace(root,"EVENTS"))
    if not events:
        raise ValueError("empty EVENTS")
    selected=[r for r in events if re.search(r"BGM|MUSIC",r["name"])]
    states=namespace(root,"STATES")
    groups=[]
    for name in GROUPS:
        rows=constants(namespace(states,name))
        group=[r for r in rows if r["name"]=="GROUP"]
        if len(group)!=1:
            raise ValueError("missing or ambiguous group: "+name)
        values=[r for r in rows if r["name"]!="GROUP"]
        if len({r["name"] for r in values})!=len(values):
            raise ValueError("duplicate state name")
        groups.append(dict(name=name,group_id=group[0]["id"],states=values))
    for row in selected+[r for g in groups for r in g["states"]]:
        row["hash_matches"]=wwise_id(row["name"])==row["id"]
    return dict(event_count=len(events),music_events=selected,music_state_groups=groups,
                evidence="generated_header_only",media_mapping="not_verified")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--header",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--expected-blob")
    args=p.parse_args()
    actual=git_blob_sha1(args.header)
    if args.expected_blob and actual!=args.expected_blob:
        p.error("header blob mismatch")
    result=parse_header(args.header.read_text(encoding="utf-8-sig"))
    result["git_blob"]=actual
    args.out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
