"""Exact namespace-aware runtime lookup; no unproven game/form ID conversion."""
import sqlite3
from contextlib import closing
from pathlib import Path
from resourcehub.database.unified import compact,safe_path
from resourcehub.mapping.pkhex_sprite import sprite_key

VERIFIED={"verified","upstream_static_selector","verified_crosswalk"}
CANDIDATE={"inferred","classified_key","candidate","static_texture_runtime_tint_unverified"}
PKHEX_PROJECT="PKHeX.Drawing.PokeSprite"

class ResourceResolver:
    def __init__(self,database,asset_root):
        self.database=Path(database).resolve()
        self.asset_root=Path(asset_root).resolve()
        with self._connect() as db:
            if db.execute("PRAGMA user_version").fetchone()[0]!=2:
                raise ValueError("expected unified catalog V2")
    def _connect(self):
        db=sqlite3.connect(self.database.as_uri()+"?mode=ro",uri=True)
        db.row_factory=sqlite3.Row
        return closing(db)
    def resolve(self,source,namespace,kind,business_key,variant="",*,allow_candidate=False,allow_placeholder=False):
        with self._connect() as db:
            rows=[dict(r) for r in db.execute("SELECT * FROM resolved_resource WHERE source_id=? AND namespace=? AND kind=? AND business_key=? AND variant=? ORDER BY relative_path",(source,namespace,kind,str(business_key),variant))]
        accepted=VERIFIED| (CANDIDATE if allow_candidate else set()) | ({"placeholder"} if allow_placeholder else set())
        rows=[r for r in rows if r["mapping_status"] in accepted and r["file_status"]!="quarantined_dimension"]
        # Different paths with same bytes are still distinct source records. Do not silently choose.
        if len(rows)>1:
            raise ValueError("ambiguous resource mapping; refine namespace/variant")
        if not rows: return None
        r=rows[0]
        path=safe_path(self.asset_root,r["relative_path"])
        if not path.is_file(): raise FileNotFoundError(path)
        return {**r,"absolute_path":str(path),"match_status":"exact" if r["mapping_status"] in VERIFIED else r["mapping_status"]}
    def pkhex_key(self,key,project=PKHEX_PROJECT):
        return self.resolve("PKHEX","ResX:"+project,"resource_key",key)
    def pokemon(self,species,form=0,gender=0,form_argument=0,*,context="Gen9a",style="b",shiny=False,allow_shiny=True,fallback=False):
        # Direct upstream SpriteName contract, not full SpriteBuilder composition.
        def key(prefix,color):
            return sprite_key(species,form,gender,form_argument,context=context,style=prefix,shiny=color,allow_shiny=allow_shiny,builder_normalization=False)
        primary=key(style,shiny)
        candidates=[(primary,"exact_resource_key")]
        if fallback:
            alt="c" if style=="b" else "b"
            candidates.append((key(alt,shiny),"style_fallback"))
            if shiny:
                candidates.extend([(key(style,False),"normal_fallback"),(key(alt,False),"normal_style_fallback")])
            candidates.extend([(f"{style}_{species}","unknown_form_base_only"),("b_unknown","unknown_placeholder")])
        trace=[]
        for resource_key,mode in candidates:
            if resource_key in trace: continue
            trace.append(resource_key)
            r=self.pkhex_key(resource_key)
            if r: return {**r,"requested_key":primary,"resolved_key":resource_key,"match_status":mode,"trace":trace}
        return None
    def home_pokemon(self,selector,usage="box_icon"):
        if len(selector)!=7 or any(type(x)!=int or not 0<=x<=0xffffffff for x in selector):
            raise ValueError("expected seven HOME native selector uint32 values")
        if usage not in ("box_icon","portrait"): raise ValueError("invalid Pokemon usage")
        return self.resolve("HOME","HOME.PokemonSelector","pokemon",compact(list(selector)),usage)
