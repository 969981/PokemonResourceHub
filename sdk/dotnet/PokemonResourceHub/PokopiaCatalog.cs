using Microsoft.Data.Sqlite;
using System.Globalization;

namespace PokemonResourceHub;

public sealed record PokopiaEntity(string Kind,int NativeId,int? NameIndex,string EvidenceGrade,string RecordJson,string? Name);
public sealed record PokopiaTextForm(int Entry,int TextId,int FormIndex,string Text,string Locale,string LocaleStatus,long? ByteOffset);
public sealed record PokopiaReference(string Kind,string ReferenceId,string EvidenceGrade,string SourcePath);
public sealed record PokopiaIconSource(string SourceOid,string WrapperOid,string OwnerOid,int ArraySlot,string G1tHash,string TexinfoHash,string ProvenanceGrade);
public sealed record PokopiaIconPath(string SourcePath,bool Published);
public sealed record PokopiaPortraitStatus(int PortraitId,string Status,string? SourceOid,string? SourcePath,bool Published);
public sealed record PokopiaRawItemGroup(int ItemId,int Raw0x26,int Raw0x39,int Raw0x3A,bool SecondaryMaterialReference,string EvidenceGrade);
public sealed record PokopiaImageAlias(string Namespace,string Key,string Variant,string CanonicalPath,string RelativePath,string EvidenceGrade,bool Candidate);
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

    // These are static asset identities, not National Dex species or game villager IDs.
    public PokopiaIconSource? GetIconSource(string sourceOid)
    {
        using var db=Open(); using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT source_oid,wrapper_oid,owner_oid,array_slot,g1t_hash,texinfo_hash,provenance_grade FROM pokopia_icon_source WHERE source_oid=$oid";
        cmd.Parameters.AddWithValue("$oid",sourceOid.ToLowerInvariant());
        using var q=cmd.ExecuteReader();
        return q.Read()?new(q.GetString(0),q.GetString(1),q.GetString(2),q.GetInt32(3),q.GetString(4),q.GetString(5),q.GetString(6)):null;
    }
    public IReadOnlyList<PokopiaIconPath> GetIconSourcePaths(string sourceOid)
    {
        using var db=Open(); using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT source_path,file_id IS NOT NULL FROM pokopia_icon_source_file WHERE source_oid=$oid ORDER BY source_path";
        cmd.Parameters.AddWithValue("$oid",sourceOid.ToLowerInvariant());
        using var q=cmd.ExecuteReader(); var result=new List<PokopiaIconPath>();
        while(q.Read())result.Add(new(q.GetString(0),q.GetBoolean(1)));
        return result;
    }
    public PokopiaPortraitStatus? GetPortraitStatus(int referencePortraitId)
    {
        using var db=Open(); using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT portrait_id,candidate_status,source_oid,source_path,file_id IS NOT NULL FROM pokopia_portrait_reference WHERE portrait_id=$id";
        cmd.Parameters.AddWithValue("$id",referencePortraitId);
        using var q=cmd.ExecuteReader();
        return q.Read()?new(q.GetInt32(0),q.GetString(1),q.IsDBNull(2)?null:q.GetString(2),q.IsDBNull(3)?null:q.GetString(3),q.GetBoolean(4)):null;
    }
    public IReadOnlyList<PokopiaRawItemGroup> GetItemsByRawGroup(int raw0x26)
    {
        if(raw0x26 is <0 or >255) throw new ArgumentOutOfRangeException(nameof(raw0x26));
        using var db=Open(); using var cmd=db.CreateCommand();
        cmd.CommandText="SELECT item_id,raw_0x26,raw_0x39,raw_0x3a,material_reference,evidence_grade FROM pokopia_item_raw_group WHERE raw_0x26=$g ORDER BY item_id";
        cmd.Parameters.AddWithValue("$g",raw0x26);
        using var q=cmd.ExecuteReader();var result=new List<PokopiaRawItemGroup>();
        while(q.Read())result.Add(new(q.GetInt32(0),q.GetInt32(1),q.GetInt32(2),q.GetInt32(3),q.GetBoolean(4),q.GetString(5)));
        return result;
    }

    // Content locale evidence only; return all matches, never guess a fallback or runtime enum.
    public IReadOnlyList<PokopiaImageAlias> FindLocalizedImage(string textureName,string locale)
        =>FindImageAliases("localized_image",locale+"/"+textureName);
    public IReadOnlyList<PokopiaImageAlias> FindLocalizedVariant(string texinfoHash,int recordIndex,string locale)
        =>FindImageAliases("native_variant_locale",locale+"/"+texinfoHash.ToLowerInvariant()+"/"+recordIndex.ToString(CultureInfo.InvariantCulture));

    // Native label and OID queries are resource identities, not game IDs.
    public IReadOnlyList<PokopiaImageAlias> FindImageAliases(string ns,string key,bool allowCandidate=false)
    {
        using var db=Open(); using var cmd=db.CreateCommand();
        cmd.CommandText="""
            SELECT a.namespace,a.business_key,a.variant,s.canonical_path,f.relative_path,a.evidence_grade,a.candidate
            FROM pokopia_image_alias a JOIN pokopia_standard_image s USING(file_id) JOIN asset_file f ON f.id=a.file_id
            WHERE a.namespace=$ns AND a.business_key=$key AND (a.candidate=0 OR $allow=1)
            ORDER BY a.variant,s.canonical_path
            """;
        cmd.Parameters.AddWithValue("$ns",ns);cmd.Parameters.AddWithValue("$key",key);cmd.Parameters.AddWithValue("$allow",allowCandidate?1:0);
        using var q=cmd.ExecuteReader();var result=new List<PokopiaImageAlias>();
        while(q.Read())result.Add(new(q.GetString(0),q.GetString(1),q.GetString(2),q.GetString(3),q.GetString(4),q.GetString(5),q.GetBoolean(6)));
        return result;
    }
}
