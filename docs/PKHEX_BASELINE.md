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

## V0.2 follow-up
Text tables decode strict UTF-8/UTF-16/UTF-32 BOM. The .NET 10 probe compiles the actual pinned Core and SpriteName source; scans all 23 Personal tables and their form availability, exports raw table indices (not native ROM IDs), and checks direct SpriteName across discovered forms, all contexts, genders, shiny/allow flags and special byte forms. SpriteBuilder's version normalization is tested separately in Python; bitmap composition and actual fallback parity remain pending. Run dotnet run --project tools/PKHeXProbe/PKHeXProbe.csproj --configuration Release -- build/probe followed by python -m resourcehub.validation.pkhex_parity --probe build/probe --output build/pkhex. No raw probe data uploaded by public CI.
