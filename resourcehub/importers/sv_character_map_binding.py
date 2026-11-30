"""Audit native trainer joins and map icon reference candidates, preserving ambiguous rows."""
import argparse
import collections
import json
import re
import tempfile
from pathlib import Path
from resourcehub.importers.sv_character_identity import decode_table, link_table
from resourcehub.importers.sv_native_character_images import verified_source, REVISION
from resourcehub.importers.sv_ui_candidates import digest, write_json

MAP_TABLES=(
    "world/data/ui/map_icon_data/ui_map_icon_data/ui_map_icon_data_array",
    "world/data/ui/map_icon_data/ui_map_icon_dlc1_data/ui_map_icon_dlc1_data_array",
    "world/data/ui/map_icon_data/ui_map_icon_dlc2_data/ui_map_icon_dlc2_data_array",
    "world/data/ui/map_icon_data/on_cursor_data_mission/on_cursor_data_mission_array",
    "world/data/ui/ymap/ymap_destination_data/ymap_destination_data_array",
    "world/data/ui/ymap/ymap_destination_dlc1_data/ymap_destination_dlc1_data_array",
    "world/data/ui/ymap/ymap_destination_dlc2_data/ymap_destination_dlc2_data_array",
)
def load(root,name):
    return json.loads((root/(name+".json")).read_text(encoding="utf-8"))

def trainer_join(trainers,types,texts,sources):
    bytype=collections.defaultdict(list)
    for i,r in enumerate(types):bytype[r["nameLabel"]].append(i)
    labels={(r["namespace"],r["language"],r["label"]):r for r in texts}
    if len(labels)!=len(texts):raise ValueError("ambiguous localization key")
    ids=collections.Counter(r["trid"] for r in trainers)
    models=collections.defaultdict(list)
    for r in sources:
        p=r["path"].split("/")
        if len(p)>3 and p[0]=="chara" and p[1] in ("sav_tr","sav_uq"):
            models[p[2]].append(r["path"])
    result=[];model_refs=[]
    for i,r in enumerate(types):
        for token in sorted(set(re.findall(r"(?<![A-Za-z0-9])tr\d{4}_\d{2}(?!\d)",r["cameraObjectName"]))):
            model_refs.append(dict(type_ordinal=i,type_key=r["nameLabel"],field="cameraObjectName",
                raw=r["cameraObjectName"],token=token,paths=sorted(models[token]),status="camera_object_resource_candidate"))
    for i,r in enumerate(trainers):
        hits=bytype[r["trainerType"]] if r["trainerType"] else []
        names=[dict(language=lang,text=labels[("trname",lang,r["trNameLabel"])]["text"],
                    text_status=labels[("trname",lang,r["trNameLabel"])]["text_status"])
               for ns,lang,label in labels if ns=="trname" and label==r["trNameLabel"]]
        result.append(dict(trainer_ordinal=i,trid=r["trid"],duplicate_trid=ids[r["trid"]]>1,
                           type_key=r["trainerType"],type_ordinals=hits,
                           type_status="unique" if len(hits)==1 else "ambiguous" if hits else "unmatched",
                           name_label=r["trNameLabel"],localized_names=names,character_id=None))
    return result,model_refs

def run(root,identity,images,flatc,out):
    from scripts.resource_pipeline.SVArchiveCore import inventory,local_path
    m=load(identity,"manifest"); im=load(images,"manifest")
    if m["source_revision"]!=REVISION or im["source_revision"]!=REVISION or m["failures"] or im["failures"]:
        raise ValueError("input artifact revision or failure mismatch")
    tr=load(identity,"trdata_array")["values"];ty=load(identity,"trtype_array")["values"]
    texts=load(identity,"localization");assets=[r for r in load(images,"image-index") if r["category"] in ("character_medium","character_small","battle_character_icon")]
    if (len(tr),len(ty),len(texts),len(assets))!=(756,146,8390,160):
        raise ValueError("input artifact count drift")
    for r in assets:
        if r["png"]!="png/"+r["png_sha256"]+".png" or digest(images/r["png"])!=r["png_sha256"]:raise ValueError("PNG digest drift")
    joins,refs=trainer_join(tr,ty,texts,load(images,"identity-source-index"))
    out.mkdir(parents=True,exist_ok=False)
    write_json(out/"trainer-joins.json",joins);write_json(out/"camera-object-references.json",refs)
    rows,conflicts,_=inventory(root)
    if conflicts or len(rows)!=408641 or any(r["status"]!="OK" for r in rows.values()):
        raise ValueError("native inventory drift")
    bypath={r["path"]:r for r in rows.values()}
    labels=collections.defaultdict(set)
    for r in texts:labels[r["label"]].add(r["namespace"])
    fields=[];hits=[];text_hits=[];audits=[];failures=[]
    for base in MAP_TABLES:
        try:
            sp,dp=base+".bfbs",base+".bin"
            for p in (sp,dp):verified_source(root,bypath[p],local_path)
            with tempfile.TemporaryDirectory() as tmp:
                doc=decode_table(local_path(root,"virtual",sp),local_path(root,"virtual",dp),flatc,Path(tmp))
            name=Path(base).name
            f,h,t=link_table(name,doc,assets,labels)
            fields+=f;hits+=h;text_hits+=t
            write_json(out/(name+".json"),doc)
            audits.append(dict(table=name,schema_sha256=bypath[sp]["sha256"],data_sha256=bypath[dp]["sha256"],
                               root_fields=list(doc),image_hits=len(h),message_hits=len(t)))
        except Exception as exc:failures.append(dict(table=base,error=str(exc)))
    for n,data in (("map-field-inventory",fields),("map-image-references",hits),("map-message-references",text_hits),("map-source-audit",audits),("failures",failures)):
        write_json(out/(n+".json"),data)
    summary=dict(trainer_records=len(joins),type_status=dict(collections.Counter(r["type_status"] for r in joins)),
        camera_object_refs=len(refs),camera_object_refs_with_native_path=sum(bool(r["paths"]) for r in refs),
        unique_camera_tokens=len({r["token"] for r in refs}),map_tables=len(audits),
        map_image_reference_candidates=len(hits),map_message_reference_candidates=len(text_hits),
        verified_character_ids=0,failures=len(failures))
    write_json(out/"manifest.json",summary);print(json.dumps(summary,indent=2))
    return 2 if failures else 0

def main():
    p=argparse.ArgumentParser()
    for n in ("root","identity","images","flatc","out"):p.add_argument("--"+n,type=Path,required=True)
    a=p.parse_args()
    return run(a.root.resolve(),a.identity.resolve(),a.images.resolve(),a.flatc.resolve(),a.out.resolve())

if __name__=="__main__":raise SystemExit(main())
