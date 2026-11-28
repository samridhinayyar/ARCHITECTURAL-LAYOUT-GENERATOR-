import unittest
from layout_engine import PropertyRequest, alternatives, poly, audit

class CompactTests(unittest.TestCase):
    def project(self,kind='villa',floors=1):
        return alternatives(PropertyRequest(property_type=kind,floors=floors,bedrooms_per_unit=4,alternatives=1))['alternatives'][0]['project']
    def test_compact_foyer(self):
        p=self.project(); l=p['buildings'][0]['plan']['levels'][0]; f=next(s for s in l['spaces'] if s['name']=='Entry foyer'); self.assertLessEqual(poly(f).area,4.2e6)
    def test_passage_ends_at_room_access(self):
        p=self.project();l=p['buildings'][0]['plan']['levels'][0];passage=next(s for s in l['spaces'] if 'passage' in s['name']);last=max(poly(s).bounds[3] for s in l['spaces'] if s['kind']=='bedroom');self.assertLess(poly(passage).bounds[3],last-1000);self.assertTrue(audit(p)['valid'])
    def test_only_one_upper_family_lounge(self):
        for kind,floors in [('duplex',2),('triplex',3),('penthouse',3)]:
            p=self.project(kind,floors);l=p['buildings'][0]['plan']['levels'][1]; self.assertEqual(sum(s['kind']=='living' for s in l['spaces']),1);self.assertTrue(audit(p)['valid'])
    def test_dressing_band_is_compact(self):
        p=self.project();l=p['buildings'][0]['plan']['levels'][0];dress=[s for s in l['spaces'] if s.get('suite_role')=='dress']; self.assertEqual(len(dress),4);self.assertTrue(all(poly(s).bounds[3]-poly(s).bounds[1]<=2000.01 for s in dress))
