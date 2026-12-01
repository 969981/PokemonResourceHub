"""PKHeX Gen1–7 reference wild codecs, based on pinned EncounterArea classes."""
import struct
import urllib.request

PIN="a5311f9f55a84376fd2e2499b25d9fb9640d9f2d"
REFS=[[1,"blue","g1","c8c9dc04c739947fc8373c1811568c2e0937596e",3292,653],[1,"blue_jp","g1","7005b9061b154c9dabde1f344e4ac724c929f25f",1112,230],[1,"red","g1","4bc98e3c78aa4ce834063d1921ea0d8dc978fe87",3292,653],[1,"yellow","g1","215258fe39945d92921e89d82af3a34e040f8bed",3636,725],[2,"crystal","g2","d5b282b48bc6fa2f59a092616b62f6e6053b7ff2",20052,3312],[2,"gold","g2","7d5e47d4163f6d238b76e0d1d023796985553092",19876,3272],[2,"silver","g2","ce02a41cf0ef57348abfaa6d794d9a7258ec07ff",19876,3272],[3,"e","em","ed753412dd87b7fd0b9aa171b8e72af75c2c4668",16316,1403],[3,"fr","fr","4cdcc5879a6c291f4c9970ebb06f3abf887b3929",20816,1829],[3,"lg","lg","1af9178035785189ead98b6a9c22a15db5c6fffd",20816,1829],[3,"r","ru","6bbae1b17cf3cc484e6bf5d12ae116fb4970a1ac",15172,1299],[3,"rse_swarm","rs","106c04b2a4c176e4ab2e4e53120882656b086af8",188,10],[3,"s","sa","1b35a789d86b4c3da37b7308e4c26b15d6fc600b",15300,1311],[4,"d","da","3543613c17cb280372c63288a53fee41a7891e1b",33900,3074],[4,"hg","hg","0693b7e4f58282f63194ee80dfbbf0692b3be607",80324,7551],[4,"p","pe","de58f83f918158dd327fe87c98993fb809faf458",33660,3053],[4,"pt","pt","5d24e33cc79a77f29de0baf6847478ada854c60e",32592,2953],[4,"ss","ss","3521b4275f2ff0630b0155af91a83bdded9c7a09",79932,7513],[5,"b","51","9f3904cbc2c8dab3468d7def9fe652594b0e2b28",14744,2974],[5,"b2","52","2bef684e34fae017ab65752a93f2c41405b2f95e",20812,4195],[5,"w","51","3f16c8b5a576d8a1396c9f9415f85d07b8b2c33e",14896,3008],[5,"w2","52","cff71f0463b07ba63cd640db5b6cac700fa5064c",20784,4190],[6,"as","ao","ba26e0162491ba7907bdc0ee9d815cbef26fcc0d",28196,6501],[6,"or","ao","be4e833233089da9852a89850858c9290287122e",28196,6501],[6,"x","xy","54a62250826e31e068bb8d57d5f2bace444c2a43",17476,4183],[6,"y","xy","2fafe7fbbf0d70e0e902899fb76859eb8ea9a226",17476,4183],[7,"mn","sm","a174a8666a6b268f8f92280420e8455ba9d16346",6136,1230],[7,"sn","sm","cc1c936b91bc223bc6430c7e12dec461868c689d",6120,1226],[7,"um","uu","606f6ddd73dc5fcb6d749cad94afc8e1c2c89c31",7696,1578],[7,"us","uu","9379b0fbf53fd8560a4961075380d7746d1ea061",7688,1576]]
def decode(raw,g,magic,swarm=False):
    if len(raw)<8 or raw[:2]!=magic.encode("ascii") or g not in range(1,8):
        raise ValueError("wrong early reference header")
    n=struct.unpack_from("<H",raw,2)[0]
    h=8+4*n
    if not n or h>len(raw):
        raise ValueError("invalid area count")
    offsets=struct.unpack_from(f"<{n+1}I",raw,4)
    if offsets[0]!=h or offsets[-1]!=len(raw) or any(a>=b or a%4 or b%4 for a,b in zip(offsets,offsets[1:])):
        raise ValueError("invalid area offsets")
    areas=[]
    for x,y in zip(offsets,offsets[1:]):
        a=raw[x:y]
        header_size=6 if g==4 else 4
        if len(a)<header_size:
            raise ValueError("truncated area")
        if g<=4:
            location,second,typ,rate=a[:4]
            header=dict(location_id=location,second_raw=second,slot_type=typ,area_rate=rate)
            if g==2:
                header["time_raw"]=second
            if g==4:
                header["ground_tile_raw"]=struct.unpack_from("<H",a,4)[0]
        else:
            location,typ,reserved=struct.unpack_from("<HBB",a)
            header=dict(location_id=location,slot_type=typ,reserved=reserved)
        stride=14 if swarm else 10 if g in (3,4) else 4
        extra=1 if g==2 and typ>1 else 0
        count=(len(a)-header_size)//(stride+extra)
        pos=header_size+count*extra
        rates=list(a[header_size:pos])
        slots=[]
        for i in range(count):
            z=a[pos+i*stride:pos+(i+1)*stride]
            if g<=2:
                species,number,lo,hi=z
                row=dict(species=species,form=31 if g==2 and species==201 else 0,slot_number=number,level_min=lo,level_max=hi,form_evidence="reader_convention_not_encoded")
                if extra:
                    row["slot_rate"]=rates[i]
            elif g in (3,4):
                species,form,number,lo,hi=struct.unpack_from("<H4B",z)
                row=dict(species=species,form=form,slot_number=number,level_min=lo,level_max=hi)
                if swarm:
                    row["moves"]=list(struct.unpack_from("<4H",z,6))
                else:
                    row.update(zip(("magnet_pull_index","magnet_pull_count","static_index","static_count"),z[6:]))
            else:
                word,lo,hi=struct.unpack("<HBB",z)
                row=dict(species=word&1023,form=word>>11,reserved_bit10=(word>>10)&1,level_min=lo,level_max=hi)
            if row["level_min"]>row["level_max"] or row["level_max"]>100:
                raise ValueError("invalid level interval")
            slots.append(row)
        padding=a[pos+count*stride:]
        if len(padding)>3 or any(padding):
            raise ValueError("unexpected area padding")
        areas.append(dict(header=header,slots=slots,padding=len(padding)))
    return areas

def encode(areas,g,magic,swarm=False):
    chunks=[]
    for a in areas:
        h=a["header"]
        if g<=4:
            out=bytearray((h["location_id"],h["second_raw"],h["slot_type"],h["area_rate"]))
            if g==4:
                out.extend(struct.pack("<H",h["ground_tile_raw"]))
        else:
            out=bytearray(struct.pack("<HBB",h["location_id"],h["slot_type"],h["reserved"]))
        if g==2 and h["slot_type"]>1:
            out.extend(r["slot_rate"] for r in a["slots"])
        for r in a["slots"]:
            if g<=2:
                out.extend((r["species"],r["slot_number"],r["level_min"],r["level_max"]))
            elif g in (3,4):
                out.extend(struct.pack("<H4B",r["species"],r["form"],r["slot_number"],r["level_min"],r["level_max"]))
                if swarm:
                    out.extend(struct.pack("<4H",*r["moves"]))
                else:
                    out.extend(r[k] for k in ("magnet_pull_index","magnet_pull_count","static_index","static_count"))
            else:
                word=r["species"]|(r["reserved_bit10"]<<10)|(r["form"]<<11)
                out.extend(struct.pack("<HBB",word,r["level_min"],r["level_max"]))
        out.extend(bytes(a["padding"]))
        chunks.append(out)
    offsets=[8+4*len(chunks)]
    for c in chunks:
        offsets.append(offsets[-1]+len(c))
    return magic.encode("ascii")+struct.pack("<H",len(chunks))+struct.pack(f"<{len(offsets)}I",*offsets)+b"".join(chunks)

def rows(raw,g,magic,swarm=False):
    areas=decode(raw,g,magic,swarm)
    if encode(areas,g,magic,swarm)!=raw:
        raise ValueError("early reference byte roundtrip mismatch")
    return [(ai,si,r["species"],r["form"],r["level_min"],r["level_max"],{**a["header"],**r,"area_padding":a["padding"],"record_status":"species_zero_placeholder" if r["species"]==0 else "nonzero_reference_slot"}) for ai,a in enumerate(areas) for si,r in enumerate(a["slots"])]

def add_early(db,pkhex,public,source,insert,j,safe_read,add_records):
    for g,name,magic,blob,size,count in REFS:
        path=f"PKHeX.Core/Resources/legality/wild/Gen{g}/encounter_{name}.pkl"
        if public:
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/kwsch/PKHeX/{PIN}/{path}",timeout=45) as r:
                raw=r.read(size+1)
        else:
            raw=safe_read(pkhex,path)
        meta=dict(game=f"Gen{g}",repository="kwsch/PKHeX",commit=PIN,path=path,git_blob=blob,bytes=size)
        sid=source(db,meta,raw,"reference",name)
        data=rows(raw,g,magic,name=="rse_swarm")
        if len(data)!=count:
            raise ValueError("early reference count mismatch: "+name)
        add_records(db,sid,"swarm" if name=="rse_swarm" else "wild",data,insert,j)
