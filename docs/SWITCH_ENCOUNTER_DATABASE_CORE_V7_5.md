# Switch EncounterDatabaseCore V7.5 — native PersonalData source discovery

## Accepted V7.4
Run 46793670019, job 143162251362 succeeded: continuous nature/fixed friendship/height/weight tail 324/324, no failures. Prefix remained 216/216. Actual species/form lookup is still not verified.

## Native source inventory
The Hub default-branch code search did not surface a native BDSP PersonalData decoder. Do not treat this as proof that the upstream asset is missing; code search does not index all binary files or this feature branch.
New `bdsp_personal_native_inventory.py` enumerates the exact pinned upstream BDSP_Resources tree (revision 9f4f1fffc210919fd1ee0fa1362476ca52293e30), under the existing 1.3.0 AssetAssistant/Pml directory. Records path, Git blob SHA, size; fetches only candidate personal files with a bounded file count and byte size, rechecks Git blob identity, and uses the existing UnityFS, serialized-file and TypeTree decoders. Reports object path ID, schema, object hash, array counts, and explicit species-key evidence. Mesprit 481 and Cresselia 488 are selected only via an explicit ID field, never via ordinal assumption. No raw binary content is committed or exported.
Tests cover pinned path traversal, missing directory rejection, explicit species key identification and rejection of ordinal inference. CI requires at least one candidate and fully consumed object. The actual native files and schema are not yet known; this is an initial discovery gate, not full species/form or parameter lookup acceptance.
Next: validate real row identification, map GetParam IDs 20/22/26–28/30 to exact serialized fields, recover GetDataID and form index, compare pinned PKHeX PersonalInfo8BDSP, then compose prefix and tail on real rows. No merge.
