# V12.4 — Marshal wrapper and SaveSystem graph

Run 47247284746 at cc1026b: 4 Marshal entry points, 385 direct references,
two save-named caller windows, 14/14 disk-reference field crosswalk matches,
2/2 local reaching-definition witnesses. These are not complete runtime proof.
SaveSystem..cctor at 31326672 calls SizeOf at 31326820; PlayerWork.makeSaveDataHash
calls it at 47104196. The X20+0x48 metadata scan returned three int32 candidates,
including Dpr.Field.EncountResult.MP_SaveIndex (definition 11072).
Its object provenance remains open.

New graph audit inventories Dpr.NX.SaveSystem, expands Marshal wrapper
direct edges two hops (including unnamed targets), retains indirect edges,
and records cctor ADRP/LDR slot candidates. A slot candidate is not a resolved
runtime type. The raw windows are bounded and not proven function boundaries.
Disk offsets and actual-save validation remain open. New CI pending.
