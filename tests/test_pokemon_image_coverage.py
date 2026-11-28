import unittest
from resourcehub.validation.pokemon_image_coverage import la_diff,lgpe_records,swsh_records
from resourcehub.exporters.character_images import classify

class CoverageTests(unittest.TestCase):
    def test_la_diff_does_not_claim_missing(self):
        rows=[dict(source_path="res_pokemon/icon_pokemon_s/pokeicon_s_001.bntx"),
              dict(source_path="res_pokemon/icon_pokemon_l/pokeicon_l_001.bntx"),
              dict(source_path="res_pokemon/icon_pokemon_s/pokeicon_s_002.bntx")]
        result=la_diff(rows)
        self.assertEqual(result["only_small"],["002"])
        self.assertEqual(result["expected_large_for_small_only"],"unresolved")
    def test_candidates_not_verified(self):
        r=lgpe_records([dict(group="pokemon",key="a",source="a.arc",rgba_sha256="b",species_candidate=25)])
        self.assertEqual(r[0]["status"],"candidate")
        r=swsh_records([dict(kind="pokemon_resource_token",asset_id="x",status="CAPLIST_FILENAME_MATCH")])
        self.assertEqual(r[0]["status"],"candidate")
    def test_character_classification(self):
        self.assertEqual(classify(dict(path="png/characters/a.png")),"characters")
        self.assertEqual(classify(dict(path="png/abc.png",object_name="npc_01")),"unclassified_character_candidate")
        self.assertIsNone(classify(dict(path="png/pokemon/x.png")))
