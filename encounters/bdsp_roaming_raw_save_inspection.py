"""Read-only BDSP v52 raw SaveData inspection using pinned roaming reference.
No wrapper detection, checksum repair, editing, or claim of live game validity.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from bdsp_roaming_save_data_core import OFFSETS, FIELD_KINDS, FORMATS, STRIDE
from bdsp_roaming_disk_crosswalk import crosswalk, read_reference_records
from bdsp_versioned_save_reference import size_for_version

VERSION=52
LENGTH=size_for_version(VERSION)
REFERENCE=Path(__file__).resolve().parent.parent/"docs/BDSP_ROAMING_SAVE_REFERENCE_V1.json"
UNKNOWN=(21,22,23,29,30,31)

def inspect_bytes(data,reference):
    if len(data)<4:raise ValueError("truncated raw SaveData header")
    version=struct.unpack_from("<I",data)[0]
    if version!=VERSION:raise ValueError("only raw version 52 is supported by this layout")
    if len(data)!=LENGTH:raise ValueError("strict raw SaveData length mismatch")
    fields={n:dict(offset=o,format=FORMATS[FIELD_KINDS[n]],width=struct.calcsize("<"+FORMATS[FIELD_KINDS[n]])) for n,o in OFFSETS.items()}
    rows=crosswalk(reference,dict(fields=fields,stride=STRIDE),dict(encounter=dict(size_words=[96,392])))
    records=read_reference_records(data,rows,fields)
    output=[]
    for row,record in zip(rows,records):
        raw=data[row["save_offset"]:row["save_offset"]+STRIDE]
        output.append(dict(index=row["index"],reference_species=row["species"],offset=row["save_offset"],
            fields=record["fields"],unknown_bytes={str(i):raw[i] for i in UNKNOWN},raw_hex=raw.hex()))
    return dict(schema="BDSP.RoamingRawSaveInspection.V1",version=version,byte_length=len(data),
        sha256=hashlib.sha256(data).hexdigest(),checksum_reference_matches=True,records=output,
        layout_scope="v52 pinned reference with independent original static converter offsets",
        actual_game_origin_verified=False,full_native_deserialization_verified=False,read_only=True)

def inspect_file(path,reference):
    with path.open("rb") as f:
        data=f.read(LENGTH+1)
    return inspect_bytes(data,reference)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("save",type=Path,help="raw version 52 SaveData file; opened read-only")
    a=p.parse_args()
    try:
        result=inspect_file(a.save,json.loads(REFERENCE.read_text(encoding="utf-8")))
    except (ValueError,OSError) as e:p.exit(2,"inspection rejected: "+str(e)+"\n")
    print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
