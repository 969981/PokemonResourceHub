# SV native runtime item selector research V2

Independent research after Native Item Catalog V1 / Pokopia V5 release. No changes to published mappings, images, database, SDK or release. 307 zero-pad and 14 equivalent placeholder candidates stay opt-in.

## SVR-001 — Original hash constant search

Pin SV 4.0.0 source revision 071b960b93558e4207271a645f619da98e0b5953, existing dual ELF hashes, original icon namespace tree 33405d3964d39f49cf919f631073473451e82598 and ItemData blob c5029fbeebad8c06d4034d07fb0a52df09cdaf65.

Reopened Scarlet decompiled 00cee868, 00fb50b4 and 018dc090. The String getter 00cee868 validates BFBS String type 13, looks up field by descriptor+8, resolves record vtable offset and relative string pointer, computes hash over the **returned string**, and returns hash/pointer/length/aux. Its initial value 0xcbf29ce484222645 differs from standard FNV-1a 0xcbf29ce484222325; multiplier 0x100000001b3. Positive controls: values -> fbec41851566601b (018dc090); Tag -> 27366b26c0d28d33 (previous attributed String descriptor calls). 00fb50b4 dynamically constructs Path%d field names and stores returned hash/StringView in a map. It is not yet an ItemData consumer. No proof the icon resource loader uses this same hash, nor that IconName is accessed by hash rather than string.

Computed examples:

| token | original-seed hash |
|---|---|
| IconName | 0f118c60df121c53 |
| item_dummy | bb599c8f62d39d3d |
| item_%04d | d9d56d05e8ede66e |
| item_%03d | d9df5f05e8f62329 |
| icon_item | 1df0dcf835bc31be |
| appli/tex/icon_item | 5c830ae72f94c8ab |
| item_332 | fb8b5ceb95f1c4b9 |
| item_0332 | 035ae767883da6c7 |
| item_0000 | fa48346782fc5feb |

SVR-001 scans native ItemData strings, all 2558 original numeric resource tokens, native full paths and explicitly hypothetical extensionless paths. C 16-digit constants, aligned non-executable u64 values (all tokens), unaligned focus constants, contiguous MOVZ/MOVN + MOVK, adjacent ADRP+ADD/LDR and direct LDR literal are covered. Nearest C entry is not a certified function boundary; following branch is not argument dataflow. Interleaved constant synthesis, indirect loads, runtime computation, alternate hash algorithms and compressed data are not exhaustively searched. Zero results would not prove absence.

Artifacts: hash-dictionary.jsonl, decompiled-hash-candidates.jsonl, literal-hash-candidates.jsonl, mov-wide-hash-candidates.jsonl, literal-hash-xrefs.jsonl, summary.json. Both ELF variants must pass and positive controls must be present. No promotion on hash hit alone.

## Next phases

SVR-002: independently compare dual outputs, attribute actual hash candidates to functions, verify instruction semantics and descriptor consumers.
SVR-003: trace generic StringView constructor, resource path builders and resource registry key lookup, including dynamic Path fields and indirect calls; separate field-name hash from returned value hash.
SVR-004: recover exact ItemData IconName access and trace to original icon resource request, including numeric formatting.
SVR-005: verify item_332/item_0332 alias (Item IDs 1230 and 328), other normalized candidates and the item_dummy fallback without relying on PNG equivalence.
SVR-006: read-only actual runtime observation with user-provided SV 4.0.0 environment; both variants, ordinary items, candidate families, dummy IDs, unknown IDs. Do not claim real-device verification until observed.
SVR-007: generate independently reviewed selector proof and only then propose a separate mapping release.

CI pending. Published V1 remains unchanged.
