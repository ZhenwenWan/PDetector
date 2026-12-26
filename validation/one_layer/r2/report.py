"""One bilingual document model -> Markdown and independently rendered R2 PDFs."""
from pathlib import Path
import json,math,hashlib,subprocess,re
import numpy as np
from pdetector.pinn import load,errors
from pdetector.workspaces import currents
from ..run import read,write,ROOT,MODEL,DATA
from . import methods
from .resolutions import ROWS,write_resolution

BASE=Path(__file__).parent;R1=BASE.parent/'evidence';E=BASE/'evidence'
def f(x,n=5):
    if x is None:return '-'
    if isinstance(x,str):return x
    if isinstance(x,(bool,np.bool_)):return 'Yes' if x else 'No'
    if not np.isfinite(x):return '-'
    return f'{x:.{n}g}'
def pct(x,n=5):return f(x*100,n)
def compact(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'))
def pair(en,zh):return {'en':en,'zh':zh}

def prose_spacing(s):
    # Natural English around quantities; preserve scientific notation and API names.
    s=re.sub(r'\b([A-Za-z]{2,})(?=\d)',lambda m:m[0] if m[0] in ('log','expm','float','int','uint') else m[0]+' ',s)
    s=re.sub(r'(?<=\d)(?=(?:cases|devices|tests|calls|points|heads|members|seeds|rounds)\b)',' ',s)
    return s

class Document:
    def __init__(self):self.blocks=[];self.chapter=0;self.table_number={};self.figures=0;self.equations={}
    def h(self,en,zh,level=1,new=False):self.blocks.append({'type':'heading','en':en,'zh':zh,'level':level,'new':new})
    def p(self,en,zh,small=False):self.blocks.append({'type':'paragraph','en':prose_spacing(en),'zh':zh,'small':small})
    def eq(self,latex):
        self.equations[self.chapter]=self.equations.get(self.chapter,0)+1
        self.blocks.append({'type':'equation','latex':latex,'number':f'{self.chapter}.{self.equations[self.chapter]}'})
    def table(self,en,zh,headers,zhheaders,rows,widths=None):
        self.table_number[self.chapter]=self.table_number.get(self.chapter,0)+1
        self.blocks.append({'type':'table','en':en,'zh':zh,'number':f'{self.chapter}.{self.table_number[self.chapter]}',
            'headers_en':headers,'headers_zh':zhheaders,'rows':rows,'widths':widths})
    def figure(self,key):
        self.figures+=1;self.blocks.append({'type':'figure','key':key,'number':self.figures})
    def method(self,source):
        for item in source:
            if item[0]=='p':self.p(item[1],item[2])
            elif item[0]=='h':self.h(item[1],item[2],3)
            else:self.eq(item[1])
    def part(self,n,en,zh):self.h(f'{self.chapter}.{n} {en}',f'{self.chapter}.{n} {zh}',2,new=True)
    def conclusion(self,rows):self.table('Validation conclusions and reasons','验证结论及依据',['Claim','Conclusion','Why / limit'],['验证主张','结论','依据/限制'],rows,[110,90,303])

def build_document():
    d=Document();model=load(MODEL);sim=read(R1/'simulator/metrics.json');sur=read(R1/'surrogate/metrics.json');cal=read(E/'calibrator/metrics.json')
    d.h('Executive scope and acceptance','评审范围与验收摘要',1,True)
    d.p('R2 substantially rebuilds the report around a consistent method → configuration → quantitative interpretation → conclusion structure. The implementation is the homogeneous one-layer InP material prototype in PDetector. This is synthetic verification, not real-wafer validation, avalanche-junction APD qualification, a growth-process model, or evidence of manufacturing yield/cost/productivity gains.',
        'R2 按统一的“方法→配置→定量解释→结论”结构实质重建报告。被测实现为 PDetector 的均质单层 InP 材料原型。本报告是合成验证，不是真实晶圆验证、雪崩结 APD 认证、生长工艺模型，也不是制造良率、成本或生产率收益的证据。')
    d.table('Evidence and current acceptance','证据与当前验收',['Area','Preserved / new evidence','Decision'],['领域','保留/新增证据','结论'],[
        [pair('Simulator','仿真器'),pair('R1:35 configs,183/184 biases; R2:183 independent profile audits,4 fresh configs,3 S33 trace meshes.','R1：35 配置、183/184 偏压收敛；R2：183 场独立审计、4 新配置、3 种 S33 追踪网格。'),pair('Conditional domain; S33 and fresh T38 failures retained.','有条件适用域；保留 S33 与新增 T38 失败。')],
        [pair('AI Surrogate','AI 代理模型'),pair('Frozen 25/6/6 split and 32 unseen devices;24 fresh component diagnostics.','冻结 25/6/6 划分及 32 未见器件；24 个新组件诊断。'),pair('Narrow-domain current gates pass; no calibrated ensemble or Newton-field claim.','狭窄域电流阈值通过；不宣称集成已校准或场牛顿收敛。')],
        [pair('Calibrator','校准器'),pair('15 saved independent observations replayed;3 same-observation repeats;CSV/robust/poor-fit checks.','回放 15 组保存的独立观测；3 组同观测复测；CSV/稳健/差拟合检查。'),pair('Initial-dependent weighting fixed;11 locally identified,4 nonunique; co-flags separate.','修复初值依赖权重；11 局部可辨识、4 不唯一；共存标记分开。')],
        [pair('Inverse Designer','逆向设计器'),pair('54 replay wafers plus48 fresh noncanceling/oracle diagnostic wafers;102 verified proposals.','54 回放晶圆及 48 个新不抵消/真偏差基准诊断晶圆；102 个复核建议。'),pair('Learning demonstrated in selected synthetic settings; no universal superiority.','仅在选定合成设置展示学习；不宣称普遍优越性。')],
        [pair('Software','软件'),pair('140 full regressions;15 affected tests;actual PowerShell launcher and bilingual desktop browser.','140 项完整回归；15 项受影响测试；实际 PowerShell 启动器及双语桌面浏览器。'),pair('Application commit b9d1253 passed local tests and both CI jobs.','应用提交 b9d1253 通过本地测试及两项 CI 任务。')],
    ],[90,230,183])
    d.p('Release meaning is a controlled engineering demonstration within stated domains. S33 weak-cooling high-bias failure and T38 cold high-doping illuminated initialization failure are supported negative results, not successes. Original evidence, native solver sources, frozen model/dataset and gates remain unchanged. PDF values are rounded; linked raw configuration/measurement files preserve full precision.',
        '发布含义是在声明域内开展受控工程演示。S33 弱散热高偏压失败和 T38 冷态高掺杂光照初始化失败属于有证据的负结果，不是成功。原始证据、原生求解器源码、冻结模型/数据集及阈值均未改变。PDF 数值做显示舍入；关联原始配置/测量文件保留完整精度。')
    d.figure('workflow')

    # CHAPTER 1
    d.chapter=1;d.h('1 Simulator','1 仿真器',1,True);d.part(1,'Method and algorithm','方法与算法');d.method(methods.SIMULATOR)
    d.part(2,'Test case configuration and criteria','测试案例配置与标准')
    d.p('The three linked R1 tables together define each distinct case. All cases share workspace=one_layer, material={}, avalanche=False, ionization_scale=1 and ionization_law=quay_temperature_table (inactive), electron/hole saturation speeds68000/49000 m/s, and base mesh_factor=1. The lifetime multiplier scales both SRH lifetimes. Exact voltage lists are printed, not just point counts. Additional meshes are separately identified.',
        '以下三张关联 R1 表共同定义每个不同案例。所有案例共有 workspace=one_layer、material={}、avalanche=False、ionization_scale=1、ionization_law=quay_temperature_table（不生效）、电子/空穴饱和速度 68000/49000 m/s、基础 mesh_factor=1。寿命倍率同时缩放两个 SRH 寿命。打印完整偏压列表而非仅点数，额外网格单独标识。')
    d.table('Case purposes','案例目的',['IDs','Purpose / reference'],['编号','目的/参考'],[
        ['S01-S04',pair('n-type dark unsaturated independent closed form','n 型暗态未饱和，独立闭式参考')],['S05-S08',pair('Same n-type contrast with saturation','相同 n 型条件的饱和对照')],['S09-S12',pair('p-type dark unsaturated independent closed form','p 型暗态未饱和，独立闭式参考')],['S13-S16',pair('Same p-type contrast with saturation','相同 p 型条件的饱和对照')],['S17-S28',pair('Mixed/boundary illumination, photon and continuity conservation','混合/边界光照、光子与连续性守恒')],['S29-S34',pair('Both-fixed/right-fixed/Robin electrothermal boundaries; S33 failure retained','两端定温/右端定温/Robin 电热边界；保留 S33 失败')],['S35',pair('Post-R1-discovery weak-cooling subgrid through0.5 V; S33 unchanged','R1 发现限制后加入的弱散热至 0.5 V 子网格；S33 不变')]], [75,428])
    d.table('R1 electrical and geometry settings','R1 电学与几何设置',['ID','n/p','L µm','D µm','N cm⁻³','μ scale','T K','Sat?'],['编号','n/p','L µm','D µm','N cm⁻³','μ 倍率','T K','饱和?'],[[r['id'],r['config']['doping_type'],f(r['config']['thickness_um']),f(r['config']['diameter_um']),f(r['config']['doping_cm3']),f(r['config']['mobility_scale']),f(r['config']['ambient_K']),f(r['config']['saturation'])] for r in sim],[35,30,45,45,95,65,58,50])
    d.table('R1 optical and lifetime settings','R1 光学及寿命设置',['ID','P W','λ nm','α m⁻¹','Reflectance','τ scale'],['编号','P W','λ nm','α m⁻¹','反射率','τ 倍率'],[[r['id'],f(r['config']['optical_power_W']),f(r['config']['wavelength_nm']),f(r['config']['absorption_m_inv']),f(r['config']['reflectance']),f(r['config']['lifetime_scale'])] for r in sim],[40,100,65,110,100,68])
    d.table('R1 thermal and exact voltage settings','R1 热学及完整偏压设置',['ID','Isothermal','Thermal mode','h W/(m² K)','Requested V'],['编号','等温','热边界模式','h W/(m² K)','请求偏压 V'],[[r['id'],f(r['config']['isothermal']),r['config']['thermal_option'],f(r['config']['heat_transfer_W_m2K']),compact(r['config']['voltages_V'])] for r in sim],[35,62,110,92,204])
    fresh=read(E/'simulator/supplementary_cases.json');first=[r for r in fresh if r['mesh_factor']==1]
    d.table('Preregistered fresh diagnostic settings','预注册新增诊断设置',['ID','n/p;L;D','N cm⁻³;μ','Thermal mode;h','Sat;bias V'],['编号','n/p;L;D','N cm⁻³;μ','热模式;h','饱和;偏压 V'],[[r['id'],f"{r['config']['doping_type']};{f(r['config']['thickness_um'])};{f(r['config']['diameter_um'])}",f"{f(r['config']['doping_cm3'])};{f(r['config']['mobility_scale'])}",f"{r['config']['thermal_option']};{f(r['config']['heat_transfer_W_m2K'])}",f"{f(r['config']['saturation'])};{compact(r['config']['voltages_V'])}"] for r in first],[35,85,110,125,148])
    d.p('Fresh cases otherwise use the complete one-layer defaults printed in Chapter2:300 K,1e-8 W,650 nm,alpha1e6 m⁻¹,R0.3,lifetime scale1. T36/T37/T38 are nonisothermal; T39 is isothermal. T36/T37/T39 use meshes1/2/4; T38 uses mesh1. Two dark S06 clones use meshes2/4. These added cases are separate from the frozen R1 matrix; failed cases are not replaced.',
        '新增案例其余设置采用第二章打印的完整单层默认值：300 K、1e-8 W、650 nm、吸收系数 1e6 m⁻¹、反射率 0.3、寿命倍率 1。T36/T37/T38 非等温，T39 等温。T36/T37/T39 使用网格 1/2/4，T38 使用网格 1；两个暗态 S06 副本使用网格 2/4。新增案例与冻结 R1 矩阵分开，失败案例不替换。')
    d.table('Unchanged scientific criteria','未改变的科学标准',['Quantity','Criterion'],['量','标准'],[
        [pair('Native solve','原生求解'),'max scaled residual<=1e-8; finite positive carriers'],[pair('Dark analytic current','暗态解析电流'),'relative<=1e-6 above1e-10 A; otherwise absolute<=1e-12 A'],[pair('Dark fields','暗态场'),'carrier relative<=1e-5; potential<=1e-6 V; T<=1e-8 K'],[pair('Continuity','连续性'),'strict particle-floor defect<=1e-5'],[pair('Photon accounting','光子核算'),'relative defect<=1e-11'],[pair('Coupled heat','耦合热'),'relative defect<=1e-4; power floor1e-12 W; isothermal excluded'],[pair('Last-two-grid difference','最后两网格差异'),'curve RMS<=1%; potential<=.01 V; carrier log10 RMS<=.05 decade; T<=.1 K; full grid must converge']], [130,373])
    d.part(3,'Quantitative results and interpretation','定量结果与解释')
    ind=read(E/'simulator/independent_conservation.json');byid={r['id']:[p for p in ind['points'] if p['id']==r['id']] for r in sim}
    d.p(f"The35-case R1 matrix has183/184 requested base biases converged. The largest dark analytical relative error is{max(r['current_error']['maximum_relative'] for r in sim if r['kind']=='dark_analytic'):.6g}. The fully independent R2 reconstruction gives strict continuity maximum{ind['strict_max']:.6g}, photon defect{ind['photon_max']:.6g}, and coupled-heat defect{ind['heat_max']:.6g}; each stays below its predeclared gate. Failed states never enter these maxima.",
        f"R1 的 35 配置基础矩阵有 183/184 个请求偏压收敛；暗态解析最大相对误差为 {max(r['current_error']['maximum_relative'] for r in sim if r['kind']=='dark_analytic'):.6g}。完全独立的 R2 重建给出严格连续性最大值 {ind['strict_max']:.6g}、光子偏差 {ind['photon_max']:.6g}、耦合热偏差 {ind['heat_max']:.6g}，均低于预声明阈值。失败状态不计入这些最大值。")
    d.table('Every R1 case: status and independent balances','每个 R1 案例：状态与独立平衡',['ID','Conv/req','Max residual','Strict continuity','Photon defect','Heat defect','Peak K'],['编号','收敛/请求','最大残差','严格连续性','光子偏差','热偏差','最高 K'],[[r['id'],f"{sum(p['status']=='converged' for p in r['points'])}/{len(r['points'])}",f(r['maximum_residual']),f(max(x['particle_floor_relative'] for x in byid[r['id']])),f(max(x['photon_relative'] for x in byid[r['id']])),f(max((x['heat_relative'] for x in byid[r['id']] if x['heat_relative'] is not None),default=None)),f(max(x['peak_temperature_K'] for x in byid[r['id']]),6)] for r in sim],[35,52,80,96,80,80,60])
    mesh=read(R1/'simulator/meshes.json');mrows=[]
    for r in mesh:
        if not r['passed']:mrows.append([r['id'],'failed','-','-','-','-']);continue
        a,b=r['comparisons'];ratio=lambda v,w:f(v/w) if w else '-'
        mrows.append([r['id'],pct(b['current']['rms_relative']),ratio(a['current']['rms_relative'],b['current']['rms_relative']),ratio(a['fields']['potential_max_V'],b['fields']['potential_max_V']),ratio(a['fields']['carrier_log10_rms'],b['fields']['carrier_log10_rms']),ratio(a['fields']['temperature_max_K'],b['fields']['temperature_max_K'])])
    d.table('Observed mesh ratios','观察到的网格比值',['ID','Fine I RMS %','I ratio','φ ratio','Carrier ratio','T ratio'],['编号','细网格 I RMS %','I 比','φ 比','载流子比','T 比'],mrows,[40,103,90,90,90,90])
    d.p('Ratios divide the81→162 difference by the162→324 difference; spacings are L/80,L/161,L/323 rather than exactly halved. Ratios near4 are consistent with second-order behavior in these cases, but do not establish an asymptotic order. S21 current ratio differs from4 and no order is forced. The S33 full-grid comparison fails on every mesh, while S35 verifies the lower-bias weak-cooling subgrid.',
        '比值为 81→162 差异除以 162→324 差异；网格间距为 L/80、L/161、L/323，并非严格折半。这些案例接近 4 的比值与二阶行为一致，但不能确立渐近阶。S21 电流比值偏离 4，不强加阶数。S33 完整偏压比较在各网格均失败；S35 验证较低偏压的弱散热子网格。')
    trace=read(E/'simulator/S33_trace_summary.json')
    d.table('S33 traced stopping evidence','S33 追踪停止证据',['Mesh','Last converged V','Peak K','T-bound rejections','Final reason'],['网格','最后收敛 V','最高 K','温度边界拒绝数','最终原因'],[[r['mesh_factor'],f(r['last_converged_V'],10),f(r['last_converged_peak_K'],10),r['temperature_rejections'],r['final_reason']] for r in trace],[40,100,95,100,168])
    d.p('The trace now directly supports proximity to the448 K admissibility ceiling. The final message remains a Newton-iteration limit, not a thermodynamic nonexistence theorem. Native source and tolerances were not altered to force convergence. Instrumentation timings are not performance benchmarks.',
        '追踪现在直接支持接近 448 K 允许温度上限这一判断。最终消息仍为牛顿迭代上限，而非热力学不存在定理。未改变原生源码或容差来强求收敛。追踪计时不作为性能基准。')
    d.table('Fresh diagnostic outcomes including failures','新增诊断结果（包含失败）',['ID','Mesh','Conv/req','Max peak K','Conservation','Failed V'],['编号','网格','收敛/请求','最高 K','守恒','失败 V'],[[r['id'],r['mesh_factor'],f"{len(r['points'])-len(r['failed_biases_V'])}/{len(r['points'])}",f(max((p['peak_temperature_K'] for p in r['points'] if p['status']=='converged'),default=None),7),f(r['conservation_passed']) if r['balances'] else '-',compact(r['failed_biases_V'])] for r in fresh],[45,45,60,90,80,183])
    d.p('T38 fails at the initial zero-bias solve with a singular coupled Jacobian, so all five requested points remain null. Exploratory controls isolate the illuminated cold high-doping initialization: dark and lower-doping controls converge; isothermal still fails. At initialization, two minority-carrier equation rows have zero finite-difference sensitivity in their own log-carrier block under large optical forcing; structural sparsity rank remains full. This supports a numerical sensitivity-cancellation/conditioning diagnosis, not absence of a physical solution. Recovery would change the fingerprinted setup/solver and requires separate requalification; it is not silently added to a frozen-model validation round.',
        'T38 在初始零偏压求解处出现耦合雅可比奇异，因此五个请求点均保留为空。探索性对照定位到冷态高掺杂光照初始化：暗态及较低掺杂收敛，等温仍失败。大光源项下，初始两个少数载流子方程行在自身对数载流子块中的有限差分灵敏度为零，但稀疏结构秩仍满秩。这支持数值灵敏度相消/条件性诊断，不代表物理解不存在。恢复方案会改变带指纹的设置/求解流程，需要另行认证，不能悄然加入冻结模型验证。')
    gains=read(E/'derived/photo_gain_diagnostics.json')
    d.table('Photon/current ratios at the last requested bias','最后请求偏压的光子/电流比',['ID','V','Abs photons/s','Total ratio','Incremental gain','τ/transit scale'],['编号','V','吸收光子/秒','总比值','增量增益','寿命/渡越尺度'],[[r['id'],f(r['bias_V']),f(r['absorbed_photons_s']),f(r['terminal_ratio_abs']),f(r['incremental_photo_gain_abs']),f(r['lifetime_transit_scale'])] for r in gains],[40,35,110,105,110,103])
    d.p('The very large total-current/photon ratios include dark conduction in a doped biased slab. They must not be interpreted as quantum efficiency or avalanche gain. Incremental gain subtracts the independent dark analytic current. The mobility/lifetime transit expression is only a scale estimate: contact reservoirs, diffusion, injection and recombination can change it. Tiny differences at weak illumination can approach cancellation precision. No gain threshold is invented.',
        '掺杂且有偏压的材料中，极大的总电流/光子比包含暗态传导，不能解释为量子效率或雪崩增益。增量增益扣除独立暗态解析电流。迁移率/寿命渡越表达式仅是尺度估计，接触库、扩散、注入和复合均可改变它；弱光下的微小差值可能接近相消精度。不编造增益验收阈值。')
    for key in ('dark_reference','thermal_boundaries','thermal_extension','conservation','meshes'):d.figure(key)
    d.part(4,'Validation conclusion and limits','验证结论与限制')
    d.conclusion([
        [pair('Dark homogeneous isothermal reference','均质暗态等温参考'),pair('Validated on stated cases','在所列案例验证'),pair('Independent formula, n/p and saturation contrasts; added dark meshes2/4 pass.','独立公式、n/p 及饱和对照；额外暗态网格 2/4 通过。')],
        [pair('Illuminated conservation and selected thermal states','光照守恒及选定热状态'),pair('Validated for converged samples','对收敛样本验证'),pair('183 independent R1 balances; fresh p-type/geometry cases extend finite coverage.','183 个 R1 独立平衡；新增 p 型/几何案例扩展有限覆盖。')],
        [pair('Weak-cooling high bias and T38','弱散热高偏压及 T38'),pair('Not supported','不支持'),pair('S33 reaches near448 K then fails; T38 optical initialization is numerically singular. Failures retained.','S33 接近 448 K 后失败；T38 光照初始化数值奇异。均保留失败。')],
        [pair('Arbitrary UI combinations, avalanche, external heat, real wafers','任意界面组合、雪崩、外加热、真实晶圆'),pair('Not validated','未验证'),pair('Finite matrix; frozen prototype lacks a qualified process/wafer model. No range-wide inference.','有限矩阵；冻结原型没有认证工艺/晶圆模型，不可推断全范围。')],
    ])

    # CHAPTER 2
    d.chapter=2;d.h('2 AI Surrogate','2 AI 代理模型',1,True);d.part(1,'Method and algorithm','方法与算法');d.method(methods.SURROGATE);d.figure('architecture')
    d.part(2,'Test case configuration and criteria','测试案例配置与标准')
    base=model.meta['base_config']
    d.table('Complete frozen base configuration','完整冻结基础配置',['Input','Actual value'],['输入','实际值'],[[k,compact(v) if isinstance(v,(dict,list)) else f(v)] for k,v in base.items()],[180,323])
    d.p('Only doping_cm3 and mobility_scale vary in U01-U32 and V01-V24. Fixed biases are0,0.1,0.2,0.3,0.4,0.5 V; n-type,10 µm thickness,20 µm diameter,300 K,1e-8 W,650 nm,alpha1e6 m⁻¹,R0.3,mesh81,isothermal,saturated. The broad Simulator inputs do not expand this trained domain.',
        'U01-U32、V01-V24 仅改变 doping_cm3 与 mobility_scale。固定偏压为 0、0.1、0.2、0.3、0.4、0.5 V；n 型、厚 10 µm、直径 20 µm、300 K、1e-8 W、650 nm、吸收系数 1e6 m⁻¹、反射率 0.3、81 网格、等温及饱和输运。更宽的仿真器输入不扩大该训练域。')
    d.table('All frozen unseen device settings','全部冻结未见器件设置',['ID','N cm⁻³','μ scale','Unit N','Unit μ'],['编号','N cm⁻³','μ 倍率','N 单位坐标','μ 单位坐标'],[[r['id'],f(r['config']['doping_cm3'],9),f(r['config']['mobility_scale'],9),f(model.unit(r['config'])[0],9),f(model.unit(r['config'])[1],9)] for r in sur],[45,135,110,105,108])
    guards=read(R1/'surrogate/guards.json')
    d.table('All incompatible/OOD probes','全部不兼容/域外探针',['Changed input','Guard reason','Returned engine'],['改变输入','保护原因','返回引擎'],[[compact(r['change']),r['reason'],r['fallback_engine']] for r in guards],[140,285,78])
    d.table('Current and field criteria','电流及场标准',['Quantity','Unchanged threshold / role'],['量','原定阈值/作用'],[
        [pair('Every current curve','每条电流曲线'),'RMS<=2%; maximum point<=5%; denominator floor1e-10 A'],[pair('Decoded field discrepancy','解码场偏差'),'max potential<=.01 V; carrier log10 RMS<=.05 decade; max T<=.1 K'],[pair('Decoded native residual','解码原生残差'),pair('Diagnostic only; not a claim of passing Newton1e-8.','仅诊断，不宣称通过牛顿 1e-8。')],[pair('Uncertainty','不确定性'),pair('Report empirical hits; no calibrated95% gate.','报告经验命中数；无已校准 95% 阈值。')],[pair('Fresh diagnostic','新增诊断'),pair('24 disjoint seed261327 devices; no production selection or gate retuning.','24 个互斥种子 261327 器件；不选择生产模型或重调阈值。')]], [150,353])
    d.part(3,'Quantitative results and interpretation','定量结果与解释')
    dataset=read(DATA);splitrows=[]
    for key in ('train','val','test'):
        refs=[];preds=[]
        for r in dataset[key]:
            curve=read(DATA.parent/r['file']);refs.append(currents(curve));preds.append(model.predict_units([r['features']])[0][0])
        er=[errors(a,b) for a,b in zip(refs,preds)]
        splitrows.append([key,len(er),pct(max(x['rms_relative'] for x in er)),pct(max(x['maximum_relative'] for x in er)),pair('Training' if key=='train' else 'Validation gate' if key=='val' else 'Original final test','训练' if key=='train' else '验证阈值' if key=='val' else '原始最终测试')])
    splitrows.append(['new U01-U32',32,pct(max(x['rms_relative'] for x in sur)),pct(max(x['maximum_relative'] for x in sur)),pair('Frozen final audit only','仅冻结最终审计')])
    d.table('Split benchmarks with whole-device separation','按完整器件隔离的划分基准',['Split','Devices','Worst RMS %','Worst point %','Role'],['划分','器件数','最差 RMS %','最大逐点 %','作用'],splitrows,[110,55,95,100,143])
    d.table('Every unseen current result','每个未见电流结果',['ID','RMS %','Max %','Global NRMSE %','Abs max A','Zero abs A'],['编号','RMS %','最大 %','全曲线 NRMSE %','最大绝对 A','零点绝对 A'],[[r['id'],pct(r['rms_relative']),pct(r['maximum_relative']),pct(r['global_nrmse']),f(r['absolute_max_A']),f(r['zero_bias_absolute_A'])] for r in sur],[40,70,70,113,105,105])
    d.table('Every unseen field, residual and coverage result','每个未见场、残差及覆盖率结果',['ID','Max φ V','Carrier log10 RMS','Max T K','Native residual','Face spread %','2σ hits/6'],['编号','最大 φ V','载流子 log10 RMS','最大 T K','原生残差','面电流差 %','2σ 命中/6'],[[r['id'],f(r['fields']['potential_max_V']),f(r['fields']['carrier_log10_rms']),f(r['fields']['temperature_max_K']),f(r['reconstructed_native_max_residual']),pct(r['field_current_spread_floor_max']),int(round(r['ensemble_2sigma_coverage_fraction']*6))] for r in sur],[35,79,100,63,90,81,55])
    summary=read(R1/'summary.json')['surrogate']
    d.p(f"All32 cases pass current and field-discrepancy gates. Worst current RMS is{pct(max(x['rms_relative'] for x in sur),7)}%, maximum point{pct(max(x['maximum_relative'] for x in sur),7)}%; median RMS{pct(np.median([x['rms_relative'] for x in sur]),7)}%. Yet reconstructed native residual reaches{f(max(x['reconstructed_native_max_residual'] for x in sur),7)}, far above1e-8. Small decoded error must not be presented as a fresh converged PDE solution. Ensemble two-sigma hits are{sum(round(x['ensemble_2sigma_coverage_fraction']*6) for x in sur)}/192; device biases are correlated.",
        f"32 个案例均通过电流和场偏差阈值。最差电流 RMS 为 {pct(max(x['rms_relative'] for x in sur),7)}%，最大逐点误差 {pct(max(x['maximum_relative'] for x in sur),7)}%，RMS 中位数 {pct(np.median([x['rms_relative'] for x in sur]),7)}%。但重建原生残差达到 {f(max(x['reconstructed_native_max_residual'] for x in sur),7)}，远高于 1e-8。不能把解码小误差表示为新运行的收敛偏微分方程解。集成两倍标准差命中 {sum(round(x['ensemble_2sigma_coverage_fraction']*6) for x in sur)}/192，同一器件的偏压点相关。")
    d.table('Explicit R1 timing scopes','明确的 R1 计时范围',['Measurement','Value','Scope'],['测量','数值','范围'],[
        [pair('ZIP model load','ZIP 模型加载'),f(summary['cold_load_seconds']*1000,7)+' ms',pair('One local load; excludes Python/Torch startup','一次本地加载；不含 Python/Torch 启动')],[pair('Warm median single-device call','预热后单器件调用中位数'),f(np.median([r['warm_inference_seconds'] for r in sur])*1000,6)+' ms',pair('50 calls/case including validate/guard overhead','每例 50 次，含 validate/guard 开销')],[pair('Fresh native median curve','新原生完整曲线中位数'),f(np.median([r['fresh_solver_seconds'] for r in sur]),6)+' s',pair('Complete six-bias curve, same case','同一案例完整六偏压曲线')],[pair('Median paired compute ratio','配对计算比中位数'),f(summary['median_warm_speedup'],6),pair('Machine-local compute, not productivity','仅本机计算，不代表生产率')]], [170,100,233])
    freshsur=read(E/'surrogate/metrics.json');field=read(E/'derived/surrogate_field_diagnostics.json')
    d.table('Fresh diagnostic model comparison','新增诊断模型比较',['Model','Worst RMS %','Worst point %','Max native residual'],['模型','最差 RMS %','最大逐点 %','最大原生残差'],[[k,pct(max(r['metrics'][k]['rms_relative'] for r in freshsur)),pct(max(r['metrics'][k]['maximum_relative'] for r in freshsur)),f(max(r['models'][k]['native_unrescaled_max_residual'] for r in field))] for k in ('released','polynomial_only','pure_data')],[130,120,120,133])
    d.table('Every fresh diagnostic current RMS','每个新增诊断电流 RMS',['ID','N cm⁻³','μ','Released %','Polynomial %','Pure data %'],['编号','N cm⁻³','μ','已发布 %','多项式 %','纯数据 %'],[[r['id'],f(r['config']['doping_cm3'],8),f(r['config']['mobility_scale'],8),*[pct(r['metrics'][k]['rms_relative']) for k in ('released','polynomial_only','pure_data')]] for r in freshsur],[38,115,90,85,90,85])
    d.p('The isolated pure-data clone slightly outperforms the released model on current error in this fresh seed, while the stored polynomial is already highly accurate in this narrow box. Field residuals are separately tabulated. This does not establish a general superiority ranking or a physics-loss benefit. Different compute budgets, one small fresh sample and a smooth near-bilinear response prevent a causal performance claim; the production bundle remains unchanged.',
        '在该新增种子的电流误差上，隔离纯数据副本略优于已发布模型；保存的多项式在狭窄盒内已非常准确。场残差另行列表。这不能确立一般优劣排序或物理损失收益。计算预算不同、仅一个小规模新样本及平滑近双线性响应均不支持因果性能结论；生产包保持不变。')
    for key in ('surrogate_domain','surrogate_heatmap','surrogate_fields','surrogate_timing_coverage','ablation'):d.figure(key)
    d.part(4,'Validation conclusion and limits','验证结论与限制')
    d.conclusion([
        [pair('Frozen narrow-domain currents','冻结狭窄域电流'),pair('Validated','已验证'),pair('32 disjoint frozen cases meet unchanged2%/5%; original split/guard provenance is checked.','32 个互斥冻结案例满足原定 2%/5%，并检查原始划分/保护来源。')],[pair('Decoded fields','解码场'),pair('Approximate only','仅为近似'),pair('Small discrepancies coexist with residuals above Newton tolerance; native rechecks remain necessary.','小偏差与高于牛顿容差的残差并存，仍须原生复核。')],[pair('Ensemble confidence or physics-term advantage','集成置信度或物理项优势'),pair('Not established','未建立'),pair('54.2% empirical ensemble coverage; fresh diagnostics do not show a consistent current benefit.','集成经验覆盖率 54.2%；新增诊断未显示一致电流收益。')],[pair('Wider conditions/materials or productivity','更宽条件/材料或生产率'),pair('Not validated','未验证'),pair('Seven probes fall back to physics; no expanded training domain or engineering economics evidence.','七个探针回退物理；没有扩展训练域或工程经济证据。')]])

    # CHAPTER 3
    d.chapter=3;d.h('3 Calibrator','3 校准器',1,True);d.part(1,'Method and algorithm','方法与算法');d.method(methods.CALIBRATOR)
    d.part(2,'Test case configuration and criteria','测试案例配置与标准')
    d.p('Fifteen independent hidden-device measurements from R1 are replayed verbatim, seed261227. Noise levels0%,0.5%,1% each contain two single-unknown cases, two independent two-unknown cases with different initial fractions, and one two-unknown case with noisy independent mobility sigma0.002. Different-initial-fraction fixture groups use different devices; only the separately listed C01/C13/C15 repeats hold observations fixed. Zero-noise measurements add no noise but retain1e-10 A instrument uncertainty.',
        '逐字回放 R1 的 15 组独立隐藏器件测量，种子 261227。在 0%、0.5%、1% 噪声下，各有两个单未知参数案例、两个初始比例不同但器件独立的双未知参数案例，以及一个附带独立含噪迁移率测量（标准差 0.002）的双未知参数案例。不同初始比例组使用不同器件；只有另表的 C01/C13/C15 复测固定观测。零噪声不加入噪声，但仍保留 1e-10 A 仪器不确定性。')
    specs={r['id']:read(E/f"calibrator/{r['id']}/measurement.json") for r in cal}
    rows=[]
    for r in cal:
        s=specs[r['id']];names=r['unknowns'];initial=[(u['initial']-u['bounds'][0])/(u['bounds'][1]-u['bounds'][0]) for u in s['unknowns']];prior=s.get('priors',{}).get('mobility_scale')
        rows.append([r['id'],'N' if names==['doping_cm3'] else 'μ' if names==['mobility_scale'] else 'N,μ',compact([float(f(v,6)) for v in initial]),f(s['config']['doping_cm3'],8) if 'doping_cm3' not in names else 'fit',f(s['config']['mobility_scale'],8) if 'mobility_scale' not in names else 'fit',pct(r['noise']),f(prior['mean'],8)+' ±.002' if prior else '-'])
    d.table('Complete unknown/known/initial/noise/prior configuration','完整未知/已知/初值/噪声/先验配置',['ID','Unknown','Initial unit','Known N cm⁻³','Known μ','Noise %','μ prior'],['编号','未知','初始单位值','已知 N cm⁻³','已知 μ','噪声 %','μ 先验'],rows,[35,55,78,103,80,50,102])
    d.p('All fits use the complete fixed condition/base table in Chapter2 and six biases0-0.5 V. Unknown bounds are N=[9e13,1.1e14] cm⁻³ and μ=[0.9,1.1]; known N/μ above are fixed to the measurement specification. Inputs passed to fitting contain no hidden truth. The next tables print observed signed currents and supplied sigmas separately; the raw files retain full precision and source IDs.',
        '所有拟合采用第二章完整固定条件/基础表和 0-0.5 V 六个偏压。未知边界为 N=[9e13,1.1e14] cm⁻³、μ=[0.9,1.1]；上表已知 N/μ 固定为测量规格。拟合输入不含隐藏真值。以下分表列出带符号观测电流及提供的标准差；原始文件保留完整精度和来源编号。')
    biasheaders=[f'{v:g} V' for v in base['voltages_V']]
    d.table('All observed currents (µA)','全部观测电流（µA）',['ID',*biasheaders],['编号',*biasheaders],[[r['id'],*[f(v*1e6,7) for v in specs[r['id']]['current_A']]] for r in cal],[35,78,78,78,78,78,78])
    d.table('All instrument sigmas (nA)','全部仪器标准差（nA）',['ID',*biasheaders],['编号',*biasheaders],[[r['id'],*[f(v*1e9,6) for v in specs[r['id']]['sigma_A']]] for r in cal],[35,78,78,78,78,78,78])
    d.table('Calibration criteria and additional interface probes','校准标准及额外接口探针',['Test','Criterion / interpretation'],['测试','标准/解释'],[
        [pair('Noiseless single-unknown','无噪单未知参数'),'recovery error<=2%; unchanged'],[pair('Noisy/two-unknown','含噪/双未知参数'),pair('Residuals and identifiability; no forced recovery pass','残差与可辨识性；不强求参数恢复通过')],[pair('Poor fit','差拟合'),'reduced effective chi-square>9 flags rejection'],[pair('Native recheck','原生复核'),'surrogate/native RMS<=2%; max<=5%'],[pair('Same observation repeats','同观测复测'),'C01 init.85;C13 init.88;C15 init.12; identical effective weights'],[pair('Incompatible guards','不兼容保护'),'301 K;651 nm;untrained thickness unknown: all rejected'],[pair('Additional API diagnostics','额外接口诊断'),pair('CSV roundtrip;20σ outlier with linear/Huber/soft-L1;duplicated compatible observations;poor-fit injection','CSV 往返；线性/Huber/soft-L1 的 20σ 异常值；重复兼容观测；差拟合注入')]], [155,348])
    d.part(3,'Quantitative results and interpretation','定量结果与解释')
    d.table('Every fit: status, sensitivity and independent discrepancy','每个拟合：状态、灵敏度及独立偏差',['ID','Status','Rank','Cond','ρ N,μ','High ρ / ill / bound','Global NRMSE %'],['编号','状态','秩','条件数','N,μ 相关','高相关/病态/边界','全曲线 NRMSE %'],[[r['id'],r['status'],r['scaled_jacobian_rank'],f(r['condition_number']),f(r['parameter_correlation'][0][1] if len(r['unknowns'])==2 else None),f"{int(r['high_correlation'])}/{int(r['ill_conditioned'])}/{int(r['bound_limited'])}",pct(r['measurement_diagnostics']['global_nrmse'])] for r in cal],[35,90,35,65,70,105,103])
    d.table('Every fit: raw/effective and near-zero residuals','每个拟合：原始/有效及近零残差',['ID','χ² raw','χ² effective','Absolute RMS A','Zero / inst σ','Legacy RMS %'],['编号','原始 χ²','有效 χ²','绝对 RMS A','零点/仪器 σ','旧 RMS %'],[[r['id'],f(r['chi2_raw']),f(r['chi2_effective']),f(r['measurement_diagnostics']['absolute_rms_A']),f(r['measurement_diagnostics']['zero_bias'][0]['instrument_sigma_residual']),pct(r['legacy_rms'])] for r in cal],[35,83,90,112,90,93])
    for key,title_en,title_zh,scale in [('doping_cm3','Doping recovery; N in10¹⁴ cm⁻³','掺杂恢复；N 单位 10¹⁴ cm⁻³',1e14),('mobility_scale','Mobility multiplier recovery','迁移率倍率恢复',1.)]:
        rows=[]
        for r in cal:
            if key not in r['parameters']:continue
            p=r['parameters'][key];ci=p['ci95'];rows.append([r['id'],f(p['truth']/scale,8),f(p['value']/scale,8),pct(p['relative_error']),f(p['local_1sigma']/scale if p['local_1sigma'] is not None else None),f'[{f(ci[0]/scale,8)},{f(ci[1]/scale,8)}]' if ci else '-',f(p['truth_in_local95'])])
        d.table(title_en,title_zh,['ID','Truth','Recovered','Error %','Local1σ','Untruncated local95%','Truth in?'],['编号','真值','恢复','误差 %','局部 1σ','未截断局部 95%','含真值?'],rows,[35,73,73,60,77,145,40])
    repeats=read(E/'calibrator/initial_guess_repeats.json')
    d.table('True same-observation repeats','真正同观测复测',['Case','New initial','Weights identical?','Status before/after','Max curve shift A'],['案例','新初值','权重完全相同?','前/后状态','最大曲线变化 A'],[[r['source'],f(r['new_initial_fraction']),f(r['weights_identical']),r['status_before']+'/'+r['status_after'],f(r['curve_change_max_A'])] for r in repeats],[50,70,95,180,108])
    inclusion=[]
    for label,selected in [('identified',[r for r in cal if not r['non_unique']]),('non_unique',[r for r in cal if r['non_unique']])]:
        params=[p for r in selected for p in r['parameters'].values() if p['ci95']]
        inclusion.append([label,len(params),sum(p['truth_in_local95'] for p in params),pair('Descriptive only; correlated/small sample','仅描述；样本小且相关')])
    d.table('Descriptive interval inclusion, not calibrated coverage','描述性区间包含率，不是已校准覆盖率',['Group','Parameters','Truth included','Scope'],['组别','参数数','包含真值数','范围'],inclusion,[110,90,100,203])
    d.p('The initial-guess weighting defect is closed by identical saved effective sigmas. Original R1 C01 truth falls just outside its very narrow local interval; the preregistered R2 budget includes it, but a small sample of local intervals is not a coverage validation. C03-C05 retain high-correlation/conditioning warnings even when locally identified. C14 remains nonunique and now also exposes its boundary-limited fit. C05 raw chi-square is119.879 in R1 and84.0593 in R2; these large values reflect emulator discrepancy relative to a1e-10 A instrument floor, not necessarily poor physical data. Effective and raw chi-square answer different questions.',
        '同观测复测保存的有效标准差完全相同，证明初值权重缺陷已关闭。原始 R1 C01 真值略超出极窄局部区间；预注册 R2 预算包含它，但少量局部区间并非覆盖率验证。C03-C05 即使局部可辨识仍保留高相关/条件性警告。C14 仍不唯一，现也显示边界限制。C05 原始卡方在 R1 为 119.879，在 R2 为 84.0593；这些较大值反映代理误差相对于 1e-10 A 仪器下限的差异，不一定是物理数据差。有效与原始卡方回答不同问题。')
    d.p('C13 illustrates why an arbitrary relative denominator must not decide fit quality: its legacy percentage is large while global NRMSE and zero-bias standardized residual are modest; material separation still remains nonunique. Robust loss reduces parameter sensitivity to one20σ outlier but all three fits correctly remain poor_fit under the unrobustified residual check. Duplicated compatible observations test API concatenation, not independent information or new-condition accuracy.',
        'C13 说明任意相对分母不能决定拟合质量：其旧百分比很大，而全曲线 NRMSE 与零偏压标准化残差不大；材料分离仍不唯一。稳健损失降低一个 20σ 异常值对参数的影响，但三种拟合在未稳健化残差检查下仍正确标记 poor_fit。重复兼容观测仅测试接口拼接，不是独立信息或新条件精度。')
    for key in ('calibration_residuals','calibration_curves','calibration_intervals','weighting_fix','objective_iv','objective_prior','robust_checks'):d.figure(key)
    d.part(4,'Validation conclusion and limits','验证结论与限制')
    d.conclusion([
        [pair('Fixed weighting and co-flags','固定权重及共存标记'),pair('Validated','已验证'),pair('Identical weights on three fixed-observation repeats; regression tests cover floor, correlation and boundary co-flags.','三个固定观测复测权重相同；回归覆盖下限、相关性和边界共存标记。')],[pair('Single-unknown recovery and guarded fitting','单未知参数恢复及受保护拟合'),pair('Validated in tested domain','在测试域验证'),pair('Noiseless recovery meets2%; every fit independently rechecked; incompatible settings rejected.','无噪恢复满足 2%；每个拟合独立复核；拒绝不兼容设置。')],[pair('Unique two-property inference /95% coverage','唯一双属性推断/95% 覆盖率'),pair('Not established','未建立'),pair('Four cases nonunique; full-rank high-correlation cases are only locally identified; intervals approximate.','四例不唯一；满秩高相关案例仅局部可辨识；区间为近似。')],[pair('Distinct conditions, thickness and real lab data','不同条件、厚度及真实实验数据'),pair('Not validated','未验证'),pair('Frozen model supports only two features and fixed operating conditions; CSV tests are synthetic.','冻结模型仅支持两个特征和固定工作条件；CSV 测试为合成数据。')]])

    # CHAPTER 4
    d.chapter=4;d.h('4 Inverse Designer and measured closed loop','4 逆向设计器与实测闭环',1,True);d.part(1,'Method and algorithm','方法与算法');d.method(methods.FABRICATION)
    d.part(2,'Test case configuration and criteria','测试案例配置与标准')
    protocols={folder:read(E/folder/'factory_protocol.json') for folder in ('fabrication','fresh_factory')}
    allscenarios=[(folder,s) for folder,p in protocols.items() for s in p['scenarios']]
    d.table('Complete held-out factory scenarios','完整独立虚拟制造场景',['Scenario','Seed','Target N cm⁻³;μ','Bias unit','Drift/round','Scatter σ','Noise%;μ info'],['场景','种子','目标 N cm⁻³;μ','单位偏差','每轮漂移','离散 σ','噪声%;μ 信息'],[[s['id'],s['seed'],f(s['target_values'][0],8)+'; '+f(s['target_values'][1],8),compact(s['bias_unit']),compact(s['drift_unit']),compact(s['scatter_unit']),pct(s['noise'])+';'+('Yes/.002' if s['material_measurement'] else 'No')] for _,s in allscenarios],[99,55,92,64,69,64,60])
    d.table('Fixed target curves (signed µA)','固定目标曲线（带符号 µA）',['Scenario',*biasheaders],['场景',*biasheaders],[[s['id'],*[f(v*1e6,6) for v in read(E/folder/s['id']/'observable_spec.json')['target']['current_A']]] for folder,s in allscenarios],[101,67,67,67,67,67,67])
    d.table('Decision model settings, shared by policies','各策略共享的决策模型设置',['Setting','Actual value / boundary'],['设置','实际值/边界'],[
        [pair('Nominal manufacturing bounds','名义制造范围'),'N=[.92e14,1.08e14] cm⁻³;μ=[.92,1.08]'],[pair('Operating conditions','工作条件'),pair('All fixed base settings of Chapter2','第二章全部固定基础设置')],[pair('Filter prior','滤波先验'),'mean=[0,0];P0=diag(.25²,.25²)'],[pair('Assumed process standard deviations','假设过程标准差'),'scatter=[.015,.015];random-walk drift=[.01,.01]'],[pair('Instrument forecast plan','仪器预测计划'),pair('Known scenario relative noise;floor1e-10 A;independent of hidden realized material','已知场景相对噪声；下限 1e-10 A；独立于隐藏实际材料')],[pair('Budget / stopping','预算/停止'),'6 observations/policy;first2% crossing recorded;no early stop'],[pair('Random candidate seed','随机候选种子'),'factory seed+72;same first design'],[pair('Proposal verification','建议复核'),'Fresh native expected-material response;2% RMS/5% point gates'],[pair('Update eligibility','更新资格'),'identified AND not non_unique AND reduced effective chi-square<=9'],[pair('Oracle policy','真偏差基准'),pair('Fresh diagnostic only;true mean bias after shared first design;no future scatter/noise','仅新诊断；共享首轮后获知真实平均偏差；不知未来波动/噪声')]], [160,343])
    d.p('R1 scenario definitions and exogenous draws are replayed unchanged into R2; updated calibration and band semantics may change recommendations or audit fields. The fresh two-seed noncanceling protocol is deliberately small. Every policy has identical per-round exogenous process/current/mobility draws, but different nominal designs can yield different actual instrument sigma because current magnitudes differ. This is a fair experiment-budget comparison, not wall-time matching. The oracle has explicitly privileged information and is not an achievable production baseline.',
        'R1 场景定义和外生抽样不变，回放到 R2；更新后的校准及区间语义可能改变建议或审计字段。新增两种子不抵消协议刻意保持小规模。各策略逐轮过程/电流/迁移率外生抽样相同，但名义设计不同会使电流大小及实际仪器标准差不同。对比公平匹配实验预算，而非运行时间。真偏差基准享有明确额外信息，不能视为实际生产可用基线。')
    d.part(3,'Quantitative results and interpretation','定量结果与解释')
    fab=read(E/'fabrication/metrics.json');freshfab=read(E/'fresh_factory/metrics.json')
    d.table('Every policy: observed/clean outcomes and applied feedback','每种策略：实测/无噪结果及实际反馈',['Scenario / policy','Obs best %','Clean best %','Clean last %','Cal eligible','Updates applied','Later used'],['场景/策略','实测最佳 %','无噪最佳 %','无噪末轮 %','校准资格','实际更新','后续使用'],[[pair(r['scenario']+' / '+r['strategy'],r['scenario']+' / '+{'feedback':'反馈','no_feedback':'无反馈','random':'随机','oracle_bias':'真偏差基准'}[r['strategy']]),pct(r['observed_best']),pct(r['clean_best']),pct(r['clean_last']),r['calibration_accepted'],r['feedback_updates_applied'],r['later_proposals_using_applied_updates']] for r in fab+freshfab],[160,64,65,65,50,50,49])
    d.table('Feedback policy bias/property audit at last round','反馈策略末轮偏差/属性审计',['Scenario','Bias RMS unit','Inferred property RMS unit','Actual distance to chosen target unit'],['场景','偏差 RMS 单位','推断属性 RMS 单位','实际至选定目标距离单位'],[[s['id'],f(a['bias_rmse_last']),f(a['rows'][-1]['inferred_property_rmse_unit_audit_only']),f(a['rows'][-1]['realized_distance_to_chosen_target_unit_audit_only'])] for folder,s in allscenarios for a in [read(E/folder/s['id']/'feedback/audit_metrics.json')]],[150,100,120,133])
    d.p('Principal feedback reduces clean error from about4.592% to a best near0.228%, supporting real synthetic bias learning rather than measurement noise alone. The final round worsens, and random search still finds the best single observed/clean wafer in this seed. Opposite-drift initially succeeds because property effects nearly cancel; its parameter-space bias tracking is not evidence of target-error improvement. The I-V-only case rejects all six updates; its better best measured value is noise/experiment variation, not a learned bias model.',
        '主案例反馈把无噪误差从约 4.592% 降至最佳约 0.228%，支持合成偏差学习，而非仅测量噪声。末轮变差，且本种子随机搜索仍得到单片实测/无噪最佳值。反向漂移因属性效应近抵消而首轮已成功；其参数空间偏差追踪不等于目标误差改善。仅 I-V 案例拒绝全部六次更新；较好的实测历史最佳来自噪声/实验变化，而非学得偏差模型。')
    d.p('The reviewer described ambiguous feedback/no-feedback curves as byte-identical. Direct audit finds a maximum difference3.176e-13 A in both R1 and R2, from numerical optimizer-start variation; the saved bias model is unchanged. The scientifically relevant conclusion is no learning, not exact byte identity. The random principal third wafer leaves the surrogate domain in actual mobility; native physics still generates its clean curve, while calibration is bounded and its feedback is rejected. This is retained as a safety-limit example.',
        '评审称歧义案例反馈/无反馈曲线字节相同。直接审计发现 R1、R2 最大差值均为 3.176e-13 A，来自优化起点的数值变化；保存的偏差模型未改变。科学结论是没有学习，而非字节完全相同。主案例随机第三片的实际迁移率越出代理域，原生物理仍生成无噪曲线，但校准受边界限制，反馈被拒绝，保留为安全限制案例。')
    coverage=[]
    for r in fab:
        c=r['coverage'];fmtcov=lambda k:f"{c[k]['hits']}/{c[k]['points']} ({pct(c[k]['fraction'])}%)" if c[k] else '-'
        coverage.append([r['scenario']+'/'+r['strategy'],fmtcov('latent_clean_hits_rounds2_6'),fmtcov('prospective_observation_hits_rounds2_6'),fmtcov('conditional_observation_hits_rounds2_6')])
    d.table('R2 empirical two-sigma counts, rounds2-6','R2 两倍标准差经验计数，第 2-6 轮',['Scenario / policy','Latent vs clean','Prospective vs observed','Conditional vs observed'],['场景/策略','潜在对无噪','事前对实测','条件对实测'],coverage,[160,111,116,116])
    d.p('These counts compare different uncertainty objects. The prospective observation band uses the declared instrument plan before the wafer is realized; the conditional band uses supplied instrument sigma afterward. R1 latent-versus-noisy coverage is not a valid latent-coverage assessment by itself. Correlated biases, local linearization, few seeds and uncalibrated model/factory errors forbid interpreting any high percentage as certified95% coverage.',
        '这些计数对应不同不确定性对象：事前观测区间在晶圆实现前使用声明仪器计划，条件区间在观测后使用提供的仪器标准差。R1 的潜在区间对含噪值覆盖率，本身不是有效的潜在覆盖率评估。偏压相关、局部线性化、种子少及模型/制造误差未校准，使任何高百分比都不能解释为认证 95% 覆盖率。')
    for folder,s in allscenarios:
        rows=[]
        for strategy in protocols[folder]['strategies']:
            a=read(E/folder/s['id']/strategy/'audit_metrics.json')
            for r in a['rows']:rows.append([strategy,r['round'],pct(r['observed_nrmse']),pct(r['clean_nrmse']),f(r['bias_rmse_unit_audit_only']),f(r['calibration_accepted']),f(r['feedback_update_applied']),r['calibration_status']])
        d.table('All rounds: '+s['id'],'全部轮次：'+s['id'],['Policy','Round','Obs %','Clean %','Stored bias RMS','Cal?','Applied?','Status'],['策略','轮次','实测 %','无噪 %','存储偏差 RMS','校准?','应用?','状态'],rows,[77,36,55,55,85,45,50,100])
    d.p('Stored-filter bias RMS is not an oracle-decision error: the oracle policy deliberately leaves the production filter unused, while its audit-only sidecar supplies true mean bias for benchmark decisions. Non-feedback baselines likewise retain the prior by design. Property distance is audit-only and is not a unique I-V optimum criterion.',
        '存储滤波器偏差 RMS 不是基准决策误差：真偏差基准刻意不使用正式滤波器，而由仅审计附属文件为基准决策提供真实平均偏差；无反馈基线同样按设计保留先验。属性距离仅供审计，不是 I-V 唯一最优的标准。')
    ver=read(E/'proposal_verifications.json')
    d.table('All102 independent proposal verifications','全部 102 次独立建议复核',['Campaign / scenario','Policy','Round','RMS %','Max point %'],['试验/场景','策略','轮次','RMS %','最大逐点 %'],[[r['campaign']+'/'+r['scenario'],r['strategy'],r['round'],pct(r['rms_relative']),pct(r['maximum_relative'])] for r in ver],[220,90,45,74,74])
    d.p(f"All102 proposals pass the unchanged2% RMS/5% maximum gates; maxima are{pct(max(r['rms_relative'] for r in ver),7)}% and{pct(max(r['maximum_relative'] for r in ver),7)}%. This validates response-consistency screening of issued candidates, not real-wafer accuracy. Fresh noncanceling seeds show feedback improving over its initial mismatch and a privileged oracle often lowering clean error, but two seeds cannot establish sample-efficiency superiority or a universal ranking.",
        f"102 个建议均通过原定 2% RMS/5% 最大误差阈值，最大值为 {pct(max(r['rms_relative'] for r in ver),7)}% 和 {pct(max(r['maximum_relative'] for r in ver),7)}%。这验证已发候选的响应一致性筛选，不验证真实晶圆精度。新增不抵消种子中，反馈较初始失配改善，享有额外信息的基准常降低无噪误差；但两个种子不能建立样本效率优势或普遍排序。")
    for key in ('campaign_principal','campaign_opposite_drift','campaign_iv_only_ambiguous','principal_responses',
        'properties_principal','bias_principal','properties_opposite_drift','bias_opposite_drift','properties_iv_only_ambiguous','bias_iv_only_ambiguous','prediction_bands','coverage','proposal_verification','campaign_noncanceling_261328','campaign_noncanceling_261329'):d.figure(key)
    d.part(4,'Validation conclusion and limits','验证结论与限制')
    d.conclusion([
        [pair('Observable-only feedback and independent verification','仅观测反馈及独立复核'),pair('Validated','已验证'),pair('102 proposals, strict schema, same budget/draws, independent native rechecks and rollback audit.','102 个建议、严格模式、同预算/抽样、独立原生复核及回退审计。')],[pair('Bias learning in selected noncanceling synthetic cases','选定不抵消合成案例中的偏差学习'),pair('Demonstrated','已展示'),pair('Clean target error and audit-only true-bias/property metrics distinguish learning from noise.','无噪目标误差及仅审计真实偏差/属性指标区分学习与噪声。')],[pair('Universal efficiency / calibrated uncertainty','普遍效率/校准不确定性'),pair('Not established','未建立'),pair('Random wins a single R1/R2 case; two fresh seeds and correlated bands are insufficient.','随机在一个 R1/R2 案例胜出；两个新种子和相关区间不足。')],[pair('Recipe kinetics, nonlinear/spatial factory, real yield/cost','配方动力学、非线性/空间制造、真实良率/成本'),pair('Not validated','未验证'),pair('Only an additive material-bias prototype; process-to-material mapping requires real process/metrology data.','仅为加性材料偏差原型；工艺到材料映射需真实工艺/计量数据。')]])

    # APPENDICES
    d.chapter=5;d.h('Appendix A - Independent review disposition','附录 A - 独立评审处理',1,True)
    d.p('The review targets304544e, while R2 starts from e7b6a97, which already includes strict continuity/CI follow-ups. All39 findings are tracked below. Correlation is not automatically nonidentifiability; latent and noisy-observation bands need different targets; ambiguous campaigns are numerically equivalent but not byte-identical. Those review inferences are qualified rather than repeated as facts.',
        '评审针对 304544e，而 R2 从已包含严格连续性/CI 后续修改的 e7b6a97 开始。以下跟踪全部 39 项。相关性不能自动等同不可辨识；潜在与含噪观测区间需要不同对象；歧义试验数值近等价但不字节相同。对这些评审推断作出限定，不直接当成事实复述。')
    for group in ('S','U','C','F'):
        d.table('Finding resolutions: '+group,'处理结果：'+group,['ID','Disposition','Resolution / evidence'],['编号','处理','结果/证据'],[[r[0],pair(r[1],r[3]),pair(r[2]+' Evidence: '+r[5],r[4]+' 证据：'+r[5])] for r in ROWS if r[0].startswith(group+'-')],[40,115,348])
    d.h('Appendix B - Software, provenance and reproduction','附录 B - 软件、来源与复现',1,True)
    d.p('The affected15-test suite and full140-test inventory passed. The first full run failed only manifest subchecks because the manifest was generated before staged changes; that failure is retained, then corrected by staging and rebuilding the index-based manifest. Final full local run:140 tests in120.974 s. Native/five-layer behavior and Windows launcher/updater fixtures are included. Actual offline PowerShell launcher plus desktop in-app browser exercised all four modules, separate co-flags, measured feedback, accepted/applied counts, a changed next verified proposal and Chinese labels/custom-bound retention. The browser reused a delivered synthetic target/observation as an interface fixture, not evidence of fabrication gains. Mobile usability was not comprehensively tested.',
        '受影响的 15 项测试及完整 140 项清单均通过。首次完整运行只因暂存之前生成清单而未通过清单子检查；保留失败日志，暂存并重建基于索引的清单后修正。最终本地完整运行：140 项、120.974 秒，包括原生/五层行为及 Windows 启动器/更新器固定测试。实际离线 PowerShell 启动器与桌面内置浏览器验证四模块、独立共存标记、实测反馈、接受/应用计数、变化后的下一轮复核建议，以及中文标签/自定义范围保留。浏览器复用了随附合成目标/观测，仅为接口固定案例，不是制造收益证据。未全面测试移动端可用性。')
    inv=read(E/'inventory.json')
    d.table('Frozen/versioned identifiers','冻结/版本化标识',['Record','Identifier'],['记录','标识'],[
        ['R1 parent','e7b6a97455634759f560d385d861393ff20e3d8c'],['R2 protocol','c161ac3'],['Tested application','b9d125354fd3f90bbad5fc9b34dd5dd85c300d61'],['Frozen model SHA256',inv['model_sha256']],['Frozen dataset SHA256',inv['dataset_sha256']],['Frozen physics fingerprint',inv['solver_fingerprint']],['R2 protocol SHA256',inv['protocol_sha256']],['Review SHA256',inv['review_sha256']]], [145,358])
    d.p('Application CI run51985162761 passed both tests and windows-launcher for b9d1253. This report is generated after that tested application revision; final publication checks and final branch head are recorded in RELEASE_R2.md. No merge or deployment is performed. Main and the original installed checkout stay at431a89d7c37bc56fe4a8e350aa656628b86569a2.',
        '应用提交 b9d1253 的 CI 运行 51985162761 中，tests 与 windows-launcher 均成功。本报告在该已测试应用版本之后生成；最终发布检查和分支头记录于 RELEASE_R2.md。未合并或部署。main 及原安装目录保持 431a89d7c37bc56fe4a8e350aa656628b86569a2。')
    d.table('Runtime versions','运行版本',['Component','Recorded version'],['组件','记录版本'],[['Python',inv['python']],['NumPy',inv['numpy']],*list(inv['dependencies'].items())],[160,343])
    d.p('Run from repository root with Python3.12 and pdetector requirements installed. Report creation additionally needs reportlab,pypdf,fonttools,Pillow and Matplotlib. The Chinese font loader uses installed licensed Deng.ttf/Dengb.ttf on Windows; it embeds subsets and does not commit system font files. Set PDETECTOR_CJK_FONT_DIR if those TrueType faces are in a different directory. Poppler renders PDF pages for visual checks.',
        '从仓库根目录使用 Python 3.12 并安装 pdetector 依赖。报告生成还需 reportlab、pypdf、fonttools、Pillow、Matplotlib。中文字体加载器使用 Windows 已安装且获许可的 Deng.ttf/Dengb.ttf，嵌入子集，不提交系统字体文件；若路径不同，设置 PDETECTOR_CJK_FONT_DIR。使用 Poppler 渲染 PDF 页面进行视觉检查。')
    commands="""python -m pip install -r pdetector/requirements.txt
python -m pip install -r validation/one_layer/r2/report_requirements.txt
python -m validation.one_layer.r2.run
python -m validation.one_layer.r2.diagnose_t38
python -m validation.one_layer.r2.audit --inventory
python -m validation.one_layer.r2.figures
python -m validation.one_layer.r2.report
python -m pdetector test
node validation/one_layer/ui_contracts.cjs
.\\run_PDetector.ps1 --offline serve --no-browser --port 8783"""
    d.blocks.append({'type':'code','text':commands})
    d.p('Execute the sequence above in a disposable checkout of this R2 branch: the default commands regenerate its R2 evidence and reports, while the separate R1 evidence tree is read-only. For a numerical-only rerun without replacing the committed R2 tree, use run --output tmp/r2-reproduction/evidence, then audit --output tmp/r2-reproduction/evidence --inventory; the T38 exploratory controls and document builders consume the canonical tree and are omitted in that variant. reproduce_before.py imports the pinned parent calibrator directly from Git into an isolated diagnostic module without editing released files. Runtime values vary by machine; numerical histories should reproduce to floating-point tolerance. Do not tune a future model on these final devices.',
        '以上顺序须在本 R2 分支的临时检出目录执行：默认命令重建其中 R2 证据和报告，独立 R1 证据树只读。若仅复算数值且不替换已提交 R2 树，使用 run --output tmp/r2-reproduction/evidence，再执行 audit --output tmp/r2-reproduction/evidence --inventory；T38 探索对照及文档生成器读取规范目录，此变体省略它们。reproduce_before.py 直接从 Git 读取固定父版本的校准器并载入隔离诊断模块，不修改发布文件。耗时随机器变化，数值历史应在浮点容差内复现。未来模型不得针对这些最终器件调参。')
    d.h('Appendix C - Remaining work and release limits','附录 C - 剩余工作与发布限制',1,True)
    d.table('Explicit outstanding gaps','明确剩余缺口',['Gap','Why still open / next evidence'],['缺口','未关闭原因/后续证据'],[
        [pair('T38 illuminated high-doping initialization','T38 光照高掺杂初始化'),pair('Frozen numerical sources preserve model compatibility. A recovery/setup change needs a separate fingerprinted revision and full requalification; no success claimed here.','冻结数值源码以保留模型兼容性。恢复/设置变更需独立带指纹版本及完整再认证；本次不宣称成功。')],
        [pair('20-30 seed strategy comparison','20-30 种子策略比较'),pair('Only two fresh noncanceling seeds plus three original scenarios. A powered preregistered repeated-seed study is still needed.','只有两个新不抵消种子及三个原场景；仍需有统计功效的预注册重复种子研究。')],
        [pair('Calibrated predictive/parameter coverage','校准预测/参数覆盖率'),pair('Local Gaussian/ensemble approximations and correlated bias points; require independent calibration and coverage study.','局部高斯/集成近似及偏压相关；需独立校准和覆盖率研究。')],
        [pair('Distinct-condition and external-heat models','不同条件及外加热模型'),pair('Frozen surrogate has fixed conditions; replicated-condition API and native generic heat tests do not qualify a new workspace domain.','冻结代理条件固定；重复条件接口与原生通用热测试不能认证新工作区适用域。')],
        [pair('Real process-to-material-to-response loop','真实工艺到材料到响应闭环'),pair('Requires measured process recipes, wafer/metrology and response data, spatial/nonlinear models and external validation.','需要实测工艺配方、晶圆/计量及响应数据、空间/非线性模型及外部验证。')],
    ], [155,348])
    d.p('The evidence supports an inspectable synthetic engineering prototype and explicitly bounded decisions. It does not establish real manufacturing accuracy, yield, savings, profitability, a complete APD avalanche model, or a broad PIC/process platform. Collaboration with device engineers and simulation developers should begin with a small measured-data pilot and an independently defined validation protocol.',
        '证据支持可检查的合成工程原型和明确有边界的决策，不建立真实制造精度、良率、节约、盈利、完整 APD 雪崩模型或宽泛 PIC/工艺平台。器件工程师与仿真开发者的合作应从小规模实测数据试点及独立定义的验证协议开始。')
    return d

WORDS={'Yes':'是','No':'否','fit':'拟合','identified':'局部可辨识','non_unique':'不唯一','bound_limited':'受边界限制','failed':'失败','feedback':'反馈','no_feedback':'无反馈','random':'随机','oracle_bias':'真偏差基准'}
CN_CELLS={
 'max scaled residual<=1e-8; finite positive carriers':'最大缩放残差<=1e-8；载流子浓度有限且为正',
 'relative<=1e-6 above1e-10 A; otherwise absolute<=1e-12 A':'电流超过 1e-10 A 时相对误差<=1e-6；否则绝对误差<=1e-12 A',
 'carrier relative<=1e-5; potential<=1e-6 V; T<=1e-8 K':'载流子相对误差<=1e-5；电势<=1e-6 V；温度<=1e-8 K',
 'strict particle-floor defect<=1e-5':'严格粒子下限归一化偏差<=1e-5',
 'relative defect<=1e-11':'相对偏差<=1e-11',
 'relative defect<=1e-4; power floor1e-12 W; isothermal excluded':'相对偏差<=1e-4；功率分母下限 1e-12 W；不包含等温案例',
 'curve RMS<=1%; potential<=.01 V; carrier log10 RMS<=.05 decade; T<=.1 K; full grid must converge':'曲线 RMS<=1%；电势<=.01 V；载流子 log10 RMS<=.05 个数量级；温度<=.1 K；完整偏压网格须收敛',
 'RMS<=2%; maximum point<=5%; denominator floor1e-10 A':'RMS<=2%；最大逐点误差<=5%；分母下限 1e-10 A',
 'max potential<=.01 V; carrier log10 RMS<=.05 decade; max T<=.1 K':'最大电势误差<=.01 V；载流子 log10 RMS<=.05 个数量级；最大温度误差<=.1 K',
 'recovery error<=2%; unchanged':'恢复误差<=2%；阈值不变',
 'reduced effective chi-square>9 flags rejection':'有效约化卡方>9 标记拒绝',
 'surrogate/native RMS<=2%; max<=5%':'代理/原生 RMS<=2%；最大误差<=5%',
 'C01 init.85;C13 init.88;C15 init.12; identical effective weights':'C01 初值 .85；C13 初值 .88；C15 初值 .12；有效权重须完全相同',
 '301 K;651 nm;untrained thickness unknown: all rejected':'301 K；651 nm；未训练的厚度未知参数：全部拒绝',
 '6 observations/policy;first2% crossing recorded;no early stop':'每种策略 6 次观测；记录首次达到 2%；不提前停止',
 'factory seed+72;same first design':'制造种子+72；共享首轮设计',
 'Fresh native expected-material response;2% RMS/5% point gates':'重新运行期望材料的原生响应；RMS 2%/逐点 5% 阈值',
 'identified AND not non_unique AND reduced effective chi-square<=9':'局部可辨识且非不唯一，并且有效约化卡方<=9',
}
def text(value,lang):
    if isinstance(value,dict) and {'en','zh'}<=set(value):return value[lang]
    s=str(value);return CN_CELLS.get(s,WORDS.get(s,s)) if lang=='zh' else s

def markdown(document,lang):
    catalog={r['key']:r for r in read(BASE/'figures/catalog.json')};parts=[]
    parts.append('# '+('PDetector one-layer scientific validation - Round 2' if lang=='en' else 'PDetector 单层科学验证 - 第二轮'))
    for b in document.blocks:
        if b['type']=='heading':parts.append('#'*(b['level']+1)+' '+b[lang])
        elif b['type']=='paragraph':parts.append(b[lang])
        elif b['type']=='equation':parts.append('$$\n'+b['latex'].strip('$')+'\n$$\n\n('+b['number']+')')
        elif b['type']=='table':
            label=('Table ' if lang=='en' else '表 ')+b['number']+'. '+b[lang];heads=b['headers_'+lang]
            parts.append('**'+label+'**\n\n| '+' | '.join(heads)+' |\n| '+' | '.join('---' for _ in heads)+' |\n'+''.join('| '+' | '.join(text(v,lang).replace('|','/') for v in row)+' |\n' for row in b['rows']))
        elif b['type']=='figure':
            c=catalog[b['key']];parts.append(f"![{c['title_'+lang]}](figures/{lang}/{b['key']}.png)\n\n**"+('Figure ' if lang=='en' else '图 ')+str(b['number'])+'. '+c['title_'+lang]+'** '+c['caption_'+lang])
        elif b['type']=='code':parts.append('```powershell\n'+b['text']+'\n```')
    name='REPORT_R2.md' if lang=='en' else 'REPORT_R2_CN.md';(BASE/name).write_text('\n\n'.join(parts)+'\n',encoding='utf-8')

def main():
    write_resolution();document=build_document();write(BASE/'document_model.json',document.blocks)
    for lang in ('en','zh'):markdown(document,lang)
    from .pdf import render
    for lang in ('en','zh'):render(document,lang)
    print('Report figures',document.figures,'tables',sum(x['type']=='table' for x in document.blocks),flush=True)

if __name__=='__main__':main()
