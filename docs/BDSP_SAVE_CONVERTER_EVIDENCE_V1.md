# BDSP V13.1 — registered native save converters

CI 47288164504 at 85bfb86 passed. Interop table candidate 78431456
has 597 rows and 597 distinct registered types. SaveData (4180) to/from/cleanup
1752896/1756048/1760416; ENC_SV_DATA (5231) 1982576/1983136/1983776.
Both rows independently match type relocations and four neighbor shapes.
MV_POKE_DATA has no independent matching row in this scan.
The previous preparation audit passed 18 argument-boundary replays and
four index initializers. The original ENC converter accesses the managed
array pointer at +0x40 relative to its value data and copies first array
element bytes from +0x20 to native output +0x13c, using two 16-byte LDP/STP
pairs (1982804–1982820). This is static instruction evidence independent
of PKHeX. New CI tests four synthetic isolated first-record copies, extracts
the second-record tail and bounded SaveData->ENC calls with block-local
argument expressions. Adjacent entry bounds are not exact function ends.
No absolute disk offset or real save verification is claimed.
