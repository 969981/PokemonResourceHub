# Switch EncounterDatabaseCore V3.1 — BDSP Underground typed objects

Independent real connector-side replay of pinned ugdata (Git blob d91480c8726525ed666d95cea2a079590f645c07). SerializedFile version 21, little endian, metadata 95702 bytes, data offset 95728, Unity 2019.4.27f1, platform 38, 44 types, 392 objects. AssetBundle PathID 1, name data/ugdata, 410 preload pointers, 28 container entries. 17 target paths resolved to unique local MonoBehaviour objects. All 17 target byte lengths fully consumed by independent JS typed parser based on actual TypeTree fields (not PKL).

| Object | Rows | Type index |
|---|---:|---:|
| UgEncount_02/03/04/05/06/07/08/09/10/11/12/20 | 68/81/46/30/19/39/45/33/27/79/22/2 | 9 |
| UgPokemonData | 493 | 39 |
| UgPokemonPos | 75 | 26 |
| UgRandMark | 20 | 34 |
| UgSpecialPokemon | 77 | 29 |
| UgEncountLevel | 9 | 40 |

Total 1165 top-level rows; 491 region rows, 205 distinct region species; raw version 1/2/3 and zukanflag 1..6. Pokemon species 1..493 exactly; flagrate length 6. Position vectors 1500. Special 19 distinct species. RandMark FileName references all 12 region tables. Levels by array order 16–20,25–29,29–33,33–37,36–40,39–43,42–46,50–55,58–63. Runtime progression mapping not yet proven.

Fields: region monsno/version/zukanflag (int32); special id/monsno/version/Dspecialrate/Pspecialrate (int32); position ZoneID and Locator vector of float32 xyz; randmark id/FileName/size/min/max/smax/mmax/lmax/llmax/watermax/typerate; pokemon monsno/type1ID/type2ID/size/movetype/reactioncode/move_rate/submove_rate/reaction/flagrate/rateup. Arrays retained, no probability interpretation. Raw PathIDs represented as strings.

New Python implementation uses V3.0 UnityFS decoder, restricted v21 object table reader, local AssetBundle pointers and typed object reader. Validates field names and exact object consumption. Synthetic tests included; independent JS actual source replay is distinct from Python real-input replay (still pending). No generated game payloads committed. Run locally:
```sh
python encounters/bdsp_underground_native.py --source /local/BDSP_Resources --output /local/bdsp-underground.json
```
Next: Python real input replay, source layer database adapter, ordinary wild sources, version/progression enum consumers, level and move semantics, independent PKL generation. Not yet runtime or legality verified.
