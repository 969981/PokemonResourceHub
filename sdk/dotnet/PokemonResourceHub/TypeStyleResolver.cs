namespace PokemonResourceHub;

public sealed record TypeStyleResult(ResourceMatch Match, IReadOnlyList<string> AttemptedSources, bool UsedFallback);

/// <summary>Source order is explicit; never substitute a different type, language, or image usage.</summary>
public static class TypeStyleResolver
{
    private static readonly IReadOnlyDictionary<string,string> HomeLocales = new Dictionary<string,string>
    {
        ["ja"]="JPN",["en"]="English",["fr"]="French",["de"]="German",["it"]="Italian",
        ["ko"]="Korean",["zh-Hans"]="Simp_Chinese",["es"]="Spanish",["zh-Hant"]="Trad_Chinese",["es-419"]="LATAM"
    };
    public static TypeStyleResult? ResolveTypeStyle(this ResourceCatalog catalog,int typeId,
        string locale,string usage,IEnumerable<string> sources)
    {
        if(typeId is <0 or >17 || usage is not ("symbol" or "label")) throw new ArgumentException("Modern MoveType 0-17 and symbol/label required.");
        var trace=new List<string>();
        foreach(var source in sources.Distinct(StringComparer.Ordinal))
        {
            trace.Add(source);
            string? variant=source switch
            {
                "HOME" when HomeLocales.TryGetValue(locale,out var native) => native+":"+(usage=="label"?"text":usage),
                "LGPE" => locale+":"+usage,
                _ => null
            };
            if(variant is null) continue;
            var image=catalog.Resolve(source,"MoveType","type",typeId.ToString(System.Globalization.CultureInfo.InvariantCulture),variant);
            if(image is not null) return new TypeStyleResult(image,trace.AsReadOnly(),trace.Count>1);
        }
        return null;
    }
}
