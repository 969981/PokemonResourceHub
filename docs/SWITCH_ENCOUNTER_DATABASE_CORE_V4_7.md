# Switch EncounterDatabaseCore V4.7 — event objects and image ownership

Observed V4.6 run 46581597457 succeeded. Specialist SQLite replay 132 source rows, 58 roaming, 290 raw candidate slots, 74 legendary. Actual metadata layout 24.2+, 11812 types, 71155 methods, 69420 parameters, 1203 selected methods (78 categorized). Key method indices: EncountDataWork.MovePoke_NextZone 27181, FieldEncount.CheckMovePokeEnc 67899, EvDataManager.EvCmdAddMovePoke 69699, FieldManager.GetLegendPokeEncountInfo 23428. Metadata index is not an RVA.

New event object decoder groups all 1384 MonoBehaviours in the 1389-object pinned ev_script container by TypeTree and script index, attempts full-consumption generic decode per object, preserves errors rather than claiming complete decode. New image owner parser verifies all type owner ranges and maps selected methods to (image, token, RID); direct byval type-index matches are candidates, not full IL2CPP type resolution. This prepares CodeGenModule method-pointer mapping but does not recover addresses. New roaming graph audit tests the prefix interpretation of nextCount, reports invalid counts, padding, duplicates and symmetry without assuming runtime transition weights.

All outputs temporary, no payloads committed. CI pending; opcode registration, native code address, event operands and fixed encounter source data remain open.
