import math
import unittest
from tools.audio_gain_evaluator import easing,raw_curve,scale,accumulate,db_to_amplitude,evaluate_property,evaluate_audit


def points(code=4):
    return [dict(from_raw=0.,to_raw=-12.,interpolation_raw=code),
            dict(from_raw=100.,to_raw=0.,interpolation_raw=9)]


def curve(rid=1,code=2,scaling=0,parameter=0):
    return dict(rtpc_id=rid,rtpc_type_raw=0,curve_id=rid+100,parameter_id=parameter,
                accumulation_raw=code,scaling_raw=scaling,points=points())


class GainEvaluatorTests(unittest.TestCase):
    def test_reference_midpoints_and_endpoints(self):
        expected=[.875,math.sqrt(.5),.625,.5,.5,.5,.375,1-math.sqrt(.5),.125,0.]
        for code,mid in enumerate(expected):
            with self.subTest(code=code):
                self.assertAlmostEqual(easing(code,0),0.)
                self.assertAlmostEqual(easing(code,.5),mid)
                self.assertAlmostEqual(easing(code,1),1.)
                values=[easing(code,i/100) for i in range(101)]
                self.assertTrue(all(a<=b+1e-12 for a,b in zip(values,values[1:])))

    def test_curve_edges_and_outgoing_interpolation(self):
        self.assertEqual(raw_curve(points(),-10),-12.)
        self.assertEqual(raw_curve(points(),50),-6.)
        self.assertEqual(raw_curve(points(),200),0.)
        self.assertEqual(raw_curve(points(9),99),-12.)
        self.assertEqual(raw_curve(points(9),100),0.)
        self.assertEqual(raw_curve(points()[:1],99),-12.)
        p=points()+[dict(from_raw=200.,to_raw=20.,interpolation_raw=9)]
        self.assertEqual(raw_curve(p,100),0.)
        self.assertEqual(raw_curve(p,150),0.)

    def test_modern_scaling(self):
        self.assertAlmostEqual(scale(-.5,2),20*math.log10(.5))
        self.assertEqual(scale(-2.,2),-96.3)
        self.assertAlmostEqual(scale(2.,2),20*math.log10(2.))
        self.assertAlmostEqual(scale(-20.,3),.1)
        self.assertAlmostEqual(scale(-20.,4),.1)
        self.assertEqual(scale(-20.,0),-20.)
        self.assertAlmostEqual(db_to_amplitude(-6.),.5011872336272722)

    def test_explicit_accumulation(self):
        self.assertEqual([accumulate(3.,2.,i) for i in (1,2,3,5)],[2.,5.,6.,3.])
        result=evaluate_property(-3.,0,[curve(),curve(2,parameter=1),curve(3)],{1:50.,3:25.})
        self.assertEqual(result["value"],-18.)
        self.assertEqual(len(result["steps"]),2)
        self.assertFalse(result["runtime_equivalent"])

    def test_reject_unsupported_or_invalid(self):
        for bad in ([],list(reversed(points())),[points()[0]]*2,
                    [dict(from_raw=0.,to_raw=math.nan,interpolation_raw=4)]):
            with self.assertRaises(ValueError):
                raw_curve(bad,50.)
        for code in (0,4,6):
            with self.assertRaises(ValueError):
                accumulate(1.,1.,code)
        for code in (1,5):
            with self.assertRaises(ValueError):
                scale(1.,code)
        with self.assertRaises(ValueError):
            evaluate_property(0.,0,[curve()],{})
        with self.assertRaises(ValueError):
            evaluate_property(0.,0,[dict(curve(),rtpc_type_raw=1)],{1:50})
        with self.assertRaises(ValueError):
            db_to_amplitude(1e10)

    def test_scoped_audit_selection(self):
        track=dict(object_key=1,parameter_node=dict(status="standard_subset_exact_end",rtpc_curves=[curve()]))
        bus=dict(object_key=2,status="property_prefix_parsed",full_status="unresolved",rtpc_curves=[])
        report=dict(music_composition=dict(tracks=[track],bus_parameters=[bus]))
        result=evaluate_audit(report,1,0,-3.,{1:50.})
        self.assertEqual(result["value"],-9.)
        self.assertFalse(result["state_context_applied"])
        with self.assertRaises(ValueError):
            evaluate_audit(report,2,0,0.,{})
        with self.assertRaises(ValueError):
            evaluate_audit(report,99,0,0.,{})
        bus["full_status"]="standard_subset_exact_end"
        self.assertEqual(evaluate_audit(report,2,0,2.,{})["value"],2.)
        report["music_composition"]["tracks"].append(track)
        with self.assertRaises(ValueError):
            evaluate_audit(report,1,0,0.,{1:50.})
