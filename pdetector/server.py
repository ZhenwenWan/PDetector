"""PDetector local browser app with durable jobs, cases, models and campaigns."""
import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from urllib.parse import urlparse,unquote,parse_qs
import uuid
from simulator.export import write_json
from .workspaces import DEFAULT,DOMAIN,RANGES,LAYERS,validate,workspace,schema,ONE_DEFAULT
from .store import ROOT,WORK,Store


def ui_revision():
    digest=hashlib.sha256()
    for name in ('web.html','i18n.js','app.js'):digest.update((ROOT/name).read_bytes())
    return digest.hexdigest()[:12]


def make_server(port=8766,store=None):
    store=store or Store();executor=ThreadPoolExecutor(max_workers=1)

    def public_file(file):
        return '/files/'+Path(file).resolve().relative_to(ROOT).as_posix()

    def register_model(path,label,key=None):
        from .pinn import load
        model=load(path)
        value={'name':label,'path':str(Path(path).resolve()),'url':public_file(path),
            'workspace':workspace(model.meta['base_config']),'validated':model.meta['validated'],'version':model.meta['version'],
            'domain':model.meta['domain'],'rms_relative':model.meta['worst_curve_rms_relative'],
            'maximum_relative':model.meta['maximum_relative']}
        return store.add('models',value,key)

    def bootstrap():
        data=store.catalog()
        if (ROOT/'results/pinn/model.zip').exists() and 'bundled' not in data['models']:
            register_model(ROOT/'results/pinn/model.zip','Delivered five-layer PINN','bundled')
        if (ROOT/'results/dataset/dataset.json').exists() and 'bundled' not in data['datasets']:
            store.add('datasets',{'name':'Delivered 25/8 device split','path':str(ROOT/'results/dataset/dataset.json')},'bundled')
        demonstration=ROOT/'results/validation/campaign/campaign.json'
        if demonstration.exists() and 'demonstration' not in data['campaigns']:
            state=json.loads(demonstration.read_text())
            store.add('campaigns',{'name':'Delivered three-experiment demonstration','path':str(demonstration),
                'status':state['status'],'iterations':len(state['history'])},'demonstration')
        for group,file,label in [('models','model/model.zip','Uniform-wafer PINN'),('datasets','dataset/dataset.json','Uniform-wafer 25/6/6 split'),('campaigns','campaign/campaign.json','Uniform-wafer fabrication campaign')]:
            path=ROOT/'results/one_layer'/file
            archived_campaign=group=='campaigns' and Path(data[group].get('one_layer',{}).get('path','')).resolve()==path.resolve()
            if path.exists() and ('one_layer' not in data[group] or archived_campaign):
                if group=='models':register_model(path,label,'one_layer')
                else:
                    if group=='campaigns':
                        # Keep released, SHA-logged campaign evidence immutable.
                        # Interactive continuation operates on a durable user copy.
                        import shutil
                        from .inverse import portable
                        destination=store.root/'campaigns'/'one_layer'
                        if not destination.exists():
                            shutil.copytree(path.parent,destination)
                            state=json.loads((destination/'campaign.json').read_text())
                            state['model_path']=portable(destination/Path(state['model_path']).parent.name/'model.zip')
                            write_json(destination/'campaign.json',state)
                        path=destination/'campaign.json'
                    store.add(group,{'name':label,'path':str(path),'workspace':'one_layer'},'one_layer')
        if 'uniform' not in data['cases']:
            store.add('cases',{'name':'Uniform InP wafer','config':ONE_DEFAULT,'workspace':'one_layer'},'uniform')
        if 'reference' not in data['cases']:
            store.add('cases',{'name':'Five-layer reference device','config':DEFAULT},'reference')

    def result_job(jobid,result,path):
        write_json(path,result)
        files=[]
        for file in sorted(path.parent.iterdir()):
            if file.is_file():files.append({'name':file.name,'url':public_file(file)})
        store.update('jobs',jobid,status='complete',result_path=str(path),files=files)

    def run(jobid,payload):
        out=store.root/'runs'/jobid;out.mkdir(parents=True,exist_ok=True)
        store.update('jobs',jobid,status='running')
        def progress(message):
            job=store.get('jobs',jobid);lines=job.get('log',[])+[str(message)]
            store.update('jobs',jobid,progress=str(message),log=lines[-200:])
        try:
            action=payload['action']
            if action=='solve':
                from .workspaces import solve_curve
                from .exports import export_curve
                result=solve_curve(payload['config'],progress);export_curve(result,out)
                result_job(jobid,result,out/'result.json')
            elif action=='predict':
                from .pinn import curve
                from .exports import export_curve
                model_path=store.get('models',payload['model_id'])['path']
                result=curve(payload['config'],model_path);export_curve(result,out)
                result_job(jobid,result,out/'result.json')
            elif action=='dataset':
                from .dataset import generate
                result=generate(out,payload['config'],payload['domain'],payload.get('grid_size',5),payload.get('holdouts',8),progress,
                                val_count=payload.get('val_count',10),test_count=payload.get('test_count',14))
                key=store.add('datasets',{'name':payload.get('name','Uniform-wafer physics dataset' if payload.get('workspace')=='one_layer' else 'Five-layer physics dataset'),'path':str(out/'dataset.json'),'workspace':payload.get('workspace','five_layer')})
                result['dataset_id']=key;result_job(jobid,result,out/'result.json')
            elif action=='train':
                from .pinn import train
                dataset=store.get('datasets',payload['dataset_id'])['path']
                model=train(dataset,out,payload.get('settings'),progress)
                key=register_model(out/'model.zip',payload.get('name','Uniform-wafer PINN' if payload.get('workspace')=='one_layer' else 'Five-layer PINN'))
                result=dict(model.meta,model_id=key,voltage_V=model.meta['base_config']['voltages_V'],
                    reference_current_A=model.arrays['heldout_current'].tolist(),
                    predicted_current_A=model.predict_units(model.arrays['heldout_x'])[0].tolist())
                result_job(jobid,result,out/'result.json')
            elif action=='verify':
                from .pinn import verify_case
                from .exports import report
                result=verify_case(payload['config'],store.get('models',payload['model_id'])['path'],out)
                report('verification',result,out);result_job(jobid,result,out/'verification.json')
            elif action=='calibrate':
                from .calibrator import fit
                from .exports import report
                result=fit(payload['measurement'],store.get('models',payload['model_id'])['path'],out,payload.get('starts',5),progress)
                report('calibration',result,out);result_job(jobid,result,out/'fit.json')
            elif action in ('fabrication_create','fabrication_propose','fabrication_ingest'):
                from . import fabrication
                if payload.get('workspace')!='one_layer':raise ValueError('Fabrication feedback requires the one-layer workspace')
                if action=='fabrication_create':
                    result=fabrication.create(payload['spec'],store.get('models',payload['model_id'])['path'],out)
                    path=out/'campaign.json'
                    key=store.add('campaigns',{'name':payload.get('name','Measured fabrication feedback'),'path':str(path),'workspace':'one_layer','kind':result['kind']})
                else:
                    key=payload['campaign_id'];path=Path(store.get('campaigns',key)['path'])
                    if fabrication.read(path).get('kind')!='measured_fabrication_feedback':raise ValueError('Select a measured fabrication campaign')
                    result=fabrication.propose(path) if action=='fabrication_propose' else fabrication.ingest(path,payload['measurement'])
                result['campaign_id']=key;fabrication.save(path,result)
                store.update('campaigns',key,status=result['status'],iterations=len(result['history']))
                write_json(out/'result.json',result);result_job(jobid,result,out/'result.json')
            elif action=='campaign_create':
                from .inverse import create
                from .exports import report
                result=create(payload['spec'],store.get('models',payload['model_id'])['path'],out,payload.get('pool_size',768))
                key=store.add('campaigns',{'name':payload.get('name','Target matching campaign'),'path':str(out/'campaign.json'),'workspace':payload.get('workspace','five_layer')})
                result['campaign_id']=key;write_json(out/'campaign.json',result)
                report('campaign',result,out);result_job(jobid,result,out/'campaign.json')
            elif action in ('campaign_step','campaign_ingest'):
                from .inverse import step,ingest,resolve_model
                from .exports import report
                entry=store.get('campaigns',payload['campaign_id']);path=Path(entry['path'])
                if json.loads(path.read_text(encoding='utf-8')).get('kind')=='measured_fabrication_feedback':
                    raise ValueError('Measured campaigns use propose/measure/calibrate; simulator assimilation cannot consume them')
                if action=='campaign_ingest':
                    if 'experiment' in payload:curve=payload['experiment']
                    else:
                        source=store.get('jobs',payload['experiment_job_id'])
                        curve=json.loads(Path(source['result_path']).read_text())
                    result=ingest(path,curve,progress)
                else:
                    steps=payload.get('steps',1)
                    if type(steps) is not int or not 1<=steps<=10:raise ValueError('Run 1..10 iterations at a time')
                    for _ in range(steps):result=step(path,progress,payload.get('design'))
                result['campaign_id']=payload['campaign_id'];write_json(path,result)
                modelid=register_model(resolve_model(result['model_path']),f'Campaign PINN v{result["history"][-1]["model_version"]}')
                result['model_id']=modelid
                store.update('campaigns',payload['campaign_id'],status=result['status'],iterations=len(result['history']))
                report('campaign',result,path.parent);write_json(out/'result.json',result)
                result_job(jobid,result,out/'result.json')
                job=store.get('jobs',jobid)
                for file in [path,path.parent/'history.csv',resolve_model(result['model_path'])]:
                    job['files'].append({'name':file.name,'url':public_file(file)})
                store.update('jobs',jobid,files=job['files'])
            else:raise ValueError('Unknown action')
        except Exception as error:
            store.update('jobs',jobid,status='failed',error=str(error))

    class Handler(BaseHTTPRequestHandler):
        def reply(self,value,status=200):
            data=json.dumps(value,allow_nan=False).encode();self.send_response(status)
            self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)

        def file(self,file):
            if not file.is_file():return self.reply({'error':'File not found'},404)
            data=file.read_bytes()
            frontend=file.parent==ROOT and file.name in ('web.html','i18n.js','app.js')
            if frontend and file.name=='web.html':
                source=data.decode('utf-8')
                for name in ('i18n.js','app.js'):
                    version=hashlib.sha256((ROOT/name).read_bytes()).hexdigest()[:12]
                    source=source.replace(f'src="/{name}"',f'src="/{name}?v={version}"')
                data=source.encode('utf-8')
            self.send_response(200)
            content_type=mimetypes.guess_type(file.name)[0] or 'application/octet-stream'
            self.send_header('Content-Type',content_type+('; charset=utf-8' if frontend else ''))
            if frontend:
                self.send_header('Cache-Control','no-store, max-age=0')
                self.send_header('Pragma','no-cache')
                self.send_header('Expires','0')
            self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)

        def do_GET(self):
            try:
                path=unquote(urlparse(self.path).path)
                if path=='/':return self.file(ROOT/'web.html')
                if path in ('/i18n.js','/app.js'):return self.file(ROOT/path[1:])
                if path=='/api/schema':return self.reply(schema(parse_qs(urlparse(self.path).query).get('workspace',['five_layer'])[0]))
                if path=='/api/catalog':
                    bootstrap();catalog=store.catalog();name=parse_qs(urlparse(self.path).query).get('workspace',['five_layer'])[0];schema(name)
                    return self.reply({group:{key:row for key,row in rows.items() if row.get('workspace','five_layer')==name} for group,rows in catalog.items()})
                if path.startswith('/api/jobs/'):
                    job=store.get('jobs',path.rsplit('/',1)[-1])
                    if job['status']=='complete':job['result']=json.loads(Path(job['result_path']).read_text())
                    return self.reply(job)
                if path.startswith('/api/models/'):
                    from .pinn import load
                    model=load(store.get('models',path.rsplit('/',1)[-1])['path'])
                    return self.reply(dict(model.meta,voltage_V=model.meta['base_config']['voltages_V'],
                        reference_current_A=model.arrays['heldout_current'].tolist(),
                        predicted_current_A=model.predict_units(model.arrays['heldout_x'])[0].tolist()))
                if path.startswith('/api/campaigns/'):
                    row=store.get('campaigns',path.rsplit('/',1)[-1]);return self.reply(json.loads(Path(row['path']).read_text()))
                if path=='/api/example':
                    name=parse_qs(urlparse(self.path).query).get('workspace',['five_layer'])[0];schema(name)
                    file=ROOT/('results/one_layer/measurement.json' if name=='one_layer' else 'results/validation/measurement.json')
                    return self.file(file)
                if path=='/api/target':
                    name=parse_qs(urlparse(self.path).query).get('workspace',['five_layer'])[0];schema(name)
                    file=ROOT/('results/one_layer/target.json' if name=='one_layer' else 'examples/target.json')
                    return self.reply(json.loads(file.read_text())['target'])
                if path=='/report':
                    language=parse_qs(urlparse(self.path).query).get('lang',['en'])[0]
                    if language not in ('en','zh-CN'):raise ValueError('Unsupported report language')
                    suffix='_CN' if language=='zh-CN' else ''
                    return self.file(ROOT.parent/f'output/pdf/PDetector_Framework_Implementation_Report{suffix}.pdf')
                if path.startswith('/files/'):
                    file=(ROOT/path[len('/files/'):]).resolve()
                    if not file.is_relative_to(ROOT.resolve()) or file.parts[len(ROOT.parts)] not in ('results','workspace'):
                        return self.reply({'error':'Artifact not found'},404)
                    return self.file(file)
                return self.reply({'error':'Not found'},404)
            except (ValueError,KeyError,OSError,TypeError) as e:self.reply({'error':str(e)},400)

        def do_POST(self):
            try:
                origin=self.headers.get('Origin')
                if origin and urlparse(origin).netloc!=self.headers.get('Host'):return self.reply({'error':'Origin mismatch'},403)
                if self.headers.get_content_type()!='application/json':raise ValueError('Expected JSON')
                size=int(self.headers.get('Content-Length',0))
                if not 0<size<=40_000_000:raise ValueError('Payload limit is 40 MB')
                data=json.loads(self.rfile.read(size))
                if self.path=='/api/cases':
                    c=validate(data['config']);key=store.add('cases',{'name':str(data.get('name','Five-layer case'))[:120],'config':c,'workspace':workspace(c)})
                    return self.reply({'id':key},201)
                if self.path=='/api/model/import':
                    content=base64.b64decode(data['data'],validate=True)
                    if len(content)>25_000_000:raise ValueError('Model archive exceeds 25 MB')
                    key=uuid.uuid4().hex;out=store.root/'models'/key;out.mkdir(parents=True)
                    (out/'model.zip').write_bytes(content)
                    from .pinn import load
                    imported=load(out/'model.zip')
                    if workspace(imported.meta['base_config'])!=data.get('workspace','five_layer'):raise ValueError('Model belongs to another workspace')
                    register_model(out/'model.zip',str(data.get('name','Imported PINN'))[:120],key)
                    return self.reply({'id':key},201)
                if self.path=='/api/jobs':
                    allowed={'solve','predict','dataset','train','verify','calibrate','campaign_create','campaign_step','campaign_ingest','fabrication_create','fabrication_propose','fabrication_ingest'}
                    if data.get('action') not in allowed:raise ValueError('Unknown workflow action')
                    name=data.get('workspace','five_layer');schema(name)
                    configurations=[data[k] for k in ('config',) if k in data]
                    if 'measurement' in data and data.get('action')!='fabrication_ingest':
                        configurations.extend(item['config'] for item in data['measurement'].get('measurements',[data['measurement']]))
                    if 'spec' in data and 'config' in data['spec']:configurations.append(data['spec']['config'])
                    for c in configurations:
                        validate(c)
                        if workspace(c)!=name:raise ValueError('Configuration belongs to another workspace')
                    for field,group in [('model_id','models'),('dataset_id','datasets'),('campaign_id','campaigns'),('experiment_job_id','jobs')]:
                        if field in data and store.get(group,data[field]).get('workspace','five_layer')!=name:
                            raise ValueError('Selected artifact belongs to another workspace')
                    if data['action'].startswith('fabrication_') and name!='one_layer':raise ValueError('Fabrication feedback requires the one-layer workspace')
                    key=store.add('jobs',{'action':data['action'],'workspace':name,'status':'queued','created_utc':datetime.now(timezone.utc).isoformat(),'log':[]})
                    executor.submit(run,key,data);return self.reply({'id':key},202)
                return self.reply({'error':'Not found'},404)
            except (ValueError,KeyError,TypeError,OSError,RuntimeError) as e:self.reply({'error':str(e)},400)

        def log_message(self,*args):pass

    bootstrap();server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    server.executor=executor;server.store=store
    return server


def serve(port=8766,open_browser=True):
    server=make_server(port);url=f'http://127.0.0.1:{server.server_port}/?ui={ui_revision()}'
    print('PDetector: '+url,flush=True)
    if open_browser:
        import webbrowser;webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close();server.executor.shutdown(wait=True,cancel_futures=True)
