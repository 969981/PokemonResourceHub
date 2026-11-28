import struct,unittest
from resourcehub.mapping.native_items import flat_items,swsh_items,join

class NativeItemsTests(unittest.TestCase):
    def test_swsh_indirection(self):
        b=bytearray(0x4a+2*0x30)
        struct.pack_into("<H",b,0,3);struct.pack_into("<H",b,4,2)
        struct.pack_into("<i",b,0x40,0x4a);struct.pack_into("<3H",b,0x44,0,1,1)
        struct.pack_into("<H",b,0x4a+0x30+0x1a,85)
        rows=swsh_items(b)
        self.assertEqual([r["item_sprite"] for r in rows],[0,85,85])
        self.assertTrue(rows[0]["placeholder"])
        with self.assertRaises(ValueError):swsh_items(b[:-1])
    def test_flat_schema_slots(self):
        for game in ("SV","ZA"):
            b=bytearray(160)
            struct.pack_into("<I",b,0,16);struct.pack_into("<3H",b,8,6,8,4)
            struct.pack_into("<iI",b,16,8,4);struct.pack_into("<II",b,24,1,36)
            struct.pack_into("<6H",b,48,12,20,4,0,8 if game=="ZA" else 12,12 if game=="ZA" else 0)
            struct.pack_into("<ii",b,64,16,123);struct.pack_into("<I",b,76,24)
            struct.pack_into("<I",b,100,9);b[104:113]=b"item_0085"
            if game=="ZA":
                struct.pack_into("<I",b,72,48);struct.pack_into("<I",b,120,4);b[124:128]=b"TEST"
            r=flat_items(b,game)[0]
            self.assertEqual((r["item_id"],r["icon_name"]),(123,"item_0085"))
            if game=="ZA":self.assertEqual(r["internal_name"],"TEST")
    def test_exact_and_zero_pad(self):
        p="appli/tex/icon_item/item_0085/item_0085.bntx";by={p:[dict(path="a.png")]}
        items=[dict(item_id=i,icon_name=n,placeholder=False) for i,n in [(5,"item_0085"),(6,"item_85"),(7,"item_0085")]]
        rows=join("SV",items,by)
        self.assertEqual([r["status"] for r in rows],["static_table_match","candidate_zero_pad","static_table_match"])
        self.assertEqual(rows[0]["path"],rows[2]["path"])
    def test_ambiguous(self):
        p="ui/tex/icon_item/item_0001/item_0001.bntx"
        r=join("ZA",[dict(item_id=5,icon_name="item_0001",placeholder=False)],{p:[dict(path="a"),dict(path="b")]})
        self.assertEqual({x["status"] for x in r},{"ambiguous"})
    def test_swsh_crosscheck(self):
        p="v1.3.2/1/bin/appli/icon_item/item_0085.bntx";by={p:[dict(path="a",texture={"asset_id":"x"})]}
        i=dict(item_id=5,icon_name="item_0085",placeholder=False)
        self.assertEqual(join("SWSH",[i],by,{5:{"x"}})[0]["status"],"static_table_match")
        self.assertEqual(join("SWSH",[i],by,{})[0]["status"],"candidate_missing_crosscheck")

class NativeItemNameTests(unittest.TestCase):
    def test_label_not_ordinal(self):
        from resourcehub.mapping.native_item_names import id_from_label
        self.assertEqual(id_from_label("ITEMNAME_00085"),85)
        self.assertIsNone(id_from_label("ITEMNAME_085_ACC"))
        self.assertIsNone(id_from_label("ITEMNAME_TEST"))
    def test_duplicate_message_index_rejected(self):
        from resourcehub.mapping.native_item_names import indexed
        with self.assertRaises(ValueError):
            indexed([{"index":1},{"index":1}])
    def test_nonsequential_indices(self):
        from resourcehub.mapping.native_item_names import indexed
        self.assertEqual(indexed([{"index":5,"text":"A"},{"index":2,"text":"B"}])[2]["text"],"B")
