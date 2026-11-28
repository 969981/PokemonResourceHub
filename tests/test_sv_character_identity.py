import unittest
from resourcehub.importers.sv_character_identity import link_table,image_key

class IdentityTests(unittest.TestCase):
    def test_exact_reference_not_id(self):
        images=[dict(resource_token="chara_d_aku_m_00",category="character_medium",
                     source_path="x.bntx",png_sha256="a")]
        doc={"Table":[{"Icon":"appli/tex/chara_d_aku_m_00.bntx","Name":"TR_001","Unknown":"chara_d_aku"}]}
        fields,hits,text=link_table("trdata",doc,images,{"TR_001":{"trname"}})
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]["field"],"/Table/0/Icon")
        self.assertEqual(hits[0]["status"],"exact_resource_token_candidate")
        self.assertEqual(len(text),1)
        self.assertNotIn("character_id",hits[0])
    def test_exact_only(self):
        self.assertEqual(image_key("a/b.bntx"),"b")
        self.assertEqual(image_key("chara_d_aku"),"chara_d_aku")
        self.assertIsNone(image_key(1))
