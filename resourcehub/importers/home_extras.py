"""HOME original auxiliary assets, preserving upstream selector namespaces."""
import json
import re
from collections import Counter

def native_pairs(text, name, count):
    match=re.search(r"const "+name+r":\[\(&str,&str\);\d+\]=\[(.*?)\];",text,re.S)
    if not match: raise ValueError("missing HOME selector "+name)
    pairs=re.findall(r'\("([^"]+)","([^"]+)"\)',match[1])
    if len(pairs)!=count: raise ValueError("HOME selector count "+name)
    return pairs

def native_array(text,name,count):
    match=re.search(r"const "+name+r":\[(?:usize|u8);\d+\]=\[([0-9,\s]+)\];",text)
    if not match: raise ValueError("missing HOME selector "+name)
    result=[int(x) for x in match[1].split(",") if x.strip()]
    if len(result)!=count: raise ValueError("HOME selector count "+name)
    return result

def origin_generation(code):
    for lo,hi,value in [(24,29,0),(30,33,1),(34,34,4),(35,41,3),(42,43,5),(44,45,6),(47,47,8),(48,49,7),(50,51,9),(52,52,10),(56,57,11)]:
        if lo<=code<=hi: return value
    return 2

def collect(root, core, register):
    """register(path, usage, status, expected_hash=None) returns validated asset row."""
    mappings=[]
    def add(category,namespace,key,path,*,variant="",raw_name="",status="upstream_static_selector",evidence="",meta=None,expected_hash=None):
        register(path,category,status,expected_hash)
        mappings.append(dict(category=category,namespace=namespace,native_key=str(key),variant=variant,path=path,raw_name=raw_name,status=status,evidence=evidence,metadata=json.dumps(meta or {},sort_keys=True,ensure_ascii=False,separators=(",",":"))))
    balls=core["ball_display"]["rows"]
    if len(balls)!=38 or {r["input"] for r in balls}!=set(range(38)):
        raise ValueError("invalid HOME ball display domain")
    for r in balls:
        add("ball","HOME.BallDisplayInput",r["input"],r["path"],raw_name=r["raw_name"],evidence="core/resource_core.json#ball_display",meta=r,status="placeholder" if r["input"]==0 else "upstream_static_selector")
        if r["input"]!=0:
            add("item","HOME.BallItemID",r["item_id"],r["path"],raw_name=r["raw_name"],evidence="core/resource_core.json#ball_display",meta=r)
    types=json.loads((root/"core/types/index.json").read_text(encoding="utf-8-sig"))
    if types["elf_sha256"]!=core["elf_sha256"] or len(types["rows"])!=360:
        raise ValueError("invalid HOME type contract")
    domain=set()
    for r in types["rows"]:
        variant=r["language"]+":"+r["kind"]
        key=(r["native_display_index"],variant)
        if key in domain: raise ValueError("duplicate type key")
        domain.add(key)
        add("type","HOME.NativeTypeDisplayIndex",key[0],r["path"],variant=variant,raw_name=r["raw_name"],evidence="core/types/index.json",meta=r,expected_hash=r["stored_png_sha256"])
    rust_path="rust/home-image-resource-core/src/native_icons.rs"
    text=(root/rust_path).read_text(encoding="utf-8")
    languages=native_pairs(text,"LANGUAGE",10)
    language_index=native_array(text,"LANGUAGE_INDEX",11)
    for code in range(1,12):
        if code==6: continue
        raw,path=languages[language_index[code-1]]
        add("language","HOME.PokemonLanguageId",code,path,raw_name=raw,evidence=rust_path)
    versions=native_pairs(text,"VERSION",25)
    for code,(raw,path) in enumerate(versions):
        add("version","HOME.VersionDisplayIndex",code,path,raw_name=raw,evidence=rust_path,status="placeholder" if code==0 else "upstream_static_selector")
    version_index=native_array(text,"VERSION_INDEX",34)
    for code,index in enumerate(version_index,24):
        raw,path=versions[index]
        add("version","HOME.NativeVersionCode",code,path,raw_name=raw,evidence=rust_path,status="placeholder" if index==0 else "upstream_static_selector")
    internal=native_array(text,"INTERNAL_GAME_VERSION",13)
    for code,version in enumerate(internal):
        index=version_index[version-24] if 24<=version<58 else 0
        raw,path=versions[index]
        add("version","HOME.InternalGameCode",code,path,raw_name=raw,evidence=rust_path,status="placeholder" if index==0 else "upstream_static_selector")
    origin=native_array(text,"ORIGIN_TEXTURE",12)
    for code in range(256):
        index=origin[origin_generation(code)]
        for variant,suffix in (("normal",""),("color","_color")):
            add("origin","HOME.OriginVersionCode",code,f"research/origin_swizzle/{variant}/{index:02}.png",variant=variant,raw_name=f"icon_generation_{index:02}{suffix}^t",evidence=rust_path,status="placeholder" if index==1 else "static_texture_runtime_tint_unverified")
    # Supplemental records are not necessarily semantic IDs. Keep source metadata and status.
    supplemental=json.loads((root/"supplemental/index.json").read_text(encoding="utf-8-sig"))
    for i,r in enumerate(supplemental["rows"]):
        path="supplemental/"+r["path"]
        category=r["category"]
        add(category,"HOME.SupplementalSourceRow",i,path,raw_name=r.get("raw_name",""),evidence="supplemental/index.json",meta=r,status="candidate",expected_hash=r.get("png_sha256"))
    # Preserve available original item, ribbon, mark and wallpaper files without guessing IDs.
    for folder,category in (("items","item"),("balls","ball"),("ribbons","ribbon"),("marks","mark"),("wallpapers","wallpaper")):
        for file in sorted((root/folder).rglob("*.png")):
            rel=file.relative_to(root).as_posix()
            add(category,"HOME.ArchivePath",rel,rel,evidence=folder,status="candidate")
    keys=[(r["category"],r["namespace"],r["native_key"],r["variant"]) for r in mappings]
    if len(keys)!=len(set(keys)): raise ValueError("duplicate auxiliary mapping keys")
    return mappings

def counts(rows):
    return dict(sorted(Counter(r["category"] for r in rows).items()))
