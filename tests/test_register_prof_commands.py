import copy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
import yaml

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('register_prof_commands',ROOT/'bin/register_prof_commands.py')
assert spec is not None and spec.loader is not None
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class RegistrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)
        self.original={'model':{'default':'existing-model'},'quick_commands':{
            'gemprof':{'type':'exec','command':'python3 card.py','allowed_origins':['telegram:42']},
            'unrelated':{'type':'alias','target':'/help'}}}
        self.write(self.home,self.original)
    def write(self,home,value):
        home.mkdir(parents=True,exist_ok=True)
        (home/'config.yaml').write_text(yaml.safe_dump(value))
    def fake_native(self,args,*,env,capture_output,text,timeout):
        self.assertEqual(args[:3],['managed-hermes','config','set'])
        self.assertEqual(timeout,30)
        home=Path(env['HERMES_HOME']);data=m.read_config(home)
        data.setdefault('quick_commands',{})[args[3].removeprefix('quick_commands.')]=json.loads(args[4])
        data['_config_version']=99
        self.write(home,data)
        return type('Result',(),{'returncode':0})()
    def test_discovers_root_and_all_named_profiles(self):
        self.write(self.home/'profiles'/'one',{})
        self.write(self.home/'profiles'/'two',{})
        self.assertEqual(len(m.profiles(self.home)),3)
    def test_skips_symlinked_profile(self):
        (self.home/'profiles').mkdir();(self.home/'profiles'/'external').symlink_to(self.home,target_is_directory=True)
        self.assertEqual(m.profiles(self.home),[self.home])
    def test_rejects_symlink_config(self):
        target=self.home/'target.yaml';(self.home/'config.yaml').rename(target);(self.home/'config.yaml').symlink_to(target)
        with self.assertRaises(ValueError):m.profiles(self.home)
    def test_merges_different_existing_prof_commands(self):
        other={'quick_commands':{'otherprof':{'type':'exec','command':'python3 other.py'}}}
        self.assertEqual(set(m.discover([self.original,other])),{'gemprof','otherprof'})
    def test_origin_pins_preserved_by_default(self):
        self.assertIn('allowed_origins',m.discover([self.original])['gemprof'])
    def test_explicit_origin_unpin(self):
        self.assertNotIn('allowed_origins',m.discover([self.original],True)['gemprof'])
    def test_conflict_requires_operator_resolution(self):
        other=copy.deepcopy(self.original);other['quick_commands']['gemprof']['command']='different'
        with self.assertRaises(ValueError):m.discover([self.original,other],True)
    def test_different_pins_only_can_be_explicitly_unpinned(self):
        other=copy.deepcopy(self.original);other['quick_commands']['gemprof']['allowed_origins']=['telegram:84']
        with self.assertRaises(ValueError):m.discover([self.original,other])
        self.assertEqual(len(m.discover([self.original,other],True)),1)
    def test_empty_inventory_fails_not_success_zero(self):
        with self.assertRaises(ValueError):m.discover([{}])
    def test_dry_run_never_executes(self):
        with patch.object(m.subprocess,'run') as native,redirect_stdout(io.StringIO()) as output:
            self.assertEqual(m.main(['--home',str(self.home),'--all-authorized-chats']),0)
        native.assert_not_called();self.assertEqual(m.read_config(self.home),self.original)
        self.assertEqual(json.loads(output.getvalue())['registrations'],1)
    def test_apply_native_setter_preserves_unrelated_values(self):
        self.write(self.home/'profiles'/'one',{'memory':{'enabled':False}})
        homes=m.profiles(self.home);before=[m.read_config(h) for h in homes];commands=m.discover(before,True)
        with patch.object(m.subprocess,'run',side_effect=self.fake_native) as native:
            result=m.register(homes,before,commands,'managed-hermes')
        self.assertEqual(len(result),2);self.assertEqual(native.call_count,2)
        for h,b in zip(homes,before):self.assertEqual(m.unrelated(m.read_config(h),commands),m.unrelated(b,commands))
    def test_repeat_is_noop(self):
        commands=m.discover([self.original]);
        with patch.object(m.subprocess,'run') as native:m.register([self.home],[self.original],commands,'managed-hermes')
        native.assert_not_called()
    def test_failed_native_write_stops(self):
        commands=m.discover([self.original],True)
        with patch.object(m.subprocess,'run',return_value=type('Result',(),{'returncode':1})()):
            with self.assertRaisesRegex(RuntimeError,'Native config setter failed'):m.register([self.home],[self.original],commands,'managed-hermes')
    def test_failed_readback_stops(self):
        commands=m.discover([self.original],True)
        with patch.object(m.subprocess,'run',return_value=type('Result',(),{'returncode':0})()):
            with self.assertRaisesRegex(RuntimeError,'readback'):m.register([self.home],[self.original],commands,'managed-hermes')
    def test_concurrent_unrelated_change_stops_before_write(self):
        changed=copy.deepcopy(self.original);changed['model']['default']='changed';self.write(self.home,changed)
        with patch.object(m.subprocess,'run') as native:
            with self.assertRaisesRegex(RuntimeError,'Concurrent'):m.register([self.home],[self.original],m.discover([self.original],True),'managed-hermes')
        native.assert_not_called()
    def test_yaml_error_does_not_echo_private_config(self):
        (self.home/'config.yaml').write_text('private-fixture-sentinel: [broken')
        with redirect_stdout(io.StringIO()) as output:self.assertEqual(m.main(['--home',str(self.home)]),1)
        self.assertNotIn('private-fixture-sentinel',output.getvalue())

if __name__=='__main__':unittest.main()
