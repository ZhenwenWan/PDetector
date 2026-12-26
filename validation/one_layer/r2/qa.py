"""PDF structure/glyph checks and Poppler page/contact-sheet renders for review."""
from pathlib import Path
import argparse,re,subprocess,hashlib,json
from PIL import Image,ImageDraw
from pypdf import PdfReader
from fontTools.ttLib import TTFont
import matplotlib
from .fonts import cjk_fonts
from ..run import read,write,ROOT

BASE=Path(__file__).parent

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    from .report import text as cell_text
    p=argparse.ArgumentParser();p.add_argument('--no-render',action='store_true');args=p.parse_args()
    out=ROOT/'tmp/validation-r2/pdf-review';out.mkdir(parents=True,exist_ok=True)
    blocks=read(BASE/'document_model.json');catalog=read(BASE/'figures/catalog.json');result={}
    assert len(catalog)==34 and sum(b['type']=='table' for b in blocks)==55
    allids=[f'{g}-{i}' for g,n in [('S',11),('U',8),('C',10),('F',10)] for i in range(1,n+1)]
    for lang in ('en','zh'):
        path=BASE/'reports'/('PDetector_One_Layer_Validation_Report_R2_'+('EN' if lang=='en' else 'CN')+'.pdf')
        pdf=PdfReader(path);pages=[page.extract_text() for page in pdf.pages];text='\n'.join(pages)
        compact=re.sub(r'\s','',text)
        assert '\ufffd' not in text and '\u25a0' not in text
        for sid in allids+[f'S{i:02}' for i in range(1,36)]+[f'U{i:02}' for i in range(1,33)]+[f'C{i:02}' for i in range(1,16)]+[f'V{i:02}' for i in range(1,25)]+[f'T{i}' for i in range(36,40)]:assert sid in text,sid
        inv=read(BASE/'evidence/inventory.json')
        for key in ('model_sha256','dataset_sha256','solver_fingerprint'):assert inv[key] in compact,key
        figs=re.findall(r'(?:Figure |图 )(\d+)\.',text)
        assert sorted(map(int,figs))==list(range(1,35)),figs
        headings=['Method and algorithm','Test case configuration and criteria','Quantitative results and interpretation','Validation conclusion and limits'] if lang=='en' else ['方法与算法','测试案例配置与标准','定量结果与解释','验证结论与限制']
        for chapter in range(1,5):
            for section,heading in enumerate(headings,1):assert f'{chapter}.{section}'+heading.replace(' ','') in compact
        source=[]
        for block in blocks:
            if block['type'] in ('heading','paragraph'):source.append(block[lang])
            elif block['type']=='table':
                source.extend(block['headers_'+lang]);source.append(block[lang])
                source.extend(cell_text(v,lang) for row in block['rows'] for v in row)
        if lang=='zh':faces=[cjk_fonts()/'Deng.ttf',cjk_fonts()/'Dengb.ttf']
        else:faces=[Path(matplotlib.get_data_path())/'fonts/ttf'/s for s in ('DejaVuSans.ttf','DejaVuSans-Bold.ttf')]
        chars={ord(c) for s in source for c in s if not c.isspace()}
        for face in faces:
            cmap=TTFont(face).getBestCmap();missing=sorted(chars-set(cmap))
            assert not missing,(str(face),missing)
        (out/(lang+'-extracted.txt')).write_text(text,encoding='utf-8')
        figure_pages=[i+1 for i,t in enumerate(pages) if re.search(r'(?:Figure |图 )\d+\.',t)]
        sparse_pages=[i+1 for i,t in enumerate(pages) if len(t)<160 and i+1 not in figure_pages]
        # A heading-only page is a layout defect, not deliberate padding.
        assert not sparse_pages,sparse_pages
        result[lang]={'pdf':path.relative_to(ROOT).as_posix(),'sha256':sha(path),'bytes':path.stat().st_size,
            'pages':len(pages),'figures':len(figs),'tables':55,'review_ids':len(allids),
            'glyphs_checked':len(chars),'sparse_nonfigure_pages':sparse_pages,'figure_pages':figure_pages}
        if not args.no_render:
            # A new PDF can have fewer pages; never count stale old render files.
            folder=out/(lang+'-'+sha(path)[:10]);folder.mkdir(exist_ok=True)
            subprocess.run(['pdftoppm','-scale-to','1100','-png',str(path),str(folder/'page')],check=True)
            files=sorted(folder.glob('page-*.png'));assert len(files)==len(pages)
            for start in range(0,len(files),12):
                sheet=Image.new('RGB',(1800,3400),'white');draw=ImageDraw.Draw(sheet)
                for i,file in enumerate(files[start:start+12]):
                    im=Image.open(file);im.thumbnail((590,815));x=i%3*600;y=i//3*850
                    sheet.paste(im,(x,y+25));draw.text((x+10,y+5),f'{lang} page {start+i+1}',fill='black')
                sheet.save(out/(lang+f'-contact-{start:03}.jpg'),quality=92)
            result[lang]['rendered_pages']=len(files)
            result[lang]['page_render_directory']=folder.relative_to(ROOT).as_posix()
        print(lang,result[lang],flush=True)
    write(BASE/'pdf_checks.json',{'scope':'Automated text, identifiers, glyph coverage and render inventory; visual interpretation is recorded separately.',**result})

if __name__=='__main__':main()
