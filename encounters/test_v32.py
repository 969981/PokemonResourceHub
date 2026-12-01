import unittest
from encounter_database import connect,insert,j
from bdsp_database_adapter import import_tables

class TestBDSPDatabase(unittest.TestCase):
    def test_native_relationships(self):
        db=connect(":memory:")
        try:
            sid=insert(db,"source",game="BDSP",edition="shared",layer="native",repository="test",revision="test",path="test",git_blob="test",bytes=1,sha256="test")
            def asset(name,kind,rows,pid):
                return dict(name=name,kind=kind,path=name+".asset",path_id=str(pid),object=dict(offset=pid,size=1,type_index=0),rows=rows)
            import_tables(db,sid,{"tables":[
                asset("UgEncount_02","region",[dict(monsno=25,version=3,zukanflag=6)],1),
                asset("UgPokemonData","pokemon",[dict(monsno=25,flagrate=[0,0,0,0,0,10],rateup=2)],2),
                asset("UgRandMark","randmark",[dict(id=1,FileName="UgEncount_02")],3),
                asset("UgPokemonPos","position",[dict(ZoneID=543,Locator=[[1,2,3],[4,5,6]])],4),
            ]},insert,j)
            v=db.execute("SELECT species_raw,version_raw,zukanflag_raw,flagrate_raw FROM bdsp_ug_region_species").fetchone()
            self.assertEqual(tuple(v),(25,3,6,"[0,0,0,0,0,10]"))
            self.assertEqual(db.execute("SELECT count(*) FROM bdsp_ug_randmark_region").fetchone()[0],1)
            self.assertEqual(db.execute("SELECT count(*) FROM bdsp_ug_position_vector").fetchone()[0],2)
            self.assertEqual(db.execute("SELECT count(*) FROM reference_encounter_index").fetchone()[0],0)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0],7)
            self.assertIsNone(db.execute("PRAGMA foreign_key_check").fetchone())
        finally:
            db.close()
