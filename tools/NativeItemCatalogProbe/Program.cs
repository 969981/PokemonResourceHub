using PokemonResourceHub;

if(args.Length!=2)throw new ArgumentException("database, asset root");
var catalog=new ResourceCatalog(args[0],args[1]);
static void Check(bool ok,string message)
{
    if(!ok)throw new InvalidDataException(message);
}
foreach(var source in new[]{"ZA","SV","SWSH"})
{
    Check(catalog.GetNativeItemName(source,1,"zh-Hans")=="大师球","Chinese name "+source);
    Check(catalog.GetNativeItemName(source,1,"ja")=="マスターボール","Japanese name "+source);
    Check(catalog.GetNativeItemName(source,1,"en")=="Master Ball","English name "+source);
    Check(catalog.SearchNativeItems(source,"大师球").Any(x=>x.ItemId==1),"search "+source);
}
Check(catalog.GetNativeItemImage("ZA",1)!=null,"ZA static");
Check(catalog.GetNativeItemImage("SWSH",1)!=null,"SWSH static");
Check(catalog.GetNativeItemImage("SV",328)!=null,"SV static");
Check(catalog.GetNativeItem("SV",1230)?.MappingGrade=="candidate_zero_pad","candidate grade");
Check(catalog.GetNativeItemImage("SV",1230)==null,"candidate default rejected");
Check(catalog.GetNativeItemImage("SV",1230,allowZeroPad:true)?.Sha256==catalog.GetNativeItemImage("SV",328)?.Sha256,"shared TM texture");
Check(catalog.GetNativeItemImage("SV",1837)==null,"placeholder default rejected");
Check(catalog.GetNativeItemImage("SV",1837,allowZeroPad:true)==null,"candidate flag must not enable placeholders");
Check(catalog.GetNativeItemImage("SV",1837,allowPlaceholder:true) is {Width:64,Height:64},"placeholder opt-in");
Check(catalog.GetNativeItemMappings("SV",1837).Single().Grade=="static_equivalent_placeholder","placeholder evidence");
Check(catalog.GetNativeItemImage("SWSH",0,allowPlaceholder:true)==null,"unmapped placeholder");
Check(catalog.GetNativeItem("SV",1230)?.RuntimeVerified==false,"runtime flag");
Check(catalog.GetNativeItem("SV",-1)==null,"unknown item");
Console.WriteLine("Native item SDK smoke assertions passed.");
