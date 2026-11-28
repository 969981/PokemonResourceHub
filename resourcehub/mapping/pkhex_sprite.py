"""Pinned SpriteName key generation (not a legality or native-form mapping)."""
DEFAULT_FORMS = {414,664,665,744,778,854,855,892,982,1012,1013}
GENDERED = {449,450,521,592,593,668}

def sprite_key(species, form=0, gender=0, form_argument=0, *, context="Gen9a",
               version=None, shiny=False, allow_shiny=True, style="b", builder_normalization=True):
    if style not in ("a","b","c"):
        raise ValueError("invalid style")
    if not 0 <= species <= 65535 or not 0 <= form <= 255 or gender not in (0,1,2) or not 0 <= form_argument <= 4294967295:
        raise ValueError("invalid sprite inputs")
    if builder_normalization and context == "Gen3" and species == 386:
        form = {"FR":1,"LG":2,"E":3}.get(version,0)
    if builder_normalization and context == "Gen4" and species == 493:
        form = 255 if form == 9 else form-1 if form > 9 else form
    if species in DEFAULT_FORMS:
        form = 0
    if species == 716 and context == "Gen9a":
        form = 1
    key = f"{style}_{species}"
    if form:
        key += f"_{form}"
        if species == 25:
            key += "c" if context == "Gen6" else "p" if form == 8 else ""
        elif species == 133 and form == 1:
            key += "p"
    if gender == 1 and species in GENDERED:
        key += "f"
    if species == 869:
        key += ("" if form else "_0") + f"_{form_argument}"
    if shiny and allow_shiny:
        key += "s"
    return key

def candidate_keys(species, form=0, gender=0, form_argument=0, *, style="b", shiny=False, **kwargs):
    """Builder base-image key order, excluding Totem/glow, egg/item/state compositing."""
    alternate = "c" if style == "b" else "b"
    result = []
    for color in ([True,False] if shiny else [False]):
        for current in (style,alternate):
            key = sprite_key(species,form,gender,form_argument,style=current,shiny=color,**kwargs)
            if key not in result:
                result.append(key)
    for key in (f"{style}_{species}","b_unknown"):
        if key not in result:
            result.append(key)
    return result
