"""Resolve base resource keys with explicit fallback/transform trace."""
from resourcehub.mapping.pkhex_sprite import sprite_key

def select_base(available, species, form, gender, argument, *, style, context,
                shiny, allow_shiny=True, totem_base=None, version=None):
    if style not in ("a","b","c"):
        raise ValueError("invalid style")
    if species == 0:
        return "b_0","empty"
    alt = "c" if style == "b" else "b"
    def find(f, color):
        for prefix in (style,alt):
            key = sprite_key(species,f,gender,argument,style=prefix,context=context,
                             shiny=color,allow_shiny=allow_shiny,version=version,
                             builder_normalization=False)
            if key in available:
                return key
        return None
    # GetBaseImage receives already normalized form; the caller handles version.
    key = find(form if totem_base is None else totem_base,shiny)
    if key:
        return key,"totem_glow" if totem_base is not None else "direct"
    if shiny:
        key = find(form,False)
        if key:
            return key,"normal_fallback"
    key = f"{style}_{species}"
    if key in available:
        return key,"unknown_form_overlay"
    return "b_unknown","unknown"
