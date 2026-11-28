using System.Globalization;

namespace PokemonResourceHub;

/// <summary>Direct pinned SpriteName resource-key contract, not SpriteBuilder composition or legality.</summary>
public static class PkhexSpriteKey
{
    public static string Get(ushort species, byte form=0, byte gender=0, uint formArgument=0,
        string context="Gen9a", string style="b", bool shiny=false, bool allowShiny=true)
    {
        if(style is not ("a" or "b" or "c") || gender>2)
            throw new ArgumentException("Invalid sprite style or gender.");
        if(species is 414 or 664 or 665 or 744 or 778 or 854 or 855 or 892 or 982 or 1012 or 1013)
            form=0;
        if(species==716 && context=="Gen9a") form=1;
        var key=style+"_"+species.ToString(CultureInfo.InvariantCulture);
        if(form!=0)
        {
            key+="_"+form.ToString(CultureInfo.InvariantCulture);
            if(species==25) key+=context=="Gen6"?"c":form==8?"p":"";
            else if(species==133 && form==1) key+="p";
        }
        if(gender==1 && species is (449 or 450 or 521 or 592 or 593 or 668)) key+="f";
        if(species==869) key+=(form==0?"_0":"")+"_"+formArgument.ToString(CultureInfo.InvariantCulture);
        if(shiny && allowShiny) key+="s";
        return key;
    }
}
