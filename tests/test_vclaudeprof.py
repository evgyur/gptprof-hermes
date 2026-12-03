import io,os,sys,unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import vclaudeprof as cli
from vclaude_browser_probe import fetch_from_context,CabinetUnavailable
class OriginTests(unittest.TestCase):
 def test_no_origin(self):self.assertFalse(cli.allowed_origin({}))
 def test_matching_chat(self):self.assertTrue(cli.allowed_origin({'VCLAUDEPROF_ALLOWED_ORIGIN':'telegram:test','HERMES_ORIGIN_PLATFORM':'telegram','HERMES_ORIGIN_CHAT_ID':'test'}))
 def test_topic_exact(self):
  e={'VCLAUDEPROF_ALLOWED_ORIGIN':'telegram:test:7','HERMES_ORIGIN_PLATFORM':'telegram','HERMES_ORIGIN_CHAT_ID':'test','HERMES_ORIGIN_THREAD_ID':'8'}
  self.assertFalse(cli.allowed_origin(e));e['HERMES_ORIGIN_THREAD_ID']='7';self.assertTrue(cli.allowed_origin(e))
 def test_wrong_chat(self):self.assertFalse(cli.allowed_origin({'VCLAUDEPROF_ALLOWED_ORIGIN':'telegram:other','HERMES_ORIGIN_PLATFORM':'telegram','HERMES_ORIGIN_CHAT_ID':'test'}))
 def test_denial_does_not_load_probe(self):
  with patch.object(cli,'allowed_origin',return_value=False),patch.object(cli,'load_fetch') as fetch,redirect_stdout(io.StringIO()):cli.main()
  fetch.assert_not_called()
 def test_args_do_not_load_probe(self):
  with patch.object(cli,'allowed_origin',return_value=True),patch.dict(os.environ,{'HERMES_COMMAND_ARGS':'wrong'}),patch.object(cli,'load_fetch') as fetch,redirect_stdout(io.StringIO()):cli.main()
  fetch.assert_not_called()
 def test_missing_probe(self):
  with patch.dict(os.environ,{'VCLAUDEPROF_PROBE':''}):
   with self.assertRaises(LookupError):cli.load_fetch()
 def test_failure_does_not_echo_secret(self):
  out=io.StringIO()
  with patch.object(cli,'allowed_origin',return_value=True),patch.dict(os.environ,{'HERMES_COMMAND_ARGS':''}),patch.object(cli,'load_fetch',side_effect=RuntimeError('sensitive sentinel')),redirect_stdout(out):cli.main()
  self.assertNotIn('sensitive sentinel',out.getvalue());self.assertNotIn('Осталось:',out.getvalue())

class BrowserProbeTests(unittest.TestCase):
 def page(self,identity='owner@example.invalid',status=200):
  p=Mock();p.url='https://vclaude.ru/cabinet/tariff';p.evaluate.side_effect=[{'status':status,'data':{'email':identity}}, {'status':200,'data':{'limit_units':100,'used_units':25,'parallel_requests':1,'generated_at':'2026-01-01T00:00:00Z','nearest_expiry':None,'connections':[{'state':'active','status':'active','limit_units':100,'used_units':25,'valid_until':None,'renewal_card':'sensitive sentinel'}],'private':'sensitive sentinel'}}];return p
 def test_success_and_minimized_response(self):
  p=self.page();d=fetch_from_context(Mock(new_page=Mock(return_value=p)),'owner@example.invalid');self.assertEqual(d['limit_units'],100);self.assertNotIn('sensitive sentinel',str(d));p.close.assert_called_once()
 def test_wrong_identity_no_usage_read(self):
  p=self.page(identity='other@example.invalid')
  with self.assertRaises(CabinetUnavailable):fetch_from_context(Mock(new_page=Mock(return_value=p)),'owner@example.invalid')
  self.assertEqual(p.evaluate.call_count,1);p.close.assert_called_once()
 def test_login_wall(self):
  p=self.page(status=401)
  with self.assertRaises(CabinetUnavailable):fetch_from_context(Mock(new_page=Mock(return_value=p)),'owner@example.invalid')
  self.assertEqual(p.evaluate.call_count,1);p.close.assert_called_once()
 def test_navigation_error_closes_page(self):
  p=self.page();p.goto.side_effect=TimeoutError
  with self.assertRaises(TimeoutError):fetch_from_context(Mock(new_page=Mock(return_value=p)),'owner@example.invalid')
  p.close.assert_called_once()
 def test_foreign_origin_no_api_read(self):
  p=self.page();p.url='https://vclaude.ru.evil.invalid/'
  with self.assertRaises(CabinetUnavailable):fetch_from_context(Mock(new_page=Mock(return_value=p)),'owner@example.invalid')
  p.evaluate.assert_not_called();p.close.assert_called_once()
 def test_bad_account_no_page(self):
  c=Mock()
  with self.assertRaises(CabinetUnavailable):fetch_from_context(c,'')
  c.new_page.assert_not_called()
if __name__=='__main__':unittest.main()
