import struct
import unittest
from tools.audio_track_parameters import parse_track_node
from tools.wwise_audio_index import music_track_index


def node(version, mode, state_props=0, rtpc=0, positioning=0):
    data=struct.pack("<BB",0,0)
    if version>=137:
        data+=struct.pack("<BB",0,0)
    data+=struct.pack("<BIIB",0,123,456,0)
    data+=struct.pack("<BBf",1,0,-6.0)
    data+=struct.pack("<BBff",1,2,-1.,1.)
    data+=struct.pack("<BB",positioning,0)
    if version>=135:
        data+=struct.pack("<I",0)
    data+=struct.pack("<BBHBB",0,0,0,0,0)
    data+=struct.pack("<BBH",state_props,0,rtpc)
    data+=struct.pack("<B",mode)
    if mode==3:
        data+=struct.pack("<BIII",1,101,201,2)+struct.pack("<II",201,202)
        data+=struct.pack("<iIiIIiIi",100,4,-5,7,0,200,4,10)
    return data+struct.pack("<i",500)


class TrackParametersTests(unittest.TestCase):
    def test_version_mode_matrix(self):
        for version in (128,135,145):
            for mode in range(4):
                with self.subTest(version=version,mode=mode):
                    r=parse_track_node(node(version,mode),0,version)
                    self.assertEqual(r["status"],"standard_subset_exact_end")
                    self.assertEqual(r["track_type_raw"],mode)
                    self.assertEqual(r["lookahead_ms"],500)
                    self.assertEqual(r["properties"][0]["float_values_candidate"],[-6.])
                    self.assertEqual(r["property_ranges"][0]["float_values_candidate"],[-1.,1.])
                    if mode==3:
                        self.assertEqual(r["switch"]["associations"],[201,202])
                        self.assertEqual(r["switch"]["destination_fade_ms"],200)

    def test_unsupported_branches_do_not_guess(self):
        for data in (node(145,0,state_props=1),node(145,0,rtpc=1),
                     node(145,0,positioning=3),node(145,0)+b"x",node(145,0)[:-1],
                     node(145,4)):
            r=parse_track_node(data,0,145)
            self.assertEqual(r["status"],"unresolved")
            self.assertNotIn("track_type",r)
            self.assertEqual(r["properties"][0]["property_name"],"Volume")

    def test_automation_boundary_integration(self):
        # flags, zero sources, zero clips, zero automation, then node.
        prefix=struct.pack("<BIII",0,0,0,0)
        r=music_track_index(prefix+node(145,2),145)
        self.assertEqual(r["automation_end_offset"],len(prefix))
        self.assertEqual(r["parameter_node"]["track_type"],"Sequence")
        self.assertEqual(r["parameter_node"]["node_end_offset"],len(prefix+node(145,2)))

    def test_all_truncated_prefixes(self):
        data=node(145,3)
        for i in range(len(data)):
            r=parse_track_node(data[:i],0,145)
            self.assertEqual(r["status"],"unresolved")
            self.assertNotIn("track_type",r)
