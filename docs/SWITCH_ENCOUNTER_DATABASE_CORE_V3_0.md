# Switch EncounterDatabaseCore V3.0 — BDSP UnityFS source location (SW-001)

Independent connector-side read and LZ4 decompression of actual pinned BDSP_Resources 9f4f1fffc210919fd1ee0fa1362476ca52293e30 UnityFS v7, revision 2019.4.27f1:

| Bundle | Compressed bytes | Expanded bytes | Blocks | SerializedFile |
|---|---:|---:|---:|---|
| Dpr/masterdatas | 449274 | 3477244 | 27 | CAB-9dc85906fd5b2461ef3e4f7cfebad93c |
| UnderGround/masterdata | 12629 | 43164 | 1 | CAB-3193b181809ead2f69c73236cb803718 |
| UnderGround/data/ugdata | 503401 | 4652304 | 36 | CAB-fdb216dab9e6e274df044f9af7ebacc2 |
| Pokemon Database/Pokemon Database | 187418 | 382684 | 3 | CAB-ec0904d1e6a09198eca4c9d3d05035cf |

UnderGround/masterdata contains UnderGroundFossilPos and UnderGroundFossilNum; not proof of underground Pokémon encounter data. ugdata has a 517232-byte serialized file and 4135072-byte resS. Exact length-prefixed asset path evidence at serialized offsets 395508 through 396772 and 397096: 12 UgEncount files (02–12,20), UgPokemonData, UgPokemonPos, UgRandMark, UgSpecialPokemon, UgEncountLevel. 17 paths, not 17 independently decoded objects. Dpr/masterdatas has FieldEncount type/name token at offset 34914 but no verified ordinary encounter table asset path. Pokemon Database container has no matching literal path in this inspection. Do not infer absence of ordinary encounters from string scan.

Run on lawful local pinned checkout:
```sh
python encounters/bdsp_unity_locator.py --source /local/BDSP_Resources --output /local/bdsp-unity-locator.json
```

Pure Python restricted UnityFS v7/LZ4 block reader, source hash validation, bounds checks and exact length-prefixed ASCII path scanning. Synthetic unit tests included. Actual independent connector inspection used separate JS decoder; Python real input replay and object TypeTree extraction still pending. No game bytes or exported data committed. Keep old two-container inventory behavior unchanged; new manifest kind includes two additional candidates.

Next SW-001: resolve AssetBundle m_Container PPtr/PathID, extract selected MonoBehaviour TypeTrees, restore per-row schema/weights/progression, compare both versions and regenerate underground PKL independently; ordinary encounter data locate remains open. SW-002–010 remain open.
