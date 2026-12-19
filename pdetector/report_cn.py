"""Chinese counterpart of the detailed 19-section implementation report."""
import html
from pathlib import Path
import re
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,Image,PageBreak
from .report import ROOT,REPO,read,pct,figures,NAVY,TEAL,PALE,GREY

OUT=REPO/'output/pdf/PDetector_Framework_Implementation_Report_CN.pdf'
FIG=ROOT/'results/report_figures_cn'


def label(text):
    names={
        '1 / SIMULATOR':'1 / 仿真器','2 / SURROGATE':'2 / 代理模型','3 / CALIBRATOR':'3 / 校准器','4 / INVERSE DESIGN':'4 / 逆向设计',
        'Five-layer case\nNative coupled physics':'五层器件配置\n原生耦合物理',
        'Whole-device dataset\nDiscrete PINN + validation':'整器件数据集\n离散 PINN 与验证',
        'Measured I-V + knowns\nInfer unknown options':'测量 I-V 与已知量\n推断未知选项',
        'Target I-V + bounds\nPropose design options':'目标 I-V 与边界\n提出设计候选',
        'Simulator experiments -> checkpoint -> trial PINN update -> acceptance gate':'仿真实验 → 检查点 → 试验 PINN 更新 → 验证门限',
        'Persistent cases | datasets | numeric model bundles | jobs | campaigns | evidence exports':'持久化配置 | 数据集 | 数值模型包 | 任务 | 设计活动 | 证据导出',
        'Training: 25 devices':'训练：25 个器件','Held out: 8 devices':'留出：8 个器件',
        'n-layer thickness (um)':'n 层厚度 (um)','Ionization scale':'碰撞电离缩放',
        'Electrons':'电子','Holes':'空穴','Depth (um), active stack':'深度 (um)，有源层区域',
        'Depth (um), full device':'深度 (um)，完整器件','Carrier density (cm^-3)':'载流子浓度 (cm^-3)',
        'Lattice temperature (K)':'晶格温度 (K)','Reverse bias (V)':'反向偏置 (V)',
        'Current magnitude (uA)':'电流幅值 (uA)','Curve RMS':'曲线 RMS','Maximum point':'最大点误差',
        '2% RMS gate':'2% RMS 门限','5% max gate':'5% 最大误差门限','Held-out device':'留出器件编号',
        'Relative error (%)':'相对误差 (%)','Joint physics training step':'联合物理训练步数',
        'Normalized data MSE':'归一化数据均方误差','Native constraint loss':'原生物理约束损失',
        'Synthetic measurement':'合成测量','PINN fit':'PINN 拟合','Physics recheck':'物理复核',
        'PINN residual / effective sigma':'PINN 残差 / 有效标准差','Target':'目标',
        'Simulator experiment iteration':'仿真实验轮次','Retained candidate options':'保留的候选选项数',
        'Tested search pool':'搜索候选池','Retained heuristic options':'启发式保留候选',
        'Hidden synthetic target design':'隐藏的合成目标设计'}
    if text in names:return names[text]
    for pattern,prefix in [(r'Device (\d+)','器件 '),(r'Member (\d+)','成员 '),(r'Experiment (\d+)','实验 ')]:
        match=re.fullmatch(pattern,text)
        if match:return prefix+match[1]
    return text


def build():
    meta=read(ROOT/'results/pinn/metadata.json');audit=read(ROOT/'results/validation/acceptance.json')
    fit=read(ROOT/'results/validation/calibration/fit.json');campaign=read(ROOT/'results/validation/campaign/campaign.json')
    data=read(ROOT/'results/dataset/dataset.json');timing=audit['benchmark'];env=audit['environment']
    regular=next((p for p in [Path('C:/Windows/Fonts/msyh.ttc'),Path('/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc')] if p.exists()),None)
    if regular is None:raise RuntimeError('Install a Chinese TrueType font (Microsoft YaHei or Noto Sans CJK) to rebuild this PDF.')
    bold=Path('C:/Windows/Fonts/msyhbd.ttc');bold=bold if bold.exists() else regular
    pdfmetrics.registerFont(TTFont('CN',str(regular),subfontIndex=0));pdfmetrics.registerFont(TTFont('CNBold',str(bold),subfontIndex=0))
    pdfmetrics.registerFontFamily('CN',normal='CN',bold='CNBold',italic='CN',boldItalic='CNBold')
    figures(meta,audit,fit,campaign,output=FIG,translate=label,font_file=regular)
    styles={
        'body':ParagraphStyle('body',fontName='CN',fontSize=10.4,leading=17,wordWrap='CJK',spaceAfter=10,textColor=colors.HexColor(NAVY)),
        'title':ParagraphStyle('title',fontName='CNBold',fontSize=28,leading=39,wordWrap='CJK',spaceAfter=18,textColor=colors.HexColor(NAVY)),
        'h1':ParagraphStyle('h1',fontName='CNBold',fontSize=22,leading=30,wordWrap='CJK',spaceAfter=17,textColor=colors.HexColor(NAVY)),
        'h2':ParagraphStyle('h2',fontName='CNBold',fontSize=12,leading=19,wordWrap='CJK',spaceBefore=10,spaceAfter=7,textColor=colors.HexColor(TEAL)),
        'small':ParagraphStyle('small',fontName='CN',fontSize=8.6,leading=13.8,wordWrap='CJK',spaceAfter=8,textColor=colors.HexColor(GREY)),
        'cell':ParagraphStyle('cell',fontName='CN',fontSize=9,leading=14,wordWrap='CJK',textColor=colors.HexColor(NAVY)),
        'code':ParagraphStyle('code',fontName='Courier',fontSize=8,leading=12,backColor=colors.HexColor(PALE),borderPadding=9,spaceAfter=13)}
    story=[];sections=[]
    def p(text,style='body'):story.append(Paragraph(text,styles[style]))
    def section(title):
        if story:story.append(PageBreak())
        sections.append(title);p(f'{len(sections):02d} / 详细实现报告 · 中文版','small');p(title,'h1')
    def sub(title):p(title,'h2')
    def table(headers,rows,widths=None):
        cells=[[Paragraph('<b>'+html.escape(str(x))+'</b>',styles['cell']) for x in headers]]
        cells += [[Paragraph(html.escape(str(x)).replace('\n','<br/>'),styles['cell']) for x in row] for row in rows]
        obj=Table(cells,colWidths=widths or [498/len(headers)]*len(headers),repeatRows=1,hAlign='LEFT')
        obj.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor(PALE)),('VALIGN',(0,0),(-1,-1),'TOP'),
            ('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor(TEAL)),('LINEBELOW',(0,1),(-1,-1),.3,colors.HexColor('#dce5e9')),
            ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8)]))
        story.extend([obj,Spacer(1,10)])
    def pic(name,caption):
        im=Image(str(FIG/(name+'.png')));iw,ih=im.imageWidth,im.imageHeight;im.drawWidth=480;im.drawHeight=480*ih/iw
        story.append(im);p(caption,'small')
    def code(text):p(html.escape(text).replace('\n','<br/>'),'code')

    section('PDetector')
    p('面向光电探测器的闭环建模、设计与优化浏览器框架','title')
    p('详细实现与验证报告 · 中文版<br/>APD 项目 | 2026 年 12 月 19 日','small')
    p('PDetector 将四个已实现组件连接为一体：原生仿真器、物理信息神经网络代理、基于训练模型的校准器，以及可持久化的逆向设计器。当前原型采用一维五层全 InP 光电探测器。')
    table(['交付结果','实际证据'],[
        ['浏览器应用','四个工作区、持久化历史、配置保存、数值模型导入/导出与设计活动检查点。'],
        ['PINN 精度',f'25 个训练器件 / 8 个留出器件；最差曲线 RMS {pct(meta["worst_curve_rms_relative"])}；最大点误差 {pct(meta["maximum_relative"])}。'],
        ['同工作量新鲜计时',f'总加速比 {timing["speedup"]:.1f} 倍，包含模型载入；共 64 个请求偏置点。'],
        ['闭环目标匹配',f'原生仿真独立核实的 RMS 为 {pct(campaign["best_experiment"]["objective_rms"])}；记录三次实验。'],
        ['回归与证据','48 项测试通过；原始求解器源文件哈希保持一致；交付证据核查通过。']], [135,363])
    p('交付代理的范围有明确边界：仅变化两个设计选项，输出八个离散电压点，其他条件固定。校准与目标匹配使用仿真生成的合成曲线。这些结果表明数值工作流已经运行，但不建立实测器件精度、全局唯一性或全局最优性。','small')

    section('需求与交付映射')
    p('本次实现遵循用户最后澄清的目标：在 APD 下开发浏览器闭环框架，当前限制为一维五层器件，最终名称为 PDetector。早期三层工作区作为历史子任务保留；本报告描述新框架及其实际神经网络模型。')
    table(['需求组件','实现行为与证据'],[
        ['1. 仿真器','五层几何和工作条件配置；原始 APD1DSolver / Reference 后端；偏置延续、收敛状态、I-V 与深度图、配置保存/导入和结果导出。'],
        ['2. 代理模型','物理生成训练工况；整器件训练/留出划分；神经网络集成和降阶场解码器；方程、边界和端电流损失；可配置训练、验证、可视化与模型包。'],
        ['3. 校准器','由测量 I-V 和已知输入反推选定未知选项；在物理/训练边界内多初值加权拟合；给出局部秩、不确定度及独立物理复核。'],
        ['4. 逆向设计器','由目标曲线和选项边界提出候选；独立仿真实验；证据吸收；模型接受/拒绝记录；候选范围显示与可恢复的活动。'],
        ['详细 PDF','中英文实现报告、可复现生成器、独立高分辨率 PNG/SVG 图和机器可读证据。']], [100,398])
    sub('保留的模型启用标准')
    p('每条留出曲线必须同时满足 RMS 相对误差不超过 2%、最大点相对误差不超过 5%。数值分母下限为 1e-10 A；交付留出样本的电流均高于该下限，不据此宣称近零电流精度。')
    sub('已经验证的范围')
    p('按照用户给定的“实验”定义，端到端示例用原生仿真器作为实验观测源。交付代理只学习 n 层厚度与碰撞电离缩放；其他受支持的连续特征域可以通过同一管线生成数据和训练，但必须另行提供验证证据。')

    section('架构与数据归属')
    pic('architecture','四个浏览器工作区共享本地科学计算后端与持久化证据。逆向设计将真实执行的仿真实验反馈到学习管线。')
    p('标准库 HTTP 服务在 127.0.0.1:8766 提供应用。前端使用 HTML/CSS/JavaScript，包含响应式卡片、SVG 曲线、偏置/场量选择与数值预览。单个后台工作线程处理耗时任务；界面轮询进度，避免长计算阻塞交互。')
    p('每个任务有独立运行目录。目录索引记录配置、数据集、模型、任务和设计活动。模型保存基础配置、特征域、精确电压网格、标准化量、POD 基、神经参数、留出验证结果和求解器指纹。原始求解器模块未经修改而被复用。')
    sub('闭环证据约束')
    p('设计建议只有在独立原生物理求解成功后才成为实验。实验曲线和场分布先写入检查点，再进行试验训练。新模型只有通过留出误差门限才会启用；未通过的版本仍可检查，但不会替代已接受模型。')
    p('物理源文件变化使数据/模型指纹失效；固定输入变化使代理不兼容。预测请求会转回原生仿真并说明原因。校准和逆向设计要求兼容且通过验证的代理，不会悄然更换优化器使用的前向模型。')

    section('五层器件与原生物理')
    table(['层角色','厚度 (um)','掺杂 (cm^-3)'],[['p 接触层',.2,'NA = 2e17'],['p 层',.6,'NA = 1e16'],['渐变过渡层',.08,'平滑 p → n'],['n 倍增层',1.2,'ND = 1e15'],['n 衬底',100,'ND = 1e17']], [205,110,183])
    p('五层材料均为 InP。固定层角色沿用 Reference 几何、界面平滑与衬底渐变网格。网格系数 1 时有 417 个节点；仿真器支持系数 1–4，但交付代理仅对应系数 1 和固定平滑宽度。')
    p('后端联合求解静电势、电子与空穴输运、晶格温度，采用守恒有限体积离散、Scharfetter–Gummel 载流子通量与耦合 Newton 迭代，包含光生、局域场依赖碰撞电离、速度饱和和已有稳态热闭合。阳极为 0 V，阴极为正反向偏置；导出保留原生端电流符号。')
    table(['标称输入','数值'],[['光功率 / 波长','10 uW / 800 nm'],['直径 / 反射率 / 吸收系数','30 um / 0.3 / 1e6 m^-1'],['环境 / 热边界','300 K / 衬底热沉'],['反向偏置','0、20、40、60、70、75、80、85 V'],['电离缩放','1.0；已有温度表定律']], [220,278])
    p('模型仍是约化稳态局域雪崩模型，没有引入异质结能带偏移、非局域雪崩、隧穿、盖革/瞬态或外部电路动力学。更宽的可编辑参数范围不等于其中所有工况都已完成实测或网格独立性验证。','small')

    section('仿真工作流与数值行为')
    p('仿真工作区提供五层厚度、角色对应掺杂、光学/热学条件、网格和电压序列。五段层结构示意图显示当前配置；计算前可以重置、保存、导入和导出 JSON 配置。')
    p('每条曲线从零偏置开始，以不超过 5 V 的步长延续并传递上一状态。失败时递归二分，深度上限 8、最小步长 0.01 V。请求点使用原始耦合求解器，残差容差 1e-10、最多 120 次 Newton 迭代；失败尝试也保留在延续记录中。')
    pic('profiles','标称训练网格中心器件在 85 V 的原生场分布。载流子图聚焦有源层区域，温度图包含完整衬底。')
    p('默认 85 V 端电流约为 -16.9341 uA，峰值温度约为 303.042 K，与已归档五层参考结果在回归容差内一致。界面可显示电流幅值，JSON/CSV 保留有符号安培。载流子分布单位为 m^-3，层编辑器的掺杂单位为 cm^-3。')
    p('未收敛点会显式标记，电流为 null，不能作为虚构零值进入训练、校准或实验真值。界面可按偏置选择电势、载流子、晶格温度和电场分布；神经电流预测不宣称具备 Newton 收敛的物理场状态。')

    section('数据集生成与适用范围')
    pic('split','交付张量网格包含 25 个完整训练器件；8 个拉丁超立方器件作为留出样本。每个器件均保留八个偏置及完整场。')
    p('交付特征域为 n 层厚度 1.1–1.3 um、碰撞电离缩放 0.9–1.1，其他设计与工作条件固定。训练采用 5×5 张量网格，留出采用随机种子 4719 的拉丁超立方抽样。一个器件的所有偏置点始终属于同一划分，避免按电压拆分造成泄漏。')
    p(f'33 个器件全部收敛，没有排除样本。数据生成耗时 {data["seconds"]:.1f} 秒，包含原生求解和写文件。清单保存归一化特征坐标、文件名、精确配置、划分规则与源文件指纹；读取器拒绝失效或不完整的数据集。')
    p('管线支持 1–4 个连续特征，每维 3–9 个网格点、4–40 个留出器件，每次最多 250 个训练器件，以限制本机工作量。支持提出四特征训练请求，不表示已经交付经过验证的四特征模型。')
    p('当前模型直接输出八个已验证偏置。可请求其子集，但未训练电压必须由原生物理求解。连续电压响应或更宽的设计/条件域仍需后续数据、训练和验证。')

    section('离散 PINN 模型与训练')
    p('PDetector 实现离散物理信息神经降阶模型。输入为归一化设计特征，输出为八个变换端电流及完整场 POD 解码器的系数。先在训练器件上拟合二次趋势，再由两隐层 tanh 网络学习修正。交付集成含三个独立随机种子成员，每个隐层宽度为 48。')
    p('POD 仅使用训练场。电势按 87 V、载流子对数按 30、温升按 10 K 归一化。16 个模态重建四场与八偏置的堆叠向量，训练方差保留率为 0.9999999999991681；这是训练场重建质量，不是独立的神经场精度保证。')
    code('z_I = asinh(I / 1e-10 A)\nq(theta) = quadratic_trend(theta) + MLP(theta)\nfields(theta) = field_mean + coefficients(theta) @ POD_basis\nL_joint = 30 L_data + 0.03 L_physics\nL_physics = mean(four_equation_losses) + 0.2 L_BC + 0.01 L_current')
    p('解码场转换回原始求解变量，使用真实有限体积残差（含接触行）以及电流头和端通量的一致性约束。残差经 asinh 变换减轻尺度差异；边界行另加权。物理配点为首、中、末训练器件各取中间与最高偏置，共六组固定状态，并非连续随机坐标配点。')
    table(['训练阶段','交付设置'],[['数据拟合','Adam 1600 轮，学习率 0.004'],['数据细化','L-BFGS 最多 350 次迭代'],['物理/数据联合阶段','80 步 Adam，学习率 1e-5，物理权重 0.03'],['精度与执行','CPU float64；PyTorch 单线程'],['训练耗时',f'{meta["training_seconds"]:.3f} 秒，不含数据生成']], [170,328])

    section('可微物理与证据边界')
    p('自定义 PyTorch 自动微分操作在前向计算原始残差，反向将传入伴随量乘以原生稀疏 Jacobian 的转置及 asinh 导数。后端 Jacobian 采用中心有限差分；端电流导数同样扰动相邻两个面节点。梯度继续通过场解码器传至网络参数。载流子方程行尺度由相应训练目标场固定，而非作为状态函数求导。')
    p('这是通过有限体积方程进行离散求导，不是对连续坐标 PDE 导数自动微分。回归测试将完整约束的伴随方向导数与有限差分比较，相对容差 1%；该测试通过。')
    pic('training','联合阶段记录的数据损失与原生约束损失。配点在六个状态间轮转，因此相邻值不是同一固定样本残差的连续评估。')
    table(['集成成员','平均物理损失：之前','平均物理损失：之后'],[[m['member']+1,f'{m["physics_loss_before"]:.3e}',f'{m["physics_loss_after"]:.3e}'] for m in meta['physics_training']], [110,194,194])
    p('监督场拟合后，物理损失已经很小，联合阶段有两个成员的平均损失略升。约束损失确实启用且梯度经过测试，但这些记录不能证明物理微调改善泛化；需要数据损失单独训练的消融对照和更广的配点研究。')

    # REMAINING SECTIONS
    section('留出精度与模型接受标准')
    pic('heldout','实线为原生物理，虚线为 PINN 集成均值。按每个留出器件单独核查两个门限，而非只报告合并平均误差。')
    table(['留出器件','曲线 RMS 误差','最大点误差'],[[i,pct(r['rms_relative']),pct(r['maximum_relative'])] for i,r in enumerate(audit['heldout_errors'])], [150,174,174])
    p('相对误差定义为 |I_PINN − I_physics| / max(|I_physics|, 1e-10 A)，曲线 RMS 为八个偏置点相对误差平方的均值再开方。交付留出电流均高于下限；最差曲线 RMS 为 1.633%，最大点误差为 4.616%，两个约定门限均通过。')
    p('八个留出器件用于初始模型和反馈模型的接受判定，但绝不吸收进训练。将同一留出集反复用于版本选择仍会产生选择依赖；最终自适应模型需要新的独立测试集，才能无此依赖地估计泛化性能。','small')

    section('预测计时与运行保护')
    p(f'新鲜基准重新求解全部八个留出配置，再逐条独立载入模型预测相同八偏置曲线。原生总耗时 {timing["physics_seconds"]:.3f} 秒，载入与预测总耗时 {timing["prediction_seconds"]:.3f} 秒，总比值 {timing["speedup"]:.1f} 倍。两条计时路径都不含导出、数据生成或训练。')
    table(['器件','原生物理 (s)','载入与预测 (s)','加速比'],[[r['heldout_device'],f'{r["physics_seconds"]:.3f}',f'{r["prediction_seconds"]:.4f}',f'{r["speedup"]:.1f}×'] for r in timing['rows']], [60,145,160,133])
    p('这是同一台电脑上的单次墙钟观测，期间可能存在其他桌面工作，既不是服务延迟保证，也不是多次重复的统计基准。每条曲线均包含模型重建/载入，而非只测常驻模型前向计算。')
    table(['保护条件','处理行为'],[['模型缺失、无效或未通过','预测记录原因并转入物理求解'],['物理源指纹改变','要求重新生成数据和训练'],['超出特征边界','转入物理，不悄然外推'],['固定几何、材料、网格或条件改变','转入物理；使用代理需匹配的新数据集'],['电压不在已验证网格','转入物理，不作未经验证的插值'],['校准/逆向设计模型不兼容','拒绝请求并给出可操作信息']], [235,263])
    p(f'环境：Python {env["python"]}、NumPy {env["numpy"]}、SciPy {env["scipy"]}、PyTorch {env["torch"]}；Windows CPU，PyTorch 单线程。处理器：{html.escape(env["processor"])}。','small')

    section('校准器：由测量曲线推断未知选项')
    p('输入包括有符号 I-V、严格为正的绝对电流不确定度、已知配置以及明确的环境温度/波长条件。用户在训练选项中选择未知量、边界和初值，未选中的设计与工作条件保持固定。界面可载入最近仿真、交付示例、完整 JSON 或电压/电流/sigma CSV。')
    p('五组固定种子的多初值有界最小二乘拟合，全部前向评估均调用已接受的 PINN。参数按其选定边界归一化。有效 sigma 将测量不确定度与最差留出曲线 RMS 代理误差合并，以加权电流残差。')
    code('sigma_eff,i^2 = sigma_measured,i^2 + (|I_measured,i| * e_model,RMS)^2\nr_i = (I_PINN(theta)_i - I_measured,i) / sigma_eff,i\nminimize sum_i r_i^2 within selected physical/trained bounds')
    p('通过奇异值分解分析加权灵敏度矩阵，报告缩放秩、条件数、多初值近似等价解、贴近边界情况和局部协方差。秩不足或宽/等价解可标记为非唯一或仅候选。它们是局部诊断，不证明全局可辨识性。')
    p('拟合设计随后由原生仿真独立复核，分别比较代理与物理、物理与测量。若代理差异超过 2% RMS 或 5% 最大门限，结果标记为候选。优化器不会将隐藏合成真值作为额外观测。')
    table(['合成演示','结果'],[['已知 n 层厚度','1.23 um'],['隐藏的电离缩放','1.045'],['恢复的电离缩放',f'{fit["parameters"]["ionization_scale"]["value"]:.9f}'],['局部 1-sigma',f'{fit["parameters"]["ionization_scale"]["local_1sigma"]:.6f}'],['局部秩 / 状态','1 / 1；局部可识别']], [220,278])

    section('校准结果与不确定度')
    pic('calibration','PINN 拟合合成测量后，执行新的原生物理复核。右图使用测量与代理误差合成的有效标准差归一化残差。')
    table(['诊断','数值'],[['拟合设计处 PINN 对物理',f'RMS {pct(fit["model_vs_physics"]["rms_relative"])}；最大 {pct(fit["model_vs_physics"]["maximum_relative"])}'],['物理复核对测量',f'RMS {pct(fit["physics_vs_measurement"]["rms_relative"])}；最大 {pct(fit["physics_vs_measurement"]["maximum_relative"])}'],['加权卡方 / 自由度',f'{fit["chi_squared"]:.6f} / {fit["degrees_of_freedom"]}'],['校准总耗时',f'{fit["seconds"]:.3f} 秒，包含最后物理复核']], [215,283])
    p('恢复电离缩放与隐藏真值相差约 1.025%。这是受约束模型校准工作流的成功演示，不是精确参数恢复。合成测量给定 sigma 为 0.5%，但代理近似主导有效加权并移动最优点；局部 1-sigma 不覆盖所有模型形式或系统误差。')
    p('加权残差小，部分源于有效 sigma 包含留出代理 RMS。低加权卡方不能解释为真实器件一致性，也不能证明实验噪声估计正确。物理复核和有符号残差是本演示更直接的证据。')
    p('输出包含拟合配置、测量规格、拟合诊断、物理复核曲线、残差 CSV 和自包含 HTML。浏览器显示参数表、已知输入、近似替代解以及测量/PINN/物理曲线。')

    section('逆向设计器：闭环算法')
    p('设计活动由目标 I-V、RMS 容差、已知配置、选项边界与兼容的已接受模型启动，使用完整已验证电压网格。交付目标来自独立仿真，隐藏设计为 n 层 1.23 um、电离缩放 1.045；搜索只获得目标电流和边界，不获得隐藏参数。')
    p('初始池有 768 个拉丁超立方候选（种子 2026）。目标差异、集成离散度、留出 RMS 和距已观测实验的距离构成启发式保留裕量。第一轮用代理多初值有界优化提出设计并加入池中，后续交替进行目标利用与包络探索。')
    code('predicted_target_RMS <= target_tolerance + margin\nmargin = 2 * heldout_RMS + 2 * relative_ensemble_spread\n         + 0.03 * nearest_observation_distance / sqrt(feature_count)')
    table(['步骤','行为'],[['1–2','在选定/训练边界内提出候选，并用原生仿真独立求解。'],['3','先保存实验曲线、完整场与待更新检查点。'],['4–5','用累积新实验热启动训练试验 PINN；核查同一留出集。'],['6–7','只接受通过的模型，否则保留上一模型；更新候选池、范围与最佳物理核实误差。']], [65,433])
    p('试验更新使用较短热训练：300 轮 Adam、最多 120 次 L-BFGS、30 个物理步。新场投影到原有训练 POD 基；禁止吸收留出配置。即使失败也保存试验模型。')
    p('实验先于训练保存；若在求解后中断，重启可完成待更新阶段而不重复实验。也可导入完整场的当前 PDetector 仿真结果，先核查来源、固定条件、范围、电压和重复记录。保留包络是获取/筛选启发式，可能扩大；空候选集不证明全局不可行，良好匹配不证明唯一或全局最优。','small')

    section('三次实验的设计演示')
    pic('campaign','独立仿真实验与目标曲线、反馈后的候选数。初始筛选保留 266 / 768；首个优化建议使原始池增至 769。')
    table(['轮次','本次 RMS','保留数','试验最大误差','模型决策'],[[h['iteration'],pct(h['tested_rms']),h['retained_count'],pct(h['new_model_max_error']),'接受 v2' if h['updated_model_accepted'] else '拒绝，保留 v2'] for h in campaign['history']], [50,90,65,125,168])
    best=campaign['best_experiment']
    p(f'第一次独立实验达到 {pct(best["objective_rms"])} RMS，优于目标 2% 容差。对应 n 层厚度 {best["config"]["n_layer_um"]:.9f} um，电离缩放 {best["config"]["ionization_scale"]:.9f}。设计不同于隐藏目标而曲线高度接近，说明存在设计歧义，并非精确恢复真值。')
    p('第一次反馈模型通过门限，成为已接受 v2。为演示找到匹配后的持续证据收集与范围细化，又执行了两次探索实验。它们的试验代理最大误差超过 5%，因此均被拒绝，保留 v2；试验版本号不意味着已经接受。')
    p('三轮最佳核实误差保持为 0.101% RMS；后两次实验各约 1.912%、2.162% 目标 RMS。活动保存全部观测，而不是只展示最佳结果。','small')

    section('哪些选项被缩小，哪些仍有歧义')
    pic('envelope','最终保留候选使用已接受 v2。金色星号为独立仿真实验，叉号仅在事后分析中表示隐藏目标设计。')
    table(['选项','初始边界','最终保留包络'],[[('n 层厚度 (um)' if k=='n_layer_um' else '电离缩放'),' – '.join(f'{v:.6f}' for v in b),' – '.join(f'{v:.6f}' for v in campaign['latest_summary']['ranges'][k])] for k,b in campaign['options'].items()], [145,163,190])
    p('初始模型筛选保留 266 个候选，三轮反馈后分别为 220、211、209。n 层包络主要在上端收窄；电离缩放几乎覆盖原始整个区间。宽区间本身是重要结果：在当前误差裕量和搜索方法下，这条目标曲线不能唯一约束两个选项。')
    p('包络受候选采样池与启发式获取/保留逻辑限制，不是后验可信区间、同时置信域或对所有其他设计的认证排除。不同采样、更强测量或不确定度模型都可能改变它；几何与雪崩参数的相关变化可产生相似 I-V。')
    p('更有信息量的下一步是改变独立工作条件，例如第二个光功率或温度，但必须先在这些条件上构建并验证新的代理。交付模型将这些条件固定，因此当前应用正确要求新增训练后才能用于多工况设计推断。')

    section('浏览器流程与持久化交付物')
    table(['工作区','操作顺序'],[['仿真器','编辑五层 → 保存/导入配置 → 求解 → 检查 I-V、偏置场 → 导出或核查代理。'],['PINN 代理','选择特征区间 → 生成数据 → 选择数据和训练设置 → 训练 → 检查误差/损失 → 模型导入/导出。'],['校准器','载入示例或测量规格 → 选未知量与已知值 → 拟合 → 检查参数、残差、秩和物理复核。'],['逆向设计器','载入目标和边界 → 创建活动 → 求解新实验或导入已有实验 → 检查范围、历史与模型决策。'],['历史','导航或服务重启后，重新打开已完成任务与已保存证据。']], [100,398])
    p('四个工作区共享当前模型选择器，标记区分已接受与实验模型。交付模型、数据、标称配置和三实验示例自动登记。耗时任务在后台执行并提供进度；浏览器发起任务期间禁用工作流按钮。')
    p('模型 ZIP 仅含 JSON 和数值 NPZ，读取使用 allow_pickle=False，并核查文件集、解压大小、格式、成员数、网络宽度和有限数值。文件路由限制在项目工件路径；跨来源修改被拒绝，请求体大小受限。这是本地科学原型，而非已鉴权的多用户服务。')
    p('目录采用原子替换写入，并针对短暂 Windows 文件锁有限重试；浏览器测试确实在 OneDrive 工作区遇到过此问题，重试行为已有回归覆盖。服务重启将未完成任务标记中断，设计活动检查点仍可恢复。')
    p('导出含配置/结果 JSON、有符号 I-V 与残差/历史 CSV、自包含 HTML、图和可移植模型。内联预览限制长度，完整场与诊断保留在下载文件；主要编辑流程避免不必要的实现术语。')

    section('验证与接受证据')
    p('完整回归命令通过 48 项测试：33 项已有数值/工作流测试，加 15 项 PDetector 测试。新增覆盖严格五层配置、标称参考一致性、真实零偏置求解、失败处理、原生残差身份、定制梯度、数值模型往返、兼容性/回退、整器件排除、校准约束、逆向检查点、持久化与 HTTP 工件范围。')
    table(['证据组','结果'],[['原生数值回归','保留原始测试；默认五层参考一致性通过。'],['物理信息学习','原生残差一致与伴随方向梯度测试通过。'],['数据/模型约束','训练/留出不交叠、失效/范围保护、回退与导出往返通过。'],['工作流完整性','已知量锁定、待更新恢复、目录重启和瞬态文件锁重试通过。'],['端到端核查',f'{len(audit["checks"])} 项通过，含新鲜 PINN 验证和已存实验吸收。'],['源文件保留','三个原始求解器源文件 SHA256 与归档基线清单一致。']], [145,353])
    p('先前基线另记录耦合求解器 31/31 门限和五层 Reference 37/37 门限，同时保留历史一维/二维中心线电子浓度对比失败，不将其改报为通过。这些归档证据不能替代所有可编辑几何域的新鲜验证。')
    sub('明确区分不同证据')
    p('本框架的 1.633% / 4.616% PINN 误差和约 290 倍计时来自新的五层神经模型，不是早期三层 RBF 的统计结果。接受核查不宣称实测器件验证、全域网格独立性、全局参数唯一性或物理训练收益。')
    p('机器证据：pdetector/results/validation/acceptance.json；新鲜计时：benchmark.json；回归记录：pdetector/results/tests.log；简表：pdetector/results/ACCEPTANCE.md。','small')

    section('复现、源码分工与接口')
    code('.\\run_PDetector.ps1\n# Browser: http://127.0.0.1:8766\n.\\run_PDetector.ps1 verify-case\n.\\run_PDetector.ps1 test\n.\\run_PDetector.ps1 validate\n.\\run_PDetector.ps1 report\npython -m pdetector.report_cn')
    p('交付本地虚拟环境已安装 CPU 包。新环境可用 Python 3.12 并安装 pdetector/requirements.txt，PyTorch 来自官方 CPU 索引。启动器限制 BLAS/OpenMP 线程。报告生成器读取既有证据，不会重新训练或悄然改善模型；中文报告额外需要可用的中文 TrueType 字体。')
    table(['源文件','职责'],[['config.py / physics.py','严格五层配置、原生求解器集成与指纹。'],['dataset.py / constraints.py / pinn.py','整器件生成、原生自动微分、训练、保护、模型包和更新。'],['calibrator.py / inverse.py','已知/未知量拟合；持久化候选—实验—学习闭环。'],['server.py / store.py / web.html','本地 API、后台任务、持久化目录与四工作区。'],['exports.py / validation.py / report*.py','输出、证据核查与中英文报告。'],['test_framework.py / examples/','回归测试、标称配置、特征域与合成目标。']], [250,248])
    p('GET 提供配置结构、目录、任务结果、模型证据和活动状态。POST /api/jobs 支持 solve、predict、dataset、train、verify、calibrate、campaign_create、campaign_step、campaign_ingest。另有配置保存、数值模型导入接口；/files/ 提供受限路径工件，/report 提供英文 PDF。')
    p('完整命令、格式与限制见 pdetector/README.md 和中英文用户指南。dataset/train 重建初始模型；calibrate 与 inverse-create/inverse-step 复现示例。validate 默认复用计时文件，若需要重新计时，应明确移除该单一基准文件后再运行。','small')

    section('局限与技术参考')
    p('PDetector 已形成可运行的闭环数值原型，但已接受代理范围刻意保持狭窄。下一科学步骤是独立验证：实测 I-V、版本选择后的新测试集、更广工作条件、按域进行网格细化，以及控制变量的物理损失消融。新增设计偏离初始降阶流形时，可能需要增加配点或刷新场基。')
    p('不确定度仍是近似量。集成分歧不是校准后的概率分布；留出 RMS 是实用的代理误差尺度。局部协方差未纳入所有模型形式/系统误差，相关参数仍可能有歧义；候选筛选不证明全局排除或最优。相同 I-V 可对应不同物理设计。')
    p('当前仅含五个固定 InP 层角色、稳态局域雪崩与约化晶格热。异质结、隧穿、非局域电离、盖革/瞬态、电路负载与二维/三维效应均需额外研发；不宣称低于数值下限的绝对暗电流精度。')
    sub('参考文献与来源')
    p('1. APD 项目：APD1DSolver 源码与验证、Reference 五层模型及来源清单 reference/sources.json、归档基线 simulator/results/baseline/reproduction.json。这些是本实现直接使用的物理与溯源依据。','small')
    p('2. M. Raissi、P. Perdikaris、G. E. Karniadakis，Physics-informed neural networks: A deep learning framework for solving forward and inverse problems involving nonlinear partial differential equations，Journal of Computational Physics 378 (2019), 686–707。DOI：<link href="https://doi.org/10.1016/j.jcp.2018.10.045" color="#087f82">10.1016/j.jcp.2018.10.045</link>。该文为物理约束学习提供背景；PDetector 采用本报告明确说明的离散原生残差构造。','small')
    p('3. PyTorch 文档：<link href="https://docs.pytorch.org/docs/stable/autograd.html" color="#087f82">自动微分包</link>，用于定制自动微分接口；<link href="https://docs.pytorch.org/get-started/locally/" color="#087f82">官方本地安装说明</link>，用于 CPU 版本。实际依赖版本记录于 acceptance.json。','small')
    sub('证据身份')
    p('物理源指纹（原生源码、适配器与配置）：','small')
    code(audit['solver_fingerprint'][:32]+'\n'+audit['solver_fingerprint'][32:])
    p('指纹仅用于工件兼容与来源核查，本身不是科学验证结果，也不能替代数值测试和留出比较。中文版与英文版使用相同证据，不引入新的精度或物理范围声明。','small')

    OUT.parent.mkdir(parents=True,exist_ok=True)
    class Doc(SimpleDocTemplate):
        def afterFlowable(self,item):
            if isinstance(item,Paragraph) and item.style.name=='h1':
                key='chapter_'+str(self.page);self.canv.bookmarkPage(key);self.canv.addOutlineEntry(item.getPlainText(),key,0)
    def decorate(canvas,doc):
        canvas.saveState();w,h=A4;canvas.setFillColor(colors.HexColor(TEAL));canvas.rect(42,h-31,w-84,3,fill=1,stroke=0)
        canvas.setFont('CN',8);canvas.setFillColor(colors.HexColor(GREY));canvas.drawString(44,29,'PDetector | 一维五层闭环设计框架 | 2026 年 12 月 19 日')
        canvas.drawRightString(w-44,29,str(doc.page));canvas.restoreState()
    Doc(str(OUT),pagesize=A4,leftMargin=48,rightMargin=48,topMargin=49,bottomMargin=48,
        title='PDetector 框架详细实现报告（中文版）',author='APD 项目 / Codex',subject='仿真器、离散 PINN、校准器与闭环逆向设计器').build(story,onFirstPage=decorate,onLaterPages=decorate)
    from pypdf import PdfReader
    pages=len(PdfReader(OUT).pages)
    if pages!=len(sections):raise RuntimeError(f'Chinese layout overflow: {len(sections)} planned, {pages} pages')
    return OUT


if __name__=='__main__':print(build())
