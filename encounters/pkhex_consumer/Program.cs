using System.Text.Json;
using PKHeX.Core;

if (args.Length != 1) throw new ArgumentException("Pass temporary fixture directory");
var root = args[0];
using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(root, "expected.json")));
int areaCount = 0, slotCount = 0, matchCount = 0, smokeCount = 0;
foreach (var name in new[] {"encounter_bd.pkl","encounter_sp.pkl","encounter_bd_underground.pkl","encounter_sp_underground.pkl"})
{
    var version = name.StartsWith("encounter_bd") ? GameVersion.BD : GameVersion.SP;
    var expected = doc.RootElement.GetProperty(name);
    var raw = File.ReadAllBytes(Path.Combine(root, name));
    Check(raw.AsSpan(0, 2).SequenceEqual("bs"u8), "magic");
    var areas = EncounterArea8b.GetAreas(BinLinkerAccessor.Get(raw, "bs"u8), version);
    Check(areas.Length == expected.GetArrayLength(), name + " area count");
    EncounterSlot8b? sample = null;
    for (int i = 0; i < areas.Length; i++)
    {
        var area = areas[i];
        var e = expected[i];
        Check(area.Location == e.GetProperty("location").GetInt32() && (int)area.Type == e.GetProperty("type").GetInt32() && area.Version == version, name+" area "+i);
        var slots = e.GetProperty("slots");
        Check(area.Slots.Length == slots.GetArrayLength(), name+" slot count "+i);
        areaCount++;
        for (int j = 0; j < area.Slots.Length; j++)
        {
            var s = area.Slots[j];
            var v = slots[j];
            string key = $"{name}/{i}/{j}";
            Check(s.Species == v[0].GetInt32() && s.Form == v[1].GetInt32() && s.LevelMin == v[2].GetInt32() && s.LevelMax == v[3].GetInt32() && s.Location == area.Location && s.Version == version, key);
            slotCount++;
            // Match semantics include special trainer-specific Munchlax tree constraints.
            var pk = new PB8 { Species=s.Species, Form=s.Form, MetLevel=s.LevelMin, MetLocation=s.Location, Version=version, ID32=12345 };
            var evo = new EvoCriteria { Species=s.Species, Form=s.Form };
            bool expectedMatch = s.Type != SlotType8b.HoneyTree || s.Species != 446 || area.IsMunchlaxTree(pk);
            Check(s.IsMatchExact(pk,evo) == expectedMatch,key+" lower level match");
            pk.MetLevel=s.LevelMax;
            Check(s.IsMatchExact(pk,evo) == expectedMatch,key+" upper level match");
            if (s.LevelMax < 100)
            {
                pk.MetLevel=(byte)(s.LevelMax+1);
                Check(!s.IsMatchExact(pk,evo),key+" upper negative");
            }
            if (s.LevelMin > 1)
            {
                pk.MetLevel=(byte)(s.LevelMin-1);
                Check(!s.IsMatchExact(pk,evo),key+" lower negative");
            }
            matchCount++;
            // A representative ordinary slot from each file, avoiding special form/tree constraints.
            if (sample is null && s.Form==0 && s.Species is 74 or 396 && !s.IsMarsh && s.Type!=SlotType8b.HoneyTree)
                sample=s;
        }
    }
    Check(sample is not null, name+" no smoke candidate");
    var trainer=new SimpleTrainerInfo(version) { OT="Audit", TID16=12345, SID16=54321 };
    var generated=sample!.ConvertToPKM(trainer);
    Check(generated.Species==sample.Species && generated.Form==sample.Form && generated.Version==version && generated.MetLocation==sample.Location && generated.MetLevel==sample.LevelMin, name+" ConvertToPKM");
    var la=new LegalityAnalysis(generated);
    Check(la.Valid,name+" LegalityAnalysis rejected sample "+sample.Species+" at "+sample.Location);
    smokeCount++;
    Console.WriteLine($"PASS {name}: {areas.Length} areas, {areas.Sum(a=>a.Slots.Length)} slots; one PB8 legality smoke");
}
Check(areaCount==1644 && slotCount==57922 && matchCount==57922 && smokeCount==4, "coverage");
Console.WriteLine($"PASS {areaCount} areas, {slotCount} slots, {matchCount} match groups, {smokeCount} legality smoke samples");
static void Check(bool value,string message)
{
    if (!value) throw new InvalidDataException(message);
}
