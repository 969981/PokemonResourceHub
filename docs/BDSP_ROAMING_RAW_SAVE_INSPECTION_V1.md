# BDSP V13.5 — read-only raw save inspection

2026-12-04. CI 47325845903 at ff906d0 passed dependency installation and
the full unittest stage; native integration was still running.
Do not infer new native replay results from this state.

A separate local inspection CLI now supports ONLY raw SaveData v52
(979108 bytes), using the pinned reference and native static converter
offsets 588472 and 588504. It rejects wrong versions, truncation,
trailing bytes, and mismatching reference MD5. It reports the seven
fields per record and preserves the six unknown bytes per record in the
report. It opens input read-only, prints JSON to stdout and never
repairs checksums or writes files. No real game save fixture is supplied;
synthetic checksum/field tests are distinct from real-save validation.

Run locally:
    python encounters/bdsp_roaming_raw_save_inspection.py /path/to/SaveData.bin

Other versions and file containers are not inferred from v52. Actual
game origin, full native conversion, and genuine save validation remain
unverified. New CI pending.
