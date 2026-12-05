"""Decode original GetParam jump entries and scalar/bitfield leaf semantics.

No parameter numbers are inferred from code ordering. The pinned jump bytes
determine targets. Unsupported assertion or complex leaves remain unresolved.
"""
import hashlib
import re

TABLE=0x3d6c34c
BASE=0x24a1024
PARAM=38408176
COUNT=110
WINDOW_HASH="af18984e1925035b05ba5bf03d378da186c99be1bcca5e8031e790f195e238a0"

def leaf(operands,target):
    by={r["site"]:r for r in operands}
    code=[]
    for pc in range(target,target+24,4):
        row=by.get(pc)
        if row is None:break
        code.append(row)
        if row["operation"] in ("ret","bl","b","br"):break
    result=dict(target=target,operands=code,kind="unresolved")
    if not code or code[-1]["operation"]!="ret":return result
    body=[r for r in code if r["operation"] not in ("ldp","ret")]
    if not body and code[0]["operation"]=="ldp":
        return result|dict(kind="constant",value=0)
    if not body:return result
    r=body[0];m=re.fullmatch(r"(w[08]), \[x8, #(0x[0-9a-f]+|[0-9]+)\]",r["operands"])
    width={"ldrb":1,"ldrh":2,"ldr":4}.get(r["operation"])
    if not m or not width:return result
    dest,offset=m.groups();offset=int(offset,0)
    if len(body)==1 and dest=="w0":
        return result|dict(kind="scalar",offset=offset,width=width,site=r["site"])
    if len(body)!=2 or dest!="w8":return result
    x=body[1]
    if x["operation"]=="and":
        a=re.fullmatch(r"w0, w8, #(0x[0-9a-f]+|[0-9]+)",x["operands"])
        if a:
            return result|dict(kind="bitfield",offset=offset,width=width,site=r["site"],shift=0,mask=int(a[1],0))
    if x["operation"]=="ubfx":
        a=re.fullmatch(r"w0, w8, #(0x[0-9a-f]+|[0-9]+), #(0x[0-9a-f]+|[0-9]+)",x["operands"])
        if a:
            shift,bits=map(lambda x:int(x,0),a.groups())
            if shift+bits<=width*8:
                return result|dict(kind="bitfield",offset=offset,width=width,site=r["site"],shift=shift,mask=(1<<bits)-1)
    return result

def dispatch(table,operands):
    if len(table)!=COUNT:raise ValueError("GetParam table length")
    entries={r["site"] for r in operands}
    rows=[]
    for param,byte in enumerate(table):
        target=BASE+4*byte
        if target not in entries:raise ValueError("jump target outside decoded window")
        rows.append(dict(param=param,table_byte=byte,**leaf(operands,target)))
    return rows

def evaluate(row,obj):
    if row["kind"]=="constant":return row["value"]
    if row["kind"] not in ("scalar","bitfield"):raise ValueError("unresolved leaf")
    offset,width=row["offset"],row["width"]
    if offset+width>len(obj):raise ValueError("object too small")
    value=int.from_bytes(obj[offset:offset+width],"little")
    return (value>>row["shift"])&row["mask"] if row["kind"]=="bitfield" else value

def audit(nso,windows,getters):
    from bdsp_native_rng_replay import OBJ,execute
    code=windows[PARAM]
    if hashlib.sha256(code).hexdigest()!=WINDOW_HASH:raise ValueError("GetParam identity drift")
    getter,=[g for g in getters if g["rva"]==PARAM]
    table=nso.read(TABLE,COUNT);rows=dispatch(table,getter["operands"])
    for row in rows:
        if row["kind"]=="unresolved":continue
        samples=[]
        for salt in (17,143,251):
            obj=bytes((i*37+salt)&255 for i in range(128))
            r,_=execute({PARAM:code},PARAM,obj,(OBJ,row["param"],0),
                extra_data={TABLE:table},capture_object_reads=True)
            expected=evaluate(row,obj)
            read_ok=row["kind"]=="constant" or any(
                x["site"]==row["site"] and x["offset"]==row["offset"] and x["width"]==row["width"]
                for x in r["object_reads"])
            samples.append(dict(expected=expected,actual=r["return_u32"],status=r["status"],
                read_match=read_ok,matched=r["status"]=="returned" and expected==r["return_u32"] and read_ok))
        row["samples"]=samples
        row["verified"]=all(r["matched"] for r in samples)
    return dict(table_rva=TABLE,table_sha256=hashlib.sha256(table).hexdigest(),table_bytes=list(table),
        rows=rows,unique_targets=len({r["target"] for r in rows}),
        classified=sum(r["kind"]!="unresolved" for r in rows),
        verified=sum(r.get("verified",False) for r in rows),
        runtime_personal_lookup_verified=False)
