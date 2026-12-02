# Switch EncounterDatabaseCore V8.5 — full SQLite value parity and generator bridge

## Independent static layout check
Read accepted artifacts 15563278559 (native PersonalTable TypeTree) and 15566293934 (GetParam operands) locally. Natural alignment of all 43 scalar fields from +0x10 yields a unique containing field for all 45 native scalar read instructions, covering 40 distinct fields; none unmatched or ambiguous. The three fields without a direct GetParam read are valid_flag (+0x10), id (+0x12), and monsno (+0x14). GetDataID separately reads valid_flag. The high-byte load at +0x27 is contained in the packed 16-bit exp_value at +0x26. This is static corroboration, not recovered jump-table parameter numbers or runtime layout proof.

## Implemented
- Compare every original decoded scalar after reopening the generated SQLite: 560*43=24080 PersonalTable values, 651*6=3906 additional values, total 27986, including ordinal order. Reject any difference; add single-field corruption test.
- Add optional read-only SQLite input to existing 32-vector native segmented roaming replay. Require exact original path/blob/size, object path ID and SHA256, ordinal and every field present in the independently decoded accepted inventory. Reconstruct traits from SQLite and require parity with the existing reference before native replay. No runtime lookup or actual roaming seed provenance claim.
- Place SQLite-backed segmented replay before exploratory accessor gate so its evidence is not blocked by a later GetDataID/GetParam failure.

V8.0 historical run 46801301168 failed at initial unit tests; V8.2–V8.4 remained queued at inspection. Latest SQLite-backed replay and full readback are not yet CI-accepted. No raw game bytes committed, no main merge.
