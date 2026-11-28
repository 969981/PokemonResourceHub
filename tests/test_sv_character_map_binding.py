import unittest
from resourcehub.importers.sv_character_map_binding import trainer_join

class MapBindingTests(unittest.TestCase):
    def test_duplicate_type_and_model_reference(self):
        tr=[dict(trid="x",trainerType="a",trNameLabel="N"),dict(trid="x",trainerType="",trNameLabel="")]
        ty=[dict(nameLabel="a",cameraObjectName="ee340_ee402_tr0240_00")]*2
        loc=[dict(namespace="trname",language="zh-Hans",label="N",text="奇树",text_status="DECODED")]
        sources=[dict(path="chara/sav_uq/tr0240_00/tr0240_00.ccdata")]
        rows,refs=trainer_join(tr,ty,loc,sources)
        self.assertEqual(rows[0]["type_status"],"ambiguous")
        self.assertEqual(rows[0]["type_ordinals"],[0,1])
        self.assertEqual(rows[1]["type_status"],"unmatched")
        self.assertTrue(rows[0]["duplicate_trid"])
        self.assertIsNone(rows[0]["character_id"])
        self.assertEqual(refs[0]["token"],"tr0240_00")
        self.assertEqual(refs[0]["paths"],[sources[0]["path"]])
