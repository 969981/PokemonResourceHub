import unittest
from bdsp_roaming_lifecycle_reference import active,event_add_permitted,league_regenerates,walk_dispatch,fly_dispatch,league_state

class RoamingLifecycleTests(unittest.TestCase):
    def test_all_byte_states(self):
        for state in range(256):
            self.assertEqual(active(state),state==1)
            self.assertEqual(event_add_permitted(state),state!=3)
            self.assertEqual(league_regenerates(state),state==2)
            self.assertEqual(league_state(state),1 if state==2 else state)
    def test_dispatch(self):
        self.assertEqual(walk_dispatch(True),("NextZone",))
        self.assertEqual(walk_dispatch(False),())
        self.assertEqual(fly_dispatch(),("RandomZoneAll","PlayerEqualZoneNextZone"))
        with self.assertRaises(ValueError):walk_dispatch(1)
if __name__=="__main__":unittest.main()
