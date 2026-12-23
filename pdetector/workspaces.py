"""Workspace routing. The original five-layer schema and physics stay frozen."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from . import config as five
from . import physics as five_physics

DEFAULT=five.DEFAULT
DOMAIN=five.DOMAIN
RANGES=five.RANGES
LAYERS=five.LAYERS
ONE_DEFAULT={
    'workspace':'one_layer','thickness_um':10.,'doping_cm3':1e14,'doping_type':'n',
    'diameter_um':20.,'ambient_K':300.,'optical_power_W':1e-8,'wavelength_nm':650.,
    'absorption_m_inv':1e6,'reflectance':.3,'mobility_scale':1.,'lifetime_scale':1.,
    'mesh_factor':1,'voltages_V':[0.,.1,.2,.3,.4,.5],
    'avalanche':False,'isothermal':True,'saturation':True,'material':{},
    'ionization_scale':1.,'ionization_law':'quay_temperature_table',
    'electron_vsat_m_s':6.8e4,'hole_vsat_m_s':4.9e4,
    'thermal_option':'both_fixed','heat_transfer_W_m2K':1e5}
ONE_RANGES={
    'thickness_um':[2.,50.],'doping_cm3':[1e12,1e16],
    'diameter_um':[5.,100.],'ambient_K':[298.,448.],
    'optical_power_W':[0.,1e-7],'wavelength_nm':[400.,850.],
    'absorption_m_inv':[1e4,1e7],'reflectance':[0.,.95],
    'mobility_scale':[.5,1.5],'lifetime_scale':[.2,5.],
    'mesh_factor':[1,4],'ionization_scale':[0.,2.],
    'electron_vsat_m_s':[1e4,2e5],'hole_vsat_m_s':[1e4,2e5],
    'heat_transfer_W_m2K':[1e3,1e7]}
ONE_DOMAIN={'doping_cm3':[.9e14,1.1e14],'mobility_scale':[.9,1.1]}
ONE_LAYERS=[('Uniform wafer','thickness_um','doping_cm3','Uniform doping')]


def workspace(c):
    return c.get('workspace','five_layer')


def validate(raw):
    if not isinstance(raw,dict):raise ValueError('Configuration must be an object')
    if workspace(raw)=='five_layer':
        c=deepcopy(raw);c.pop('workspace',None)
        return five.validate(c)
    if workspace(raw)!='one_layer' or set(raw)-set(ONE_DEFAULT):
        raise ValueError('Use the selected workspace configuration keys')
    c=deepcopy(ONE_DEFAULT);c.update(deepcopy(raw))
    for k,(lo,hi) in ONE_RANGES.items():
        v=c[k]
        if isinstance(v,bool) or not isinstance(v,(int,float)) or not np.isfinite(v) or not lo<=v<=hi:
            raise ValueError(f'{k}: expected a finite value in [{lo}, {hi}]')
    if type(c['mesh_factor']) is not int:raise ValueError('mesh_factor must be an integer')
    for k in ('avalanche','isothermal','saturation'):
        if type(c[k]) is not bool:raise ValueError(k+' must be boolean')
    if c['material']!={}:raise ValueError('Only the illustrative uniform InP material is supported')
    if c['doping_type'] not in ('n','p'):raise ValueError('doping_type must be n or p')
    if c['ionization_law']!='quay_temperature_table':raise ValueError('Use temperature_table ionization')
    if c['thermal_option'] not in ('both_fixed','robin_package','right_fixed'):
        raise ValueError('Unsupported thermal boundary')
    v=np.asarray(c['voltages_V'],dtype=float)
    if v.ndim!=1 or not 1<=len(v)<=101 or not np.isfinite(v).all() or np.any(np.diff(v)<=0) or np.any((v<0)|(v>2)):
        raise ValueError('Uniform slab: 1..101 strictly increasing biases in [0,2] V')
    c['voltages_V']=v.tolist()
    return c


def validate_domain(base,domain):
    if workspace(base)=='five_layer':return five.validate_domain(base,domain)
    if not isinstance(domain,dict) or not 1<=len(domain)<=4:raise ValueError('Choose 1..4 continuous parameters')
    for name,b in domain.items():
        if name not in ONE_RANGES or name=='mesh_factor' or not isinstance(b,list) or len(b)!=2:
            raise ValueError('Unsupported uniform-wafer feature: '+str(name))
        lo,hi=ONE_RANGES[name]
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) for v in b) or not np.isfinite(b).all() or not lo<=b[0]<b[1]<=hi:
            raise ValueError('Bounds outside physical interval: '+name)
        for value in b:validate(dict(base,**{name:value}))
    return deepcopy(domain)


def case_at(base,domain,unit):
    return validate(dict(base,**{k:float(a+u*(b-a)) for (k,(a,b)),u in zip(domain.items(),unit)}))


def load(path):return validate(json.loads(Path(path).read_text(encoding='utf-8')))


def reference(c,voltage):
    if workspace(c)=='five_layer':return five.reference(c,voltage)
    return SimpleNamespace(**{k:v for k,v in c.items() if k!='voltages_V'},
        reverse_bias_V=float(voltage),area=float(np.pi*(c['diameter_um']*1e-6)**2/4),
        layers=[{'name':'Uniform wafer','thickness_um':c['thickness_um'],'material':'InP',
                 'doping_cm3':c['doping_cm3'],'doping_type':c['doping_type']}])


def device(c,voltage):
    if workspace(c)=='five_layer':
        from reference.model import APDDevice
        return APDDevice(reference(c,voltage))
    from .one_layer import UniformDevice
    return UniformDevice(reference(c,voltage))


def fingerprint(c=None):
    original=five_physics.fingerprint()
    if c is None or workspace(c)=='five_layer':return original
    root=Path(__file__).parent
    return hashlib.sha256(original.encode()+(root/'workspaces.py').read_bytes()+(root/'one_layer.py').read_bytes()).hexdigest()


def solve_curve(raw,progress=None):
    c=validate(raw)
    if workspace(c)=='five_layer':return five_physics.solve_curve(c,progress)
    from .one_layer import solve
    return solve(c,progress)


currents=five_physics.currents


def schema(name='five_layer'):
    if name not in ('five_layer','one_layer'):raise ValueError('Unknown workspace')
    one=name=='one_layer'
    return {'framework':'PDetector','workspace':name,'config':ONE_DEFAULT if one else DEFAULT,
            'domain':ONE_DOMAIN if one else DOMAIN,'ranges':ONE_RANGES if one else RANGES,
            'layers':ONE_LAYERS if one else LAYERS}
