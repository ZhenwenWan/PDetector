"""Read-only extraction of the confirmed 2D fields; never runs Elmer."""
import hashlib
import json
from pathlib import Path
import re

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
TASK=Path(__file__).resolve().parent


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')


def prepare(source):
    source=Path(source);destination=TASK/'reference';destination.mkdir(exist_ok=True)
    checks=json.loads((source/'field_checks.json').read_text())
    if not checks['smooth_case_gate']:raise ValueError('Reference is not a confirmed numerical case')
    from .vtu_reader import read_vtu
    vtu=next(source.rglob('*.vtu'));points,tri,fields=read_vtu(vtu)
    if np.any(fields['carriers'][:,1:]<=0):raise ValueError('Nonpositive reference carriers')
    np.savez_compressed(destination/'confirmed_2d.npz',points_cm=points,triangles=tri,fields=fields['carriers'])
    text=(source/'SPhotonics.sif').read_text();(destination/'SPhotonics.sif').write_text(text)
    profiles=[]
    for kind,number in re.findall(r'(Electron|Hole) Doping (\d+) General Function',text):
        prefix=f'{kind} Doping {number}'
        integers=list(map(int,re.search(prefix+r' Integers\(5\) = Integer ([^\n]+)',text).group(1).split()))
        floats=list(map(float,re.search(prefix+r' Floats\(13\) = Real ([^\n]+)',text).group(1).split()))
        profiles.append(dict(species='donor' if kind=='Electron' else 'acceptor',integers=integers,floats=floats))
    config=dict(length_cm=1e-4,raw_vertical_origin_cm=-5e-5,raw_x_cm=0.,temperature_K=300.,
        epsilon_relative=12.,electron_mobility=1471.,hole_mobility=470.5,intrinsic_cm3=1.05494e10,
        profiles=profiles,bottom_applied_V=.5,top_boundary='zero_flux',recombination='none',
        comment='Original mesh x=0, screenshot x=0.625 um. Top is an insulating boundary, not the side electrode.')
    save(TASK/'examples/centerline.json',config)
    manifest=dict(source_case=str(source),coordinate_definition='raw mesh x=0 cm; s_cm=y_cm+5e-5; screenshot x=0.625 um',
        original_files={str(p.resolve()):sha(p) for p in (vtu,source/'SPhotonics.sif',source/'field_checks.json')},
        archived_sha256=sha(destination/'confirmed_2d.npz'),reference_checks=checks,
        limitations=['Only fixed-mesh numerical qualification','Not measured-device truth','Historical affine frozen recombination, not consistent SRH'])
    save(destination/'manifest.json',manifest)
    return config


def load_reference():
    folder=TASK/'reference';manifest=json.loads((folder/'manifest.json').read_text())
    if sha(folder/'confirmed_2d.npz')!=manifest['archived_sha256']:raise ValueError('Reference archive checksum mismatch')
    with np.load(folder/'confirmed_2d.npz') as data:return {k:data[k] for k in data.files},manifest


def sample(reference,z_cm,x_cm=0.,log_interpolation=False):
    import matplotlib.tri as mtri
    points=reference['points_cm'];tri=mtri.Triangulation(points[:,0],points[:,1],reference['triangles'])
    y=np.asarray(z_cm)-5e-5;values=[]
    # Native P1 fields are the primary comparison. Log interpolation is a
    # sensitivity diagnostic; it must not silently replace the stored field.
    for k in range(3):
        field=reference['fields'][:,k]
        if log_interpolation and k:field=np.log(field)
        result=mtri.LinearTriInterpolator(tri,field)(np.full_like(y,x_cm),y)
        if np.ma.getmaskarray(result).any():raise ValueError('Requested profile lies outside reference mesh')
        values.append(np.exp(result) if log_interpolation and k else result)
    return np.column_stack(values)


def doping(config,z_cm,x_cm=None):
    z_cm=np.asarray(z_cm);x=config['raw_x_cm'] if x_cm is None else x_cm
    if not config.get('profiles'):
        return np.full_like(z_cm,config.get('donor_cm3',0.)),np.full_like(z_cm,config.get('acceptor_cm3',0.))
    points=np.column_stack((np.full_like(z_cm,x),z_cm+config['raw_vertical_origin_cm'],np.zeros_like(z_cm)))
    output={'donor':np.zeros(len(points)),'acceptor':np.zeros(len(points))}
    for profile in config['profiles']:
        integer=profile['integers'];f=np.array(profile['floats'])
        if integer[2]!=2:raise ValueError('This subtask supports the supplied XY doping functions')
        xyz=points*f[0]+f[1:4];lo=f[4:7]-f[7:10]/2;hi=f[4:7]+f[7:10]/2
        mask=np.all((xyz>=lo)&(xyz<=hi),axis=1)
        if integer[3]==0:value=np.full(len(points),f[10])
        else:
            low,high=lo+f[12],hi-f[12];axis=integer[4]%3
            low[axis]+=(-1 if integer[4]<3 else 0)*f[12]
            high[axis]+=(0 if integer[4]<3 else 1)*f[12]
            distance=(np.maximum(low-xyz,0)**2+np.minimum(high-xyz,0)**2).sum(1)
            value=f[10]*np.exp(-distance/(f[12]**2/np.log(f[10]/f[11])))
        output[profile['species']]+=mask*value
    return output['donor'],output['acceptor']


def make_model(config,nodes=801,top=None,recombination=None):
    from .solver import Model,Boundary,ohmic
    z=np.linspace(0,config['length_cm'],nodes);nd,na=doping(config,z)
    left=ohmic(nd[0]-na[0],config['intrinsic_cm3'],config['temperature_K'],config['bottom_applied_V'])
    if top is not None:right=top
    elif config.get('top_boundary','zero_flux')=='zero_flux':right=Boundary()
    elif config['top_boundary']=='ohmic':
        right=ohmic(nd[-1]-na[-1],config['intrinsic_cm3'],config['temperature_K'],config.get('top_applied_V',0.))
    elif config['top_boundary']=='dirichlet':right=Boundary('dirichlet',**config['top_contact'])
    else:raise ValueError('top_boundary must be zero_flux, ohmic or dirichlet')
    return Model(z,nd,na,left,right,temperature_K=config['temperature_K'],epsilon_relative=config['epsilon_relative'],
        electron_mobility=config['electron_mobility'],hole_mobility=config['hole_mobility'],
        intrinsic_cm3=config['intrinsic_cm3'],recombination=recombination or config['recombination'],
        tau_n_s=config.get('tau_n_s',2e-8),tau_p_s=config.get('tau_p_s',2e-8))
