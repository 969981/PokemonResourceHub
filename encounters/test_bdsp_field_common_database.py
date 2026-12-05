import unittest
import sqlite3
from bdsp_field_common_database import join,build

class FieldCommonTests(unittest.TestCase):
    def test_alias_and_float32_replay(self):
        config={"assets":{"masterdatas":{"rows":[{"name":"FieldCommonParam","status":"fully_decoded","path_id":"6649315624937146328","source_blob":"fixture","data":{"data":[{"param":0.5} for _ in range(281)]}}]}}}
        enums={"enums":[{"index":6035,"namespace":"FieldCommon","name":"ParamIndx","members":[{"name":"MVPokeEncRate","value":2},{"name":"MVPokeEncMoveRate","value":1},{"name":"Alias","value":1},{"name":"Max","value":281}]}]}
        result=join(config,enums)
        self.assertEqual(result["focus"]["MVPokeEncRate"]["index"],2)
        self.assertEqual(result["named_slots"],2)
        with sqlite3.connect(":memory:") as db:
            build(result,db)
            self.assertEqual(db.execute("SELECT count(*) FROM parameter").fetchone()[0],281)
if __name__=="__main__":
    unittest.main()
