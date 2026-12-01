# EncounterDatabaseCore V2.3 — SV and PLA generated PKL bridge

Schema user_version 4 adds pkl_record (source FK, kind, original area/slot index, sequential record index, national species, raw form, level range, complete decoded properties) and generation_evidence (source FK, receipt scope and JSON). source.layer native_generated is separate from reference/native/derived_catalog. PKL species are national IDs from the codec, not native development IDs.

Actual independent pinned public reference inspection: SV (PKHeX 0660d1e1f4924b8478daec73281bb8071a82ad19) wild 400 areas/26861 slots, fixed 977, raids Paldea 454, Kitakami 133, Blueberry 113; 28538 rows. PLA (PKHeX a5311f9f55a84376fd2e2499b25d9fb9640d9f2d) 1738 areas/7132 slots; area types 519/213/169/227/610. All PLA slots fit current codec bounds and areas have expected alignment. Extended reference total 35670 new rows, stored separately from previous 59298 slots. CI now downloads six extra public pinned files, verifies Git blobs and counts, PLA byte replay, SQLite integrity and JSON/CSV parity. SV codec decoding is not byte reconstruction.

Local generated SV import uses archived upstream attest() to verify 61 M2 and 223 TRCOL evidence entries, consumed-file evidence and five generated output hashes. This checks prior manifest consistency, not independent rehash of original 284 inputs or current pkNX generation. PLA import verifies eight receipt-listed source files against pinned manifest Git blobs and receipt SHA256, plus generated PKL SHA, record/type counts and byte roundtrip; it does not rerun GFPak extraction or prove all unlisted source inputs. No reference is promoted to native merely because bytes match.

```sh
python encounters/encounter_database.py --public-reference --extended-reference --output /local/db-v23
python encounters/encounter_database.py --public-reference --extended-reference --sv-native-output /local/sv-native --sv-source-manifest /local/m2.json --sv-collision-manifest /local/trcol.json --pla-native-output /local/pla-native --pla-source /local/PLA_Resources --output /local/db-native-v23
```

Native generated paths optional, require complete flag groups. Public reference mode does not run original exporters. For local PKHeX checkouts references must match both pinned revisions; use public mode if different. No game payloads committed. Native generated import of actual outputs and full original source replay still pending; four new synthetic tests and expanded reference CI. Next: real source replay, SWSH wild/raid, BDSP Unity, older generations.
