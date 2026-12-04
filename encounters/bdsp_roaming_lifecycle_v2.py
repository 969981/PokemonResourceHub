"""Read-only unified BDSP roaming lifecycle reference. No save mutation."""
from dataclasses import dataclass
import argparse
import json
from pathlib import Path
import sqlite3
from bdsp_roaming_lifecycle_core import GetPokeStatus,BtlResult,status,transition,move
from bdsp_roaming_core_v1 import RoamingInput,reconstruct
from bdsp_roaming_raw_save_inspection import inspect_file,REFERENCE
from bdsp_roaming_zone_graph_core import RoamingZoneGraphCore
from bdsp_roaming_transition_matrix import transition_matrix
from bdsp_roaming_save_data_core import OFFSETS,FIELD_KINDS,FORMATS,decode
from bdsp_roaming_battle_dispatch import EXPECTED_BOUNDARIES

@dataclass(frozen=True)
class RoamingSnapshot:
    slot:int
    reference_species:int
    fields:tuple
    raw:bytes

    @classmethod
    def from_report(cls,row):
        raw=bytes.fromhex(row["raw_hex"])
        fields={k:dict(offset=v,format=FORMATS[FIELD_KINDS[k]]) for k,v in OFFSETS.items()}
        if type(row["index"]) is not int or row["reference_species"] not in (481,488) or decode(raw,fields)!=row["fields"]:
            raise ValueError("record identity or bytes disagree")
        return cls(row["index"],row["reference_species"],tuple((k,row["fields"][k]) for k in OFFSETS),raw)

    def values(self):return dict(self.fields)

    def describe(self,rows):
        v=self.values();idx=v["ZoneIDIndex"]
        state=GetPokeStatus._value2member_map_.get(v["EncountStatus"])
        return dict(slot=self.slot,reference_species=self.reference_species,fields=v,
            status_name=state.name if state is not None else None,
            zone_id=rows[idx].zone_id if 0<=idx<len(rows) else None,
            species_matches_slot=v["MonsNo"]==self.reference_species,
            unknown_bytes={str(i):self.raw[i] for i in (21,22,23,29,30,31)},
            raw_hex=self.raw.hex(),stored_seed_to_ec_verified=False)

    def event(self,kind):
        return transition(self.values()["EncountStatus"],kind)|dict(projection_only=True,save_write_verified=False)

    def active_index(self,rows):
        v=self.values();idx=v["ZoneIDIndex"]
        if status(v["EncountStatus"])!=GetPokeStatus.Active or v["MonsNo"]!=self.reference_species or not 0<=idx<len(rows):
            raise ValueError("active matching record and valid zone required")
        return idx

    def movement(self,rows,**rolls):
        v=self.values();s=status(v["EncountStatus"]);idx=v["ZoneIDIndex"]
        if s!=GetPokeStatus.Active:return dict(from_index=idx,to_index=idx,changed=False,projection_only=True)
        dest=move(rows,self.active_index(rows),s,**rolls)
        return dict(from_index=idx,to_index=dest,to_zone_id=rows[dest].zone_id,changed=dest!=idx,projection_only=True)

    def conditional_distribution(self,rows):
        idx=self.active_index(rows);ids,matrix=transition_matrix(rows)
        return dict(zone_ids=ids,probabilities=[str(p) for p in matrix[idx]],
            conditional_on_move=True,engine_rng_verified=False)

    def generator(self,*,ec_seed,nature=-1):
        if self.values()["MonsNo"]!=self.reference_species:raise ValueError("record species mismatch")
        return reconstruct(RoamingInput(self.reference_species,ec_seed,nature))|dict(
            seed_source="explicit_caller_uint32_not_derived_from_save",stored_seed_to_ec_verified=False)

def battle_boundary(result):
    if type(result) is not int and not isinstance(result,BtlResult):raise ValueError("invalid result")
    e=BtlResult(result)
    return dict(result=int(e),name=e.name,capture_entry_guard=int(e)==5,persistence_skip_guard=int(e)==1,
        state_write_verified=False,projection_only=True)

def verify_evidence(converter,life,graph,matrix):
    b=converter["bidirectional_replay"];rows=b["cases"]
    expected={"all_zero","all_ff","pattern","reversed"}|{f"byte_{i}" for i in range(64)}
    if (b["vector_count"]!=68 or b["instruction_replay_count"]!=204 or len(rows)!=68
        or {r["vector"] for r in rows}!=expected
        or not all(r["byte_count"]==64 and r["forward"] and r["reverse"] and r["independent_reverse"] and r["other_bytes_preserved"] for r in rows)
        or not converter["native_serialized_layout_supported"] or converter["composed_native_offsets"]!=[588472,588504]):
        raise ValueError("unaccepted converter evidence")
    if (life["schema"]!="BDSP.RoamingLifecycleCore.V1" or life["status_enum_members"]!=4
        or life["battle_boundary_matches"]!=EXPECTED_BOUNDARIES
        or not life["enum_bindings"]["static_status_binding_verified"]
        or not life["enum_bindings"]["static_battle_result_binding_verified"]):
        raise ValueError("unaccepted lifecycle evidence")
    if (graph["nodes"]!=58 or graph["active_slots"]!=152 or not graph["source_rows_verified"]
        or matrix["enumeration_matches"]!=3904 or matrix["row_sums_verified"]!=58 or not matrix["uniform_conditional_model"]):
        raise ValueError("unaccepted graph evidence")
    return dict(schema="BDSP.RoamingLifecycleCore.V2",converter_vectors=68,converter_fragment_executions=204,
        battle_boundaries=EXPECTED_BOUNDARIES,graph_nodes=58,conditional_enumeration_matches=3904,
        native_serialized_record_layout_supported=True,full_runtime_lifecycle_verified=False,
        actual_game_save_verified=False,stored_seed_to_ec_verified=False,battle_result_state_write_verified=False,read_only=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("inspect");a.add_argument("save",type=Path);a.add_argument("--graph-db",type=Path,required=True)
    a.add_argument("--edition",choices=("bd","sp"),required=True)
    a=sub.add_parser("audit")
    for name in ("converter","lifecycle","graph","matrix","output"):a.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args();read=lambda f:json.loads(f.read_text(encoding="utf-8"))
    if a.command=="audit":
        result=verify_evidence(read(a.converter),read(a.lifecycle),read(a.graph),read(a.matrix))
        with a.output.open("x",encoding="utf-8") as f:json.dump(result,f,indent=2)
    else:
        result=inspect_file(a.save,read(REFERENCE))
        with sqlite3.connect(a.graph_db.resolve().as_uri()+"?mode=ro",uri=True) as db:
            rows=RoamingZoneGraphCore(db).zone_rows(a.edition)
            if len(rows)!=29:raise ValueError("graph node count mismatch")
            transition_matrix(rows)
            result["lifecycle_records"]=[RoamingSnapshot.from_report(r).describe(rows) for r in result["records"]]
        result["edition"]=a.edition;result["graph_runtime_origin_verified"]=False
    print(json.dumps(result,indent=2,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
