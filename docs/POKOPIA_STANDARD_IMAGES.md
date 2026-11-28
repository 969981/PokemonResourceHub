# Pokopia Standard Images V1

Builds on accepted Native Identity V1, CI 46111183591. M33 research CI 46113606169 also passed; the shared class-registration target has 3946 incoming direct branches, but no gameplay species/villager selector has been observed.

All 6545 published native PNGs receive deterministic category/native-label/source-path-hash aliases. Raw originals stay under image-assets/POKOPIA/2.0.1/png; no duplicated PNG committed to main. A separate CI artifact contains a canonical PNG tree and CSV indexes (images, aliases, item-coverage, portrait-alternatives). Export locally via tools/export_pokopia_standard.py; use --materialize to copy PNGs, omit for index-only. Original paths and SHA256 retained.

Business alias namespaces item_id, item_raw_group, portrait_reference, skill_reference, reaction_reference, skill_id, reaction_id, pokemon_label_number require explicit allowCandidate in SDK. Filename numeric tokens are not National Dex IDs. 1619 item-image variants across 1615 IDs; all 4600 item records remain queryable including missing images. M25.9 54 alternatives across nine ambiguous portraits are imported after exact OID/slot/wrapper/hash checks. No visual winner selected. Actual official category names and stack limits remain unverified; raw group numbers only. Native label, canonical path and source OID namespaces are resource identity queries, not gameplay identity.

Existing eight-source release and already published native PNGs remain untouched. New build and artifact must pass CI. Do not publish third-party or original game assets beyond established permission.
