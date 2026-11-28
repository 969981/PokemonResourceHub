# V0.3 scope

V0.2 merged: 2b04f24. V0.3 preserves the validated SpriteName implementation and adds explicit special key facts. Gigantamax is a separate visual state, not a canonical game Form number. Numeric base form is a candidate. Egg, Manaphy egg, empty, unknown and Shadow Lugia are independent categories.

Windows probe runs actual upstream Drawing.PokeSprite private GetBaseImage via reflection. Exact/direct and normal fallback compare returned bitmap to expected resource; species-only unknown overlay checks selection structure but not exact composition. Totem cases are counted as skipped, not passed. No claim of full SpriteBuilder parity. Public GetSprite, version normalization, item, shiny, egg, glow and overlay pixel parity remain open.

HOME source: [research snapshot](https://github.com/969981/PokeHome_Resources/tree/624659f07ac7b9bd0c35e1bfb99badb2a07ff7b7/HomeImageResources). Default 4.1.0 branch does not contain this package. core/resource_core.json has 3506 selector rows; actual folders contain 3538 portraits and 3506 icons. key order follows upstream Rust: species, form, color, view, gender_code, variant, decoration. Retain all seven raw values; do not equate HOME gender or form with PKHeX. Unpaired portraits remain in inventory. Static upstream selector is not GPU parity. Separate SQLite for now; integrate common identity layer later. No original images copied or publicly uploaded.

Local commands: python -m resourcehub import-home --source upstream/HOME --out build/home (clean pinned checkout); Windows drawing workflow compiles actual upstream code. Only aggregate reports uploaded.

## Auxiliary resources
HOME native type, ball display/item, language, version, origin and candidate supplementary assets are imported into home_auxiliary. Native IDs stay in explicit namespaces. Mismatched Pokemon dimensions are quarantined in home_dimension_issue; original selector remains for traceability, not as a high-res match. See GAME_IMPORT_PLAN.md. No general HOME held-item/ribbon ID mapping inferred. Actual CI pending.
