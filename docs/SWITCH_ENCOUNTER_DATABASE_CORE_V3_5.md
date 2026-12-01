# Switch EncounterDatabaseCore V3.5 — Reference-calibrated BDSP reconstruction

V3.4 real source room audit passed (46553776021). Independent JS experiment on pinned original ugdata and pinned BD/SP PKL: 6735 location/species/form groups, 0 non-contiguous level suffixes, 0 duplicate slots; room minimum stage and species/form minimum stage factorization fits all groups. Room minimum stage histogram 0:38, 2:11, 3:3, 5:11, 7:12. Reference form1 species 422/423 at 591/595/604; exact form rule still reference-derived. Native ordinary row order, edition filter, positive-any-stage flagrate filter, then append matching special rows in native order, stable species dedup. For each species use reference-calibrated form and max(room minimum, species/form minimum), expand suffix of native level array. All 75 rooms per edition ordered slots match; BD 23379, SP 24144, total 47523. No new room-ID disambiguation from ordering. Header type 1, reserved bytes and bit10 zero.

New Python reconstruction builds fresh slots from native arrays and an explicitly reference-calibrated policy learned from reference rows. It refuses disagreeing tied candidates; encodes BinLinker bytes and checks pinned source Git blob, size and SHA256. The actual independent JS experiment compared ordered slots, not full encoded bytes; new Python byte check pending CI. No original or generated payload committed. This is not reference-independent extraction, nor runtime legality proof. Do not use the learned minima as verified native gameplay gates. Next recover native room map, room and species/form stage consumers, then use a policy with no reference input.

Run:
```sh
python encounters/bdsp_underground_reconstruction.py --db /local/db-v32/encounters.sqlite --output /local/bdsp-reconstruction.json
```
