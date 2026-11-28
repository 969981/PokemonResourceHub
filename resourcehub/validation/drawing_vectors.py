"""Generate base selector requests from actual ResX and Personal forms."""
import argparse
import json
import sqlite3
from pathlib import Path
from contextlib import closing
from resourcehub.mapping.pkhex_selection import select_base

def generate(db, out):
    with closing(sqlite3.connect(db)) as c:
        available={r[0] for r in c.execute("SELECT resource_key FROM pkhex_aliases WHERE project='PKHeX.Drawing.PokeSprite'")}
        forms=set(c.execute("SELECT DISTINCT species,form FROM pkhex_personal_forms"))
    forms.update([(25,8),(25,3),(869,0),(716,0),(65535,0),(6,255),(493,255)])
    contexts=("Gen6","Gen7","Gen7b","Gen8","Gen8a","Gen8b","Gen9","Gen9a")
    count=0
    with Path(out).open("w",encoding="utf-8") as handle:
        for species,form in sorted(forms):
            for context in contexts:
                for style in ("a","b","c"):
                    for gender in (0,1,2):
                        for shiny in (False,True):
                            for argument in (range(7) if species==869 else (0,)):
                                key,mode=select_base(available,species,form,gender,argument,style=style,context=context,shiny=shiny)
                                handle.write(json.dumps(dict(species=species,form=form,gender=gender,argument=argument,style=style,context=context,shiny=shiny,allow=True,key=key,mode=mode))+"\n")
                                count+=1
    print("Drawing vectors:",count)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--db",required=True)
    p.add_argument("--out",required=True)
    a=p.parse_args()
    generate(a.db,a.out)
