using System.Reflection;
using System.Text.Json;
using PKHeX.Core;
using PKHeX.Drawing.PokeSprite;

if (args.Length != 1)
    throw new ArgumentException("Usage: PKHeXProbe <output-directory>");
Directory.CreateDirectory(args[0]);
using var entries = new StreamWriter(Path.Combine(args[0], "personal_entries.jsonl"));
using var forms = new StreamWriter(Path.Combine(args[0], "personal_forms.jsonl"));
using var vectors = new StreamWriter(Path.Combine(args[0], "sprite_vectors.jsonl"));
var tableCounts = new Dictionary<string, object>();
var knownForms = new HashSet<(ushort Species, byte Form)>();
foreach (var field in typeof(PersonalTable).GetFields(BindingFlags.Public | BindingFlags.Static).OrderBy(f => f.Name, StringComparer.Ordinal))
{
    if (field.GetValue(null) is not IPersonalTable table) continue;
    int formRows = 0, presentRows = 0;
    for (int i = 0; i < table.Count; i++)
    {
        PersonalInfo p = table[i];
        entries.WriteLine(JsonSerializer.Serialize(new {
            table = field.Name, index = i, record_type = p.GetType().Name,
            hp = p.HP, atk = p.ATK, def = p.DEF, spe = p.SPE, spa = p.SPA, spd = p.SPD,
            type1 = p.Type1, type2 = p.Type2, gender_ratio = p.Gender,
            form_count = p.FormCount, form_stats_index = p.FormStatsIndex,
            catch_rate = p.CatchRate, growth = p.EXPGrowth,
            ability_count = p.AbilityCount,
            abilities = Enumerable.Range(0, p.AbilityCount).Select(p.GetAbilityAtIndex).ToArray()
        }));
    }
    for (int s = 1; s <= table.MaxSpeciesID; s++)
    {
        ushort species = (ushort)s;
        var p = table[species];
        // Early games can have display forms without separate stat records.
        for (int n = 0; n <= byte.MaxValue; n++)
        {
            byte form = (byte)n;
            bool present = table.IsPresentInGame(species, form);
            if (!present && n >= Math.Max(1,(int)p.FormCount)) continue;
            int index = table.GetFormIndex(species, form);
            if (index < 0 || index >= table.Count)
                throw new InvalidDataException($"{field.Name}:{s}:{n} -> {index}");
            forms.WriteLine(JsonSerializer.Serialize(new {
                table = field.Name, species, form, personal_index = index,
                present_in_game = present, has_separate_stats = index != table.GetFormIndex(species,0)
            }));
            formRows++;
            if (present) presentRows++;
            knownForms.Add((species,form));
        }
    }
    tableCounts[field.Name] = new { entries = table.Count, max_species = table.MaxSpeciesID, forms = formRows, present = presentRows };
}
if (tableCounts.Count != 23) throw new InvalidDataException($"Expected 23 pinned Personal tables, got {tableCounts.Count}");
// Cover all discovered forms across every defined context, all genders and both colors.
// Add every byte form of the special-case species and all known Alcremie decorations.
ushort[] special = [25,133,386,414,449,450,493,521,592,593,664,665,668,716,744,778,854,855,869,892,982,1012,1013];
foreach (ushort species in special)
    for (int form = 0; form <= byte.MaxValue; form++)
        knownForms.Add((species,(byte)form));
knownForms.Add((0,0));
long vectorCount = 0;
foreach (var (species,form) in knownForms.OrderBy(x => x.Species).ThenBy(x => x.Form))
foreach (var context in Enum.GetValues<EntityContext>().Distinct())
foreach (byte gender in new byte[]{0,1,2})
foreach (bool shiny in new[]{false,true})
foreach (bool allow in new[]{false,true})
foreach (uint argument in species == 869 && form < 9 ? new uint[]{0,1,2,3,4,5,6,7,uint.MaxValue} : new uint[]{0})
{
    SpriteName.AllowShinySprite = allow;
    string key = SpriteName.GetResourceStringSprite(species,form,gender,argument,context,shiny);
    vectors.WriteLine(JsonSerializer.Serialize(new {species,form,gender,argument,context=context.ToString(),shiny,allow,key}));
    vectorCount++;
}
File.WriteAllText(Path.Combine(args[0],"probe_summary.json"),
    JsonSerializer.Serialize(new {tables=tableCounts, vector_count=vectorCount}, new JsonSerializerOptions{WriteIndented=true}));
Console.WriteLine($"Personal tables={tableCounts.Count}, SpriteName vectors={vectorCount}");
