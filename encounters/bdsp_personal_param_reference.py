"""BDSP GetParam reference from accepted native replay 46811931266.

Logical field names follow the independently recovered SheetPersonal layout.
Parameter 48 reaches an assertion; reject rather than emulate runtime failure.
This module consumes decoded serialized rows, not managed runtime objects.
"""
from hashlib import sha256

TABLE_SHA256="5d750b1c72b4355c59575b2cc8289a786cdeea7b2eea057c4b6055701bebbcab"
SCALAR_FIELDS={
    0:"basic_hp",1:"basic_atk",2:"basic_def",3:"basic_agi",
    4:"basic_spatk",5:"basic_spdef",6:"type1",7:"type2",8:"get_rate",
    9:"give_exp",17:"item1",18:"item2",19:"item3",20:"sex",21:"egg_birth",
    22:"initial_friendship",23:"grow",24:"egg_group1",25:"egg_group2",
    26:"tokusei1",27:"tokusei2",28:"tokusei3",29:"form_index",30:"form_max",
    31:"color",32:"rank",33:"height",34:"weight",35:"machine1",36:"machine2",
    37:"machine3",38:"machine4",39:"hiden_machine",44:"gra_no",49:"egg_monsno",
    50:"egg_formno",51:"egg_formno_kawarazunoishi",
    52:"egg_form_inherit_kawarazunoishi",54:"chihou_zukan_no",
}
EV_SHIFTS={i:2*(i-10) for i in range(10,16)}
ZERO_PARAMS=frozenset((16,40,41,42,43,45,46,47,53,*range(55,110)))
ASSERT_PARAMS=frozenset((48,))

def get_param(row,param):
    if type(param) is not int or not 0<=param<110:
        raise ValueError("parameter outside original dispatch range")
    if param in ASSERT_PARAMS:
        raise ValueError("parameter 48 enters original assertion path")
    if param in ZERO_PARAMS:return 0
    if param in EV_SHIFTS:return (int(row["exp_value"])>>EV_SHIFTS[param])&3
    return int(row[SCALAR_FIELDS[param]])

def verify_dispatch(report,layout):
    """Check this logical reference against the actual accepted native audit."""
    rows=report["rows"]
    if len(rows)!=110 or {r["param"] for r in rows}!=set(range(110)):
        raise ValueError("original dispatch domain mismatch")
    if sha256(bytes(report["table_bytes"])).hexdigest()!=TABLE_SHA256:
        raise ValueError("original dispatch table identity mismatch")
    if layout["type_name"]!="SheetPersonal" or layout["instance_size_candidate"]!=96:
        raise ValueError("original layout identity mismatch")
    offsets={f["name"]:f["offset_candidate"] for f in layout["fields"]}
    if len(offsets)!=43:raise ValueError("original field count mismatch")
    for r in rows:
        p=r["param"]
        if p in ASSERT_PARAMS:
            if r["kind"]!="unresolved" or r["target"]!=38408740 or r.get("verified"):
                raise ValueError("assertion target mismatch")
            continue
        if not r.get("verified"):raise ValueError("unverified dispatch")
        if p in ZERO_PARAMS:
            if r["kind"]!="constant" or r["value"]!=0:raise ValueError("zero dispatch mismatch")
        elif p in EV_SHIFTS:
            if r["kind"]!="bitfield" or r["mask"]!=3 or 8*(r["offset"]-offsets["exp_value"])+r["shift"]!=EV_SHIFTS[p]:
                raise ValueError("packed EV dispatch mismatch")
        else:
            if r["kind"]!="scalar" or r["offset"]!=offsets[SCALAR_FIELDS[p]]:
                raise ValueError("scalar dispatch mismatch")
    return dict(parameters=110,verified=109,scalar=len(SCALAR_FIELDS),bitfield=len(EV_SHIFTS),
        constant_zero=len(ZERO_PARAMS),assertion_params=sorted(ASSERT_PARAMS),
        runtime_personal_lookup_verified=False)
