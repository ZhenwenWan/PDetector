// UI locale is presentation-only; numeric payloads, API keys and saved user data are stable.
'use strict';
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const intl=globalThis.PDetectorI18n, t=(key,params)=>intl.t(key,params), h=(key,params)=>esc(t(key,params));
const text=key=>`<span data-i18n="${esc(key)}">${h(key)}</span>`;
const paramsFor=node=>Object.fromEntries(Object.entries(JSON.parse(node.dataset.i18nParams||'{}')).map(([k,v])=>[k,intl.has(v)?t(v):v]));
const aria=(key,params={})=>`aria-label="${esc(t(key,Object.fromEntries(Object.entries(params).map(([k,v])=>[k,intl.has(v)?t(v):v]))))}" data-i18n-aria-label="${esc(key)}" data-i18n-params="${esc(JSON.stringify(params))}"`;
let activeWorkspace='five_layer',workspaceStates={},switching=false;
let schema,cfg,domain,catalog={},modelMeta=null,lastPhysics=null,lastPhysicsId=null,busy=false,currentView='simulator',lastRendered=null;
let currentStatus={headline:'Ready to explore the five-layer model.',progress:'Configure a device or inspect the delivered trained PINN.',params:{},log:[]};
const colors=['#00868b','#d49a48','#557fb3','#b76577','#7c9e61','#8b79ae','#438cac','#b28655'];
const featureNames={p_contact_um:'p-contact thickness (µm)',p_layer_um:'p-layer thickness (µm)',transition_um:'Transition thickness (µm)',n_layer_um:'n-layer thickness (µm)',substrate_um:'Substrate thickness (µm)',p_contact_cm3:'p-contact doping (cm⁻³)',p_layer_cm3:'p-layer doping (cm⁻³)',n_layer_cm3:'n-layer doping (cm⁻³)',substrate_cm3:'Substrate doping (cm⁻³)',interface_smoothing_um:'Interface smoothing length (µm)',diameter_um:'Diameter (µm)',wavelength_nm:'Wavelength (nm)',absorption_m_inv:'Absorption (m⁻¹)',reflectance:'Reflectance',optical_power_W:'Optical power (W)',ambient_K:'Ambient temperature (K)',ionization_scale:'Ionization scale',heat_transfer_W_m2K:'Heat transfer coefficient (W/m²/K)',electron_vsat_m_s:'Electron saturation velocity (m/s)',hole_vsat_m_s:'Hole saturation velocity (m/s)',mesh_factor:'Mesh refinement factor'};
const waferFeatureNames={thickness_um:'Wafer thickness (µm)',doping_cm3:'Uniform doping (cm⁻³)',mobility_scale:'Mobility scale',lifetime_scale:'Lifetime scale'};
const featureLabel=k=>featureNames[k]||waferFeatureNames[k]||k;
const feature=k=>t(featureLabel(k)), named=value=>intl.has(value)?t(value):value;
const actions={solve:'Simulator solve',predict:'PINN prediction',dataset:'Dataset generation',train:'PINN training',verify:'Case verification',calibrate:'Parameter calibration',campaign_create:'Campaign creation',campaign_step:'Campaign iteration',campaign_ingest:'Experiment assimilation',fabrication_create:'Measured campaign creation',fabrication_propose:'Fabrication proposal',fabrication_ingest:'Measured feedback update'};
const actionLabel=action=>t(actions[action]||action);
const statusLabel=status=>named(String(status).replaceAll('_',' '));
const titles={simulator:['01 / High-fidelity reference','Build a device. Solve its response.','Configure the five-layer stack and inspect I–V curves and depth profiles.'],surrogate:['02 / Physics-informed learning','Learn a fast, verified surrogate.','Generate complete-device cases, train the PINN and test unseen designs.'],calibrator:['03 / Model-based identification','Let a measured curve constrain the unknowns.','Lock known inputs, infer bounded options and recheck them with physics.'],inverse:['04 / Closed-loop design','Turn a target curve into tested options.','Propose designs, run simulator experiments and narrow the search with feedback.'],history:['Project / Persistent evidence','Continue where you left off.','Reopen a saved case, model-based fit, simulator experiment or design campaign.']};
const viewNames={simulator:'Simulator',surrogate:'PINN surrogate',calibrator:'Calibrator',inverse:'Inverse designer',history:'Cases & history'};
function navigate(view,scroll=true){
 currentView=view;document.querySelectorAll('.nav').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
 document.querySelectorAll('.view').forEach(v=>v.classList.toggle('active',v.id==='view-'+view));
 ['#eyebrow','#page-title','#page-subtitle'].forEach((id,i)=>$(id).textContent=t(titles[view][i]));
 $('#crumb').textContent=t(viewNames[view]);if(scroll)window.scrollTo({top:0,behavior:'smooth'});
}
function translateDOM(){
 document.querySelectorAll('[data-i18n]').forEach(node=>node.textContent=t(node.dataset.i18n,paramsFor(node)));
 document.querySelectorAll('[data-i18n-aria-label]').forEach(node=>node.setAttribute('aria-label',t(node.dataset.i18nAriaLabel,paramsFor(node))));
}
function updateLanguageButtons(locale){
 document.querySelectorAll('[data-locale]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.locale===locale)));
}
function setLanguage(locale,persist=true){
 intl.setLocale(locale);document.documentElement.lang=locale;document.title=t('PDetector | Photodetector design');
 updateLanguageButtons(locale);
 if(persist){try{localStorage.setItem('pdetector.language',locale)}catch{/* Storage may be disabled. */}}
 translateDOM();navigate(currentView,false);workspaceCopy();updateModelSummary();renderStatus();
 $('#implementation-report').href='/report?lang='+encodeURIComponent(locale);
 if(catalog.jobs)renderHistory();
 if(lastRendered){
  const state=[...document.querySelectorAll('#result-content input,#result-content select')].filter(e=>e.id).map(e=>({id:e.id,value:e.value,checked:e.checked}));
  renderResult(lastRendered.action,lastRendered.result);
  state.forEach(s=>{const e=document.getElementById(s.id);if(e){e.value=s.value;e.checked=s.checked}});
  state.forEach(s=>document.getElementById(s.id)?.onchange?.());
 }
}
function progressText(value){
 if(!value)return '';
 if(intl.has(value))return t(value);
 let m;
 if((m=value.match(/^Physics: ([\d.eE+-]+) V \/ (\w+)$/)))return t('Physics: {voltage} V / {status}',{voltage:m[1],status:statusLabel(m[2])});
 if((m=value.match(/^Dataset (train|val|heldout|test): (\d+)\/(\d+)$/)))return t('Dataset {split}: {index}/{total}',{split:t(m[1]),index:m[2],total:m[3]});
 if((m=value.match(/^Inverse iteration (\d+): independent simulator experiment$/)))return t('Inverse iteration {index}: independent simulator experiment',{index:m[1]});
 if((m=value.match(/^PINN calibration start (\d+)\/(\d+)$/)))return t('PINN calibration start {index}/{total}',{index:m[1],total:m[2]});
 if((m=value.match(/^Rechecking fitted options with physics: condition (\d+)$/)))return t('Rechecking fitted options with physics: condition {index}',{index:m[1]});
 if((m=value.match(/^PINN member (\d+)\/(\d+): physics loss (\S+) -> (\S+)$/)))return t('PINN member {index}/{total}: physics loss {before} -> {after}',{index:m[1],total:m[2],before:m[3],after:m[4]});
 return intl.getLocale()==='en'?value:t('Technical diagnostic: {message}',{message:value});
}
function renderStatus(){
 const params={...currentStatus.params};if(params.action)params.action=actionLabel(params.action);
 $('#status .headline').textContent=t(currentStatus.headline,params);
 $('#status .progress').textContent=progressText(currentStatus.progress);
 $('#job-log').textContent=currentStatus.log.map(progressText).join('\n');
}
async function api(url,opts){const r=await fetch(url,opts),data=await r.json();if(!r.ok)throw Error(data.error||r.statusText);return data}
const post=(url,data)=>api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
function fail(e){$('#status').className='status failed';currentStatus={headline:'Action needs attention',progress:Object.keys(intl.messages).find(key=>intl.messages[key]===(e.message||String(e)))||e.message||String(e),params:{},log:currentStatus.log};renderStatus();$('#status').scrollIntoView({behavior:'smooth',block:'center'})}
function needModel(){const id=$('#active-model').value;if(!id)throw Error(t('Generate and train a PINN, or import a model bundle first.'));return id}
function download(name,data){const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
function input(label,key,value,lo,hi){return `<label>${text(label)}<input data-key="${key}" type="number" step="any" value="${esc(value)}" min="${lo}" max="${hi}"><span class="small" data-i18n="{low} to {high}" data-i18n-params="${esc(JSON.stringify({low:lo,high:hi}))}">${h('{low} to {high}',{low:lo,high:hi})}</span></label>`}
function renderCase(){
 $('#layer-inputs').innerHTML=schema.layers.map(([name,thick,doping,kind])=>`<tr><td><b>${text(name)}</b><div class="small">${text(kind)}</div></td><td>InP</td><td><input ${aria('{name} thickness in micrometers',{name})} data-key="${thick}" type="number" step="any" value="${cfg[thick]}"></td><td>${doping?`<input ${aria('{name} doping per cubic centimeter',{name})} data-key="${doping}" type="number" step="any" value="${cfg[doping]}">`:text('graded p → n')}</td></tr>`).join('');
 drawStack();const keys=['ambient_K','optical_power_W','wavelength_nm','diameter_um','reflectance','absorption_m_inv','ionization_scale','mesh_factor',...(activeWorkspace==='one_layer'?['mobility_scale','lifetime_scale']:[])];
 $('#operating-inputs').innerHTML=keys.map(k=>input(featureLabel(k),k,cfg[k],...schema.ranges[k])).join('');
 $('#biases').value=cfg.voltages_V.join(', ');$('#avalanche').checked=cfg.avalanche;$('#isothermal').checked=cfg.isothermal;$('#case-json').value=JSON.stringify(cfg,null,2);
 if(activeWorkspace==='one_layer'){$('#doping-type').value=cfg.doping_type;$('#doping-type').onchange=()=>{cfg.doping_type=$('#doping-type').value;$('#case-json').value=JSON.stringify(cfg,null,2)}}
 document.querySelectorAll('[data-key]').forEach(i=>i.onchange=()=>{cfg[i.dataset.key]=Number(i.value);drawStack();$('#case-json').value=JSON.stringify(cfg,null,2)});
}
function drawStack(){$('#stack').innerHTML=schema.layers.map(([name,key])=>`<div class="layer"><b>${text(name)}</b><span>${esc(cfg[key])} µm · InP</span></div>`).join('')}
function readCase(){document.querySelectorAll('[data-key]').forEach(i=>cfg[i.dataset.key]=Number(i.value));cfg.voltages_V=$('#biases').value.split(',').map(s=>Number(s.trim()));cfg.avalanche=$('#avalanche').checked;cfg.isothermal=$('#isothermal').checked;$('#case-json').value=JSON.stringify(cfg,null,2);return structuredClone(cfg)}
function renderDomain(){
 const choices=Object.keys(schema.ranges).filter(k=>!['mesh_factor','interface_smoothing_um'].includes(k));
 $('#domain-inputs').innerHTML=Object.entries(domain).map(([k,b],i)=>`<tr><td><select class="domain-key" ${aria('Training feature {index}',{index:i+1})}>${choices.map(c=>`<option value="${c}" data-i18n="${esc(featureLabel(c))}" ${c===k?'selected':''}>${esc(feature(c))}</option>`).join('')}</select></td><td><input class="domain-lo" ${aria('Feature {index} lower bound',{index:i+1})} type="number" step="any" value="${b[0]}"></td><td><input class="domain-hi" ${aria('Feature {index} upper bound',{index:i+1})} type="number" step="any" value="${b[1]}"></td><td><button class="secondary mini" data-remove="${i}" ${aria('Remove feature {index}',{index:i+1})}>×</button></td></tr>`).join('');
 document.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{readDomain();if(Object.keys(domain).length<=1)return fail(Error(t('Keep at least one feature')));delete domain[Object.keys(domain)[Number(b.dataset.remove)]];renderDomain()});
}
function readDomain(){const result={};$('#domain-inputs').querySelectorAll('tr').forEach(r=>{const key=r.querySelector('select').value;if(key in result)throw Error(t('Training features must be distinct'));result[key]=[Number(r.querySelector('.domain-lo').value),Number(r.querySelector('.domain-hi').value)]});domain=result;return structuredClone(result)}
function fillSelect(id,items,placeholder,selected){
 const e=$(id),old=selected??e.value;
 e.innerHTML=`<option value="" data-i18n="${esc(placeholder)}">${h(placeholder)}</option>`+Object.values(items||{}).map(x=>{
 const name=x.name||actions[x.action]||x.id.slice(0,8);
 return `<option value="${esc(x.id)}" ${intl.has(name)?`data-i18n="${esc(x.version?'{name} / v{version}':name)}" data-i18n-params="${esc(JSON.stringify({name,version:x.version}))}"`:''}>${esc(named(name))}${x.version?' / v'+x.version:''}</option>`;
 }).join('');
 if(old&&[...e.options].some(o=>o.value===old))e.value=old;else if(e.options.length>1&&id!=='#saved-case')e.selectedIndex=e.options.length-1;
}
async function refresh(preferredModel){
 const requestedWorkspace=activeWorkspace;const nextCatalog=await api('/api/catalog?workspace='+requestedWorkspace);if(activeWorkspace!==requestedWorkspace)return;catalog=nextCatalog;fillSelect('#active-model',catalog.models,'No trained model',preferredModel);fillSelect('#dataset-select',catalog.datasets,'Choose a dataset');fillSelect('#saved-case',catalog.cases,'Choose a saved case');fillSelect('#campaign-select',catalog.campaigns,'Choose a campaign');
 const experiments=Object.fromEntries(Object.entries(catalog.jobs).filter(([,j])=>j.status==='complete'&&j.action==='solve').map(([id,j])=>[id,{id,name:(j.created_utc||'').slice(11,19)+' / '+id.slice(0,7)}]));
 fillSelect('#experiment-select',experiments,'Choose a simulator experiment');renderHistory();await selectModel();
}
function updateModelSummary(){
 if(!modelMeta){$('#model-badge').textContent=t('NOT LOADED');$('#model-badge').className='badge warn';$('#model-summary').textContent=t('Generate and train a PINN, or import a model bundle first.');$('#model-download').innerHTML='';$('#unknown-inputs').innerHTML='';return}
 $('#model-badge').textContent=t(modelMeta.validated?'VERIFIED':'EXPERIMENTAL');$('#model-badge').className='badge'+(modelMeta.validated?'':' warn');
 $('#model-summary').textContent=t('Active PINN v{version} · {train} training devices · {val} validation devices. Features: {features}. Other inputs stay fixed.',{version:modelMeta.version,train:modelMeta.train_devices,val:modelMeta.heldout_devices,features:Object.entries(modelMeta.domain).map(([k,b])=>feature(k)+' ['+b.join(', ')+']').join('; ')});
 const item=catalog.models[$('#active-model').value];
 $('#model-download').innerHTML=item?`<a class="btn secondary" download="PDetector_model.zip" href="${esc(item.url)}">${text('Export active model.zip')}</a>`:'';
}
function compatibleInverseBounds(trained,raw){
 try{const bounds=JSON.parse(raw),keys=Object.keys(bounds);if(keys.length&&keys.every(k=>k in trained&&Array.isArray(bounds[k])&&bounds[k].length===2&&bounds[k].every(Number.isFinite)&&trained[k][0]<=bounds[k][0]&&bounds[k][0]<bounds[k][1]&&bounds[k][1]<=trained[k][1]))return raw}catch{}
 return JSON.stringify(trained,null,2);
}
async function selectModel(){const id=$('#active-model').value;if(!id){modelMeta=null;updateModelSummary();return}const requestedWorkspace=activeWorkspace;const nextMeta=await api('/api/models/'+id);if(activeWorkspace!==requestedWorkspace||$('#active-model').value!==id)return;modelMeta=nextMeta;updateModelSummary();let measurementSpec;try{const spec=JSON.parse($('#measurement').value);if((spec.config?.workspace||'five_layer')===activeWorkspace)measurementSpec=spec}catch{}renderUnknowns(measurementSpec);$('#inverse-domain').value=compatibleInverseBounds(modelMeta.domain,$('#inverse-domain').value)}
function renderUnknowns(spec){
 if(!modelMeta)return;const chosen=spec?.unknowns?.map(x=>x.name)||Object.keys(modelMeta.domain);
 $('#unknown-inputs').innerHTML=Object.entries(modelMeta.domain).map(([k,b])=>{const s=spec?.unknowns?.find(s=>s.name===k),name=featureLabel(k);return `<tr data-unknown="${k}"><td><input ${aria('Fit {name}',{name})} type="checkbox" ${chosen.includes(k)?'checked':''}></td><td>${text(name)}</td><td><input ${aria('{name} fit lower bound',{name})} class="u-lo" type="number" step="any" value="${s?.bounds[0]??b[0]}"></td><td><input ${aria('{name} fit upper bound',{name})} class="u-hi" type="number" step="any" value="${s?.bounds[1]??b[1]}"></td><td><input ${aria('{name} initial or known value',{name})} class="u-init" type="number" step="any" value="${s?.initial??spec?.config?.[k]??modelMeta.base_config[k]}"></td></tr>`}).join('');
}
function unknowns(){return [...document.querySelectorAll('[data-unknown]')].filter(r=>r.querySelector('input[type=checkbox]').checked).map(r=>({name:r.dataset.unknown,bounds:[Number(r.querySelector('.u-lo').value),Number(r.querySelector('.u-hi').value)],initial:Number(r.querySelector('.u-init').value)}))}
function chart(container,x,lines,{xlabel='Reverse bias (V)',ylabel='|Current| (µA)',log=false}={}){if(activeWorkspace==='one_layer'&&xlabel==='Reverse bias (V)')xlabel='Applied bias (V)';xlabel=named(xlabel);ylabel=named(ylabel);lines=lines.map(line=>({...line,name:named(line.name)}));const target=typeof container==='string'?$(container):container;if(!target)return;const W=760,H=282,L=66,R=19,T=18,B=43;const ys=lines.flatMap(l=>l.y.map(v=>v==null?NaN:log?(v>0?Math.log10(v):NaN):v)).filter(Number.isFinite);if(!x.length||!ys.length){target.innerHTML=`<p class="small">${h('No valid points to plot.')}</p>`;return}let xmin=Math.min(...x),xmax=Math.max(...x),ymin=Math.min(...ys),ymax=Math.max(...ys);if(xmin===xmax){xmin-=1;xmax+=1}let pad=(ymax-ymin)*.08||Math.max(Math.abs(ymax)*.05,1e-6);ymin-=pad;ymax+=pad;const X=v=>L+(v-xmin)/(xmax-xmin)*(W-L-R),Y=v=>H-B-(v-ymin)/(ymax-ymin)*(H-T-B);const fmt=v=>Math.abs(v)>=10000||(Math.abs(v)<.001&&v!==0)?v.toExponential(1):Number(v.toPrecision(4));let s=`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('{y} versus {x}',{y:ylabel,x:xlabel}))}">`;for(let k=0;k<=4;k++){const y=ymin+(ymax-ymin)*k/4,px=xmin+(xmax-xmin)*k/4;s+=`<line x1="${L}" y1="${Y(y)}" x2="${W-R}" y2="${Y(y)}" stroke="#e7edf1"/><text x="${L-8}" y="${Y(y)+4}" text-anchor="end" font-size="11" fill="#728a9b">${esc(log?'10^'+Number(y.toFixed(2)):fmt(y))}</text><text x="${X(px)}" y="${H-B+19}" text-anchor="middle" font-size="11" fill="#728a9b">${esc(fmt(px))}</text>`}s+=`<line x1="${L}" y1="${H-B}" x2="${W-R}" y2="${H-B}" stroke="#b9ccd8"/><text x="${(L+W-R)/2}" y="${H-4}" text-anchor="middle" font-size="11" fill="#587486">${esc(xlabel)}</text><text x="13" y="${H/2}" transform="rotate(-90 13 ${H/2})" text-anchor="middle" font-size="11" fill="#587486">${esc(ylabel)}</text>`;lines.forEach((line,j)=>{let path='',move=true;line.y.forEach((raw,i)=>{const y=raw==null?NaN:log?(raw>0?Math.log10(raw):NaN):raw;if(!Number.isFinite(y)){move=true;return}path+=(move?'M':'L')+X(x[i]).toFixed(2)+','+Y(y).toFixed(2);move=false});const col=line.color||colors[j%colors.length];s+=`<path d="${path}" fill="none" stroke="${col}" stroke-width="${line.width||2}" ${line.dash?'stroke-dasharray="5 4"':''}/>`;if(x.length<=16)line.y.forEach((raw,i)=>{const y=raw==null?NaN:log?(raw>0?Math.log10(raw):NaN):raw;if(Number.isFinite(y))s+=`<circle cx="${X(x[i])}" cy="${Y(y)}" r="3" fill="${col}"><title>${esc(line.name)}: ${esc(x[i])}, ${esc(raw)}</title></circle>`})});s+='</svg><div class="legend">'+lines.map((l,i)=>`<span><i style="background:${l.color||colors[i%colors.length]}"></i>${esc(l.name)}</span>`).join('')+'</div>';target.innerHTML=s}

function metrics(values){$('#metrics').innerHTML=values.map(([value,label])=>`<div class="metric"><div class="value">${esc(named(value))}</div><div class="label">${esc(named(label))}</div></div>`).join('')}
function block(title,id){return `<div class="card plot"><div class="plot-title">${h(title)}</div><div id="${id}"></div></div>`}
function showOutput(title,tag,result){
 $('#output').classList.add('visible');$('#output-title').textContent=t(title);$('#engine-tag').textContent=named(tag);
 const preview=JSON.stringify(result,null,2);$('#raw-result').textContent=preview.length>12000?preview.slice(0,12000)+'\n… '+t('Preview truncated. Download the result JSON for complete fields and diagnostics.'):preview;
}
function percent(x){return (100*x).toFixed(3)+'%'}
function renderCurve(r){
 showOutput('Device response',r.engine,r);const failed=r.points.filter(p=>p.status==='nonconverged');
 metrics([[r.points.length,'Requested biases'],[failed.length,'Nonconverged points'],[r.engine,'Evaluation engine'],[r.points.at(-1)?.current_A==null?t('unavailable'):(Math.abs(r.points.at(-1).current_A)*1e6).toFixed(3)+' µA','Last-point current magnitude']]);
 const profiles=(r.profiles||[]).filter(Boolean);
 $('#result-content').innerHTML=(r.fallback_reason?`<div class="note warn">${h('Physics fallback: {reason}',{reason:progressText(r.fallback_reason)})}</div>`:'')+`<div class="card"><div class="card-head"><h2>${h('I–V curve')}</h2><label><input type="checkbox" id="iv-log">${h('Log current axis')}</label></div><div id="iv-plot"></div>${failed.length?`<div class="error small">${h('Unavailable biases: {biases} V. No valid current is assigned.',{biases:failed.map(p=>p.voltage_V).join(', ')})}</div>`:''}</div>`+(profiles.length?`<div class="card"><div class="card-head"><h2>${h('Depth profiles')}</h2><select id="profile-bias" ${aria('Profile bias')} style="max-width:170px">${profiles.map((p,i)=>`<option value="${i}">${p.voltage_V} V</option>`).join('')}</select><select id="profile-field" ${aria('Profile field')} style="max-width:180px">${[['field','Electric field'],['carriers','Electrons & holes'],['potential','Potential'],['temperature','Lattice temperature']].map(([value,label])=>`<option value="${value}">${h(label)}</option>`).join('')}</select></div><div id="depth-plot"></div></div>`:`<div class="note">${h('PINN output is a curve prediction. Use verification or the simulator for converged depth profiles.')}</div>`);
 const draw=()=>chart('#iv-plot',r.points.map(p=>p.voltage_V),[{name:r.engine,y:r.points.map(p=>p.current_A==null?null:Math.abs(p.current_A)*1e6)}],{log:$('#iv-log').checked});$('#iv-log').onchange=draw;draw();
 if(profiles.length){
  $('#profile-bias').value=profiles.length-1;
  const drawDepth=()=>{const p=profiles[Number($('#profile-bias').value)],kind=$('#profile-field').value,x=p.x_m.map(v=>v*1e6);
   if(kind==='field')chart('#depth-plot',p.field_x_m.map(v=>v*1e6),[{name:'electric field',y:p.electric_field_V_m.map(v=>v/1e6)}],{xlabel:'Depth from anode (µm)',ylabel:'Electric field (MV/m)'});
   if(kind==='carriers')chart('#depth-plot',x,[{name:'electrons',y:p.electron_m3},{name:'holes',y:p.hole_m3}],{xlabel:'Depth from anode (µm)',ylabel:'Density (m⁻³)',log:true});
   if(kind==='potential')chart('#depth-plot',x,[{name:'potential',y:p.potential_V}],{xlabel:'Depth from anode (µm)',ylabel:'Potential (V)'});
   if(kind==='temperature')chart('#depth-plot',x,[{name:'lattice temperature',y:p.temperature_K}],{xlabel:'Depth from anode (µm)',ylabel:'Temperature (K)'});
  };$('#profile-bias').onchange=drawDepth;$('#profile-field').onchange=drawDepth;drawDepth();
 }
}
function renderModel(r){
 showOutput('PINN learning & verification',r.validated?'VALIDATION LIMITS PASSED':'EXPERIMENTAL',r);
 metrics([[r.train_devices,'Training devices'],[r.heldout_devices,'Validation devices'],[percent(r.worst_curve_rms_relative),'Worst curve RMS'],[percent(r.maximum_relative),'Maximum point error']]);
 $('#result-content').innerHTML=`<div class="plots">${block('Validation curves','model-curves')}${block('Validation error by device','model-error')}</div><div class="plots">${block('Joint training data loss','training-data')}${block('Physics residual loss','training-physics')}</div><div class="note">${h('A discrete PINN with a neural field decoder, governing-equation residuals, boundary conditions and terminal-current consistency. Approximate fields do not carry Newton-convergence status.')}</div>`;
 if(r.reference_current_A){const lines=[];r.reference_current_A.forEach((y,i)=>{lines.push({name:t('Physics {index}',{index:i}),y:y.map(v=>Math.abs(v)*1e6),color:colors[i%colors.length],width:1});lines.push({name:t('PINN {index}',{index:i}),y:r.predicted_current_A[i].map(v=>Math.abs(v)*1e6),color:colors[i%colors.length],dash:true,width:1})});chart('#model-curves',r.voltage_V||r.base_config.voltages_V,lines)}
 chart('#model-error',r.heldout.map(x=>x.device_id),[{name:'RMS',y:r.heldout.map(x=>100*x.rms_relative)},{name:'maximum',y:r.heldout.map(x=>100*x.maximum_relative)}],{xlabel:'Validation device',ylabel:'Relative error (%)'});
 const histories=r.physics_training||[];
 if(histories.length){chart('#training-data',histories[0].history.map(x=>x.step),histories.map(h=>({name:t('Member {index}',{index:h.member+1}),y:h.history.map(s=>s.data_loss)})),{xlabel:'Physics fine-tuning step',ylabel:'Supervised loss',log:true});chart('#training-physics',histories[0].history.map(x=>x.step),histories.map(h=>({name:t('Member {index}',{index:h.member+1}),y:h.history.map(s=>s.physics_loss)})),{xlabel:'Physics fine-tuning step',ylabel:'Physics residual loss',log:true})}
}
function renderVerification(r){
 showOutput('Independent case verification',r.prediction_engine,r);
 metrics([[percent(r.curve_error.rms_relative),'Curve RMS error'],[percent(r.curve_error.maximum_relative),'Maximum point error'],[r.physics_seconds.toFixed(2)+' s','Simulator runtime'],[r.prediction_engine==='PINN'?r.speedup.toFixed(1)+'×':t('physics fallback'),'Same-case speedup']]);
 $('#result-content').innerHTML=block('Physics reference and model response','verify-plot')+(r.prediction.fallback_reason?`<div class="note warn">${esc(progressText(r.prediction.fallback_reason))}. ${h('This result uses physics fallback; it does not measure surrogate accuracy.')}</div>`:'');
 chart('#verify-plot',r.config.voltages_V,[{name:'physics',y:r.reference.points.map(p=>Math.abs(p.current_A)*1e6)},{name:r.prediction.engine,y:r.prediction.points.map(p=>Math.abs(p.current_A)*1e6),dash:true}]);
}
function renderFit(r){
 showOutput('Inferred device options',statusLabel(r.status),r);
 metrics([[r.scaled_jacobian_rank+' / '+r.selected_unknowns.length,'Scaled sensitivity rank'],[r.chi_squared.toPrecision(3),'Weighted chi-square'],[percent(r.model_vs_physics.rms_relative),'PINN vs physics RMS'],[percent(r.measurement_diagnostics?.global_nrmse??r.physics_vs_measurement.rms_relative),'Measurement global NRMSE']]);
 $('#result-content').innerHTML=`<div class="card"><h2>${h('Fitted options')}</h2><table><thead><tr>${['Option','Fitted value','Local 1-sigma','Physical bounds'].map(x=>`<th>${h(x)}</th>`).join('')}</tr></thead><tbody>${Object.entries(r.parameters).map(([k,p])=>`<tr><td>${esc(feature(k))}</td><td>${p.value.toPrecision(7)}</td><td>${p.local_1sigma==null?h('unavailable'):p.local_1sigma.toPrecision(4)}</td><td>${h('{low} to {high}',{low:p.bounds[0].toPrecision(5),high:p.bounds[1].toPrecision(5)})}</td></tr>`).join('')}</tbody></table>${r.non_unique?`<div class="note warn">${h('Non-unique / weakly identified fit.')} ${esc(r.second_measurement?progressText(r.second_measurement):'')}</div>`:''}</div><div class="plots">${block('Measured, fitted and physics-rechecked curves','fit-curves')}${block('Weighted residuals','fit-residual')}</div><div class="note">${h('Known inputs stay fixed. Local uncertainty includes supplied measurement sigma, per-bias validation error and ensemble spread; global uniqueness is not established.')}</div>`;
 const warnings=[r.high_correlation?'High parameter correlation; local full rank is not global uniqueness.':null,r.ill_conditioned?'Ill-conditioned sensitivity.':null,r.bound_limited?'Fit reaches a parameter bound.':null].filter(Boolean);
 if(warnings.length)$('#result-content').insertAdjacentHTML('afterbegin',`<div class="note warn">${warnings.map(x=>h(x)).join(' ')}</div>`);
 chart('#fit-curves',r.voltage_V,[{name:'measured',y:r.measured_current_A.map(v=>v*1e6)},{name:'PINN fit',y:r.fitted_current_A.map(v=>v*1e6)},{name:'physics recheck',y:r.physics_current_A.map(v=>v*1e6),dash:true}],{ylabel:'Signed current (µA)'});
 chart('#fit-residual',r.voltage_V,[{name:'residual / effective sigma',y:r.weighted_residual}],{ylabel:'Weighted residual'});
}
function renderCampaign(r){
 if(r.kind==='measured_fabrication_feedback')return renderFabrication(r);
 showOutput('Closed-loop design campaign',statusLabel(r.status),r);const history=r.history,summary=r.latest_summary||r.initial_summary;
 metrics([[r.experiments.length,'Simulator experiments'],[history.length?percent(history.at(-1).best_observed_rms):'—','Best solver-verified target RMS'],[summary?.retained_count??'—','Retained option sets'],[history.length?'v'+history.at(-1).model_version:t('initial'),'Accepted model version']]);
 $('#result-content').innerHTML=`<div class="plots">${block('Target and tested experimental curves','campaign-curves')}${block('Best verified target error','campaign-error')}</div><div class="plots">${block('Remaining candidate envelope','campaign-count')}<div class="card"><h2>${h('Remaining option ranges')}</h2><table><thead><tr>${['Design option','Original bounds','Current envelope'].map(x=>`<th>${h(x)}</th>`).join('')}</tr></thead><tbody>${Object.entries(r.options).map(([k,b])=>`<tr><td>${esc(feature(k))}</td><td>${h('{low} to {high}',{low:b[0],high:b[1]})}</td><td>${summary?.ranges?.[k]?h('{low} to {high}',{low:summary.ranges[k][0].toPrecision(6),high:summary.ranges[k][1].toPrecision(6)}):h('No retained candidate')}</td></tr>`).join('')}</tbody></table><div class="note warn">${h('Heuristic envelope, not confidence bounds or a global infeasibility proof. Ranges may widen as new evidence changes the model.')}</div></div></div><div class="card"><h2>${h('Experimental feedback history')}</h2><div class="table-wrap"><table><thead><tr>${['Iteration','Option set','Tested RMS','Retained','PINN trial'].map(x=>`<th>${h(x)}</th>`).join('')}</tr></thead><tbody>${r.experiments.map((e,i)=>`<tr><td>${e.iteration}</td><td>${Object.keys(r.options).map(k=>esc(feature(k))+'='+e.config[k].toPrecision(6)).join('<br>')}</td><td>${percent(e.objective_rms)}</td><td>${history[i]?.retained_count??h('pending')}</td><td>${history[i]?(history[i].updated_model_accepted?h('accepted'):h('rejected; prior model kept')):h('pending update')}</td></tr>`).join('')}</tbody></table></div></div>`;
 chart('#campaign-curves',r.target.voltages_V,[{name:'target',y:r.target.current_A.map(v=>Math.abs(v)*1e6),color:'#183346',width:3},...r.experiments.map(e=>({name:t('Experiment {index}',{index:e.iteration}),y:e.observed_current_A.map(v=>Math.abs(v)*1e6)}))]);
 if(history.length){chart('#campaign-error',history.map(x=>x.iteration),[{name:'best simulator-verified RMS',y:history.map(x=>100*x.best_observed_rms)}],{xlabel:'Experiment iteration',ylabel:'Target RMS error (%)'});chart('#campaign-count',[0,...history.map(x=>x.iteration)],[{name:'retained options',y:[r.initial_summary?.retained_count??history[0].retained_count,...history.map(x=>x.retained_count)]}],{xlabel:'Experiment iteration',ylabel:'Candidate count'})}
}
function renderFabrication(r){
 showOutput('Measured fabrication feedback',statusLabel(r.status),r);
 const history=r.history,p=r.pending,last=r.experiments.at(-1),grid=r.target.voltages_V;
 metrics([[r.experiments.length+' / '+r.budget,'Fabrication observations'],[history.length?percent(history.at(-1).best_nrmse):'—','Best measured target NRMSE'],[last?(last.update_accepted?t('accepted'):t('rejected; prior model kept')):'—','Bias model update'],[r.first_success_round??'—','First tolerance crossing']]);
 $('#result-content').innerHTML=`<div class="note">${h('Measured feedback uses a frozen response surrogate and an uncertain nominal-to-material bias model. All curves in the validation campaign are synthetic; real manufacturing gains are unverified.')}</div><div class="plots">${block('Target, measured and next verified response','fabrication-curves')}${block('Current and best measured error','fabrication-error')}</div><div class="card"><h2>${h('Nominal and inferred material properties')}</h2><table><thead><tr>${['Round','Design option','Nominal','Inferred','Bias model update'].map(x=>`<th>${h(x)}</th>`).join('')}</tr></thead><tbody>${r.experiments.map(e=>Object.keys(r.options).map(k=>`<tr><td>${e.round}</td><td>${esc(feature(k))}</td><td>${e.proposal.nominal_config[k].toPrecision(6)}</td><td>${e.inferred_properties[k].toPrecision(6)}</td><td>${esc(statusLabel(e.calibration_status))} · ${e.update_accepted?h('accepted'):h('rejected; prior model kept')}</td></tr>`).join('')).join('')}${p?Object.keys(r.options).map(k=>`<tr><td>${p.round}</td><td>${esc(feature(k))}</td><td>${p.nominal_config[k].toPrecision(6)}</td><td>${h('Awaiting measurement')}</td><td>${h('Physics verified proposal')}</td></tr>`).join(''):''}</tbody></table></div>`;
 if(r.format>=2)$('#result-content').insertAdjacentHTML('afterbegin',`<div class="note">${h('Calibration accepted: {accepted}; feedback updates applied: {applied}.',{accepted:r.calibration_accepted_count,applied:r.feedback_update_applied_count})} ${h('Latent-device uncertainty and observation uncertainty are recorded separately; coverage is uncalibrated.')}</div>`);
 const series=[{name:t('target'),y:r.target.current_A.map(v=>v*1e6),color:'#183346',width:3},...r.experiments.map(e=>({name:t('Experiment {index}',{index:e.round}),y:e.measurement.current_A.map(v=>v*1e6)}))];
 if(p)series.push({name:t('Next physics verified response'),y:p.physics_verified_current_A.map(v=>v*1e6),dash:true});
 chart('#fabrication-curves',grid,series,{ylabel:'Signed current (µA)'});
 if(history.length)chart('#fabrication-error',history.map(x=>x.round),[{name:t('current error'),y:history.map(x=>x.current_nrmse*100)},{name:t('best error'),y:history.map(x=>x.best_nrmse*100)}],{xlabel:'Experiment iteration',ylabel:'Target NRMSE (%)'});
 if(p){$('#fabrication-measurement').value=JSON.stringify({proposal_id:p.proposal_id,experiment_id:'replace-with-unique-observation-id',provenance:{kind:'laboratory_measurement',source_id:'replace-with-measurement-source'},voltages_V:grid,current_A:[],sigma_A:[],conditions:{ambient_K:r.base_config.ambient_K,wavelength_nm:r.base_config.wavelength_nm},material_measurements:{}},null,2)}
}
function renderDataset(r){showOutput('Physics learning dataset',r.complete?'COMPLETE':'HAS FAILED CASES',r);metrics([[r.train.length,'Training devices'],[(r.val||r.heldout).length,'Validation devices'],[(r.test||[]).length,'Frozen test devices'],[r.base_config.voltages_V.length,'Bias points per device'],[r.excluded.length,'Excluded configurations']]);$('#result-content').innerHTML=`<div class="card"><h2>${h('Whole-device split')}</h2><p>${h('Every voltage point of a configuration stays in one split. The generated dataset is now available in the PINN training selector.')}</p><pre>${esc(JSON.stringify(r.domain,null,2))}</pre></div>`}
function renderResult(action,result){lastRendered={action,result};if(['solve','predict'].includes(action))renderCurve(result);else if(action==='train')renderModel(result);else if(action==='verify')renderVerification(result);else if(action==='calibrate')renderFit(result);else if(action==='dataset')renderDataset(result);else renderCampaign(result)}
async function run(payload){
 if(busy||switching)return;payload.workspace=activeWorkspace;busy=true;$('#workspace-select').disabled=true;document.querySelectorAll('.job-action').forEach(b=>b.disabled=true);$('#status').className='status';currentStatus={headline:'Working · {action}',progress:'queued',params:{action:payload.action},log:[]};renderStatus();$('#status .progress').className='progress running';
 try{
  const {id}=await post('/api/jobs',payload);let j;
  while(true){j=await api('/api/jobs/'+id);currentStatus.progress=j.progress||j.status;currentStatus.log=j.log||[];renderStatus();if(['complete','failed','interrupted'].includes(j.status))break;await new Promise(r=>setTimeout(r,1500))}
  if(j.status!=='complete')throw Error(j.error||j.status);
  currentStatus={headline:'Completed · {action}',progress:'Results and evidence are saved locally.',params:{action:payload.action},log:currentStatus.log};renderStatus();
  $('#downloads').innerHTML=(j.files||[]).map(f=>`<a href="${esc(f.url)}" download>${esc(f.name)}</a>`).join('');
  if(payload.action==='solve'){lastPhysics=j.result;lastPhysicsId=id}
  await refresh(j.result.model_id||$('#active-model').value);if(j.result.campaign_id)$('#campaign-select').value=j.result.campaign_id;if(j.result.dataset_id)$('#dataset-select').value=j.result.dataset_id;
  renderResult(payload.action,j.result);$('#output').scrollIntoView({behavior:'smooth',block:'start'});
 }catch(e){fail(e)}finally{busy=false;$('#workspace-select').disabled=false;document.querySelectorAll('.job-action').forEach(b=>b.disabled=false);$('#status .progress').className='progress'}
}
function renderHistory(){
 const rows=Object.values(catalog.jobs||{}).sort((a,b)=>(b.created_utc||'').localeCompare(a.created_utc||''));
 $('#history').innerHTML=rows.map(j=>`<tr><td>${esc((j.created_utc||'').replace('T',' ').slice(0,19))}</td><td>${esc(actionLabel(j.action))}</td><td>${esc(statusLabel(j.status))}</td><td>${j.status==='complete'?`<button class="secondary mini" data-open-job="${j.id}">${h('Open result')}</button>`:esc(progressText(j.error||j.progress||''))}</td></tr>`).join('');
 document.querySelectorAll('[data-open-job]').forEach(b=>b.onclick=async()=>{try{const j=await api('/api/jobs/'+b.dataset.openJob);if(j.action==='solve'){lastPhysics=j.result;lastPhysicsId=j.id}renderResult(j.action,j.result);$('#downloads').innerHTML=(j.files||[]).map(f=>`<a href="${esc(f.url)}" download>${esc(f.name)}</a>`).join('');$('#output').scrollIntoView({behavior:'smooth'})}catch(e){fail(e)}});
}
$('#reset-case').onclick=()=>{cfg=structuredClone(schema.config);renderCase()};$('#export-case').onclick=()=>download('PDetector_'+activeWorkspace+'.json',readCase());$('#save-case').onclick=async()=>{try{const name=t(activeWorkspace==='one_layer'?'Uniform wafer':'Five-layer case')+' '+new Date().toLocaleTimeString(intl.getLocale());await post('/api/cases',{name,config:readCase()});await refresh();currentStatus={headline:'Saved {name}',progress:'Results and evidence are saved locally.',params:{name},log:[]};renderStatus()}catch(e){fail(e)}};$('#saved-case').onchange=()=>{if($('#saved-case').value){cfg=structuredClone(catalog.cases[$('#saved-case').value].config);renderCase()}};$('#apply-case').onclick=()=>{try{const imported=JSON.parse($('#case-json').value);if((imported.workspace||'five_layer')!==activeWorkspace)throw Error(t('Configuration belongs to another workspace'));const next={...structuredClone(schema.config),...imported};if(!Array.isArray(next.voltages_V))throw Error(t('voltages_V must be an array'));cfg=next;renderCase()}catch(e){fail(e)}};$('#case-file').onchange=async e=>{try{$('#case-json').value=await e.target.files[0].text();$('#apply-case').click()}catch(e){fail(e)}};
$('#solve').onclick=()=>run({action:'solve',config:readCase()});$('#predict-case').onclick=()=>{try{run({action:'predict',config:readCase(),model_id:needModel()})}catch(e){fail(e)}};$('#verify-case').onclick=$('#verify-lab').onclick=()=>{try{run({action:'verify',config:readCase(),model_id:needModel()})}catch(e){fail(e)}};
$('#add-domain').onclick=()=>{try{readDomain();if(Object.keys(domain).length>=4)throw Error(t('Use at most four features'));const k=Object.keys(schema.ranges).find(k=>!(k in domain)&&!['mesh_factor','interface_smoothing_um'].includes(k));domain[k]=schema.ranges[k];renderDomain()}catch(e){fail(e)}};$('#generate-data').onclick=()=>{try{run({action:'dataset',config:readCase(),domain:readDomain(),grid_size:Number($('#grid-size').value),val_count:Number($('#holdouts').value),test_count:Number($('#test-count').value)})}catch(e){fail(e)}};$('#train').onclick=()=>{try{const id=$('#dataset-select').value;if(!id)throw Error(t('Generate a physics dataset first'));run({action:'train',dataset_id:id,settings:{adam_epochs:Number($('#epochs').value),lbfgs_steps:Number($('#lbfgs').value),physics_steps:Number($('#physics-steps').value),physics_weight:Number($('#physics-weight').value),ensemble:Number($('#ensemble').value),width:Number($('#width').value)}})}catch(e){fail(e)}};$('#inspect-model').onclick=()=>{try{needModel();renderResult('train',modelMeta);$('#output').scrollIntoView({behavior:'smooth'})}catch(e){fail(e)}};$('#active-model').onchange=()=>selectModel().catch(fail);$('#model-file').onchange=async e=>{try{const file=e.target.files[0],bytes=new Uint8Array(await file.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=32768)binary+=String.fromCharCode(...bytes.subarray(i,i+32768));const r=await post('/api/model/import',{name:file.name,data:btoa(binary),workspace:activeWorkspace});await refresh(r.id);currentStatus={headline:'Imported numeric PINN bundle',progress:'Results and evidence are saved locally.',params:{},log:[]};renderStatus()}catch(e){fail(e)}};
function setMeasurement(spec){$('#measurement').value=JSON.stringify(spec,null,2);renderUnknowns(spec)}
$('#measurement-last').onclick=()=>{try{needModel();if(!lastPhysics)throw Error(t('Run or reopen a simulator experiment from history first'));const names=unknowns().map(s=>s.name),c=structuredClone(lastPhysics.config),specs=names.map(name=>{c[name]=modelMeta.base_config[name];return{name,bounds:modelMeta.domain[name],initial:c[name]}});setMeasurement({config:c,conditions:{ambient_K:c.ambient_K,wavelength_nm:c.wavelength_nm},voltages_V:c.voltages_V,current_A:lastPhysics.points.map(p=>p.current_A),sigma_A:lastPhysics.points.map(p=>Math.max(Math.abs(p.current_A)*.005,1e-10)),unknowns:specs})}catch(e){fail(e)}};$('#measurement-example').onclick=async()=>{try{setMeasurement(await api('/api/example?workspace='+activeWorkspace))}catch(e){fail(e)}};$('#measurement-file').onchange=async e=>{try{setMeasurement(JSON.parse(await e.target.files[0].text()))}catch(e){fail(e)}};$('#measurement-csv').onchange=async e=>{try{const spec=JSON.parse($('#measurement').value),lines=(await e.target.files[0].text()).trim().split(/\r?\n/),headers=lines.shift().split(',').map(s=>s.trim().replace(/^"|"$/g,'')),rows=lines.filter(x=>x.trim()).map(x=>x.split(',').map(s=>{const cell=s.trim().replace(/^"|"$/g,'');if(!cell.trim()||!Number.isFinite(Number(cell)))throw Error(t('CSV cells must be finite and nonempty'));return Number(cell)}));for(const key of ['voltage_V','current_A','sigma_A']){const i=headers.indexOf(key);if(i<0)throw Error(t('CSV needs voltage_V,current_A,sigma_A'));spec[key==='voltage_V'?'voltages_V':key]=rows.map(r=>{if(!Number.isFinite(r[i])||(key==='sigma_A'&&r[i]<=0))throw Error(t('CSV needs finite values and positive sigma'));return r[i]})}setMeasurement(spec)}catch(e){fail(e)}};$('#fit').onclick=()=>{try{const spec=JSON.parse($('#measurement').value);spec.unknowns=unknowns();if(!spec.unknowns.length)throw Error(t('Select at least one unknown'));document.querySelectorAll('[data-unknown]').forEach(row=>{spec.config[row.dataset.unknown]=Number(row.querySelector('.u-init').value)});$('#measurement').value=JSON.stringify(spec,null,2);run({action:'calibrate',model_id:needModel(),measurement:spec})}catch(e){fail(e)}};
$('#target-last').onclick=()=>{try{if(!lastPhysics)throw Error(t('Run or reopen a simulator experiment first'));$('#target').value=JSON.stringify({voltages_V:lastPhysics.config.voltages_V,current_A:lastPhysics.points.map(p=>p.current_A),rms_tolerance:.02},null,2)}catch(e){fail(e)}};$('#target-example').onclick=async()=>{try{$('#target').value=JSON.stringify(await api('/api/target?workspace='+activeWorkspace),null,2)}catch(e){fail(e)}};$('#target-file').onchange=async e=>{try{const spec=JSON.parse(await e.target.files[0].text());$('#target').value=JSON.stringify(spec.target||spec,null,2)}catch(e){fail(e)}};$('#create-campaign').onclick=()=>{try{run({action:'campaign_create',model_id:needModel(),spec:{config:readCase(),target:JSON.parse($('#target').value),options:JSON.parse($('#inverse-domain').value)}})}catch(e){fail(e)}};function campaignId(){const id=$('#campaign-select').value;if(!id)throw Error(t('Create or choose an inverse campaign first'));return id}$('#run-iteration').onclick=()=>{try{const value=$('#proposed-design').value.trim();run({action:'campaign_step',campaign_id:campaignId(),steps:Number($('#iterations').value),...(value?{design:JSON.parse(value)}:{})})}catch(e){fail(e)}};$('#open-campaign').onclick=async()=>{try{renderCampaign(await api('/api/campaigns/'+campaignId()));$('#output').scrollIntoView({behavior:'smooth'})}catch(e){fail(e)}};$('#ingest-experiment').onclick=()=>{try{const id=$('#experiment-select').value;if(!id)throw Error(t('Choose a simulator experiment'));run({action:'campaign_ingest',campaign_id:campaignId(),experiment_job_id:id})}catch(e){fail(e)}};$('#experiment-file').onchange=async e=>{try{run({action:'campaign_ingest',campaign_id:campaignId(),experiment:JSON.parse(await e.target.files[0].text())})}catch(e){fail(e)}};$('#refresh-history').onclick=()=>refresh().catch(fail);


const waferCopy={
 'FIVE-LAYER 1D PROTOTYPE':'UNIFORM WAFER / 1D',
 'Five-layer device':'Uniform wafer',
 '1D five-layer prototype':'1D uniform wafer',
 'Anode 0 V → cathode +reverse bias · all regions InP':'Two ohmic contacts · uniform InP · applied bias',
 'Configure the five-layer stack and inspect I–V curves and depth profiles.':'Configure a uniform wafer and inspect I–V curves and depth profiles.',
 'The thin transition grades doping from p to n. Layer roles stay fixed in this five-layer prototype.':'One homogeneous slab with uniform n-type or p-type doping. No internal junction. Doping and mobility can be correlated; independent metrology helps calibration.',
 'This is a numerical five-layer prototype. Experimental accuracy, heterojunctions and Geiger/transient behavior are outside the current model.':'Ideal uniform InP photoconductor. Simulator evidence supports screening and experiment planning; fabrication yield improvement is not yet measured.',
 'The target and search bounds must be compatible with the active PINN. This release searches the five-layer all-InP prototype only.':'The target and search bounds must match the uniform-wafer model. Verify proposed wafer options with physics before planning fabrication.',
 'PDetector · Local model-based photodetector design · Five-layer 1D all-InP prototype · Physics, trained models and campaign evidence remain in the APD project.':'PDetector · Uniform-wafer fabrication planning · Ideal 1D InP material · Simulator evidence, not measured manufacturing yield.',
 'Requested reverse biases (V)':'Applied biases (V)',
 'Ready to explore the five-layer model.':'Ready to explore the uniform wafer.'
};
function workspaceCopy(){
 document.querySelectorAll('[data-i18n]').forEach(node=>{
  const original=node.dataset.workspaceOriginal||node.dataset.i18n;
  if(waferCopy[original]){node.dataset.workspaceOriginal=original;node.dataset.i18n=activeWorkspace==='one_layer'?waferCopy[original]:original}
 });
 $('#wafer-controls').hidden=activeWorkspace!=='one_layer';
 $('#fabrication-controls').hidden=activeWorkspace!=='one_layer';
 $('#proposed-design').placeholder=activeWorkspace==='one_layer'?'{"doping_cm3":1.02e14,"mobility_scale":1.03}':'{"n_layer_um":1.22,"ionization_scale":1.03}';
 translateDOM();navigate(currentView,false);
 if(activeWorkspace==='one_layer'&&currentView==='simulator')$('#page-subtitle').textContent=t(waferCopy[titles.simulator[2]]);
}
async function switchWorkspace(name){
 if(busy||switching)return;
 switching=true;$('#workspace-select').disabled=true;document.querySelectorAll('.job-action').forEach(b=>b.disabled=true);
 try{
 if(schema){
  const fields={};document.querySelectorAll('input[id],select[id],textarea[id]').forEach(e=>{if(e.type!=='file'&&e.id!=='workspace-select')fields[e.id]={value:e.value,checked:e.checked}});
  const fitRows=[...document.querySelectorAll('[data-unknown]')].map(r=>({name:r.dataset.unknown,values:[...r.querySelectorAll('input')].map(e=>({value:e.value,checked:e.checked}))}));
  workspaceStates[activeWorkspace]={cfg:readCase(),domain:readDomain(),lastPhysics,lastPhysicsId,lastRendered,currentView,fields,fitRows,downloads:$('#downloads').innerHTML};
 }
 const nextSchema=await api('/api/schema?workspace='+encodeURIComponent(name));
 activeWorkspace=name;schema=nextSchema;const saved=workspaceStates[name];
 cfg=structuredClone(saved?.cfg||schema.config);domain=structuredClone(saved?.domain||schema.domain);
 lastPhysics=saved?.lastPhysics||null;lastPhysicsId=saved?.lastPhysicsId||null;lastRendered=null;modelMeta=null;
 $('#workspace-select').value=name;
 try{localStorage.setItem('pdetector.workspace',name)}catch{}
 ['#measurement','#target','#inverse-domain','#proposed-design','#downloads','#result-content'].forEach(id=>{const e=$(id);if('value' in e)e.value='';else e.innerHTML=''});
 $('#output').classList.remove('visible');$('#unknown-inputs').innerHTML='';updateModelSummary();workspaceCopy();
 renderCase();renderDomain();await refresh(saved?.fields?.['active-model']?.value);
 if(saved){
  if(saved.fields['active-model'])$('#active-model').value=saved.fields['active-model'].value;
  await selectModel();
  navigate(saved.currentView,false);
  if(saved.lastRendered)renderResult(saved.lastRendered.action,saved.lastRendered.result);
  for(const [id,state] of Object.entries(saved.fields)){const e=document.getElementById(id);if(e&&e.type!=='file'){e.value=state.value;e.checked=state.checked}}
  for(const row of saved.fitRows){const r=[...document.querySelectorAll('[data-unknown]')].find(r=>r.dataset.unknown===row.name);if(r)[...r.querySelectorAll('input')].forEach((e,i)=>{e.value=row.values[i].value;e.checked=row.values[i].checked})}
  for(const id of ['iv-log','profile-bias','profile-field'])document.getElementById(id)?.onchange?.();
  $('#downloads').innerHTML=saved.downloads;
 }else{
  const one=name==='one_layer',defaults=one?{holdouts:6,'test-count':6,epochs:800,lbfgs:200,'physics-steps':20,'physics-weight':.001,ensemble:3,width:32}:{holdouts:10,'test-count':14,epochs:1600,lbfgs:350,'physics-steps':80,'physics-weight':.03,ensemble:3,width:48};
  for(const [id,value] of Object.entries(defaults))document.getElementById(id).value=value;
  navigate('simulator',false);$('#inverse-domain').value=JSON.stringify(modelMeta?.domain||domain,null,2);
 }
 currentStatus={headline:name==='one_layer'?'Ready to explore the uniform wafer.':'Ready to explore the five-layer model.',progress:'Configure a device or inspect the delivered trained PINN.',params:{},log:[]};
 workspaceCopy();renderStatus();
 }finally{switching=false;$('#workspace-select').disabled=false;document.querySelectorAll('.job-action').forEach(b=>b.disabled=false)}
}
$('#workspace-select').onchange=()=>switchWorkspace($('#workspace-select').value).catch(fail);

document.querySelectorAll('.nav').forEach(b=>b.onclick=()=>{navigate(b.dataset.view);workspaceCopy()});
document.querySelectorAll('[data-locale]').forEach(button=>button.onclick=()=>setLanguage(button.dataset.locale));
let savedLanguage='en';try{savedLanguage=localStorage.getItem('pdetector.language')||'en'}catch{/* Locale still works without storage. */}
setLanguage(intl.supported.includes(savedLanguage)?savedLanguage:'en',false);
let savedWorkspace='five_layer';try{savedWorkspace=localStorage.getItem('pdetector.workspace')||'five_layer'}catch{}
switchWorkspace(['five_layer','one_layer'].includes(savedWorkspace)?savedWorkspace:'five_layer').catch(fail);

$('#create-fabrication').onclick=()=>{try{run({action:'fabrication_create',model_id:needModel(),spec:{config:readCase(),target:JSON.parse($('#target').value),options:JSON.parse($('#inverse-domain').value),budget:6}})}catch(e){fail(e)}};
$('#propose-fabrication').onclick=()=>{try{run({action:'fabrication_propose',campaign_id:campaignId()})}catch(e){fail(e)}};
$('#ingest-fabrication').onclick=()=>{try{run({action:'fabrication_ingest',campaign_id:campaignId(),measurement:JSON.parse($('#fabrication-measurement').value)})}catch(e){fail(e)}};
$('#fabrication-file').onchange=async e=>{try{$('#fabrication-measurement').value=JSON.stringify(JSON.parse(await e.target.files[0].text()),null,2)}catch(e){fail(e)}};
