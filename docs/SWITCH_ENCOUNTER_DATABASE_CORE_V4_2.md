# Switch EncounterDatabaseCore V4.2 — BDSP four-file strict release gate

V4.1 real candidate generation passed both target hashes, run 46564983668 job 142361554036. BD 747 groups / 5200 slots / 26784 bytes / blob 25f2c8cf7bc3ab93bce8612bfa6176ff36cb76e9; SP 747 / 5199 / 26780 / blob 66cb1fc24f8eacc57e4937986e8e155a52085989. Both zero differences and duplicate zone conflicts. Underground 75 groups each, 23379/24144 slots, 94124/97184 bytes, same run also passed hashes. All four total 1644 areas/57922 slots. SHA256 pinned from actual CI receipt.

Real zui diagnostics: each edition 18 rows, all zoneID=0, each form vector 28 binary flags. In original row order masks exactly correspond to ascending reference Unown-only location order. New generator derives sorted native Unown-only locations from ground_mons and zips with original zui vector order. Removes per-location form constants from production generation path (retained legacy/test/diagnostic baseline). Association is reference-calibrated, not proven runtime consumer. CI must reverify after the change.

New bdsp_release_gate.py regenerates all four from hash-verified original gamesettings/masterdatas/ugdata, no reference PKL reads, fails on count/size/Git blob/SHA256 mismatch or duplicate conflicts; exports local four PKLs, receipt and standalone unified generated SQLite catalog only after gate. Catalog preserves file/area/slot ordinal, empty areas, repeated location/type, forms and reserved bits; strict exact DB-to-PKL roundtrip. Separate generated catalog, not yet integrated into existing Hub schema7; does not validate PKHeX runtime legality. Policy still calibrated (east forms, Feebas, honey level bounds, underground room/level maps). No raw/generated game payload uploaded or committed. New real CI pending.

```sh
python encounters/bdsp_release_gate.py --ug-source /local/BDSP_Resources --field-source /local/BDSP_Resources --output /local/BDSP-Generated
```

Next integrate generated catalog/native provenance into Hub schema, validate actual PKHeX consumers and recover original remaining runtime gates, then fixed/roaming/legendary data and next Switch series.
