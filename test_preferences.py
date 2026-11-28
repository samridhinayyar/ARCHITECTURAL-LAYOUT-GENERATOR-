import unittest
from layout_engine import PropertyRequest, alternatives
from planning_preferences import model,train,assess
class Preferences(unittest.TestCase):
    def test_all_bedroom_counts(self):
        for n in range(1,5):
            with self.subTest(bedrooms=n):
                result=alternatives(PropertyRequest(bedrooms_per_unit=n, alternatives=5))
                self.assertEqual(len(result['alternatives']),5)
                for a in result['alternatives']:
                    self.assertTrue(a['report']['valid']); p=assess(a['project'])
                    self.assertEqual(p['bedrooms'],n); self.assertEqual(p['shared_bedroom_wall_pairs'],0)
                    self.assertEqual(p['bedrooms_with_modeled_windows'],n)
    def test_multiunit(self):
        result=alternatives(PropertyRequest(property_type='apartment',floors=3,units_per_floor=2,plot_width_mm=35000,bedrooms_per_unit=4))
        for a in result['alternatives']:
            self.assertTrue(a['report']['valid']); self.assertEqual(assess(a['project'])['shared_bedroom_wall_pairs'],0)
    def test_retraining(self):
        m=train(); self.assertEqual(m['training_examples'],736)
        self.assertAlmostEqual(m['weights'][0],model()['weights'][0]); self.assertLess(m['weights'][0],0)
