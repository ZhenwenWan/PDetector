"""Offline update transactions, conflicts, interrupted writes and Git fast-forwards."""
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import pdetector_update as updater


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'ZIP app with spaces'
        self.root.mkdir()
        self.old={'run_PDetector.ps1':b'# old launcher\n','pdetector_update.py':b'# old updater\n',
                  'pdetector/requirements.txt':b'# requirements\n','pdetector/app.js':b'old app\n',
                  'obsolete.py':b'old file\n'}
        self.new={**self.old,'pdetector/app.js':b'new app\n','new.py':b'new file\n'}
        del self.new['obsolete.py']
        self.previous=self.manifest(self.old)
        self.incoming=self.manifest(self.new)
        for name,data in self.old.items():
            target=self.root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
        updater.write_json(self.root/updater.MANIFEST,self.previous)

    @staticmethod
    def manifest(files):
        return {'schema':1,'repository':updater.REPO,'files':{name:updater.entry(data) for name,data in files.items()}}

    def payload(self):
        return {**self.new,updater.MANIFEST:json.dumps(self.incoming).encode()}

    def archive(self,payload=None):
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w') as archive:
            for name,data in (payload or self.payload()).items():archive.writestr('PDetector-abc/'+name,data)
        return buffer.getvalue()

    def apply(self):
        updater.apply_release(self.root,self.previous,self.incoming,self.payload())

    def test_zip_update_adds_removes_backs_up_and_preserves_user_work(self):
        for name in ('pdetector/workspace/catalog.json','.venv/keep','my-experiment.json','pdetector/results/custom/data.json'):
            path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'user work')
        incoming,payload=updater.unpack_release(self.root,self.archive())
        updater.apply_release(self.root,self.previous,incoming,payload)
        self.assertEqual((self.root/'pdetector/app.js').read_bytes(),b'new app\n')
        self.assertTrue((self.root/'new.py').exists())
        self.assertFalse((self.root/'obsolete.py').exists())
        self.assertEqual((self.root/'pdetector/workspace/catalog.json').read_bytes(),b'user work')
        self.assertEqual((self.root/'.venv/keep').read_bytes(),b'user work')
        self.assertEqual((self.root/'pdetector/results/custom/data.json').read_bytes(),b'user work')
        backups=list((self.root/updater.STATE/'backups').glob('*/pdetector/app.js'))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_bytes(),b'old app\n')
        self.assertFalse((self.root/updater.STATE/'pending.json').exists())

    def test_local_edit_blocks_entire_update(self):
        (self.root/'pdetector/app.js').write_bytes(b'my code')
        with self.assertRaisesRegex(updater.UpdateError,'preserve edits'):self.apply()
        self.assertEqual((self.root/'pdetector/app.js').read_bytes(),b'my code')
        self.assertTrue((self.root/'obsolete.py').exists())
        self.assertFalse((self.root/'new.py').exists())

    def test_user_deleted_managed_file_is_preserved(self):
        (self.root/'obsolete.py').unlink()
        with self.assertRaises(updater.UpdateError):self.apply()
        self.assertFalse((self.root/'obsolete.py').exists())

    def test_new_release_will_not_overwrite_untracked_file(self):
        (self.root/'new.py').write_bytes(b'user file')
        with self.assertRaises(updater.UpdateError):self.apply()
        self.assertEqual((self.root/'new.py').read_bytes(),b'user file')

    def test_crlf_checkout_is_not_a_local_edit(self):
        (self.root/'pdetector/app.js').write_bytes(b'old app\r\n')
        self.apply()
        self.assertEqual((self.root/'pdetector/app.js').read_bytes(),b'new app\n')

    def test_failed_write_rolls_back_all_changed_files(self):
        original=updater.replace_bytes
        def fail_once(path,data):
            if path.name=='app.js' and data==b'new app\n':raise OSError('fixture locked file')
            return original(path,data)
        with patch.object(updater,'replace_bytes',side_effect=fail_once):
            with self.assertRaises(OSError):self.apply()
        for name,data in self.old.items():self.assertEqual((self.root/name).read_bytes(),data)
        self.assertFalse((self.root/'new.py').exists())
        self.assertEqual(json.loads((self.root/updater.MANIFEST).read_text()),self.previous)

    def test_interrupted_transaction_is_recovered_before_network_access(self):
        backup=self.root/updater.STATE/'backups/fixture'
        backup.mkdir(parents=True)
        (backup/'obsolete.py').write_bytes(self.old['obsolete.py'])
        (self.root/'obsolete.py').unlink()
        (self.root/'new.py').write_bytes(b'partial write')
        updater.write_json(self.root/updater.STATE/'pending.json',{'backup':'fixture','paths':{'obsolete.py':True,'new.py':False}})
        with patch.object(updater,'latest_release',side_effect=OSError('offline')):
            self.assertEqual(updater.main(['--root',str(self.root)]),0)
        self.assertEqual((self.root/'obsolete.py').read_bytes(),self.old['obsolete.py'])
        self.assertFalse((self.root/'new.py').exists())

    def test_unrecoverable_transaction_does_not_start_app(self):
        updater.write_json(self.root/updater.STATE/'pending.json',{'backup':'missing','paths':{'obsolete.py':True}})
        self.assertNotEqual(updater.main(['--root',str(self.root)]),0)

    def test_offline_launch_continues_but_explicit_update_fails(self):
        with patch.object(updater,'latest_release',side_effect=OSError('fixture network unavailable')):
            self.assertEqual(updater.main(['--root',str(self.root)]),0)
            self.assertEqual(updater.main(['--root',str(self.root),'--strict']),1)
        self.assertEqual((self.root/'pdetector/app.js').read_bytes(),self.old['pdetector/app.js'])

    def test_same_revision_avoids_archive_download(self):
        commit='a'*40
        updater.write_json(self.root/updater.STATE/'version.json',{'commit':commit})
        with patch.object(updater,'latest_release',return_value=commit),patch.object(updater,'fetch') as fetch:
            self.assertFalse(updater.update(self.root));fetch.assert_not_called()

    def test_fresh_zip_checks_manifest_before_downloading_archive(self):
        with patch.object(updater,'latest_release',return_value='a'*40),patch.object(updater,'fetch',return_value=json.dumps(self.previous).encode()) as fetch:
            self.assertFalse(updater.update(self.root))
            self.assertEqual(fetch.call_count,1)

    def test_download_is_pinned_and_full_update_restarts_launcher(self):
        urls=[]
        def fetch(url,*args):
            urls.append(url)
            return self.archive() if 'codeload.github.com' in url else json.dumps(self.incoming).encode()
        with patch.object(updater,'latest_release',return_value='a'*40),patch.object(updater,'fetch',side_effect=fetch):
            self.assertEqual(updater.main(['--root',str(self.root)]),20)
        self.assertTrue(all('a'*40 in url for url in urls))
        self.assertEqual(json.loads((self.root/updater.STATE/'version.json').read_text())['commit'],'a'*40)

    def test_archive_rejects_bad_checksums_missing_files_and_protected_paths(self):
        for change in ('checksum','missing','traversal','workspace'):
            payload=self.payload()
            if change=='checksum':payload['new.py']=b'tampered'
            if change=='missing':del payload['new.py']
            if change=='traversal':payload['../outside.py']=b'bad'
            if change=='workspace':payload['pdetector/workspace/catalog.json']=b'bad'
            with self.subTest(change=change),self.assertRaises(updater.UpdateError):
                updater.unpack_release(self.root,self.archive(payload))

    def test_manifest_rejects_case_aliases_and_links(self):
        manifest=copy.deepcopy(self.incoming)
        manifest['files']['NEW.py']=manifest['files']['new.py']
        with self.assertRaises(updater.UpdateError):updater.validate_manifest(self.root,manifest)
        outside=Path(self.temp.name)/'outside';outside.mkdir()
        try:(self.root/'linked').symlink_to(outside,target_is_directory=True)
        except OSError:return  # Windows accounts may lack symlink permission.
        with self.assertRaises(updater.UpdateError):updater.safe_path(self.root,'linked/file.py')

    def test_windows_path_aliases_cannot_overwrite_protected_data(self):
        for name in ('.git./config','pdetector/workspace /data','.venv./python.exe','CON.txt','dir/NUL', 'C:/outside', 'dir\\file'):
            with self.subTest(name=name),self.assertRaises(updater.UpdateError):
                updater.safe_path(self.root,name)

    def test_case_rename_and_file_to_directory_change_stop_before_any_writes(self):
        for name in ('obsolete.py/child.py','OBSOLETE.py'):
            incoming=copy.deepcopy(self.incoming)
            incoming['files'][name]=updater.entry(b'new')
            with self.subTest(name=name),self.assertRaises(updater.UpdateError):
                updater.apply_release(self.root,self.previous,incoming,{**self.payload(),name:b'new'})
            self.assertEqual((self.root/'obsolete.py').read_bytes(),self.old['obsolete.py'])


class ReleaseManifestTests(unittest.TestCase):
    def test_distributed_files_match_release_manifest(self):
        root=Path(__file__).resolve().parents[1]
        manifest=updater.validate_manifest(root,json.loads((root/updater.MANIFEST).read_text(encoding='utf-8')))
        for name,expected in manifest['files'].items():
            with self.subTest(file=name):
                self.assertTrue(updater.matches((root/name).read_bytes(),expected),'Regenerate pdetector-release.json after staging release changes: '+name)


@unittest.skipUnless(shutil.which('git'),'Git integration tests')
class GitUpdateTests(unittest.TestCase):
    def test_fast_forward_preserves_work_and_rejects_edits_or_feature_branch(self):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);source=base/'source';install=base/'install';source.mkdir()
            def git(root,*args):
                return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True)
            git(source,'init','-b','main')
            git(source,'config','user.email','fixture@example.test');git(source,'config','user.name','Fixture')
            (source/'app.txt').write_text('old')
            git(source,'add','.');git(source,'commit','-m','old')
            subprocess.run(['git','clone',str(source),str(install)],check=True,capture_output=True)
            git(install,'remote','set-url','origin','https://github.com/'+updater.REPO+'.git')
            (install/'my-work.txt').write_text('keep')
            (source/'app.txt').write_text('new');git(source,'commit','-am','new')
            real_git=updater.git
            def local_git(root,*args):
                if args and args[0]=='fetch':args=('fetch',str(source),'main:refs/remotes/origin/main')
                return real_git(root,*args)
            with patch.object(updater,'git',side_effect=local_git):
                self.assertTrue(updater.git_install(install))
                self.assertEqual((install/'app.txt').read_text(),'new')
                self.assertEqual((install/'my-work.txt').read_text(),'keep')
                self.assertFalse(updater.git_install(install))
                (install/'app.txt').write_text('my edit')
                with self.assertRaisesRegex(updater.UpdateError,'edits'):updater.git_install(install)
                git(install,'checkout','--','app.txt');git(install,'checkout','-b','codex/fixture')
                with self.assertRaisesRegex(updater.UpdateError,'main branch'):updater.git_install(install)
                git(install,'checkout','main')
                (source/'collision.txt').write_text('release file')
                git(source,'add','collision.txt');git(source,'commit','-m','new release file')
                (install/'collision.txt').write_text('local experiment')
                with self.assertRaises(updater.RecoveryError):updater.git_install(install)
                self.assertEqual((install/'collision.txt').read_text(),'local experiment')


if __name__=='__main__':unittest.main()
