import json, unittest
from unittest.mock import patch
from ai_assistant import AssistantRequest, AssistantError, respond
from layout_engine import PropertyRequest, alternatives, PlanningError, audit
from brief_constraints import explicit_constraints

class BriefLayoutTests(unittest.TestCase):
    brief='Design a 3 BHK builder floor on a 45 × 60 ft north-facing plot in Gurugram with four residential floors, one residence per floor, 40 ft road, required lift and staircase. Use compact corner-core planning and generate five alternatives.'
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_wrong_valid_ai_values_corrected_and_generated(self,m):
        m.return_value=json.dumps({'answer':'Review','changes':{'plot_width_mm':25000,'plot_depth_mm':28000,'floors':2,'bedrooms_per_unit':2,'alternatives':1},'unresolved':[]})
        result=respond(AssistantRequest(message=self.brief,mode='interpret',current=PropertyRequest().model_dump()))
        p=PropertyRequest.model_validate(result['proposal']);self.assertEqual((p.plot_width_mm,p.plot_depth_mm,p.floors,p.bedrooms_per_unit,p.alternatives),(13716,18288,4,3,5))
        self.assertEqual(result['customer_proposal']['facing'],'North');self.assertEqual(result['customer_proposal']['road_width_ft'],40)
        self.assertEqual(p.layout_strategy,'corner_core')
        data=alternatives(p); self.assertEqual(len(data['alternatives']),5)
        for a in data['alternatives']:
            project=a['project'];self.assertEqual(project['request'],p.model_dump());self.assertTrue(audit(project)['valid'])
            self.assertEqual(len(project['buildings'][0]['plan']['levels']),4)
            for l in project['buildings'][0]['plan']['levels']:
                self.assertEqual(sum(s['kind']=='bedroom' for s in l['spaces']),3)
                for role in ('ensuite','dress','balcony'):self.assertEqual(sum(s.get('suite_role')==role for s in l['spaces']),3)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_stilt_not_converted_to_open_parking(self,m):
        m.return_value=json.dumps({'answer':'Review','changes':{'parking_spaces':4},'unresolved':[]})
        result=respond(AssistantRequest(message=self.brief+' Add stilt parking for 4 cars, swimming pool and puja room.',mode='interpret',current=PropertyRequest().model_dump()))
        self.assertEqual(result['proposal']['parking_spaces'],0);self.assertIn('Stilt/basement parking', ' '.join(result['unresolved']));self.assertIn('Swimming pool', ' '.join(result['unresolved']))
    def test_room_dimensions_not_plot(self):
        changes,*_=explicit_constraints('Make the bedroom 12 x 14 ft.')
        self.assertNotIn('plot_width_mm',changes)
    @patch.dict('os.environ',{'ARCH_AI_PROVIDER':'ollama'})
    @patch('ai_assistant.call_model')
    def test_unsupported_numeric_request_not_silently_clamped(self,m):
        m.return_value='{"answer":"Review","changes":{"floors":6},"unresolved":[]}'
        with self.assertRaises(AssistantError):respond(AssistantRequest(message='Design 9 residential floors',mode='interpret',current=PropertyRequest().model_dump()))
