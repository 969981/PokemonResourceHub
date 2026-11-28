using PokemonResourceHub;
if(args.Length!=2) throw new ArgumentException("db assets");
var catalog=new ResourceCatalog(args[0],args[1]);
var lgpe=catalog.ResolveTypeStyle(9,"zh-Hans","label",["LGPE","HOME"]);
var home=catalog.ResolveTypeStyle(9,"zh-Hans","label",["ZA","HOME"]);
if(lgpe?.Match.Source!="LGPE" || lgpe.UsedFallback || home?.Match.Source!="HOME" || !home.UsedFallback)
    throw new InvalidDataException("type style selection failed");
if(catalog.ResolveTypeStyle(9,"zh-Hans","label",["ZA"]) is not null) throw new InvalidDataException("unexpected mapping");
Console.WriteLine("Type style SDK smoke passed: LGPE preferred, HOME explicit fallback.");
