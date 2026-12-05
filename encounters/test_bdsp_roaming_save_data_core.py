import unittest
from bdsp_roaming_save_data_core import contract,decode,patch,OFFSETS

def fixture():
    kinds=[8,11,9,9,5,9,5]
    fields=[dict(name=n,offset_candidate=o+16,type_index=i) for i,(n,o) in enumerate(OFFSETS.items())]
    return contract(dict(definition_index=5228,name="MV_POKE_DATA",namespace="DPData",
                         size_words=[48,32,0,0],fields=fields),dict(enumerate(kinds)))

class SaveDataCoreTests(unittest.TestCase):
    def test_lossless_patch(self):
        fields=fixture();before=bytes(range(32))
        after=patch(before,{"EncountStatus":3},fields)
        self.assertEqual(decode(after,fields)["EncountStatus"],3)
        self.assertEqual([i for i in range(32) if before[i]!=after[i]],[28])
        self.assertEqual(patch(before,decode(before,fields),fields),before)
    def test_bad_input(self):
        fields=fixture()
        for data,changes in ((bytes(31),{}),(bytes(32),{"missing":1}),(bytes(32),{"Lv":True})):
            with self.assertRaises(ValueError):patch(data,changes,fields)
    def test_full_record(self):
        fields=fixture()
        values=dict(ZoneIDIndex=7,RndSeed=0x1122334455667788,MonsNo=481,Hp=100,Lv=50,Sick=0,EncountStatus=1)
        self.assertEqual(decode(patch(bytes(32),values,fields),fields),values)
