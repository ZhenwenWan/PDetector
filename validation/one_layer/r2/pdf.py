"""Deterministic, paginated bilingual scientific report from the common model."""
from pathlib import Path
from html import escape
import re,hashlib
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image as PILImage
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.platypus import (BaseDocTemplate,PageTemplate,Frame,Paragraph,Spacer,
    PageBreak,LongTable,TableStyle,Image,KeepTogether,CondPageBreak)
from reportlab.platypus.tableofcontents import TableOfContents
from reportlab.lib.pagesizes import A4
from .fonts import cjk_fonts
from ..run import read,ROOT

BASE=Path(__file__).parent
WIDTH=A4[0]-92
BLUE=colors.HexColor('#24567b');TEAL=colors.HexColor('#00857d')

def fonts():
    folder=Path(matplotlib.get_data_path())/'fonts/ttf';cjk=cjk_fonts()
    for alias,path in [('R2EN',folder/'DejaVuSans.ttf'),('R2ENB',folder/'DejaVuSans-Bold.ttf'),
        ('R2Mono',folder/'DejaVuSansMono.ttf'),('R2CN',cjk/'Deng.ttf'),('R2CNB',cjk/'Dengb.ttf')]:
        if alias not in pdfmetrics.getRegisteredFontNames():pdfmetrics.registerFont(TTFont(alias,str(path)))
    for name in ('R2EN','R2CN'):
        pdfmetrics.registerFontFamily(name,normal=name,bold=name+'B',italic=name,boldItalic=name+'B')

def rich(value,mono=False):
    value=str(value).replace('\u2011','-').replace('\u2013','-').replace('\u2014',' - ')
    value=escape(value)
    value=re.sub(r'`([^`]+)`',r'<font name="R2Mono" size="7.6">\1</font>',value)
    value=re.sub(r'\*\*([^*]+)\*\*',r'<b>\1</b>',value)
    return value.replace('\n','<br/>')

class Doc(BaseDocTemplate):
    def __init__(self,path,lang,**kw):
        self.lang=lang;self.current='';self.bookmarks=0
        super().__init__(str(path),pagesize=A4,leftMargin=46,rightMargin=46,
            topMargin=53,bottomMargin=48,title='PDetector One-layer Scientific Validation - R2 '+lang.upper(),
            author='PDetector validation project',**kw)
        # BaseDocTemplate has its own lang default; retain our report language.
        self.lang=lang
        self.addPageTemplates(PageTemplate(id='main',frames=[Frame(46,48,WIDTH,A4[1]-101,
            leftPadding=0,rightPadding=0,topPadding=0,bottomPadding=0)],onPage=self.decorate))
    def beforeDocument(self):
        self.bookmarks=0
    def decorate(self,c,doc):
        c.saveState();c.setStrokeColor(colors.HexColor('#d6dfe7'));c.setLineWidth(.5)
        c.line(46,A4[1]-36,A4[0]-46,A4[1]-36);c.line(46,35,A4[0]-46,35)
        font='R2CN' if self.lang=='zh' else 'R2EN';c.setFont(font,7)
        c.setFillColor(colors.HexColor('#566777'))
        c.drawString(46,A4[1]-28,'PDetector | '+('单层科学验证 · 第二轮' if self.lang=='zh' else 'One-layer scientific validation | Round 2'))
        c.drawString(46,23,'合成数据 · 非真实晶圆认证' if self.lang=='zh' else 'Synthetic evidence | Not real-wafer validation')
        c.drawRightString(A4[0]-46,23,str(doc.page));c.restoreState()
    def afterFlowable(self,flowable):
        if getattr(flowable,'toc_level',None) is not None:
            self.bookmarks+=1;key='section-'+str(self.bookmarks)
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(flowable.getPlainText(),key,flowable.toc_level,False)
            self.notify('TOCEntry',(flowable.toc_level,flowable.getPlainText(),self.page,key))

def equation(latex,number):
    directory=ROOT/'tmp/validation-r2/equations';directory.mkdir(parents=True,exist_ok=True)
    file=directory/(hashlib.sha256(latex.encode()).hexdigest()[:20]+'.png')
    if not file.exists():
        fig=plt.figure(figsize=(14,1));fig.text(.01,.5,latex,fontsize=15,va='center')
        fig.savefig(file,dpi=240,bbox_inches='tight',pad_inches=.08,transparent=False,facecolor='white');plt.close(fig)
    w,h=PILImage.open(file).size;scale=min(1, (WIDTH-40)/w*240/72)
    image=Image(str(file),width=w*72/240*scale,height=h*72/240*scale)
    label=Paragraph('('+number+')',ParagraphStyle('eqnum',fontName='R2EN',fontSize=8,alignment=2))
    tab=LongTable([[image,label]],colWidths=[WIDTH-35,35]);tab.setStyle(TableStyle([
        ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0)]))
    return tab

def render(document,lang):
    from .report import text
    fonts();cn=lang=='zh';normal='R2CN' if cn else 'R2EN';bold=normal+'B'
    styles={
        'body':ParagraphStyle('body',fontName=normal,fontSize=9.6,leading=15 if cn else 14.5,
            spaceAfter=8,wordWrap='CJK' if cn else None,splitLongWords=True),
        'small':ParagraphStyle('small',fontName=normal,fontSize=8.5,leading=12.5,spaceAfter=7,wordWrap='CJK' if cn else None),
        'table':ParagraphStyle('table',fontName=normal,fontSize=7.4,leading=10.4,wordWrap='CJK' if cn else None,splitLongWords=True),
        'th':ParagraphStyle('th',fontName=bold,fontSize=7.5,leading=10.6,textColor=colors.white,wordWrap='CJK' if cn else None),
        'caption':ParagraphStyle('caption',fontName=normal,fontSize=8.8,leading=13,spaceAfter=10,wordWrap='CJK' if cn else None),
        'code':ParagraphStyle('code',fontName='R2Mono',fontSize=7.1,leading=10.5,spaceAfter=8,splitLongWords=True),
    }
    for level,size in [(1,19),(2,14),(3,11)]:
        styles['h'+str(level)]=ParagraphStyle('h'+str(level),fontName=bold,fontSize=size,
            leading=size*1.35,textColor=BLUE,spaceBefore=10,spaceAfter=12,keepWithNext=True,wordWrap='CJK' if cn else None)
    output=BASE/'reports';output.mkdir(exist_ok=True)
    path=output/('PDetector_One_Layer_Validation_Report_R2_'+('CN' if cn else 'EN')+'.pdf')
    story=[]
    story.append(Spacer(1,70))
    story.append(Paragraph('PDetector',ParagraphStyle('cover',fontName=bold,fontSize=35,leading=44,textColor=BLUE)))
    story.append(Paragraph('单层材料工作区<br/>科学验证报告 · 第二轮' if cn else 'One-layer material workspace<br/>Scientific validation report | Round 2',
        ParagraphStyle('subtitle',fontName=bold,fontSize=23,leading=34,textColor=BLUE,spaceAfter=26)))
    for line in (['方法、测试配置、定量证据与适用边界','英文与中文由同一文档模型生成','2026 年 12 月 26 日 | 审查修订版','以均质 InP 最小原型为对象；非真实晶圆认证'] if cn else
        ['Methods, test configurations, quantitative evidence and limits','English and Chinese generated from one document model','26 December 2026 | Independent-review revision','Homogeneous InP minimum prototype; not real-wafer certification']):
        story.append(Paragraph(rich(line),styles['body']))
    story.append(Spacer(1,35));story.append(Paragraph(
        '本版保留前轮证据与失败记录。新增确定性校准权重、制造预测不确定性修正、独立守恒审计与诊断；不改变冻结物理模型、数据划分及验收阈值。' if cn else
        'This revision preserves earlier evidence and failures. It adds deterministic calibration weighting, manufacturing uncertainty corrections, independent conservation audits and diagnostics while retaining frozen physics, data splits and acceptance gates.',styles['body']))
    story.append(PageBreak());story.append(Paragraph('目录' if cn else 'Contents',styles['h1']))
    toc=TableOfContents();toc.levelStyles=[ParagraphStyle('toc0',fontName=normal,fontSize=10.3,leading=17,spaceBefore=6),
        ParagraphStyle('toc1',fontName=normal,fontSize=9,leading=14,leftIndent=13,firstLineIndent=0)]
    story.append(toc);story.append(PageBreak())
    catalog={r['key']:r for r in read(BASE/'figures/catalog.json')}
    for block in document.blocks:
        kind=block['type']
        if kind=='heading':
            follows_chapter=bool(story and getattr(story[-1],'toc_level',None)==0)
            if block['new'] and story and not isinstance(story[-1],PageBreak) and not follows_chapter:story.append(PageBreak())
            p=Paragraph(rich(block[lang]),styles['h'+str(block['level'])])
            if block['level']<=2:p.toc_level=block['level']-1
            story.append(p)
        elif kind=='paragraph':story.append(Paragraph(rich(block[lang]),styles['small' if block['small'] else 'body']))
        elif kind=='equation':story.extend([equation(block['latex'],block['number']),Spacer(1,8)])
        elif kind=='code':
            for line in block['text'].splitlines():story.append(Paragraph(rich(line),styles['code']))
        elif kind=='table':
            story.append(CondPageBreak(90))
            title=('表 ' if cn else 'Table ')+block['number']+'. '+block[lang]
            p=Paragraph('<b>'+rich(title)+'</b>',styles['caption']);p.keepWithNext=True;story.append(p)
            data=[[Paragraph(rich(v),styles['th']) for v in block['headers_'+lang]]]
            data.extend([[Paragraph(rich(text(v,lang)),styles['table']) for v in row] for row in block['rows']])
            widths=block['widths'] or [WIDTH/len(data[0])]*len(data[0]);widths=[w*WIDTH/sum(widths) for w in widths]
            table=LongTable(data,colWidths=widths,repeatRows=1,hAlign='LEFT',splitByRow=1)
            commands=[('BACKGROUND',(0,0),(-1,0),BLUE),('VALIGN',(0,0),(-1,-1),'TOP'),
                ('LEFTPADDING',(0,0),(-1,-1),5),('RIGHTPADDING',(0,0),(-1,-1),5),
                ('TOPPADDING',(0,0),(-1,-1),4),('BOTTOMPADDING',(0,0),(-1,-1),4),
                ('LINEBELOW',(0,0),(-1,0),.6,BLUE),('LINEBELOW',(0,-1),(-1,-1),.4,colors.HexColor('#cdd6df'))]
            for i,row in enumerate(block['rows'],1):
                value=' '.join(str(v) for v in row)
                bg=colors.HexColor('#fff2da') if any(x in value for x in ('S33','T38','non_unique','poor_fit')) else (colors.HexColor('#f0f5f8') if i%2 else colors.white)
                commands.append(('BACKGROUND',(0,i),(-1,i),bg))
            table.setStyle(TableStyle(commands));story.extend([table,Spacer(1,15)])
        elif kind=='figure':
            if not isinstance(story[-1],PageBreak):story.append(PageBreak())
            c=catalog[block['key']];title=('图 ' if cn else 'Figure ')+str(block['number'])+'. '+c['title_'+lang]
            story.append(Paragraph(rich(title),styles['h2']))
            file=BASE/'figures'/lang/(block['key']+'.png');w,h=PILImage.open(file).size
            scale=min(WIDTH/w,540/h);story.append(Image(str(file),width=w*scale,height=h*scale))
            story.append(Spacer(1,10));story.append(Paragraph(rich(c['caption_'+lang]),styles['caption']))
            story.append(PageBreak())
    Doc(path,lang).multiBuild(story)
    print('PDF complete',lang,str(path),flush=True)
    return path
