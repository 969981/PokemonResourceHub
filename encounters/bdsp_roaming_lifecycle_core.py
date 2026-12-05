"""Bounded roaming lifecycle reference and native enum-registration audit.

No original save writer or complete battle-result state machine is asserted.
"""
import argparse
from enum import IntEnum
import json
from pathlib import Path
import re
import struct
from bdsp_roaming_lifecycle_reference import league_state, event_add_permitted, walk_dispatch, fly_dispatch
from bdsp_roaming_movement_reference import next_row
from bdsp_roaming_battle_dispatch import EXPECTED_BOUNDARIES

class GetPokeStatus(IntEnum):
    NoActive = 0
    Active = 1
    Kill = 2
    Get = 3

class BtlResult(IntEnum):
    BTL_RESULT_LOSE = 0
    BTL_RESULT_WIN = 1
    BTL_RESULT_DRAW = 2
    BTL_RESULT_RUN = 3
    BTL_RESULT_RUN_ENEMY = 4
    BTL_RESULT_CAPTURE = 5
    BTL_RESULT_COMM_ERROR = 6
    BTL_RESULT_FORCE_QUIT = 7
    BTL_RESULT_MAX = 8
    BTL_RESULT_LOSE_NOT_GAMEOVER_FOR_SKY = 9

def battle_result_binding_verified(row):
    return (row.get("definition_index") == 9787 and row.get("kind") == 0x11
            and row.get("type_index") == 60523 and row.get("name") == "BtlResult"
            and row.get("namespace") == "Dpr.Battle.Logic"
            and row.get("image") == "Assembly-CSharp.dll"
            and row.get("members") == {e.name: e.value for e in BtlResult})

def status(value):
    if type(value) is not int and not isinstance(value, GetPokeStatus):
        raise ValueError("invalid status type")
    return GetPokeStatus(value)

def transition(value, event):
    """Only verified status predicates; battle boundaries do not imply writes."""
    s = status(value)
    if event == "league":
        return {"status": int(league_state(s)), "regeneration_required": s == GetPokeStatus.Kill}
    if event == "event_add":
        return {"status": int(s), "permitted": event_add_permitted(s), "write_verified": False}
    if event in ("walk", "fly"):
        return {"status": int(s), "dispatch": walk_dispatch(True) if event == "walk" else fly_dispatch()}
    raise ValueError("unverified event")

def move(rows, index, value, **rolls):
    return next_row(rows, index, int(status(value)), **rolls)

def resolve_type(nso, table, count, index, type_count):
    """IL2CPP v24 candidate: data.klassIndex + attrs/type bitfield."""
    if type(index) is not int or not 0 <= index < count:
        raise ValueError("type index outside registration")
    entry = nso.ptr(table + 8 * index)
    if not entry or entry % 4:
        raise ValueError("invalid type pointer")
    data, bits = struct.unpack("<QI", nso.read(entry, 12))
    kind = (bits >> 16) & 255
    if kind not in (0x11, 0x12) or data >= type_count:
        raise ValueError("not a direct class/value-type definition")
    return dict(type_index=index, entry_rva=entry, kind=kind, definition_index=data)

def bind_enums(nso, registration, enums, battle, type_count):
    pairs = registration["preceding_pairs"]
    if registration["anchor_matches"] != 6 or len(pairs) != 4:
        raise ValueError("registration anchors")
    # typesCount/types immediately precede methodSpecsCount/methodSpecs.
    table, count = pairs[-2]["pointer"], pairs[-2]["count"]
    nso.read(table, 8 * count)
    bydef = {e["index"]: e for e in enums}
    out = {}
    for key, index in (("status", battle["metadata"]["status_type_index"]),
                       ("battle_result", 60523)):
        try:
            row = resolve_type(nso, table, count, index, type_count)
            e = bydef.get(row["definition_index"])
            if row["kind"] != 0x11 or e is None or not e["is_enum"]:
                raise ValueError("type definition is not an enum")
            row.update(name=e["name"], namespace=e["namespace"], image=e["image"],
                       members={m["name"]: m["value"] for m in e["members"]})
            out[key] = row
        except (ValueError, struct.error) as exc:
            out[key] = {"type_index": index, "error": str(exc)}
    expected = {e.name: e.value for e in GetPokeStatus}
    s = out["status"]
    confirmed = (s.get("definition_index") == 4241 and s.get("name") == "GetPokeStatus"
                 and s.get("members") == expected)
    return dict(types_table=table, types_count=count, resolutions=out,
                static_status_binding_verified=confirmed,
                static_battle_result_binding_candidate="members" in out["battle_result"],
                static_battle_result_binding_verified=battle_result_binding_verified(out["battle_result"]),
                live_runtime_binding_verified=False)

def inventory_save(report):
    selected = []
    for t in report["metadata_field_candidates"]:
        if re.search(r"enc.?sv.?data|encount.?save|mvpoke|movepoke|roam", t["type_name"], re.I):
            selected.append(t)
    methods = []
    for w in report["windows"]:
        for a in w["aliases"]:
            if re.search(r"save|serializ|deserialize|movepoke|mvpoke", a["name"], re.I):
                methods.append({"rva": w["rva"], "name": a["name"], "type_name": a["type_name"],
                                "window_sha256": w["sha256"]})
    return dict(field_type_candidates=selected, method_candidates=methods,
                serialized_layout_verified=False, actual_save_roundtrip_verified=False)

def main():
    from bdsp_nso_codegen import NSO, load
    from bdsp_static_inventory import fetch
    from bdsp_metadata_images import bind
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("save", "fields", "enums", "battle", "output"):
        p.add_argument("--" + arg, type=Path, required=True)
    a = p.parse_args()
    read = lambda f: json.loads(f.read_text(encoding="utf-8"))
    battle = read(a.battle)
    if battle["matched"] != EXPECTED_BOUNDARIES or battle["expected"] != EXPECTED_BOUNDARIES:
        raise ValueError("battle boundary coverage")
    enums = read(a.enums)["enums"]
    status_enum, = [e for e in enums if e["index"] == 4241 and e["name"] == "GetPokeStatus"]
    if {m["name"]: m["value"] for m in status_enum["members"]} != {e.name: e.value for e in GetPokeStatus}:
        raise ValueError("original status enum drift")
    registration, = read(a.fields)["field_offset_candidates"]
    raw, _ = fetch("metadata")
    nso = NSO(load(None))
    nso.dynamic()
    bindings = bind_enums(nso, registration, enums, battle, bind(raw)["type_count"])
    if not bindings["static_status_binding_verified"] or not bindings["static_battle_result_binding_verified"]:
        raise ValueError("pinned enum registration binding drift")
    save = inventory_save(read(a.save))
    result = dict(schema="BDSP.RoamingLifecycleCore.V1", status_enum_members=4,
                  battle_boundary_matches=EXPECTED_BOUNDARIES, enum_bindings=bindings, save_inventory=save,
                  reference_transitions=[dict(value=s.value, event=e, result=transition(s,e))
                    for s in GetPokeStatus for e in ("league","event_add","walk","fly")],
                  full_battle_dispatch_verified=False, full_runtime_lifecycle_verified=False)
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(dict(enum_bindings=bindings, status_enum_members=4, battle_boundary_matches=EXPECTED_BOUNDARIES,
          save_type_candidates=len(save["field_type_candidates"]), save_method_candidates=len(save["method_candidates"]),
          full_runtime_lifecycle_verified=False), sort_keys=True), flush=True)

if __name__ == "__main__":
    main()
