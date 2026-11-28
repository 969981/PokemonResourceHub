using PokemonResourceHub;
if(args.Length!=2) throw new ArgumentException("Usage: <database> <image-assets root>");
var catalog=new ResourceCatalog(args[0],args[1]);
var matches=new[] {
    catalog.GetPokemonImage(25),
    catalog.GetHomeBallImage(4),
    catalog.GetBallImage(4),
    catalog.GetHomeTypeImage(9),
    catalog.GetHomeLanguageImage(9)
};
if(matches.Any(x=>x is null)) throw new InvalidDataException("Expected resource missing.");
foreach(var match in matches)
    Console.WriteLine($"{match!.Source}:{match.BusinessKey} {match.RelativePath} {match.Width}x{match.Height}");
if(catalog.GetHomeLanguageImage(6) is not null) throw new InvalidDataException("Unused language returned.");
if(PkhexSpriteKey.Get(25,8)!="b_25_8p" ||
    PkhexSpriteKey.Get(25,3,context:"Gen6")!="b_25_3c" ||
    PkhexSpriteKey.Get(449,gender:1,shiny:true)!="b_449fs" ||
    PkhexSpriteKey.Get(869,formArgument:3)!="b_869_0_3" ||
    PkhexSpriteKey.Get(716)!="b_716_1" ||
    PkhexSpriteKey.Get(892,1)!="b_892")
    throw new InvalidDataException("SDK sprite-key smoke mismatch.");
Console.WriteLine("SDK smoke queries passed.");
