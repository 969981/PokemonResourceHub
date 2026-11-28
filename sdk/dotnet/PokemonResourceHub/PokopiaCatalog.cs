using Microsoft.Data.Sqlite;
using System.Globalization;

namespace PokemonResourceHub;

public sealed record PokopiaEntity(string Kind,int NativeId,int? NameIndex,string EvidenceGrade,string RecordJson,string? Name);
public sealed record PokopiaTextForm(int Entry,int TextId,int FormIndex,string Text,string Locale,string LocaleStatus,long? ByteOffset);
public sealed record PokopiaReference(string Kind,string ReferenceId,string EvidenceGrade,string SourcePath);
public sealed class PokopiaCatalog
{
    private readonly string _connectionString;
    private readonly ResourceCatalog _images;
    public PokopiaCatalog(string database,string assetRoot)
    {
        _images=new ResourceCatalog(database,assetRoot);
        _connectionString=new SqliteConnectionStringBuilder { DataSource=Path.GetFullPath(database),Mode=SqliteOpenMode.ReadOnly }.ToString();
        using var db=Open(); using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT count(*) FROM catalog_meta WHERE key='nine_source_base_release'";
        if(Convert.ToInt64(cmd.ExecuteScalar(),CultureInfo.InvariantCulture)!=1)
            throw new InvalidDataException("Nine-source catalog required.");
    }
    private SqliteConnection Open() { var db=new SqliteConnection(_connectionString);db.Open();return db; }
    public PokopiaEntity? GetEntity(string kind,int id,string locale="zhs")
    {
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="""
            SELECT e.kind,e.native_id,e.name_index,e.evidence_grade,e.record_json,n.text
            FROM pokopia_entity e LEFT JOIN pokopia_name n ON n.kind=e.kind AND n.native_id=e.native_id AND n.locale=$locale
            WHERE e.kind=$kind AND e.native_id=$id
            """;
        cmd.Parameters.AddWithValue("$kind",kind);cmd.Parameters.AddWithValue("$id",id);cmd.Parameters.AddWithValue("$locale",locale);
        using var q=cmd.ExecuteReader();
        return q.Read()?new(q.GetString(0),q.GetInt32(1),q.IsDBNull(2)?null:q.GetInt32(2),q.GetString(3),q.GetString(4),q.IsDBNull(5)?null:q.GetString(5)):null;
    }
    public PokopiaEntity? GetItem(int id,string locale="zhs")=>GetEntity("item",id,locale);
    public PokopiaEntity? GetSkill(int id,string locale="zhs")=>GetEntity("skill",id,locale);
    public PokopiaEntity? GetReaction(int id,string locale="zhs")=>GetEntity("reaction",id,locale);
    public ResourceMatch? GetItemImage(int id,string variant="primary",bool allowCandidate=false)=>
        _images.Resolve("POKOPIA","POKOPIA.ItemID","item",id.ToString(CultureInfo.InvariantCulture),variant,allowCandidate:allowCandidate);
    public ResourceMatch? GetNativeImage(string kind,string sourcePath,bool allowCandidate=false)=>
        _images.Resolve("POKOPIA","POKOPIA.NativePath",kind,sourcePath,allowCandidate:allowCandidate);
    public IReadOnlyList<PokopiaReference> GetReferenceCandidates(string kind,string referenceId)
    {
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT r.kind,r.reference_id,r.evidence_grade,f.source_path FROM pokopia_reference r JOIN asset_file f ON f.id=r.file_id WHERE r.kind=$k AND r.reference_id=$i ORDER BY f.source_path";
        cmd.Parameters.AddWithValue("$k",kind);cmd.Parameters.AddWithValue("$i",referenceId);
        using var q=cmd.ExecuteReader();var result=new List<PokopiaReference>();
        while(q.Read())result.Add(new(q.GetString(0),q.GetString(1),q.GetString(2),q.GetString(3)));
        return result;
    }
    public IReadOnlyList<PokopiaReference> GetVillagerPortraitCandidates(string referenceSpriteId)=>GetReferenceCandidates("villager",referenceSpriteId);
    public IReadOnlyList<PokopiaTextForm> GetTextForms(int entry,int textId)
    {
        using var db=Open();using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT t.entry,t.text_id,t.form_index,t.text,s.locale,s.locale_status,t.byte_offset FROM pokopia_text t JOIN pokopia_text_table s ON s.entry=t.entry WHERE t.entry=$e AND t.text_id=$i ORDER BY t.form_index";
        cmd.Parameters.AddWithValue("$e",entry);cmd.Parameters.AddWithValue("$i",textId);
        using var q=cmd.ExecuteReader();var result=new List<PokopiaTextForm>();
        while(q.Read())result.Add(new(q.GetInt32(0),q.GetInt32(1),q.GetInt32(2),q.GetString(3),q.GetString(4),q.GetString(5),q.IsDBNull(6)?null:q.GetInt64(6)));
        return result;
    }
}
