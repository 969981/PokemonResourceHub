"""Run the bounded FullData inverse copy audit independently."""
import argparse,json
from pathlib import Path
from bdsp_roaming_codec_fragments import reverse_full

def main():
    from bdsp_nso_codegen import NSO,load
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("candidates","codec","output"):p.add_argument("--"+k,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text())
    nso=NSO(load(None));nso.dynamic()
    result=reverse_full(nso,read(a.candidates),read(a.codec))
    if result["matched"]!=125:raise ValueError("full import coverage drift")
    with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    print(json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
