using Microsoft.Data.Sqlite;
using System.Globalization;
using System.Text.Json;

namespace PokemonResourceHub;

public sealed record ResourceMatch(string Source, string Version, string Revision, string Namespace,
    string Kind, string BusinessKey, string Variant, string MappingStatus, string Evidence,
    string RelativePath, string AbsolutePath, string Sha256, long ByteSize, int? Width, int? Height);

public sealed partial class ResourceCatalog
{
    private readonly string _connectionString, _root;
    public ResourceCatalog(string database, string assetRoot)
    {
        _root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(assetRoot));
        _connectionString = new SqliteConnectionStringBuilder { DataSource=Path.GetFullPath(database), Mode=SqliteOpenMode.ReadOnly }.ToString();
        using var db=Open();
        using var cmd=db.CreateCommand();
        cmd.CommandText="PRAGMA user_version";
        if(Convert.ToInt64(cmd.ExecuteScalar(),CultureInfo.InvariantCulture)!=2)
            throw new InvalidDataException("Expected PokemonResourceHub catalog V2.");
    }
    private SqliteConnection Open()
    {
        var db=new SqliteConnection(_connectionString); db.Open(); return db;
    }
    public ResourceMatch? Resolve(string source,string ns,string kind,string id,string variant="",
        bool allowCandidate=false,bool allowPlaceholder=false)
    {
        using var db=Open();
        using var cmd=db.CreateCommand();
        cmd.CommandText="""
            SELECT source_id,version,revision,namespace,kind,business_key,variant,mapping_status,evidence,
              relative_path,sha256,byte_size,width,height,file_status
            FROM resolved_resource
            WHERE source_id=$s AND namespace=$n AND kind=$k AND business_key=$i AND variant=$v
            ORDER BY relative_path
            """;
        cmd.Parameters.AddWithValue("$s",source);cmd.Parameters.AddWithValue("$n",ns);
        cmd.Parameters.AddWithValue("$k",kind);cmd.Parameters.AddWithValue("$i",id);cmd.Parameters.AddWithValue("$v",variant);
        using var reader=cmd.ExecuteReader();
        ResourceMatch? result=null;
        while(reader.Read())
        {
            var status=reader.GetString(7);
            bool verified=status is "verified" or "upstream_static_selector" or "verified_crosswalk";
            bool candidate=status is "inferred" or "classified_key" or "candidate" or "static_texture_runtime_tint_unverified";
            if(reader.GetString(14)=="quarantined_dimension" || !(verified || (allowCandidate && candidate) || (allowPlaceholder && status=="placeholder"))) continue;
            if(result is not null) throw new InvalidDataException("Ambiguous resource; refine namespace and variant.");
            var rel=reader.GetString(9);
            if(rel.Contains('\\') || rel.Contains(':') || Path.IsPathRooted(rel) || rel.Split('/').Any(x=>x is "" or "." or ".."))
                throw new InvalidDataException("Invalid resource path.");
            var full=Path.GetFullPath(Path.Combine(_root,rel.Replace('/',Path.DirectorySeparatorChar)));
            var comparison=OperatingSystem.IsWindows()?StringComparison.OrdinalIgnoreCase:StringComparison.Ordinal;
            if(!full.StartsWith(_root+Path.DirectorySeparatorChar,comparison)||!File.Exists(full))
                throw new FileNotFoundException("Resource missing or outside root.",full);
            // Runtime asset snapshot is expected to be a trusted, locally extracted checkout.
            // Refuse symbolic links/reparse points on every relative component.
            var cursor=_root;
            foreach(var part in rel.Split('/'))
            {
                cursor=Path.Combine(cursor,part);
                if((File.GetAttributes(cursor)&FileAttributes.ReparsePoint)!=0) throw new InvalidDataException("Linked asset path refused.");
            }
            result=new(reader.GetString(0),reader.GetString(1),reader.GetString(2),reader.GetString(3),
                reader.GetString(4),reader.GetString(5),reader.GetString(6),status,reader.GetString(8),
                rel,full,reader.GetString(10),reader.GetInt64(11),reader.IsDBNull(12)?null:reader.GetInt32(12),reader.IsDBNull(13)?null:reader.GetInt32(13));
        }
        return result;
    }
    public ResourceMatch? GetPkhexResource(string key,string project="PKHeX.Drawing.PokeSprite") =>
        Resolve("PKHEX","ResX:"+project,"resource_key",key);
    public ResourceMatch? GetPokemonImage(ushort species,byte form=0,byte gender=0,uint formArgument=0,
        string context="Gen9a",string style="b",bool shiny=false,bool allowShiny=true) =>
        GetPkhexResource(PkhexSpriteKey.Get(species,form,gender,formArgument,context,style,shiny,allowShiny));
    public ResourceMatch? GetHomeBallImage(int nativeDisplayId,bool allowPlaceholder=false) =>
        Resolve("HOME","HOME.BallDisplayInput","ball",nativeDisplayId.ToString(CultureInfo.InvariantCulture),allowPlaceholder:allowPlaceholder);
    public ResourceMatch? GetHomeBallItemImage(int nativeItemId) =>
        Resolve("HOME","HOME.BallItemID","item",nativeItemId.ToString(CultureInfo.InvariantCulture));
    public ResourceMatch? GetItemImage(int itemId,string style="b") =>
        Resolve("PKHEX","PKHeX.ModernItemIndex","item",itemId.ToString(CultureInfo.InvariantCulture),style);
    public ResourceMatch? GetBallImage(int ballId) =>
        Resolve("PKHEX","Ball","ball",ballId.ToString(CultureInfo.InvariantCulture));
    public ResourceMatch? GetRibbonImage(int ribbonIndex,bool mark=false) =>
        Resolve("PKHEX","RibbonIndex",mark?"mark":"ribbon",ribbonIndex.ToString(CultureInfo.InvariantCulture));
    public ResourceMatch? GetHomeTypeImage(int modernTypeId,string locale="JPN",string usage="symbol") =>
        Resolve("HOME","MoveType","type",modernTypeId.ToString(CultureInfo.InvariantCulture),locale+":"+usage);
    public ResourceMatch? GetHomeLanguageImage(int languageId) =>
        Resolve("HOME","LanguageID","language",languageId.ToString(CultureInfo.InvariantCulture));
    public ResourceMatch? GetHomePokemonImage(uint[] selector,string usage="box_icon")
    {
        if(selector.Length!=7 || usage is not ("box_icon" or "portrait")) throw new ArgumentException("Expected native seven-field selector and valid usage.");
        return Resolve("HOME","HOME.PokemonSelector","pokemon",JsonSerializer.Serialize(selector),usage);
    }
}
