using PokemonResourceHub;
if(args.Length!=2)throw new ArgumentException("database, image root");
var p=new PokopiaCatalog(args[0],args[1]);
if(p.GetItem(6,"zhs")?.Name!="成熟的蘑菇")throw new Exception("item localization mismatch");
if(p.GetItem(4599,"en") is null||p.GetSkill(60) is null||p.GetReaction(127) is null)throw new Exception("native slots lost");
if(p.GetItemImage(6) is not null||p.GetItemImage(6,allowCandidate:true) is null)throw new Exception("candidate gate failed");
if(p.GetTextForms(4646,1).Count!=6)throw new Exception("native text forms lost");
if(p.GetVillagerPortraitCandidates("1").Count==0)throw new Exception("villager references lost");
var old=new ResourceCatalog(args[0],args[1]);
if(old.GetHomeLanguageImage(9) is null)throw new Exception("eight-source compatibility regression");
Console.WriteLine("Nine-source .NET SDK acceptance passed.");

var source=p.GetIconSource("96c4247e");
if(source?.WrapperOid!="dee45e8d"||source.ProvenanceGrade!="STATIC_TWO_HOP_SOURCE_BYTES")throw new Exception("native OID provenance mismatch");
if(!p.GetIconSourcePaths("96c4247e").Any(x=>x.Published))throw new Exception("published source path missing");
if(p.GetPortraitStatus(1)?.Published!=true||p.GetPortraitStatus(378) is null)throw new Exception("portrait status coverage mismatch");
var group=p.GetItemsByRawGroup(16);
if(group.Count!=48||group.Any(x=>!x.SecondaryMaterialReference))throw new Exception("raw group evidence mismatch");
Console.WriteLine("Pokopia native identity evidence SDK acceptance passed.");

if(p.FindImageAliases("source_oid","96c4247e").Count==0)throw new Exception("static OID index missing");
if(p.FindImageAliases("item_id","6").Count!=0||p.FindImageAliases("item_id","6",true).Count==0)throw new Exception("standard item candidate gate");
if(p.FindImageAliases("portrait_reference","16",true).Count!=6||p.FindImageAliases("portrait_reference","16").Count!=0)throw new Exception("ambiguous portrait candidates missing");
if(p.FindImageAliases("pokemon_label_number","0025").Count!=0||p.FindImageAliases("pokemon_label_number","0025",true).Count==0)throw new Exception("filename candidate gate");
Console.WriteLine("Pokopia standard alias SDK acceptance passed.");

if(Directory.Exists(Path.Combine(args[1],"POKOPIA","2.0.1","recovery-m36")))
{
    for(var id=317;id<=378;id++)
    {
        if(p.GetPortraitStatus(id)?.Published!=true||p.GetVillagerPortraitCandidates(id.ToString()).Count!=1)throw new Exception("recovered portrait not available");
        if(p.FindImageAliases("portrait_reference",id.ToString()).Count!=0||p.FindImageAliases("portrait_reference",id.ToString(),true).Count!=1)throw new Exception("recovered portrait candidate gate");
    }
    Console.WriteLine("Pokopia M36/M37 supplemental SDK acceptance passed.");
}

if(Directory.Exists(Path.Combine(args[1],"POKOPIA","2.0.1","recovery-m39")))
{
    var variants=p.FindImageAliases("native_variant","07901300/0");
    if(variants.Count!=3||variants.Any(x=>x.Candidate))throw new Exception("native variant query mismatch");
    Console.WriteLine("Pokopia M39 native variant SDK acceptance passed.");
}

if(Directory.Exists(Path.Combine(args[1],"POKOPIA","2.0.1","recovery-m40")))
{
    var variants=p.FindImageAliases("native_variant","085975bf/0");
    if(variants.Count!=9||variants.Any(x=>x.Candidate)||variants.Count(x=>x.EvidenceGrade=="M40_EXACT_TYPED_PAIR_LOCALE_UNKNOWN")!=2)throw new Exception("M40 native variant query mismatch");
    var dbGroup=p.FindImageAliases("native_variant_db","63c9df3c9c14026f9003e015d7f5fe698fec28319b1fb078c232e9365a65a685");
    if(dbGroup.Count!=48||dbGroup.Any(x=>x.Candidate))throw new Exception("M40 original DB group mismatch");
    Console.WriteLine("Pokopia M40 cumulative native variant SDK acceptance passed.");
}

if(Directory.Exists(Path.Combine(args[1],"POKOPIA","2.0.1","recovery-m40")))
{
    foreach(var locale in new[]{"ja","de","ko","it","zh-Hant","zh-Hans","es","fr","en"})
        if(p.FindLocalizedImage("8000_minigame_clear",locale).Count!=1||p.FindLocalizedImage("8000_minigame_failure",locale).Count!=1)throw new Exception("M41 locale anchor missing");
    if(p.FindLocalizedVariant("07901300",0,"ja").Count!=0||p.FindLocalizedVariant("07901300",0,"de").Count!=0)throw new Exception("M41 invented locale fallback");
    Console.WriteLine("Pokopia M41 nine content-locale SDK acceptance passed.");
}
