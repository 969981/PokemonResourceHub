# BDSP V14.5 — codec fragment composition
2026-12-05. V14.4 CI 47454102092 passed all eight workflows and
30 boundary cases (10 forward, 5 reverse, 10 wrapper, 5 encoder).
The original encoding argument excludes header bytes 0..7 and
passes the leading UInt32 as seed. Core first copy at 38422372.

Add ten synthetic Core/Full export cases, with original core-copy
arguments and the FullData 16-byte calc-copy approach at 38422304.
Use a host reference copy only at verified external call boundaries;
do not claim actual native MemCpy execution. Reverse core copy is
tested independently after poisoning destination. Full reverse calc
copy remains pending.

Resolve Encoder.CalcChecksum, Encode and Decode signatures and
bounded windows. Try 45 primitive differential executions (5 seeds,
3 sizes, 3 methods) against the little-endian word sum and LCG XOR
reference; unsupported signatures, external calls and mismatches
remain explicit diagnostics, not acceptance. Reference PokeCrypto.cs
at PKHeX a5311f9f55a84376fd2e2499b25d9fb9640d9f2d,
blob 8e2fe105247d1b0319920280c4fbc2b2341eeca3.
Three unit tests included. No genuine saves or complete codec execution
claimed. CI pending.
