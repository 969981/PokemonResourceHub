import unittest
import sqlite3
from resourcehub.mapping.image_business import classify,records,tokens

def row(**kw):
    r=dict(source_id="ZA",category="items",usage="native_texture",file_status="indexed",
           source_path="core/png/items/"+"a"*64+".png",namespace="ZA.NativeTexture",
           kind="resource_key",business_key="[]",variant="",mapping_status="verified",metadata="{}")
    r.update(kw)
    return r

class ImageBusinessTests(unittest.TestCase):
    def test_hash_not_id(self):
        self.assertEqual(classify(row())[5],"unresolved")
    def test_native_name_candidate(self):
        self.assertEqual(classify(row(metadata='{"texture_name":"item_0085"}'))[2:6],
                         ("ZA.NativeNameToken","item_0085","","candidate"))
    def test_home_selector(self):
        for usage in ("portrait","box_icon"):
            r=classify(row(source_id="HOME",category=usage,usage=usage,kind="pokemon",
                           namespace="HOME.PokemonSelector",variant=usage,business_key="[25,0,0,0,0,0,0]",
                           mapping_status="upstream_static_selector"))
            self.assertEqual(r[:6],("pokemon",usage,"HOME.PokemonSelector","[25,0,0,0,0,0,0]",usage,"verified_native_selector"))
    def test_quarantine(self):
        r=classify(row(source_id="HOME",category="portrait",usage="portrait",kind="pokemon",
                       namespace="HOME.PokemonSelector",variant="portrait",file_status="quarantined_dimension"))
        self.assertEqual(r[5],"quarantined")
    def test_items(self):
        self.assertEqual(classify(row(source_id="PKHEX",kind="item",namespace="PKHeX.ModernItemIndex",business_key="85",variant="a"))[5:],
                         ("verified_business_id","item_0085"))
        self.assertEqual(classify(row(source_id="SWSH",kind="item",namespace="SWSH.NativeItemID",business_key="85"))[5],"candidate")
    def test_la_large_not_portrait(self):
        r=classify(row(source_id="LA",category="pokemon",source_path="res_pokemon/icon_pokemon_l/pokeicon_l_0025_000_000_n_00000000_fn_r.bntx"))
        self.assertEqual(r[1],"large_icon_candidate")
        self.assertTrue(r[3].endswith("_fn_r"))
    def test_artwork_not_box_icon(self):
        self.assertEqual(classify(row(source_id="PKHEX",category="pokemon",namespace="ResX:PKHeX.Drawing.PokeSprite",business_key="a_25"))[1],"artwork")
    def test_distinct_aliases(self):
        db=sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        from resourcehub.database.unified import create_schema
        create_schema(db)
        db.execute("INSERT INTO catalog_source VALUES ('PKHEX','rev','commit','PKHEX/rev')")
        db.execute("INSERT INTO content_asset VALUES (?,1,32,32)",("a"*64,))
        db.execute("INSERT INTO asset_file VALUES (1,'PKHEX','PKHEX/rev/x.png','x.png',?,'item','icon','indexed')",("a"*64,))
        for key in ("1","2"):
            db.execute("INSERT INTO resource_lookup VALUES (NULL,'PKHEX','PKHeX.ModernItemIndex','item',?,'a',1,'verified','test','{}')",(key,))
        rs=records(db,{"en":["","Master Ball","Ultra Ball"]})
        self.assertEqual(len(rs),2)
        self.assertEqual({r["business_key"] for r in rs},{"1","2"})
        self.assertTrue(any("master_ball" in r["named_path"] for r in rs))

    def test_searchable_tokens_not_crosswalk(self):
        r=tokens("pokemon","HOME.PokemonSelector","[25,0,0,0,0,0,0]",
                 "poke_icon_0025_000_mf_n_00000000_f_r")
        self.assertEqual((r["species_token"],r["form_token"],r["gender_token"],r["shiny_token"]),(25,0,"mf","r"))
        item=tokens("item","SWSH.NativeItemID","85","item_0085")
        self.assertEqual(item["native_item_token"],85)
        self.assertIsNone(item["verified_item_id"])
        self.assertEqual(tokens("item","PKHeX.ModernItemIndex","85","item_0085")["verified_item_id"],85)
