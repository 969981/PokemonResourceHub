using System.Drawing;
using PKHeX.Core;
using PKHeX.Drawing.PokeSprite;

namespace PokemonResourceHub.PKHeXDrawing;

/// <summary>A detached caller-owned bitmap with provenance; null for upstream-only fallback.</summary>
public sealed record DrawingMatch(Bitmap Bitmap, ResourceMatch? Resource, string MatchStatus) : IDisposable
{
    public void Dispose() => Bitmap.Dispose();
}

/// <summary>
/// Opt-in adapter for editors referencing PKHeX.Core and Drawing.PokeSprite.
/// Does not mutate SpriteUtil globals, patch the resource manager, or claim full composite parity.
/// </summary>
public sealed class DrawingResourceProvider(ResourceCatalog catalog)
{
    private static DrawingMatch? Load(ResourceMatch? match)
    {
        if(match is null) return null;
        using var stream=File.OpenRead(match.AbsolutePath);
        using var original=new Bitmap(stream);
        if(match.Width is int width && original.Width!=width ||
           match.Height is int height && original.Height!=height)
            throw new InvalidDataException("Bitmap dimensions changed.");
        return new DrawingMatch(new Bitmap(original),match,"exact_resource");
    }

    public DrawingMatch? GetBasePokemonImage(PKM pk,string style="b",bool allowShiny=true,bool stockFallback=false)
    {
        // Egg state, version-normalized Gen3/4 forms, Totem glow and composite overlays
        // need the stock builder; do not pretend the raw base file is the composite.
        var arg=pk is IFormArgument f?f.FormArgument:0u;
        if(!pk.IsEgg && pk.Context is not (EntityContext.Gen3 or EntityContext.Gen4))
        {
            var result=Load(catalog.GetPokemonImage(pk.Species,pk.Form,pk.Gender,arg,
                pk.Context.ToString(),style,pk.IsShiny,allowShiny));
            if(result is not null) return result;
        }
        return stockFallback?new DrawingMatch(new Bitmap(pk.Sprite()),null,"stock_composite_fallback"):null;
    }

    // Explicit native selector prevents an unverified Form ID crosswalk.
    public DrawingMatch? GetHomePokemonImage(uint[] nativeSelector,string usage="box_icon") =>
        Load(catalog.GetHomePokemonImage(nativeSelector,usage));
    public DrawingMatch? GetItemImage(int itemId,string style="b") => Load(catalog.GetItemImage(itemId,style));
    public DrawingMatch? GetBallImage(byte ball) => Load(catalog.GetBallImage(ball));
    public DrawingMatch? GetRibbonImage(int index,bool mark=false) => Load(catalog.GetRibbonImage(index,mark));
    public DrawingMatch? GetHomeTypeImage(int typeId,string locale="JPN",string usage="symbol") =>
        Load(catalog.GetHomeTypeImage(typeId,locale,usage));
    public DrawingMatch? GetHomeLanguageImage(int languageId) => Load(catalog.GetHomeLanguageImage(languageId));
}
