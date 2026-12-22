"""Exercise the Windows launcher in a fresh ZIP-like folder without network installs."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
POWERSHELL=shutil.which('powershell.exe') or shutil.which('pwsh')


@unittest.skipUnless(os.name=='nt' and POWERSHELL,'Windows PowerShell launcher tests')
class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'Fresh ZIP download with spaces'
        self.root.mkdir()
        shutil.copy2(ROOT/'run_PDetector.ps1',self.root/'run_PDetector.ps1')
        for module in ('numpy','scipy','matplotlib','torch','reportlab','pypdf'):
            (self.root/(module+'.py')).write_text('# Dependency-probe fixture\n')
        for package in ('pip','pdetector'):
            (self.root/package).mkdir();(self.root/package/'__init__.py').write_text('')
        (self.root/'pdetector/requirements.txt').write_text('# No real package installs in tests\n')
        (self.root/'pdetector_update.py').write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "p=Path('update-calls.jsonl')\n"
            "first=not p.exists()\n"
            "with p.open('a') as f:f.write(json.dumps(sys.argv[1:])+'\\n')\n"
            "sys.exit(20 if first and Path('fixture-new-release').exists() else 0)\n")
        (self.root/'pip/__main__.py').write_text(
            "import json,os,sys\nfrom pathlib import Path\n"
            "with Path('pip-calls.jsonl').open('a') as f:f.write(json.dumps(sys.argv[1:])+'\\n')\n"
            "sys.exit(int(os.environ.get('PDETECTOR_FIXTURE_PIP_EXIT','0')))\n")
        (self.root/'pdetector/__main__.py').write_text(
            "import json,os,sys\nfrom pathlib import Path\n"
            "Path('app-call.json').write_text(json.dumps({'args':sys.argv[1:],'blas':os.environ.get('OPENBLAS_NUM_THREADS'),'omp':os.environ.get('OMP_NUM_THREADS')}))\n")

    def run_launcher(self,args=(),python_available=True,pip_exit=0):
        env=dict(os.environ)
        # Restrict discovery to the tested Python, forcing the no-py fallback.
        env['PATH']=str(Path(sys.executable).parent) if python_available else ''
        env['PDETECTOR_FIXTURE_PIP_EXIT']=str(pip_exit)
        return subprocess.run([POWERSHELL,'-NoProfile','-NonInteractive','-File',str(self.root/'run_PDetector.ps1'),*args],
            cwd=self.root.parent,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=90)

    def test_first_run_creates_environment_and_preserves_arguments(self):
        args=['solve','--config','case with spaces.json','--output','output directory']
        result=self.run_launcher(args)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertTrue((self.root/'.venv/Scripts/python.exe').is_file())
        call=json.loads((self.root/'app-call.json').read_text())
        self.assertEqual(call,{'args':args,'blas':'1','omp':'1'})
        install=json.loads((self.root/'pip-calls.jsonl').read_text().splitlines()[0])
        self.assertEqual(install[-2],'-r')
        # Windows may expand an 8.3 TEMP alias (RUNNER~1) to its long name.
        self.assertTrue(Path(install[-1]).samefile(self.root/'pdetector/requirements.txt'))
        result=self.run_launcher(['--help'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(len((self.root/'pip-calls.jsonl').read_text().splitlines()),1)

    def test_setup_only_does_not_start_the_application(self):
        result=self.run_launcher(['setup'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertTrue((self.root/'.venv/Scripts/python.exe').exists())
        self.assertTrue((self.root/'pip-calls.jsonl').exists())
        self.assertFalse((self.root/'app-call.json').exists())

    def test_failed_install_is_actionable_and_setup_can_retry(self):
        result=self.run_launcher(pip_exit=9)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Dependency installation failed',result.stdout)
        self.assertIn('run_PDetector.ps1 setup',result.stdout)
        self.assertFalse((self.root/'app-call.json').exists())
        result=self.run_launcher(['setup'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(len((self.root/'pip-calls.jsonl').read_text().splitlines()),2)

    def test_missing_python_prints_installation_instructions(self):
        result=self.run_launcher(python_available=False)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('Python 3.12 or newer was not found',result.stdout)
        self.assertIn('python.org/downloads/windows/',result.stdout)
        self.assertFalse((self.root/'.venv').exists())

    def test_default_checks_updates_and_offline_skips_the_check(self):
        result=self.run_launcher()
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(json.loads((self.root/'app-call.json').read_text())['args'],['serve'])
        calls=(self.root/'update-calls.jsonl').read_text().splitlines()
        self.assertEqual(len(calls),1)
        self.assertNotIn('--strict',json.loads(calls[0]))
        result=self.run_launcher(['--offline','serve','--port','8779'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(len((self.root/'update-calls.jsonl').read_text().splitlines()),1)
        self.assertEqual(json.loads((self.root/'app-call.json').read_text())['args'],['serve','--port','8779'])

    def test_updated_launcher_restarts_once_and_keeps_arguments(self):
        (self.root/'fixture-new-release').touch()
        result=self.run_launcher(['serve','--port','8779','--no-browser'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(len((self.root/'update-calls.jsonl').read_text().splitlines()),1)
        self.assertEqual(json.loads((self.root/'app-call.json').read_text())['args'],['serve','--port','8779','--no-browser'])
        self.assertEqual(len((self.root/'pip-calls.jsonl').read_text().splitlines()),1)

    def test_update_only_is_strict_and_does_not_start_the_app(self):
        result=self.run_launcher(['update'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertIn('--strict',json.loads((self.root/'update-calls.jsonl').read_text()))
        self.assertFalse((self.root/'app-call.json').exists())

    def test_changed_requirements_are_installed_before_launch(self):
        (self.root/'apd1dsolver').mkdir()
        included=self.root/'apd1dsolver/requirements.txt'
        included.write_text('# Included requirements\n')
        (self.root/'pdetector/requirements.txt').write_text('-r ../apd1dsolver/requirements.txt\n')
        result=self.run_launcher(['--help'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        (self.root/'pdetector/requirements.txt').write_text('# Changed dependency requirements\n')
        result=self.run_launcher(['--help'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(len((self.root/'pip-calls.jsonl').read_text().splitlines()),2)
        (self.root/'pdetector/requirements.txt').write_text('--requirement=../apd1dsolver/requirements.txt\n')
        result=self.run_launcher(['--help'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        included.write_text('# Changed included requirements\n')
        result=self.run_launcher(['--help'])
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        self.assertEqual(len((self.root/'pip-calls.jsonl').read_text().splitlines()),4)

    def test_running_installation_cannot_be_updated_or_started_twice(self):
        command="$f=[IO.File]::Open($args[0], 'OpenOrCreate', 'ReadWrite', 'None'); Write-Output 'locked'; [Console]::ReadLine() | Out-Null; $f.Dispose()"
        # A separate PowerShell holds the same exclusive file handle as the server launcher.
        script=self.root/'hold-lock.ps1'
        script.write_text(command)
        holder=subprocess.Popen([POWERSHELL,'-NoProfile','-File',str(script),str(self.root/'.pdetector-launch.lock')],
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            self.assertEqual(holder.stdout.readline().strip(),'locked')
            result=self.run_launcher(['update'])
            self.assertNotEqual(result.returncode,0)
            self.assertIn('already running',result.stdout)
            self.assertFalse((self.root/'update-calls.jsonl').exists())
        finally:
            holder.communicate('\n',timeout=10)


if __name__=='__main__':unittest.main()
