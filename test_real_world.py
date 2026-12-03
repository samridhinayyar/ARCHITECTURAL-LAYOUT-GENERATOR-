import unittest
from layout_engine import PropertyRequest, alternatives, audit, PlanningError, poly
from real_world.analysis import metrics, regulations, coordination, daylight_proxy, feasibility
from real_world.drawings import section_svg, elevation_svg
from xml.etree import ElementTree

class RealWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request=PropertyRequest(property_type='builder_floor',plot_width_mm=13716,plot_depth_mm=18288,floors=4,bedrooms_per_unit=3,alternatives=5)
        cls.result=alternatives(cls.request)
        cls.project=cls.result['alternatives'][0]['project']

    def test_gurugram_core(self):
        self.assertEqual(len(self.result['alternatives']),5)
        for alt in self.result['alternatives']:
            p=alt['project']; self.assertTrue(audit(p)['valid']); self.assertEqual(p['planning_profile'],'corner-core-concept-v1')
            for l in p['buildings'][0]['plan']['levels']:
                self.assertEqual(sum(s['kind']=='bedroom' for s in l['spaces']),3)
                for role in ('ensuite','dress','balcony'): self.assertEqual(sum(s.get('suite_role')==role for s in l['spaces']),3)
    def test_no_silent_drop_parking(self):
        with self.assertRaises(PlanningError): alternatives(self.request.model_copy(update={'parking_spaces':4}))
    def test_screen_no_false_approval(self):
        self.assertEqual(regulations(self.project)['status'],'requires_authority_review')
        self.assertEqual(regulations(self.project,{'max_nominal_far':0})['checks'][0]['status'],'exceeds_supplied_limit')
        self.assertEqual(regulations(self.project,{'setbacks_mm':{'left':0,'front':0,'right':0,'rear':0}})['checks'][0]['status'],'within_supplied_limit')
    def test_reports(self):
        self.assertGreater(metrics(self.project)['plot_m2'],250)
        self.assertEqual(len(coordination(self.project)['levels']),4)
        self.assertTrue(all(r['vertical_wet_area_overlap_fraction']==1 for r in coordination(self.project)['wet_stack_review']))
        self.assertTrue(daylight_proxy(self.project)['rooms'])
        self.assertEqual(feasibility(self.project,{'saleable_area_m2':100,'sale_rate_inr_m2':100000,'land_cost_inr':2000000,'construction_cost_inr':4000000,'other_cost_inr':1000000})['profit_inr'],3000000)
    def test_section(self):
        svg=section_svg(self.project,'x'); self.assertTrue(ElementTree.fromstring(svg).tag.endswith('svg')); self.assertIn('SCHEMATIC SECTION',svg)
        with self.assertRaises(ValueError): section_svg(self.project,'invalid')

    def test_elevations(self):
        for side in ('front','rear','left','right'):
            self.assertTrue(ElementTree.fromstring(elevation_svg(self.project,side)).tag.endswith('svg'))
