# BDSP V14.6 — FullData inverse copy composition
2026-12-05. V14.5 CI 47460132060 was uploading artifacts; seven
other workflows passed. Its detailed log was not yet downloadable.
No primitive differential acceptance is asserted.

Pin original Accessor.Deserialize at 38422432 and MemCpy sites
38422528 and 38422600. Replay original core-copy approach, calc
assertion approach and calc-copy approach with captured preserved
registers. External assertion and MemCpy execution are excluded;
bounded host copies use original captured arguments. Independent
poisoned destination buffers are restored and full memory compared.
Five seeds, baseline plus independent mutations of eight header and
sixteen calc bytes: 125 vectors, 375 planned local fragment executions.
Two reference contract unit tests added. New CI pending. No genuine
save or full runtime codec execution claimed.
