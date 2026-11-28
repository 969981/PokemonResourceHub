using System.Reflection;
using System.Text.Json;
using Microsoft.Data.Sqlite;
using PKHeX.Core;
using PKHeX.Drawing.PokeSprite;
using PokemonResourceHub;
using PokemonResourceHub.PKHeXDrawing;

if(args.Length!=3) throw new ArgumentException("Usage: db assets output");
Directory.CreateDirectory(args[2]);
var catalog=new ResourceCatalog(args[0],args[1]);
var adapter=new DrawingResourceProvider(catalog);
var pk=new PK9 { Species=25, Form=0, Gender=1 };
using var pokemon=adapter.GetBasePokemonImage(pk,allowShiny:false);
using var ball=adapter.GetBallImage(4);
using var type=adapter.GetHomeTypeImage(9);
using var language=adapter.GetHomeLanguageImage(9);
if(pokemon?.Bitmap.Width!=68 || ball?.Bitmap.Width!=20 || type?.Bitmap.Width!=64 || language?.Bitmap.Width!=120)
    throw new InvalidDataException("Bitmap adapter smoke failed.");
var tables=typeof(PersonalTable).GetFields(BindingFlags.Public|BindingFlags.Static)
    .Where(f=>typeof(IPersonalTable).IsAssignableFrom(f.FieldType))
    .OrderBy(f=>f.Name,StringComparer.Ordinal)
    .Select(f=>(f.Name,Table:(IPersonalTable)f.GetValue(null)!)).ToArray();
if(tables.Length!=23) throw new InvalidDataException($"Personal tables: {tables.Length}");
var home=new HashSet<(ushort Species,byte Form)>();
using(var db=new SqliteConnection(new SqliteConnectionStringBuilder{DataSource=args[0],Mode=SqliteOpenMode.ReadOnly}.ToString()))
{
    db.Open();
    using var cmd=db.CreateCommand();
    cmd.CommandText="SELECT DISTINCT business_key FROM resource_lookup WHERE source_id='HOME' AND namespace='HOME.PokemonSelector'";
    using var reader=cmd.ExecuteReader();
    while(reader.Read())
    {
        var a=JsonSerializer.Deserialize<uint[]>(reader.GetString(0))!;
        if(a.Length!=7 || a[0]>ushort.MaxValue || a[1]>byte.MaxValue) throw new InvalidDataException("unexpected native selector");
        home.Add(((ushort)a[0],(byte)a[1]));
    }
}
int candidates=0,available=0,absent=0;
using(var output=new StreamWriter(Path.Combine(args[2],"home_personal_candidates.jsonl")))
foreach(var (species,form) in home.OrderBy(x=>x.Species).ThenBy(x=>x.Form))
foreach(var (name,table) in tables)
{
    if(species==0) continue;
    bool inRange=species<=table.MaxSpeciesID;
    bool present=inRange && table.IsPresentInGame(species,form);
    int? index=inRange?table.GetFormIndex(species,form):null;
    output.WriteLine(JsonSerializer.Serialize(new {home_species=species,home_form=form,pkhex_table=name,
        pkhex_species_candidate=species,pkhex_form_candidate=form,personal_index=index,present_in_game=present,
        mapping_status="numeric_candidate_only",reason="Native form semantic equivalence is not established."}));
    candidates++;
    if(present) available++; else absent++;
}
// Independently compare the SDK key port to the real upstream SpriteName across all
// discovered HOME forms, not just representative hard-coded strings.
long vectors=0,mismatches=0;
foreach(var (species,form) in home)
foreach(var ctx in Enum.GetValues<EntityContext>().Distinct())
foreach(byte gender in new byte[]{0,1,2})
foreach(bool shiny in new[]{false,true})
foreach(bool allow in new[]{false,true})
foreach(uint arg in species==869?new uint[]{0,1,2,3,4,5,6,7}:new uint[]{0})
{
    SpriteName.AllowShinySprite=allow;
    string expected="b"+SpriteName.GetResourceStringSprite(species,form,gender,arg,ctx,shiny);
    string actual=PkhexSpriteKey.Get(species,form,gender,arg,ctx.ToString(),"b",shiny,allow);
    vectors++;
    if(expected!=actual) mismatches++;
}
var summary=new {home_species_form_pairs=home.Count,personal_tables=tables.Length,candidates,available,absent,
    verified_cross_game_forms=0,sdk_sprite_vectors=vectors,sdk_sprite_mismatches=mismatches,bitmap_smoke="pass"};
File.WriteAllText(Path.Combine(args[2],"summary.json"),JsonSerializer.Serialize(summary,new JsonSerializerOptions{WriteIndented=true}));
Console.WriteLine(JsonSerializer.Serialize(summary));
if(mismatches!=0||vectors==0) Environment.ExitCode=1;
