import sqlite3
import unittest
from bdsp_personal_database import FIELDS,ADD,SOURCE_BLOB,build,PersonalDataCore,layout_candidates,ev_yield,verify_roundtrip

def fixtures():
    rows=[dict.fromkeys((k for k,w in FIELDS),0) for _ in range(560)]
    for i,row in enumerate(rows):
        row.update(id=i,monsno=i,valid_flag=1,form_max=1)
    rows[25].update(form_index=500,form_max=2)
    rows[500]["monsno"]=25
    rows[481].update(sex=255,initial_friendship=140)
    add=[dict.fromkeys((k for k,w in ADD),0) for _ in range(651)]
    return rows,add

class PersonalDatabaseTests(unittest.TestCase):
    def test_layout_and_ev(self):
        offsets={r["field"]:r["offset_candidate"] for r in layout_candidates()}
        self.assertEqual(len(offsets),43)
        self.assertEqual((offsets["valid_flag"],offsets["exp_value"],offsets["sex"],offsets["give_exp"],offsets["hiden_machine"]),(16,38,46,58,84))
        self.assertEqual(ev_yield(0b110010010011),{"hp":3,"atk":0,"def":1,"spe":2,"spa":0,"spd":3})
    def test_query_and_form(self):
        rows,add=fixtures()
        with sqlite3.connect(":memory:") as db:
            db.execute("PRAGMA foreign_keys=ON")
            result=build(db,rows,add,dict(git_blob=SOURCE_BLOB))
            self.assertEqual((result["personal_rows"],result["additional_rows"]),(560,651))
            core=PersonalDataCore(db)
            self.assertEqual(core.by_id(481)["sex"],255)
            self.assertEqual(len(core.by_species(25)),2)
            self.assertEqual(core.get_candidate(25,1)["ordinal"],500)
            self.assertEqual(core.get_candidate(25,1)["evidence"],"static_candidate")
            with self.assertRaises(LookupError):core.get_candidate(25,2)
            self.assertFalse(result["native_runtime_lookup_verified"])
    def test_full_value_roundtrip(self):
        rows,add=fixtures()
        with sqlite3.connect(":memory:") as db:
            build(db,rows,add,dict(git_blob=SOURCE_BLOB))
            self.assertEqual(verify_roundtrip(db,"personal",FIELDS,rows),24080)
            self.assertEqual(verify_roundtrip(db,"additional",ADD,add),3906)
            db.execute("UPDATE personal SET sex=0 WHERE ordinal=481")
            with self.assertRaises(ValueError):verify_roundtrip(db,"personal",FIELDS,rows)
    def test_schema_and_source_rejection(self):
        rows,add=fixtures()
        with sqlite3.connect(":memory:") as db:
            with self.assertRaises(ValueError):build(db,rows,add,dict(git_blob="unknown"))
            rows[0]["sex"]=256
            with self.assertRaises(ValueError):build(db,rows,add,dict(git_blob=SOURCE_BLOB))
if __name__=="__main__":unittest.main()
