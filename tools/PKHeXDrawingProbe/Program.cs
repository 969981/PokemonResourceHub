using System.Drawing;
using System.Reflection;
using System.Resources;
using System.Text.Json;
using PKHeX.Core;
using PKHeX.Drawing.PokeSprite;

if (args.Length != 2) throw new ArgumentException("Usage: drawing probe <request-jsonl> <summary-json>");
var type = typeof(SpriteBuilder);
var method = type.GetMethod("GetBaseImage", BindingFlags.NonPublic | BindingFlags.Instance)
    ?? throw new MissingMethodException("GetBaseImage");
var defaultMethod = type.GetMethod("GetBaseImageDefault", BindingFlags.NonPublic | BindingFlags.Instance)
    ?? throw new MissingMethodException("GetBaseImageDefault");
var resourcesType = type.Assembly.GetType("PKHeX.Drawing.PokeSprite.Properties.Resources", true)!;
var manager = (ResourceManager)resourcesType.GetProperty("ResourceManager", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)!.GetValue(null)!;
var builders = new Dictionary<string, SpriteBuilder> { ["a"]=new SpriteBuilder5668a(), ["b"]=new SpriteBuilder5668s(), ["c"]=new SpriteBuilder5668c() };
int total=0, direct=0, normal=0, unknown=0, overlay=0, skippedTotem=0, mismatch=0;
var examples=new List<object>();
foreach(var line in File.ReadLines(args[0])) {
    var r=JsonSerializer.Deserialize<Request>(line)!;
    var ctx=Enum.Parse<EntityContext>(r.context);
    // Totem requires independently validated glow composition. Do not count it as a pass.
    if(FormInfo.IsTotemForm(r.species,r.form,ctx)) { skippedTotem++; continue; }
    SpriteName.AllowShinySprite=r.allow;
    var builder=builders[r.style];
    object[] input=[r.species,r.form,r.gender,r.argument,r.shiny,ctx];
    if(r.mode=="empty") continue; // public GetSprite sentinel, not private base-image path
    var actual=(Bitmap)method.Invoke(builder,input)!;
    var expected=(Bitmap?)manager.GetObject(r.key);
    bool ok=false;
    if(expected is not null) {
        switch(r.mode) {
            case "direct":
                direct++;
                ok=ReferenceEquals(actual,expected) || SamePixels(actual,expected);
                break;
            case "normal_fallback":
                normal++;
                ok=defaultMethod.Invoke(builder,input) is null &&
                   (ReferenceEquals(actual,expected)||SamePixels(actual,expected));
                break;
            case "unknown":
                unknown++;
                ok=ReferenceEquals(actual,expected)||SamePixels(actual,expected);
                break;
            case "unknown_form_overlay":
                // Prove missing exact/normal resources and a distinct composition; not pixel parity.
                overlay++;
                ok=defaultMethod.Invoke(builder,input) is null;
                if(r.shiny) { input[4]=false; ok &= defaultMethod.Invoke(builder,input) is null; }
                ok &= actual.Width==expected.Width && actual.Height==expected.Height && !ReferenceEquals(actual,expected);
                actual.Dispose();
                break;
        }
    }
    total++;
    if(!ok) { mismatch++; if(examples.Count<30) examples.Add(r); }
}
File.WriteAllText(args[1],JsonSerializer.Serialize(new {total,direct,normal,unknown,overlay,skippedTotem,mismatch,examples},new JsonSerializerOptions{WriteIndented=true}));
if(mismatch!=0 || total==0) Environment.ExitCode=1;

static bool SamePixels(Bitmap a, Bitmap b) {
    if(a.Width!=b.Width || a.Height!=b.Height) return false;
    for(int y=0;y<a.Height;y++)
    for(int x=0;x<a.Width;x++)
        if(a.GetPixel(x,y).ToArgb()!=b.GetPixel(x,y).ToArgb()) return false;
    return true;
}
record Request(ushort species, byte form, byte gender, uint argument,string style,string context,bool shiny,bool allow,string key,string mode);
