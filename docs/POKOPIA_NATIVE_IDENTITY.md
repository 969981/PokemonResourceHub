# Pokopia native identity evidence V1

Accepted baseline: main 215228bf39a97ab64306c410d3d61e47c7c8b88f, Actions 46110799993, Artifact 15249707727. Nine sources, 80,648 image paths, 2,738 native text tables, 841,039 forms; 6,545 Pokopia PNGs (6,153 unique content hashes). The existing eight-source release remains untouched.

This additive extension imports the pinned M25 registry (629 source OIDs), M31.5 two-hop asset evidence (628), 378 reference portrait records including unresolved/ambiguous cases, and all 4,600 original item raw group records. 48 items have raw +0x26=16; a secondary guide contains 50 material IDs, including two outside that group. This is not proof of an official enum.

The four tables preserve source OID, wrapper OID, owner, slot, G1T/TEXINFO hashes, image paths including missing paths, portrait candidate status, raw group bytes and evidence grades. No National Dex species/form or game villager ID is inferred. SDK methods GetIconSource, GetIconSourcePaths, GetPortraitStatus, GetItemsByRawGroup are explicitly evidence-oriented. Full build and SDK probe must pass before this extension is accepted. Existing V2 APIs and eight-source baseline remain unchanged.

Next native work: follow the runtime game entity selection through the StaticScreenLayoutTextures wrapper consumer to establish actual species/form and villager selectors; establish the original 00983 loader to category consumer and enum before promoting raw groups. Do not use lexical or visual similarity as identity proof.
