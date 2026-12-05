using System.Text.Json;
using PKHeX.Core;

if (args.Length != 2) throw new ArgumentException("Pass vector fixture and report path");
using var doc = JsonDocument.Parse(File.ReadAllText(args[0]));
var rows = doc.RootElement;
if (rows.GetArrayLength()!=832) throw new InvalidDataException("fixture coverage");
int rng=0, roundtrip=0, legal=0, negative=0, total=0, headerMatches=0;
var failures=new List<object>();
foreach (var v in rows.EnumerateArray())
{
    uint U(string k)=>v.GetProperty(k).GetUInt32();
    int I(string k)=>v.GetProperty(k).GetInt32();
    foreach (var version in new[]{GameVersion.BD,GameVersion.SP})
    {
        total++;
        var enc=new EncounterStatic8b(version){ Species=(ushort)I("species"), Level=50,
            Location=197, FlawlessIVCount=3, IsRoaming=true };
        uint tid=U("trainer_id");
        var tr=new SimpleTrainerInfo(version){OT="Audit",TID16=(ushort)tid,SID16=(ushort)(tid>>16)};
        // Use pinned PKHeX only to initialize contextual encounter fields/moves.
        // Every correlated attribute is overwritten from the independent fixture.
        var pk=enc.ConvertToPKM(tr);
        pk.EncryptionConstant=U("seed");pk.PID=U("pid");
        pk.Gender=(byte)I("gender");pk.Nature=pk.StatAlignment=(Nature)I("nature");
        var iv=v.GetProperty("iv").EnumerateArray().Select(x=>x.GetInt32()).ToArray();
        pk.IV_HP=iv[0];pk.IV_ATK=iv[1];pk.IV_DEF=iv[2];
        pk.IV_SPA=iv[3];pk.IV_SPD=iv[4];pk.IV_SPE=iv[5];
        pk.RefreshAbility(I("ability_index"));
        pk.OriginalTrainerFriendship=(byte)I("friendship");
        pk.HeightScalar=(byte)I("height");pk.WeightScalar=(byte)I("weight");
        pk.ResetPartyStats();
        byte[] data=new byte[pk.SIZE_STORED];
        pk.WriteDecryptedDataStored(data);
        bool headerExact=System.Buffers.Binary.BinaryPrimitives.ReadUInt32LittleEndian(data.AsSpan(0,4))==U("seed");
        if(headerExact)headerMatches++;
        var read=new PB8(data.ToArray());
        bool exact=headerExact && read.ChecksumValid && read.EncryptionConstant==U("seed") && read.PID==U("pid")
            && read.ID32==tid && read.Species==I("species") && read.Form==0
            && read.MetLevel==50 && read.MetLocation==197 && read.Version==version
            && read.Gender==I("gender") && (int)read.Nature==I("nature")
            && read.OriginalTrainerFriendship==I("friendship")
            && read.HeightScalar==I("height") && read.WeightScalar==I("weight")
            && read.Ability==I("ability_id") && read.AbilityNumber==(1<<I("ability_index"))
            && new[]{read.IV_HP,read.IV_ATK,read.IV_DEF,read.IV_SPA,read.IV_SPD,read.IV_SPE}.SequenceEqual(iv);
        bool correlation=Roaming8bRNG.ValidateRoamingEncounter(read,Shiny.Random,3);
        bool valid=new LegalityAnalysis(read).Valid;
        var mutated=read.Clone();mutated.PID^=1;
        bool rejected=!Roaming8bRNG.ValidateRoamingEncounter(mutated,Shiny.Random,3);
        if(exact)roundtrip++;if(correlation)rng++;if(valid)legal++;if(rejected)negative++;
        if(!exact||!correlation||!valid||!rejected)
            failures.Add(new{species=I("species"),seed=U("seed"),nature_input=I("nature_input"),tid,version=version.ToString(),exact,correlation,valid,rejected});
    }
}
var result=new{total,roundtrip,rng,legal,negative,headerMatches,failures,synthetic_capture_reference=true,native_capture_runtime_verified=false};
string json=JsonSerializer.Serialize(result);
File.WriteAllText(args[1],json);
Console.WriteLine(JsonSerializer.Serialize(new{total,roundtrip,rng,legal,negative,headerMatches,failed=failures.Count}));
if(total!=1664||headerMatches!=total||failures.Count!=0)throw new InvalidDataException("PB8 consumer differential failed");
