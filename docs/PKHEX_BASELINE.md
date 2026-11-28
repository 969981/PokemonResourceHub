# PKHeX baseline V0.2

Pinned upstream: [a5311f9f55a84376fd2e2499b25d9fb9640d9f2d](https://github.com/kwsch/PKHeX/commit/a5311f9f55a84376fd2e2499b25d9fb9640d9f2d).

Run locally on a clean checkout:
```sh
git clone https://github.com/kwsch/PKHeX.git upstream/PKHeX
git -C upstream/PKHeX checkout --detach a5311f9f55a84376fd2e2499b25d9fb9640d9f2d
python -m resourcehub import-pkhex --source upstream/PKHeX --out build/pkhex --strict
```

Outputs: CSV, JSON, SQLite Hub tables and pkhex_* import facts, manifest counts, duplicate SHA256, orphan/special keys. ResX aliases verified against paths; inverse sprite parameters inferred, not canonical forms; legacy game item indices distinct. No assets copied. Public CI publishes only aggregate counts, not image files or raw text. Local exports retain upstream text metadata.

Current limits: SpriteName key rules ported; runtime Totem/overlay behavior not reproduced, no compiled C# parity test yet. PKHeX form candidates are not canonical cross-game form IDs. Older ribbons and count variants, types, wallpapers and special sprite keys need semantic verification. No image pixels decoded; PNG dimensions/header only. Personal per-game forms and native ID crosswalk still pending. CI must run before claiming a validated baseline.
