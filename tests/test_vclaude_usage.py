import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bin"))
import unittest,copy
from datetime import datetime,timezone,timedelta
from vclaude_usage import normalize,render,UsageUnavailable
NOW=datetime(2026,1,1,tzinfo=timezone.utc)
def fixture():
 return {'limit_units':110,'used_units':25,'parallel_requests':7,'generated_at':NOW.isoformat(),'nearest_expiry':(NOW+timedelta(days=30)).isoformat(),'connections':[{'name':'active','state':'active','status':'active','limit_units':100,'used_units':25,'valid_until':None,'renewal_card':'must-not-leak'},{'name':'queued','state':'waiting','status':'waiting','limit_units':10,'used_units':0,'valid_until':None}]}
class UsageTests(unittest.TestCase):
 def test_active_not_queued(self):
  d=normalize(fixture(),NOW);self.assertEqual(d['remaining_units'],75);self.assertEqual(d['queued_units'],10);self.assertEqual(d['remaining_percent'],'75')
 def test_render(self):
  text=render(normalize(fixture(),NOW));self.assertIn('75 юнитов из 100',text);self.assertIn('В очереди',text);self.assertNotIn('must-not-leak',text)
 def test_missing_units(self):
  d=fixture();d.pop('used_units')
  with self.assertRaises(UsageUnavailable):normalize(d,NOW)
 def test_bool_units(self):
  d=fixture();d['limit_units']=True
  with self.assertRaises(UsageUnavailable):normalize(d,NOW)
 def test_stale(self):
  with self.assertRaises(UsageUnavailable):normalize(fixture(),NOW+timedelta(minutes=11))
 def test_future(self):
  with self.assertRaises(UsageUnavailable):normalize(fixture(),NOW-timedelta(minutes=6))
 def test_unzoned(self):
  d=fixture();d['generated_at']='2026-01-01T00:00:00'
  with self.assertRaises(UsageUnavailable):normalize(d,NOW)
 def test_unknown_state(self):
  d=fixture();d['connections'][0]['state']='surprise'
  with self.assertRaises(UsageUnavailable):normalize(d,NOW)
 def test_zero(self):
  d=fixture();d.update(limit_units=0,used_units=0,connections=[]);d=normalize(d,NOW);self.assertIsNone(d['remaining_percent']);self.assertIn('0 юнитов',render(d))
 def test_overuse(self):
  d=fixture();d['connections'][0]['used_units']=101;d=normalize(d,NOW);self.assertEqual(d['remaining_units'],0);self.assertEqual(d['overused_units'],1)
 def test_connections_required(self):
  d=fixture();d.pop('connections')
  with self.assertRaises(UsageUnavailable):normalize(d,NOW)
 def test_no_mutation(self):
  d=fixture();old=copy.deepcopy(d);normalize(d,NOW);self.assertEqual(d,old)
if __name__=='__main__':unittest.main()