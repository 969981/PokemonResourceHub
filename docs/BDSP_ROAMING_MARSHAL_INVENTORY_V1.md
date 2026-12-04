# BDSP-314L4 — original Marshal inventory (V12.3)

Evidence from successful encounter run 47241918689 at 33d7904:
PlayerWork.makeSaveDataHash (47103984) calls Type.GetTypeFromHandle at 47104148
and Marshal.SizeOf at 47104196 (target 36466256). The returned type is preserved in
X22 and forwarded to SizeOf; W0 is forwarded to W3 for the hash length.
Registered SaveData.enc_sv_data offset 600 is a managed object offset, not a disk address.
Registered ENC_SV_DATA size 392 and MV_POKE_DATA size 32 are not a proof of
the offset of either record in the serialized payload.

The new inventory scans named Marshal methods and direct B/BL references in the
pinned original text, preserves metadata aliases, and retains save-related caller
windows. Nearest metadata entry is only a candidate owner, not a proven boundary.
No actual save is accessed and no offset is derived from the PKHeX reference.
CI pending; native disk offset proof and real save validation remain open.
