using PokemonResourceHub;
if(args.Length!=2) throw new ArgumentException("Usage: <database> <image-assets root>");
var catalog=new ResourceCatalog(args[0],args[1]);
var matches=new[] {
    catalog.GetPkhexResource("b_25"),
    catalog.GetBallImage(4),
    catalog.GetHomeTypeImage(9),
    catalog.GetHomeLanguageImage(9)
};
if(matches.Any(x=>x is null)) throw new InvalidDataException("Expected resource missing.");
foreach(var match in matches)
    Console.WriteLine($"{match!.Source}:{match.BusinessKey} {match.RelativePath} {match.Width}x{match.Height}");
if(catalog.GetHomeLanguageImage(6) is not null) throw new InvalidDataException("Unused language returned.");
Console.WriteLine("SDK smoke queries passed.");
