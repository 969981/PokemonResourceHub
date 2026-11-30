using Microsoft.Data.Sqlite;
using System.Globalization;

namespace PokemonResourceHub;

public sealed record NativeItemRecord(string Source,int ItemId,string IconName,string InternalName,
    string MappingGrade,bool Placeholder,bool RuntimeVerified,string TableSha256,long RecordOffset,string MetadataJson);
public sealed record NativeItemName(string Source,int ItemId,string Language,string DisplayName);
public sealed record NativeItemMapping(string Grade,string OriginalResourcePath,string? RelativePath,string? Sha256,string EvidenceJson);

public sealed partial class ResourceCatalog
{
    private static string NativeSource(string source) =>
        source is "ZA" or "SV" or "SWSH" ? source : throw new ArgumentException("Expected ZA, SV or SWSH.",nameof(source));
    public NativeItemRecord? GetNativeItem(string source,int itemId)
    {
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT source_id,item_id,icon_name,internal_name,mapping_grade,placeholder,runtime_verified,table_sha256,record_offset,metadata_json FROM native_item WHERE source_id=$s AND item_id=$i";
        cmd.Parameters.AddWithValue("$s",NativeSource(source));cmd.Parameters.AddWithValue("$i",itemId);
        using var r=cmd.ExecuteReader();
        return r.Read()?new NativeItemRecord(r.GetString(0),r.GetInt32(1),r.GetString(2),r.GetString(3),r.GetString(4),r.GetBoolean(5),r.GetBoolean(6),r.GetString(7),r.GetInt64(8),r.GetString(9)):null;
    }
    public ResourceMatch? GetNativeItemImage(string source,int itemId,bool allowZeroPad=false,bool allowPlaceholder=false) =>
        Resolve(NativeSource(source),source+".NativeItemID","item",itemId.ToString(CultureInfo.InvariantCulture),
            allowCandidate:allowZeroPad,allowPlaceholder:allowPlaceholder);
    public string? GetNativeItemName(string source,int itemId,string language="zh-Hans")
    {
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT display_name FROM native_item_name WHERE source_id=$s AND item_id=$i AND language=$l";
        cmd.Parameters.AddWithValue("$s",NativeSource(source));cmd.Parameters.AddWithValue("$i",itemId);
        cmd.Parameters.AddWithValue("$l",language);
        return cmd.ExecuteScalar() as string;
    }
    public IReadOnlyList<NativeItemName> SearchNativeItems(string source,string query,string language="zh-Hans",int limit=100)
    {
        if(string.IsNullOrWhiteSpace(query)||limit<1||limit>1000)throw new ArgumentException("Nonempty query and limit 1–1000 required.");
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT source_id,item_id,language,display_name FROM native_item_name WHERE source_id=$s AND language=$l AND instr(display_name,$q)>0 ORDER BY item_id LIMIT $n";
        cmd.Parameters.AddWithValue("$s",NativeSource(source));cmd.Parameters.AddWithValue("$l",language);
        cmd.Parameters.AddWithValue("$q",query);cmd.Parameters.AddWithValue("$n",limit);
        using var r=cmd.ExecuteReader();var result=new List<NativeItemName>();
        while(r.Read())result.Add(new(r.GetString(0),r.GetInt32(1),r.GetString(2),r.GetString(3)));
        return result;
    }
    public IReadOnlyList<NativeItemMapping> GetNativeItemMappings(string source,int itemId)
    {
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT e.grade,e.original_resource_path,f.relative_path,f.sha256,e.evidence_json FROM native_item_image_evidence e LEFT JOIN asset_file f ON f.id=e.file_id AND f.source_id=e.source_id WHERE e.source_id=$s AND e.item_id=$i ORDER BY e.grade";
        cmd.Parameters.AddWithValue("$s",NativeSource(source));cmd.Parameters.AddWithValue("$i",itemId);
        using var r=cmd.ExecuteReader();var result=new List<NativeItemMapping>();
        while(r.Read())result.Add(new(r.GetString(0),r.GetString(1),r.IsDBNull(2)?null:r.GetString(2),r.IsDBNull(3)?null:r.GetString(3),r.GetString(4)));
        return result;
    }
}
