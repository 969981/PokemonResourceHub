import hashlib
import unittest
import bdsp_pkl
from encounter_database import connect,insert,j,source
from bdsp_full_database_adapter import import_generated,replay,native_object

class TestBDSPFullDatabase(unittest.TestCase):
    def test_generated_layer_and_empty_area(self):
        db=connect(":memory:")
        try:
            raw=bdsp_pkl.encode(dict(schema=bdsp_pkl.SCHEMA,areas=[
                dict(location=24,slot_type=1,reserved=0,slots=[]),
                dict(location=24,slot_type=2,reserved=0,slots=[dict(species=72,form=0,level_min=10,level_max=20,reserved_bit10=0)])]))
            receipt=dict(git_blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),bytes=len(raw))
            src=insert(db,"source",game="BDSP",edition="shared",layer="native",repository="test",revision="x",path="original",git_blob="x",bytes=1,sha256="x")
            sid=import_generated(db,"encounter_bd.pkl",raw,receipt,(src,),source,insert,j)
            self.assertEqual(replay(db,sid),raw)
            self.assertEqual(db.execute("SELECT count(*) FROM bdsp_generated_area").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT count(*) FROM bdsp_generated_encounter").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM reference_encounter_index").fetchone()[0],0)
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(),[])
        finally:
            db.close()
