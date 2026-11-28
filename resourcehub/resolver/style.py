"""Verified modern type style selection with explicit ordered fallback."""
HOME_LOCALES={"ja":"JPN","en":"English","fr":"French","de":"German","it":"Italian","ko":"Korean","zh-Hans":"Simp_Chinese","es":"Spanish","zh-Hant":"Trad_Chinese","es-419":"LATAM"}

def resolve_type(resolver,type_id,locale,usage,sources=("HOME","LGPE")):
    if type(type_id)!=int or not 0<=type_id<18 or usage not in ("symbol","label"):
        raise ValueError("modern MoveType 0-17 and symbol/label required")
    trace=[]
    for source in dict.fromkeys(sources):
        if source=="HOME":
            lang=HOME_LOCALES.get(locale)
            variant=lang+":"+("text" if usage=="label" else usage) if lang else None
        elif source=="LGPE":
            variant=locale+":"+usage
        else:
            variant=None
        trace.append({"source":source,"variant":variant})
        if variant is None: continue
        result=resolver.resolve(source,"MoveType","type",type_id,variant)
        if result: return {**result,"requested_sources":list(sources),"source_trace":trace,"match_status":"preferred_source" if len(trace)==1 else "source_fallback"}
    return None
