"""Bilingual scientific figures derived from preserved R1 and versioned R2 evidence."""
from pathlib import Path
import json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch
from matplotlib import font_manager
from pdetector.pinn import load
from pdetector.workspaces import currents
from ..run import read,write,MODEL,ROOT
from .fonts import cjk_fonts

BASE=Path(__file__).parent;R1=BASE.parent/'evidence';E=BASE/'evidence'
BLUE='#24567b';TEAL='#00857d';AMBER='#c28620';RED='#b3443a';PURPLE='#8768a8';GRAY='#647487'
COLORS=[BLUE,TEAL,AMBER,RED,PURPLE,GRAY]
LANG='en';CATALOG=[]
def t(en,zh):return zh if LANG=='zh' else en
def save(fig,key,en,zh,caption_en,caption_zh):
    folder=BASE/'figures'/LANG;folder.mkdir(parents=True,exist_ok=True)
    fig.tight_layout(pad=1.6);fig.savefig(folder/(key+'.png'),dpi=190);plt.close(fig)
    if LANG=='en':CATALOG.append({'key':key,'title_en':en,'title_zh':zh,'caption_en':caption_en,'caption_zh':caption_zh})
def common(ax,x=None,y=None,title=None):
    if x:ax.set_xlabel(x)
    if y:ax.set_ylabel(y)
    if title:ax.set_title(title)
    ax.grid(alpha=.12)
def raw_sim(sid):return read(R1/f'simulator/raw/{sid}.json.gz')
def scenarios():return read(E/'fabrication/factory_protocol.json')['scenarios']
def name(s):return {'principal':t('Principal','主案例'),'opposite_drift':t('Opposite drift','反向漂移'),'iv_only_ambiguous':t('I-V ambiguity','仅 I-V 有歧义')}.get(s,s.replace('noncanceling_',t('Seed ','种子 ')))
def strategy(s):return {'feedback':t('Feedback','反馈闭环'),'no_feedback':t('No feedback','无反馈'),'random':t('Random','随机搜索'),'oracle_bias':t('Oracle (audit only)','真偏差基准（仅审计）')}[s]

def methods():
    fig,ax=plt.subplots(figsize=(7.5,5.6));ax.axis('off');ax.set(xlim=(0,10),ylim=(0,8))
    boxes=[(.3,6.1,'Target + feasible bounds','目标与可行边界','Signed target I-V; nominal N and mobility','带符号目标 I-V；名义掺杂与迁移率'),
        (5.5,6.1,'Inverse Designer + AI Surrogate','逆向设计器 + AI 代理模型','Screen expected responses in the trained domain','在训练域内快速筛选预期响应'),
        (5.5,4.0,'Simulator','仿真器','Independent native candidate verification','独立原生求解复核候选'),
        (5.5,1.9,'Fabrication + measurement','制造与测量','Property deviation and instrument noise are distinct','区分材料属性偏差与仪器噪声'),
        (.3,1.9,'Calibrator','校准器','Measured I-V + independent material information','实测 I-V 加独立材料信息'),
        (.3,4.,'Uncertain bias update','带不确定性的偏差更新','Eligible calibration is not always applied feedback','满足校准条件不等于已应用反馈')]
    for x,y,a,b,c,d in boxes:
        ax.add_patch(FancyBboxPatch((x,y),4.2,1.2,boxstyle='round,pad=.08',fc='#fff2dd' if y==1.9 and x>5 else '#edf5f5',ec=TEAL))
        ax.text(x+2.1,y+.86,t(a,b),ha='center',fontsize=10,fontweight='bold',color=BLUE)
        label=t(c,d)
        if LANG=='en':
            import textwrap
            label='\n'.join(textwrap.wrap(label,40))
        ax.text(x+2.1,y+.35,label,ha='center',va='center',fontsize=8.6)
    for a,b in [((4.6,6.7),(5.4,6.7)),((7.6,6.),(7.6,5.3)),((7.6,3.9),(7.6,3.2)),((5.4,2.5),(4.7,2.5)),((2.4,3.2),(2.4,3.9)),((4.6,4.7),(6.,6.))]:
        ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=12,color=BLUE))
    ax.text(5,.65,t('Response model frozen. Hidden factory truth is audit-only.','响应模型冻结；制造隐藏真值仅供审计。'),ha='center',fontsize=11,color=TEAL)
    save(fig,'workflow','A measured decision loop','实测决策闭环','Schematic, not a physical factory simulation. Four modules have distinct inputs and outputs. No measured curve is relabelled as a converged solver field.','此图为数据流示意，不是工厂物理仿真。四模块的输入输出不同，实测曲线不会被改称为收敛求解器场。')
    fig,ax=plt.subplots(figsize=(7.5,4.4));ax.axis('off');ax.set(xlim=(0,10),ylim=(0,5))
    nodes=[(.2,2.0,2.1,1.25,t('2 inputs\nunit → [-1,1]','2 个输入\n单位坐标 → [-1,1]')),(3.0,3.0,2.8,1.1,t('Degree-2 trend\n6 polynomial terms','二次趋势项\n6 个多项式基项')),(3.0,.9,2.8,1.1,t('3 residual MLPs\n2 → 32 → 32 → 22','3 个残差 MLP\n2 → 32 → 32 → 22')),(6.6,2.,3.,1.4,t('6 current heads\n16 SVD field coefficients','6 个电流输出\n16 个 SVD 场系数'))]
    for x,y,w,h,label in nodes:
        ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle='round,pad=.08',fc='#edf5f5',ec=TEAL));ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=10,color=BLUE)
    for a,b in [((2.35,2.8),(2.95,3.5)),((2.35,2.4),(2.95,1.45)),((5.85,3.5),(6.55,2.9)),((5.85,1.45),(6.55,2.4))]:ax.add_patch(FancyArrowPatch(a,b,arrowstyle='-|>',mutation_scale=12,color=BLUE))
    ax.text(5,.2,t('Tanh hidden layers; float64. Decoded fields remain approximate.','Tanh 隐藏层；float64。解码场仍为近似。'),ha='center',fontsize=10)
    save(fig,'architecture','Actual frozen surrogate architecture','冻结代理模型的实际架构','Width 32 is read from the frozen bundle, not the software default 48. A polynomial trend and residual ensemble jointly predict currents and reduced fields.','宽度 32 来自冻结模型包，而非软件默认值 48。多项式趋势与残差集成共同预测电流和降阶场。')

def simulator():
    metrics=read(R1/'simulator/metrics.json');ind=read(E/'simulator/independent_conservation.json')['points']
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.7))
    for j,sid in enumerate(('S02','S06','S10','S14')):
        row=next(x for x in metrics if x['id']==sid);raw=raw_sim(sid);v=row['config']['voltages_V'];ref=np.array(row['analytic_current_A']);native=np.array([p['current_A'] for p in raw['points']])
        axs[0].plot(v,ref*1e6,color=COLORS[j],ls='--',label=sid+t(' reference',' 参考'))
        axs[0].plot(v,native*1e6,'o',mfc='none',color=COLORS[j],ms=4)
        err=abs(native-ref)/np.maximum(abs(ref),1e-10)
        axs[1].plot(v,np.maximum(err,1e-17),'o-',color=COLORS[j],label=sid)
    common(axs[0],t('Bias (V)','偏压（V）'),t('Signed current (µA)','带符号电流（µA）'),t('Lines: reference; markers: native','线：参考解；标记：原生解'))
    axs[0].legend(fontsize=7.5)
    axs[1].set_yscale('log');axs[1].axhline(1e-6,color=RED,ls='--',label=t('Relative gate','相对误差阈值'))
    common(axs[1],t('Bias (V)','偏压（V）'),t('Floored point-relative error','带分母下限的逐点相对误差'),t('Error versus independent closed form','相对独立闭式解的误差'));axs[1].legend(fontsize=7.5)
    save(fig,'dark_reference','Independent dark reference and errors','独立暗态参考与误差','Representative n/p and unsaturated/saturated cases; symbols can overlap because the solutions agree. Zero plotted errors use a display floor of 1e-17 only. Acceptance still uses the declared absolute/relative rules.','展示 n/p 型及未饱和/饱和代表案例；解吻合时标记会重合。仅绘图时把零误差置于 1e-17，不改变声明的绝对/相对验收规则。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.8))
    for sid,label in [('S29',t('Both fixed','两端定温')),('S31',t('Right fixed','右端定温')),('S33',t('Robin h=1000','Robin h=1000'))]:
        raw=raw_sim(sid);p=next(x for x in raw['profiles'] if x is not None and x['voltage_V']==.5);x=np.array(p['x_m'])*1e6;rise=np.array(p['temperature_K'])-300
        axs[0].plot(x,rise*1e3,label=sid+' '+label)
        axs[1].plot(x,np.where(rise>0,rise,np.nan),label=sid+' '+label)
    axs[0].set_ylim(-1,60);axs[1].set_yscale('log')
    common(axs[0],t('Depth (µm)','深度（µm）'),t('Temperature rise (mK)','温升（mK）'),t('Strong-cooling detail at 0.5 V','0.5 V 强散热细节'))
    common(axs[1],t('Depth (µm)','深度（µm）'),t('Temperature rise (K)','温升（K）'),t('Same material and operating conditions','材料与工作条件相同'))
    for ax in axs:ax.legend(fontsize=7.2)
    save(fig,'thermal_boundaries','Thermal boundaries without flat-line occlusion','避免平直曲线遮挡的热边界比较','Only the boundary mode differs. Left zoom is in millikelvin and clips weak-cooling S33 intentionally; the logarithmic right panel includes all three. Zero-rise endpoints are omitted only on the log panel.','仅边界模式不同。左图以毫开尔文放大，特意不显示超出范围的弱散热 S33；右侧对数图包含三者，仅省略零温升端点。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.8))
    for sid in ('T36','T37'):
        raw=read(E/f'simulator/raw/{sid}_mesh1.json.gz');p=raw['profiles'][-1]
        axs[0].plot(np.array(p['x_m'])*1e6,p['temperature_K'],label=sid)
    axs[0].axhline(448,color=RED,ls='--',label=t('Admissibility ceiling','允许温度上限'))
    for mesh in (1,2,4):
        trace=read(E/f'simulator/S33_mesh_{mesh}_trace.json.gz')['attempts'];good=[a for a in trace if a['status']=='converged']
        axs[1].plot([a['voltage_V'] for a in good],[a['peak_temperature_K'] for a in good],'o-',ms=3,mfc='none',label=t('Mesh ','网格 ')+str(mesh))
    axs[1].axhline(448,color=RED,ls='--');axs[1].set(xlim=(.45,.54),ylim=(410,450))
    common(axs[0],t('Depth (µm)','深度（µm）'),t('Temperature (K)','温度（K）'),t('Fresh p-type / longer-slab heating','新增 p 型与较厚材料发热'))
    common(axs[1],t('Continuation bias (V)','续算偏压（V）'),t('Converged peak T (K)','收敛最高温度（K）'),t('S33 approaches 448 K','S33 接近 448 K'))
    for ax in axs:ax.legend(fontsize=7.5)
    save(fig,'thermal_extension','New heating cases and traced S33 limitation','新增发热案例与 S33 限制追踪','T36 and T37 converge with substantial heating. S33 reaches about 447.988 K at 0.533984375 V on all meshes; temperature-bound trial rejections accompany a Newton-limit stop. This is not a proof of nonexistence of an unconstrained physical solution.','T36、T37 在明显发热下收敛。S33 各网格均在 0.533984375 V 达到约 447.988 K；温度边界试探被拒绝，最终触发牛顿迭代上限。这不证明无约束物理解不存在。')
    fig,axs=plt.subplots(2,2,figsize=(7.5,6.1))
    definitions=[('particle_floor_relative',1e-5,t('Strict continuity','严格连续性')),('photon_relative',1e-11,t('Independent photons','独立光子核算')),('heat_relative',1e-4,t('Coupled heat','耦合热平衡'))]
    for ax,(key,gate,title) in zip(axs.ravel(),definitions):
        data=[r for r in ind if r[key] is not None];ax.semilogy(range(1,len(data)+1),[max(r[key]/gate,1e-16) for r in data],'o',ms=2.8,color=TEAL);ax.axhline(1,color=RED,ls='--');common(ax,t('Converged point sequence','收敛点序号'),t('Defect / declared gate','偏差/声明阈值'),title)
    ax=axs[1,1];ax.semilogy(range(1,36),[r['maximum_residual']/1e-8 for r in metrics],'o',ms=4,color=BLUE);ax.axhline(1,color=RED,ls='--');common(ax,t('Case S01-S35','案例 S01-S35'),t('Native residual / gate','原生残差/阈值'),t('Native convergence diagnostic','原生收敛诊断'))
    save(fig,'conservation','Independent residual and conservation gates','独立残差与守恒阈值','Control-volume widths and Beer-Lambert generation are reconstructed from exported coordinates/configuration. Isothermal energy closure is not evaluated. S33 failed points stay unavailable.','控制体宽度及 Beer-Lambert 产生率由导出坐标/配置独立重建；不评价等温能量闭合，S33 失败点保持不可用。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.7))
    for row in read(R1/'simulator/meshes.json'):
        if not row['passed']:continue
        for ax,key in [(axs[0],'current'),(axs[1],'carrier')]:
            values=[a['current']['rms_relative']*100 if key=='current' else a['fields']['carrier_log10_rms'] for a in row['comparisons']]
            ax.semilogy([0,1],values,'o-',label=row['id'])
    for ax in axs:ax.set_xticks([0,1],[t('81 vs 162','81 对 162'),t('162 vs 324','162 对 324')]);ax.legend(fontsize=8);ax.grid(alpha=.15)
    axs[0].set(ylabel=t('Pairwise current RMS difference (%)','两网格电流 RMS 差（%）'),title=t('Converged full-grid comparisons','全偏压收敛比较'))
    axs[1].set(ylabel=t('Carrier log10 RMS difference (decade)','载流子 log10 RMS 差（数量级）'),title=t('Common-node interpolation','共同节点插值'))
    save(fig,'meshes','Three-resolution comparison and observed refinement','三种分辨率比较及观察到的加密趋势','Differences are between successive grids, not exact-solution errors. Observed ratios are tabulated separately; three meshes alone do not prove asymptotic order. S33 is retained as a failed full-grid case.','图中为相邻网格差异，而非精确解误差。另表列出观察到的比值；三种网格不能单独证明渐近阶。S33 保留为完整偏压网格失败案例。')

def surrogate():
    model=load(MODEL);u=read(R1/'surrogate/metrics.json')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.9))
    for key,mark,label in [('train_x','s',t('Train 25','训练 25')),('val_x','D',t('Validation 6','验证 6')),('test_x','^',t('Original test 6','原始测试 6'))]:
        a=model.arrays[key];axs[0].scatter(a[:,0],a[:,1],marker=mark,s=29,facecolors='none',edgecolors=GRAY,label=label)
    xy=np.array([model.unit(r['config']) for r in u]);sc=axs[0].scatter(xy[:,0],xy[:,1],c=[r['rms_relative']*100 for r in u],s=22,cmap='viridis',label=t('New test 32','新测试 32'));fig.colorbar(sc,ax=axs[0],label=t('Curve RMS (%)','曲线 RMS（%）'))
    common(axs[0],t('Unit doping coordinate','掺杂单位坐标'),t('Unit mobility coordinate','迁移率单位坐标'),t('Whole-device split geometry','完整器件划分位置'));axs[0].legend(fontsize=7)
    axs[1].semilogy(range(1,33),[r['rms_relative']*100 for r in u],'o',label=t('Curve RMS','曲线 RMS'))
    axs[1].semilogy(range(1,33),[r['maximum_relative']*100 for r in u],'x',label=t('Maximum point','最大逐点'))
    for val,label in [(2,t('2% RMS gate','2% RMS 阈值')),(5,t('5% point gate','5% 逐点阈值'))]:axs[1].axhline(val,ls='--',label=label)
    common(axs[1],t('Unseen device U01-U32','未见器件 U01-U32'),t('Current error (%)','电流误差（%）'),t('Unchanged gates on a log scale','对数坐标下的原定阈值'));axs[1].legend(fontsize=7)
    save(fig,'surrogate_domain','Sampling geometry and current gates','采样位置与电流阈值','The 32 new test devices are disjoint from all original whole-device splits. The plot does not expand the two-feature trained domain or certify changed conditions.','32 个新测试器件与全部原始完整器件划分互斥。此图不扩大双特征训练域，也不认证变化后的工作条件。')
    point=[]
    for row in u:
        r=read(R1/f"surrogate/raw/{row['id']}.json.gz");ref=currents(r['reference']);point.append(abs(np.array(r['prediction_A'])-ref)/np.maximum(abs(ref),1e-10)*100)
    fig,ax=plt.subplots(figsize=(7.5,7.5));im=ax.imshow(point,aspect='auto',cmap='YlGnBu');ax.set_yticks(range(32),[r['id'] for r in u],fontsize=8);ax.set_xticks(range(6),model.meta['base_config']['voltages_V']);fig.colorbar(im,ax=ax,label=t('Point error (%)','逐点误差（%）'));common(ax,t('Bias (V)','偏压（V）'),t('Unseen device','未见器件'),t('All 192 final-test current errors','全部 192 个最终测试电流误差'))
    save(fig,'surrogate_heatmap','All pointwise unseen errors','全部未见逐点误差','Denominator max(abs(reference),1e-10 A). The display scale resolves errors far below the unchanged 5% maximum-point gate.','分母为 max(|参考电流|,1e-10 A)。色标用于分辨远低于原定 5% 最大逐点阈值的误差。')
    worst=max(u,key=lambda r:r['rms_relative']);r=read(R1/f"surrogate/raw/{worst['id']}.json.gz");p=r['reference']['profiles'][-1];f=np.array(r['decoded_fields'])[-1];x=np.array(p['x_m'])*1e6
    fig,axs=plt.subplots(2,2,figsize=(7.5,6.4))
    axs[0,0].plot(x,p['potential_V'],label=t('Native','原生解'));axs[0,0].plot(x,f[:,0],'--',label=t('Decoded','解码场'));axs[0,0].legend(fontsize=8)
    axs[0,1].plot(x,(f[:,0]-p['potential_V'])*1e6)
    axs[1,0].plot(x,np.log10(f[:,1]/p['electron_m3']),label=t('Electrons','电子'));axs[1,0].plot(x,np.log10(f[:,2]/p['hole_m3']),label=t('Holes','空穴'));axs[1,0].legend(fontsize=8)
    axs[1,1].semilogy(range(1,33),[r['reconstructed_native_max_residual'] for r in u],'o',ms=4);axs[1,1].axhline(1e-8,color=RED,ls='--',label=t('Native gate','原生阈值'));axs[1,1].legend(fontsize=8)
    for ax,y,title in [(axs[0,0],t('Potential (V)','电势（V）'),t('U29 at 0.5 V','U29，0.5 V')),(axs[0,1],t('Potential error (µV)','电势误差（µV）'),t('Resolved field discrepancy','放大的场偏差')),(axs[1,0],t('log10(decoded/native)','log10（解码/原生）'),t('Carrier field error','载流子场误差'))]:common(ax,t('Depth (µm)','深度（µm）'),y,title)
    common(axs[1,1],t('Unseen device','未见器件'),t('Native reconstructed residual','原生重建残差'),t('Not a Newton solution','并非牛顿法收敛解'))
    save(fig,'surrogate_fields','Small field error is not PDE convergence','小场误差不等于偏微分方程收敛','Worst current-RMS device U29 illustrates field accuracy. All decoded fields remain approximate: their unrescaled maximum residual exceeds the native convergence gate, despite small potential/carrier errors.','电流 RMS 最差的 U29 用于展示场精度。尽管电势/载流子误差很小，未重新缩放的最大残差仍高于原生收敛阈值，解码场依然只是近似。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.7));s=read(R1/'summary.json')['surrogate']
    vals=[np.median([r['fresh_solver_seconds'] for r in u])*1000,np.median([r['warm_inference_seconds'] for r in u])*1000,s['cold_load_seconds']*1000]
    axs[0].bar([t('Native','原生求解'),t('Warm','预热推断'),t('ZIP load','ZIP 加载')],vals,color=[BLUE,TEAL,AMBER]);axs[0].set_yscale('log')
    for j,v in enumerate(vals):axs[0].text(j,v*1.1,f'{v:.2f}',ha='center',fontsize=9)
    common(axs[0],None,t('Time (ms)','耗时（ms）'),t('R1 timing scopes','R1 计时范围'))
    axs[1].bar(range(1,33),[r['ensemble_2sigma_coverage_fraction']*100 for r in u],color=TEAL);axs[1].axhline(95.4,color=RED,ls='--',label=t('Gaussian nominal, not validated','高斯名义值，未验证'));axs[1].set_ylim(0,105);axs[1].legend(fontsize=7)
    common(axs[1],t('Unseen device','未见器件'),t('Points inside ±2σ (%)','±2σ 内的点（%）'),t('Ensemble coverage diagnostic','集成覆盖率诊断'))
    save(fig,'surrogate_timing_coverage','Timing and uncalibrated ensemble spread','计时与未校准集成离散程度','R1 single-machine timing separates warm inference, fresh full curves and ZIP load, excluding Python/Torch startup. Only 54.2% of 192 correlated bias points lie inside the ensemble two-sigma band.','R1 单机计时区分预热推断、新运行完整曲线与 ZIP 加载，不含 Python/Torch 启动。192 个相关偏压点中仅 54.2% 落在集成两倍标准差区间内。')
    rows=read(E/'surrogate/metrics.json');field=read(E/'derived/surrogate_field_diagnostics.json');fig,axs=plt.subplots(1,2,figsize=(7.5,4.8))
    labels=[t('Released PINN','已发布 PINN'),t('Polynomial','多项式'),t('Pure data','纯数据')]
    keys=['released','polynomial_only','pure_data'];x=np.arange(3)
    axs[0].bar(x-.16,[max(r['metrics'][k]['rms_relative']*100 for r in rows) for k in keys],.32,label=t('Worst curve RMS','最差曲线 RMS'))
    axs[0].bar(x+.16,[max(r['metrics'][k]['maximum_relative']*100 for r in rows) for k in keys],.32,label=t('Worst point','最大逐点'));axs[0].set_xticks(x,labels,rotation=12);axs[0].legend(fontsize=7)
    axs[1].bar(labels,[max(r['models'][k]['native_unrescaled_max_residual'] for r in field) for k in keys],color=[BLUE,AMBER,TEAL]);axs[1].set_yscale('log');axs[1].tick_params(axis='x',rotation=12);axs[1].axhline(1e-8,color=RED,ls='--')
    common(axs[0],None,t('Current error (%)','电流误差（%）'),t('24 fresh diagnostic devices','24 个新增诊断器件'))
    common(axs[1],None,t('Unrescaled native max residual','未重新缩放的原生最大残差'),t('Field residual diagnostic','场残差诊断'))
    save(fig,'ablation','Fresh polynomial and pure-data diagnostics','新增多项式与纯数据诊断','Same original training data and data-training settings; only the isolated pure-data clone omits physics steps. No production model is changed or selected. This finite diagnostic does not establish a causal or general accuracy benefit from the physics term.','使用相同原始训练数据与数据训练设置；隔离纯数据副本仅省略物理训练步。未替换或选择生产模型。有限诊断不能证明物理项具有因果或普遍精度收益。')

def calibration():
    cases=read(E/'calibrator/metrics.json');fits=[read(E/f"calibrator/{r['id']}/fit.json") for r in cases]
    fig,axs=plt.subplots(1,2,figsize=(7.5,6.6))
    for ax,key,title in [(axs[0],'sigma_A',t('Instrument-standardized native residual','按仪器 σ 标准化的原生残差')),(axs[1],'effective_sigma_A',t('Effective-standardized native residual','按有效 σ 标准化的原生残差'))]:
        z=np.array([(np.array(f['physics_current_A'])-f['measured_current_A'])/f[key] for f in fits]);limit=max(1,float(abs(z).max()))
        im=ax.imshow(z,aspect='auto',cmap='coolwarm',vmin=-limit,vmax=limit);ax.set_yticks(range(15),[r['id'] for r in cases]);ax.set_xticks(range(6),['0','.1','.2','.3','.4','.5']);ax.set(xlabel=t('Bias (V)','偏压（V）'),title=title);fig.colorbar(im,ax=ax,label=t('Residual / σ','残差/σ'),shrink=.8)
    save(fig,'calibration_residuals','All calibration residuals across all biases','全部校准案例各偏压残差','Both panels use fresh native rechecks, not surrogate residuals. Their color scales differ intentionally because effective uncertainty includes validation discrepancy. C05 raw high-bias mismatch is visible; zero bias is not judged by a point-relative percentage.','两图均使用新运行的原生复核残差，非代理残差。有效不确定性计入验证误差，因此两图色标刻意不同。C05 高偏压原始偏差可见；不以逐点相对百分比判断零偏压。')
    fig,axs=plt.subplots(2,2,figsize=(7.5,6.6))
    for col,sid in enumerate(('C05','C13')):
        f=read(E/f'calibrator/{sid}/fit.json');v=f['voltage_V'];obs=np.array(f['measured_current_A']);native=np.array(f['physics_current_A']);pred=np.array(f['fitted_current_A'])
        axs[0,col].errorbar(v,obs*1e6,yerr=np.array(f['sigma_A'])*1e6,fmt='o',ms=4,color=GRAY,label=t('Measured ±σ','实测 ±σ'))
        axs[0,col].plot(v,native*1e6,'-',color=BLUE,label=t('Fresh native','新原生解'));axs[0,col].plot(v,pred*1e6,'--',color=TEAL,label=t('Surrogate fit','代理拟合'));axs[0,col].legend(fontsize=7)
        axs[1,col].plot(v,(native-obs)/f['sigma_A'],'o-',label=t('Native / instrument σ','原生/仪器 σ'));axs[1,col].plot(v,(pred-obs)/f['effective_sigma_A'],'s--',label=t('Fit / effective σ','拟合/有效 σ'));axs[1,col].axhline(0,color=GRAY,lw=.6);axs[1,col].legend(fontsize=7)
        common(axs[0,col],t('Bias (V)','偏压（V）'),t('Signed current (µA)','带符号电流（µA）'),sid)
        common(axs[1,col],t('Bias (V)','偏压（V）'),t('Standardized residual','标准化残差'),t('Resolved discrepancies','放大的偏差'))
    save(fig,'calibration_curves','Curve agreement and resolved residuals','曲线吻合与放大的残差','C05 illustrates emulator discrepancy relative to a very small instrument floor; C13 illustrates a good noisy curve fit with nonunique material inference. Error bars may be smaller than markers.','C05 展示相对于极小仪器下限的代理误差；C13 展示含噪曲线拟合良好而材料推断不唯一。误差棒可能小于标记。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,6.3))
    for ax,key,title in [(axs[0],'doping_cm3',t('Doping','掺杂')),(axs[1],'mobility_scale',t('Mobility scale','迁移率倍率'))]:
        rows=[r for r in cases if key in r['parameters']]
        for i,row in enumerate(rows):
            p=row['parameters'][key];error=p['relative_error']*100;ci=p['ci95'];half=(ci[1]-ci[0])/2/p['truth']*100 if ci else 0
            color=AMBER if row['non_unique'] else TEAL;mark='*' if row['priors'] else 'o'
            ax.errorbar(error,i,xerr=half,fmt=mark,color=color,capsize=2,ms=6 if row['priors'] else 4)
        ax.axvline(0,color=GRAY,ls='--');ax.set_yticks(range(len(rows)),[r['id'] for r in rows]);ax.invert_yaxis();common(ax,t('Error and local 95% interval (%)','误差及局部 95% 区间（%）'),None,title)
    save(fig,'calibration_intervals','Parameter recovery and untruncated local intervals','参数恢复及未截断局部区间','Amber marks nonunique fits; stars indicate independent mobility information. Intervals can exceed the fit bounds and do not establish global uniqueness or calibrated experimental coverage.','琥珀色表示拟合不唯一；星号表示使用独立迁移率信息。区间可能超出拟合边界，不能证明全局唯一或经校准的实验覆盖率。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.7))
    before=read(E/'development/before/weighting_defect.json')
    before_ratio=np.array(before['effective_sigma_A'][1])/before['effective_sigma_A'][0]
    f=read(E/'calibrator/C01/fit.json');repeat=read(E/'calibrator/C01_repeat/fit.json')
    axs[0].plot(f['voltage_V'],before_ratio,'o-',label=t('R1 changed initial','R1 改变初值'))
    axs[0].plot(f['voltage_V'],np.array(repeat['effective_sigma_A'])/f['effective_sigma_A'],'s--',label=t('R2 changed initial','R2 改变初值'));axs[0].axhline(1,color=GRAY,lw=.6);axs[0].legend(fontsize=8)
    common(axs[0],t('Bias (V)','偏压（V）'),t('Repeat/original effective σ','复测/原拟合有效 σ'),t('C01 identical observations','C01 观测数据相同'))
    truth=read(E/'calibrator/C01/hidden_truth.json.gz')['config']['doping_cm3']
    for pos,(label,result) in enumerate([(t('R1','R1'),read(R1/'calibrator/C01/fit.json')),(t('R2','R2'),f)]):
        p=result['parameters']['doping_cm3'];ci=p['ci95'];axs[1].errorbar((p['value']/truth-1)*100,pos,xerr=1.96*p['local_1sigma']/truth*100,fmt='o',capsize=4,label=label)
    axs[1].axvline(0,color=GRAY,ls='--');axs[1].set_yticks([0,1],['R1','R2']);common(axs[1],t('N error and local interval (%)','N 误差及局部区间（%）'),None,t('C01 truth reference at zero','C01 真值参考为零'))
    save(fig,'weighting_fix','The weighting defect and its deterministic correction','权重缺陷及确定性修正','R1 effective weights changed with the initial guess. R2 weights are exactly equal across the saved repeat. The original C01 interval miss remains preserved; one corrected interval covering truth is not a coverage validation.','R1 有效权重随初值变化。R2 对保存的复测使用完全相同的权重。保留原始 C01 区间漏真值证据；修正后一个区间覆盖真值不等于验证了覆盖率。')
    model=load(MODEL);fit=read(E/'calibrator/C15/fit.json');spec=read(E/'calibrator/C15/measurement.json')
    u=np.linspace(0,1,251);xx,yy=np.meshgrid(u,u);units=np.c_[xx.ravel(),yy.ravel()];pred=model.predict_units(units)[0]
    iv=np.sum(((pred-fit['measured_current_A'])/fit['effective_sigma_A'])**2,axis=1).reshape(xx.shape)
    prior=spec['priors']['mobility_scale'];combined=iv+((.9+.2*yy-prior['mean'])/prior['sigma'])**2
    write(E/'derived/C15_objective_definition.json',{'case':'C15','grid':[251,251],'sigma':'saved R2 effective_sigma_A','prior':prior,'threshold_scope':'Diagnostic delta-objective contours, no calibrated/global confidence claim'})
    np.savez_compressed(E/'derived/C15_objectives.npz',iv=iv,combined=combined,axis=u)
    for key,cost in [('iv',iv),('prior',combined)]:
        delta=cost-cost.min();fig,ax=plt.subplots(figsize=(7.5,5.8));im=ax.pcolormesh(.9+.2*xx,.9+.2*yy,np.log10(1+delta),cmap='viridis',shading='auto');cs=ax.contour(.9+.2*xx,.9+.2*yy,delta,levels=[2.30,5.991,9.21],colors='white',linewidths=1)
        if key=='iv':ax.clabel(cs,fmt='%.2f',fontsize=8)
        else:
            inset=ax.inset_axes([.1,.12,.55,.35]);inset.pcolormesh(.9+.2*xx,.9+.2*yy,np.log10(1+delta),cmap='viridis',shading='auto');inset.contour(.9+.2*xx,.9+.2*yy,delta,levels=[2.3,5.991,9.21],colors='white',linewidths=.8);inset.set(xlim=(1.003,1.037),ylim=(1.045,1.064),title=t('Local zoom','局部放大'));inset.tick_params(labelsize=7);inset.title.set_size(8)
        iy,ix=np.unravel_index(cost.argmin(),cost.shape);ax.plot(.9+.2*u[ix],.9+.2*u[iy],'rx',ms=8,label=t('Grid minimum','网格最小值'));ax.legend(fontsize=8)
        common(ax,t('Doping / (10¹⁴ cm⁻³)','掺杂 /（10¹⁴ cm⁻³）'),t('Mobility scale','迁移率倍率'),t('C15: I-V only','C15：仅 I-V') if key=='iv' else t('C15: same I-V + independent mobility','C15：同一 I-V 加独立迁移率'))
        fig.colorbar(im,ax=ax,label=t('log10(1 + objective - grid minimum)','log10（1 + 目标值 - 网格最小值）'))
        save(fig,'objective_'+key,'C15 '+('I-V objective' if key=='iv' else 'objective with mobility information'),'C15 '+('I-V 目标函数' if key=='iv' else '加入迁移率信息的目标函数'),'Same recorded C15 observation and fixed R2 uncertainty. Contours at 2.30/5.991/9.21 are diagnostic objective differences, not certified confidence regions. No new training labels are used.','使用同一保存的 C15 观测及固定 R2 不确定性。2.30/5.991/9.21 等高线仅表示诊断性目标函数差，不是认证置信域。未使用新的训练标签。')
    checks=read(E/'interfaces/summary.json');fig,axs=plt.subplots(1,2,figsize=(7.5,4.4));a=checks['robust_outlier_results']
    axs[0].bar([x['loss'] for x in a],[abs(x['relative_parameter_error'])*100 for x in a],color=[BLUE,TEAL,AMBER]);common(axs[0],None,t('Absolute N recovery error (%)','N 恢复误差绝对值（%）'),t('Controlled 20σ outlier','受控的 20σ 异常值'))
    axs[1].bar([x['loss'] for x in a],[x['chi2_effective']/5 for x in a],color=[BLUE,TEAL,AMBER]);axs[1].axhline(9,color=RED,ls='--',label=t('Poor-fit threshold','差拟合阈值'));axs[1].legend(fontsize=8);common(axs[1],None,t('Unrobustified χ² / dof','未稳健化 χ² / 自由度'),t('All remain poor fits','三者仍为差拟合'))
    save(fig,'robust_checks','Robust losses do not hide poor fit','稳健损失不掩盖差拟合','Huber and soft-L1 improve parameter resistance to this controlled outlier, while the independent unrobustified residual check still flags poor fit. This is one API diagnostic, not general robust-estimation validation.','Huber 和 soft-L1 在该受控异常值下改善参数抗扰性，但独立的未稳健化残差检查仍标记为差拟合。这只是一个接口诊断，并非一般稳健估计验证。')

def draw_campaign(folder,scenario):
    sid=scenario['id'];strategies=read(E/folder/'factory_protocol.json')['strategies'];fig,axs=plt.subplots(2,2,figsize=(7.5,6.8));curves={}
    for j,s in enumerate(strategies):
        a=read(E/folder/sid/s/'audit_metrics.json');rows=a['rows'];observed=np.array([r['observed_nrmse']*100 for r in rows]);clean=np.array([r['clean_nrmse']*100 for r in rows]);curves[s]=(observed,clean)
    maxval=max(max(x.max() for x in a) for a in curves.values())
    styles=[('o','-',BLUE),('s','--',AMBER),('x',':',TEAL),('D','-.',PURPLE)]
    for ax,(key,best,title) in zip(axs.ravel(),[(0,False,t('Observed: each round','实测：每轮')),(0,True,t('Observed: best so far','实测：历史最佳')),(1,False,t('Clean audit: each round','无噪审计：每轮')),(1,True,t('Clean audit: best so far','无噪审计：历史最佳'))]):
        shown=[]
        for j,s in enumerate(strategies):
            values=curves[s][key];values=np.minimum.accumulate(values) if best else values
            # Explicitly label numerical overlap rather than silently occluding it.
            if any(np.allclose(values,v,rtol=0,atol=1e-6) for v in shown):
                ax.text(.03,.07,t('Overlapping baseline/feedback values','基线/反馈数值重合'),transform=ax.transAxes,fontsize=7,color=GRAY)
            mark,ls,col=styles[j];ax.plot(range(1,7),values,marker=mark,ls=ls,color=col,label=strategy(s),mfc='none' if j==1 else col,ms=5 if j<2 else 6,zorder=4-j);shown.append(values)
        ax.axhline(2,color=GRAY,ls='--',lw=.8);ax.set(ylim=(0,maxval*1.08+.05),xticks=range(1,7));common(ax,t('Round','轮次'),t('Target NRMSE (%)','目标 NRMSE（%）'),title)
    axs[0,0].legend(fontsize=7.1)
    save(fig,'campaign_'+sid,'Campaign '+name(sid),'试验：'+name(sid),'All six rounds and all policies are retained. The four panels share a y-range within this scenario; measured and independently clean errors are different quantities. Dashed horizontal line: 2% criterion, not a guaranteed improvement gate.','保留全部六轮及全部策略；同一场景的四图使用相同纵轴范围。实测与独立无噪误差不同。水平虚线为 2% 标准，不保证改善。')

def fabrication():
    for scenario in scenarios():draw_campaign('fabrication',scenario)
    state=read(E/'fabrication/principal/feedback/campaign.json');fig,axs=plt.subplots(1,2,figsize=(7.5,4.9));target=np.array(state['target']['current_A']);v=state['target']['voltages_V']
    for i,e in enumerate(state['experiments']):
        obs=np.array(e['measurement']['current_A']);sigma=np.array(e['measurement']['sigma_A']);axs[0].errorbar(v,(obs-target)*1e6,yerr=sigma*1e6,fmt='o-',ms=3,label=t('Round ','第 ')+str(i+1)+(t('',' 轮')))
    axs[0].axhline(0,color=GRAY,ls='--');axs[0].legend(fontsize=7);common(axs[0],t('Bias (V)','偏压（V）'),t('Observed - target (µA)','实测减目标（µA）'),t('Principal: response differences','主案例：响应差异'))
    for s,col in [('feedback',BLUE),('no_feedback',AMBER),('random',TEAL)]:
        a=read(E/f'fabrication/principal/{s}/audit_metrics.json');axs[1].plot(range(1,7),[r['clean_nrmse']*100 for r in a['rows']],'o-',label=strategy(s),color=col)
    axs[1].axhline(2,color=GRAY,ls='--');axs[1].legend(fontsize=7);common(axs[1],t('Round','轮次'),t('Clean target NRMSE (%)','无噪目标 NRMSE（%）'),t('Audit distinguishes learning from noise','审计区分学习与噪声'))
    save(fig,'principal_responses','Principal curve differences and independent clean audit','主案例曲线差异与独立无噪审计','Error bars use supplied instrument sigma. Subtracting the fixed target reveals changes hidden by overlapping raw I-V curves. Hidden clean curves are used only for validation audit.','误差棒使用提供的仪器标准差。减去固定目标后可分辨原始 I-V 曲线重合时隐藏的变化。隐藏无噪曲线仅供验证审计使用。')
    for scenario in scenarios():
        sid=scenario['id'];state=read(E/f'fabrication/{sid}/feedback/campaign.json');fig,axs=plt.subplots(1,2,figsize=(7.5,4.9))
        for ax,key,scale,label in [(axs[0],'doping_cm3',1e14,t('Doping (10¹⁴ cm⁻³)','掺杂（10¹⁴ cm⁻³）')),(axs[1],'mobility_scale',1.,t('Mobility scale','迁移率倍率'))]:
            nominal=[];realized=[];inferred=[];sd=[]
            for r,e in enumerate(state['experiments'],1):
                truth=read(E/f'fabrication/{sid}/feedback/round_{r:02d}_hidden_truth.json.gz');fit=read(E/f"fabrication/{sid}/feedback/{e['proposal']['proposal_id']}/calibration/fit.json")
                nominal.append(e['proposal']['nominal_config'][key]/scale);realized.append(truth['realized_config'][key]/scale);inferred.append(e['inferred_properties'][key]/scale);sd.append((fit['parameters'][key]['local_1sigma'] or 0)/scale)
            ax.plot(range(1,7),nominal,'o--',label=t('Nominal','名义'),color=BLUE);ax.plot(range(1,7),realized,'D',mfc='none',label=t('Realized (audit)','实际（审计）'),color=GRAY);ax.plot(range(1,7),inferred,'s-',label=t('Inferred','推断'),color=TEAL);ax.fill_between(range(1,7),np.array(inferred)-1.96*np.array(sd),np.array(inferred)+1.96*np.array(sd),color=TEAL,alpha=.12,label=t('Local 95% interval','局部 95% 区间'));ax.legend(fontsize=6.9);common(ax,t('Round','轮次'),label,name(sid))
        save(fig,'properties_'+sid,name(sid)+' material history',name(sid)+'材料历史','Nominal, realized and inferred values are distinct; realized values are audit-only. N and mobility have separate axes and units. Wide local intervals do not establish global uncertainty coverage.','名义、实际和推断值分开记录；实际值仅供审计。掺杂与迁移率使用不同坐标和单位。宽局部区间不证明全局不确定性覆盖率。')
        fig,axs=plt.subplots(1,2,figsize=(7.5,4.8))
        for j,ax in enumerate(axs):
            mean=np.array([e['bias_after_unit'][j] for e in state['experiments']]);sd=np.sqrt([e['covariance_after_unit'][j][j] for e in state['experiments']]);true=scenario['bias_unit'][j]+np.arange(6)*scenario['drift_unit'][j]
            ax.plot(range(1,7),true,'k--',label=t('True mean bias (audit)','真实平均偏差（审计）'));ax.plot(range(1,7),mean,'o-',color=BLUE,label=t('Estimated after update','更新后估计'));ax.fill_between(range(1,7),mean-sd,mean+sd,color=BLUE,alpha=.15,label=t('Local ±1σ','局部 ±1σ'));ax.legend(fontsize=7);common(ax,t('Round','轮次'),t('Bias / trained-domain span','偏差/训练域跨度'),t('Doping bias','掺杂偏差') if j==0 else t('Mobility bias','迁移率偏差'))
        save(fig,'bias_'+sid,name(sid)+' bias learning audit',name(sid)+'偏差学习审计','Dashed hidden mean bias/drift is not an optimizer input. Each parameter is plotted separately to avoid band occlusion. Rejected ambiguous updates preserve prior mean/covariance; best measured noise realizations are not learning.','虚线隐藏平均偏差/漂移不是优化器输入。两参数分别绘制，避免区间遮挡。有歧义更新被拒绝后保留先验均值/协方差；较好的实测噪声样本并不代表学习。')
    fig,axs=plt.subplots(1,2,figsize=(7.5,4.8));state=read(E/'fabrication/principal/feedback/campaign.json');x=np.arange(1,7)
    center=np.array([e['proposal']['predicted_current_A'][-1] for e in state['experiments']])*1e6
    latent=np.array([e['proposal']['latent_predictive_sigma_A'][-1] for e in state['experiments']])*1e6
    obs_sd=np.array([e['proposal']['observation_predictive_sigma_A'][-1] for e in state['experiments']])*1e6
    observed=np.array([e['measurement']['current_A'][-1] for e in state['experiments']])*1e6
    clean=np.array([currents(read(E/f'fabrication/principal/feedback/round_{r:02d}_hidden_truth.json.gz')['clean_curve'])[-1] for r in x])*1e6
    for ax,start in [(axs[0],0),(axs[1],1)]:
        sl=slice(start,None);ax.fill_between(x[sl],center[sl]-2*obs_sd[sl],center[sl]+2*obs_sd[sl],color=AMBER,alpha=.2,label=t('Prospective observation ±2σ','事前观测 ±2σ'));ax.fill_between(x[sl],center[sl]-2*latent[sl],center[sl]+2*latent[sl],color=BLUE,alpha=.2,label=t('Latent device ±2σ','潜在器件 ±2σ'));ax.plot(x[sl],observed[sl],'x',color=RED,label=t('Measured','实测'));ax.plot(x[sl],clean[sl],'D',mfc='none',color=TEAL,label=t('Clean (audit)','无噪（审计）'));ax.plot(x[sl],center[sl],'o-',ms=3,color=BLUE);common(ax,t('Round','轮次'),t('Current at 0.5 V (µA)','0.5 V 电流（µA）'),t('All rounds','全部轮次') if start==0 else t('Rounds 2-6 zoom','第 2-6 轮放大'))
    axs[0].legend(fontsize=6.7)
    save(fig,'prediction_bands','Latent-device versus observation uncertainty','潜在器件与观测不确定性','Forecast includes elapsed process drift. Instrument noise is added only to the observation band using the declared plan, independently of hidden realized properties. The right panel avoids the broad first prior hiding later detail. These are heuristic bands.','预测计入累计过程漂移。仪器噪声仅依据事先声明的测量计划加入观测区间，不使用隐藏实际属性。右图避免首轮宽先验掩盖后续细节。区间仍属启发式。')
    rows=read(E/'fabrication/metrics.json');fig,axs=plt.subplots(1,2,figsize=(7.5,4.8))
    selected=[r for r in rows if r['strategy']=='feedback'];xx=np.arange(3)
    for offset,key,label,col in [(-.22,'latent_clean_hits_rounds2_6',t('Latent / clean','潜在/无噪'),BLUE),(0,'prospective_observation_hits_rounds2_6',t('Prospective / observed','事前/实测'),AMBER),(.22,'conditional_observation_hits_rounds2_6',t('Conditional / observed','条件/实测'),TEAL)]:
        axs[0].bar(xx+offset,[r['coverage'][key]['fraction']*100 for r in selected],.22,label=label,color=col)
    axs[0].set_xticks(xx,[name(r['scenario']) for r in selected],rotation=12);axs[0].set_ylim(0,110);axs[0].legend(fontsize=6.8);common(axs[0],None,t('Covered points (%)','覆盖点（%）'),t('R2 feedback: rounds 2-6','R2 反馈：第 2-6 轮'))
    old=read(E/'fabrication/r1_audit_only/summary.json');oldsel=[r for r in old if r['strategy']=='feedback']
    for off,key,label,col in [(-.16,'legacy_latent_measured_hits_all',t('Latent band vs measured','潜在区间对实测'),RED),(.16,'conditional_observation_hits_all',t('Add supplied instrument σ','加入提供的仪器 σ'),TEAL)]:axs[1].bar(xx+off,[r['coverage'][key]['fraction']*100 for r in oldsel],.32,label=label,color=col)
    axs[1].set_xticks(xx,[name(r['scenario']) for r in oldsel],rotation=12);axs[1].set_ylim(0,110);axs[1].legend(fontsize=6.8);common(axs[1],None,t('Covered points (%)','覆盖点（%）'),t('R1 audit: different uncertainty targets','R1 审计：不同不确定性对象'))
    save(fig,'coverage','Empirical coverage with the correct comparison target','区分比较对象的经验覆盖率','Counts include correlated biases and very few seeds; no nominal 95% calibration claim. R1 latent-versus-measured coverage mixes device variation with instrument noise, so it is not a valid latent-coverage test. Conditional bands use sigma supplied after observation.','计数包含相关偏压且种子极少，不宣称具有名义 95% 校准。R1 将潜在区间与实测值比较，混合了器件变化和仪器噪声，不能作为有效潜在覆盖率检验。条件区间使用观测后提供的标准差。')
    ver=read(E/'proposal_verifications.json');fig,ax=plt.subplots(figsize=(7.5,4.5))
    ax.semilogy(range(1,len(ver)+1),[r['rms_relative']*100 for r in ver],'o',ms=3,label=t('Curve RMS','曲线 RMS'));ax.semilogy(range(1,len(ver)+1),[r['maximum_relative']*100 for r in ver],'x',ms=3,label=t('Maximum point','最大逐点'));ax.axhline(2,color=GRAY,ls='--',label=t('2% RMS gate','2% RMS 阈值'));ax.axhline(5,color=RED,ls='--',label=t('5% point gate','5% 逐点阈值'));ax.legend(fontsize=8);common(ax,t('Proposal verification sequence (102)','建议复核序号（102）'),t('Surrogate versus native error (%)','代理相对原生误差（%）'),t('All recommendations independently rechecked','全部建议经独立复核'))
    save(fig,'proposal_verification','Every proposal verification','每次建议的独立复核','All 54 R2 replay proposals and 48 fresh diagnostic proposals receive a fresh native solve. Gates remain 2% RMS and 5% maximum point error. Oracle benchmark decisions remain audit-only.','54 个 R2 回放建议与 48 个新增诊断建议均重新运行原生求解。阈值仍为 2% RMS、5% 最大逐点误差。真偏差基准决策仅供审计。')
    for scenario in read(E/'fresh_factory/factory_protocol.json')['scenarios']:draw_campaign('fresh_factory',scenario)

def main():
    global LANG
    fonts=cjk_fonts();font_manager.fontManager.addfont(str(fonts/'Deng.ttf'));font_manager.fontManager.addfont(str(fonts/'Dengb.ttf'))
    family=font_manager.FontProperties(fname=str(fonts/'Deng.ttf')).get_name()
    for LANG in ('en','zh'):
        plt.rcParams.update({'font.family':['DejaVu Sans'] if LANG=='en' else [family,'DejaVu Sans'],
            'font.size':9.2,'axes.titlesize':10.2,'axes.labelsize':9.2,'legend.fontsize':8,
            'axes.spines.top':False,'axes.spines.right':False,'axes.unicode_minus':False,'mathtext.fontset':'dejavusans',
            'savefig.facecolor':'white','figure.facecolor':'white'})
        methods();simulator();surrogate();calibration();fabrication();print('Figures complete',LANG,flush=True)
    write(BASE/'figures/catalog.json',CATALOG)

if __name__=='__main__':main()
