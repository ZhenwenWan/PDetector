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


if __name__=='__main__':unittest.main()
