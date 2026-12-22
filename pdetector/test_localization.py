"""Translation coverage, scientific terminology, interpolation and HTTP contracts."""
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import unittest
from urllib.request import urlopen
from urllib.error import HTTPError
from .config import RANGES

ROOT=Path(__file__).resolve().parent


def messages():
    source=(ROOT/'i18n.js').read_text(encoding='utf-8')
    return json.loads(source.split('const messages=')[1].split(';\nlet locale=')[0])


class LocalizationTests(unittest.TestCase):
    def test_static_labels_and_accessible_names_have_reviewed_translations(self):
        catalog=messages();found=[]
        class Labels(HTMLParser):
            def handle_starttag(self,tag,attrs):
                for key,value in attrs:
                    if key in ('data-i18n','data-i18n-aria-label'):found.append(value)
        Labels().feed((ROOT/'web.html').read_text(encoding='utf-8'))
        self.assertGreater(len(found),140)
        self.assertEqual(set(found)-catalog.keys(),set())
        self.assertTrue(all(catalog[key].strip() for key in found))

    def test_translations_preserve_interpolation_fields_and_scientific_units(self):
        pattern=r'\{([A-Za-z_][A-Za-z_0-9]*)\}'
        for english,chinese in messages().items():
            with self.subTest(message=english):
                self.assertEqual(sorted(re.findall(pattern,english)),sorted(re.findall(pattern,chinese)))
                for unit in ('µm','µA','cm⁻³','m⁻³','MV/m','W/m²/K','m/s','10⁻¹⁰ A'):
                    if unit in english:self.assertIn(unit,chinese)
                self.assertNotIn('\ufffd',chinese)

    def test_dynamic_captions_and_parameter_names_have_catalog_entries(self):
        source=(ROOT/'app.js').read_text(encoding='utf-8');catalog=messages()
        captions=re.findall(r"(?:\bt|\bh|\bblock|\bshowOutput)\('([^'\n]*)'",source)
        captions+=re.findall(r"(?:xlabel|ylabel|name):'([A-Za-z][^'\n]*)'",source)
        feature_block=source.split('const featureNames={')[1].split('};')[0]
        features=dict(re.findall(r"(\w+):'([^']*)'",feature_block))
        self.assertEqual(set(features),set(RANGES))
        captions+=list(features.values())
        self.assertEqual(set(captions)-catalog.keys(),set())

    @unittest.skipUnless(shutil.which('node'),'Node is optional for browser-runtime unit checks')
    def test_runtime_switching_interpolation_and_progress_use_the_same_locale(self):
        script=r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const intl=require('./pdetector/i18n.js');
intl.setLocale('zh-CN');
assert.equal(intl.t('Maximum point error'),'最大单点相对误差');
assert.equal(intl.t('Physics {index}',{index:6}),'物理仿真 6');
assert.equal(intl.t('{low} to {high}',{low:1.1,high:1.3}),'1.1 至 1.3');
assert.throws(()=>intl.setLocale('unreviewed-language'));
assert.equal(intl.t('{reason}',{reason:'<user text>'}),'<user text>');
const source=fs.readFileSync('./pdetector/app.js','utf8');
const progress=source.slice(source.indexOf('function progressText(value)'),source.indexOf('function renderStatus()'));
const context={intl,t:(...args)=>intl.t(...args),statusLabel:s=>intl.t(s.replaceAll('_',' '))};
vm.createContext(context);vm.runInContext(progress,context);
assert.equal(context.progressText('Physics: 85 V / converged'),'物理仿真：85 V / 已收敛');
assert.equal(context.progressText('Dataset val: 4/10'),'数据集 验证集：4/10');
assert.equal(context.progressText('PINN calibration start 2/5'),'PINN 标定起点 2/5');
intl.setLocale('en');
assert.equal(intl.t('Maximum point error'),'Maximum point error');
assert.equal(context.progressText('Physics: 85 V / converged'),'Physics: 85 V / converged');
console.log('locale runtime contracts passed');
"""
        result=subprocess.run(['node','-e',script],cwd=ROOT.parent,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)

    def test_html_loads_both_locales_and_does_not_depend_on_external_translation(self):
        source=(ROOT/'web.html').read_text(encoding='utf-8')
        self.assertIn('id="language-select"',source)
        self.assertIn('data-locale="zh-CN"',source)
        self.assertIn('data-locale="en"',source)
        self.assertIn('<script src="/i18n.js"></script><script src="/app.js"></script>',source)
        self.assertNotIn('<script src="https://',source)

    @unittest.skipUnless(shutil.which('node'),'Node is optional for browser-runtime unit checks')
    def test_sidebar_buttons_select_one_global_language_and_persist_it(self):
        script=r"""
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const intl=require('./pdetector/i18n.js');
const source=fs.readFileSync('./pdetector/app.js','utf8');
const buttonSource=source.slice(source.indexOf('function updateLanguageButtons('),source.indexOf('function progressText('));
const buttons=['en','zh-CN'].map(locale=>({dataset:{locale},setAttribute(key,value){this[key]=value}}));
const report={},storage={};
const context={intl,document:{documentElement:{},querySelectorAll:()=>buttons},
 t:(...args)=>intl.t(...args),$:()=>report,localStorage:{setItem:(key,value)=>storage[key]=value},
 translateDOM(){},navigate(){},updateModelSummary(){},renderStatus(){},currentView:'simulator',catalog:{},lastRendered:null};
vm.createContext(context);vm.runInContext(buttonSource,context);
for(const language of ['zh-CN','en','zh-CN']){
 context.setLanguage(language);
 assert.equal(intl.getLocale(),language);
 assert.equal(context.document.documentElement.lang,language);
 assert.equal(storage['pdetector.language'],language);
 assert.equal(report.href,'/report?lang='+encodeURIComponent(language));
 assert.equal(buttons.filter(button=>button['aria-pressed']==='true').length,1);
 assert.equal(buttons.find(button=>button['aria-pressed']==='true').dataset.locale,language);
}
assert.equal(context.document.title,'PDetector | 光电探测器设计');
"""
        result=subprocess.run(['node','-e',script],cwd=ROOT.parent,capture_output=True,text=True,encoding='utf-8')
        self.assertEqual(result.returncode,0,result.stderr)


class LocalizedHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from .server import make_server
        from .store import Store
        cls.temp=tempfile.TemporaryDirectory()
        cls.server=make_server(0,Store(cls.temp.name))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.url=f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown();cls.server.server_close();cls.server.executor.shutdown(wait=True);cls.thread.join(timeout=3);cls.temp.cleanup()

    def test_browser_assets_are_available_and_match_local_files(self):
        for name in ('i18n.js','app.js'):
            with urlopen(self.url+'/'+name,timeout=10) as response:
                self.assertEqual(response.read(),(ROOT/name).read_bytes())
                self.assertIn('javascript',response.headers['Content-Type'])

    def test_served_sidebar_has_exact_english_chinese_options(self):
        with urlopen(self.url+'/',timeout=10) as response:source=response.read().decode('utf-8')
        buttons=[]
        class LanguageButtons(HTMLParser):
            def handle_starttag(self,tag,attrs):
                attrs=dict(attrs)
                if tag=='button' and 'data-locale' in attrs:buttons.append(attrs)
        LanguageButtons().feed(source)
        self.assertEqual([b['data-locale'] for b in buttons],['en','zh-CN'])
        self.assertEqual([b['aria-pressed'] for b in buttons],['true','false'])
        self.assertIn('>English</button>',source)
        self.assertIn('>中文</button>',source)
        self.assertNotIn('>简体中文</option>',source)

    def test_report_link_selects_matching_english_or_chinese_pdf(self):
        for language,suffix in (('en',''),('zh-CN','_CN')):
            with urlopen(self.url+'/report?lang='+language,timeout=10) as response:
                self.assertEqual(response.read(),(ROOT.parent/f'output/pdf/PDetector_Framework_Implementation_Report{suffix}.pdf').read_bytes())
        with self.assertRaises(HTTPError) as error:urlopen(self.url+'/report?lang=unsupported',timeout=10)
        self.assertEqual(error.exception.code,400)


if __name__=='__main__':unittest.main()
