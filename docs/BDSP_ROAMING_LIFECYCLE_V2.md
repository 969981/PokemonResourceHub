# BDSP RoamingLifecycleCore V2 (V13.7)
2026-12-04. CI 47333415495 passed 68 vectors, 204 original fragment
executions and both parent base identities. V2 integrates read-only v52
snapshots, status predicates, explicit-roll movement, conditional
distribution, caller-supplied independent UInt32 seed reconstruction and
battle guard observations. It audits the four existing evidence artifacts.
No actual save, complete runtime lifecycle, seed-to-EC relation or battle
state-write proof is claimed. Five new unit tests and integration CI pending.

    python encounters/bdsp_roaming_lifecycle_v2.py inspect SaveData.bin --graph-db bdsp-roaming-zone-graph.sqlite --edition bd

Use the pinned generated graph database; the CLI checks shape and adjacency,
not authenticity of arbitrary user-supplied SQLite. No save writing.
