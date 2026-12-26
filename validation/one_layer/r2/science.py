"""Independent exported-field audit and non-mutating solver trace instrumentation."""
from copy import deepcopy
from unittest.mock import patch
import numpy as np
from scipy.special import exprel
from apd1dsolver.solver import Q,KB,ConvergenceError
from pdetector.workspaces import solve_curve
from pdetector.one_layer import UniformDevice
from ..run import read,write,ROOT,field_error,profile_array

HC=6.62607015e-34*299792458
R1=ROOT/'validation/one_layer/evidence'


def independent_balance(c,p):
    x=np.asarray(p['x_m']);dx=np.diff(x)
    phi,n,h,t=[np.asarray(p[k]) for k in ('potential_V','electron_m3','hole_m3','temperature_K')]
    boundaries=np.r_[x[0],(x[1:]+x[:-1])/2,x[-1]]
    volume=np.diff(boundaries);area=np.pi*(c['diameter_um']*1e-6/2)**2
    photon_flux=c['optical_power_W']*(1-c['reflectance'])/(area*HC/(c['wavelength_nm']*1e-9))
    generation=photon_flux*np.exp(-c['absorption_m_inv']*boundaries[:-1])*(-np.expm1(-c['absorption_m_inv']*volume))/volume
    tf=(t[1:]+t[:-1])/2;vt=KB*tf/Q;e=-np.diff(phi)/dx;g=np.diff(phi)/vt
    mn=.5*c['mobility_scale']*(tf/300)**-1;mp=.015*c['mobility_scale']*(tf/300)**-2.2
    if c['saturation']:
        mn/=np.sqrt(1+(mn*e/c['electron_vsat_m_s'])**2)
        mp/=np.sqrt(1+(mp*e/c['hole_vsat_m_s'])**2)
    jn=Q*mn*vt/dx*(n[1:]/exprel(g)-n[:-1]/exprel(-g))
    jp=Q*mp*vt/dx*(h[:-1]/exprel(g)-h[1:]/exprel(-g))
    eg=lambda T:1.421-4.9e-4*T*T/(T+327)
    ni=1.3e13*(t/300)**1.5*np.exp(-Q*eg(t)/(2*KB*t)+Q*eg(300)/(2*KB*300))
    srh=ni*ni*np.expm1(np.log(n/ni)+np.log(h/ni))/(2e-8*c['lifetime_scale']*(n+h+2*ni))
    pair=Q*np.dot(volume[1:-1],(srh-generation)[1:-1])
    absolute=max(abs(jn[-1]-jn[0]-pair),abs(jp[-1]-jp[0]+pair))*area
    scale=max(abs(pair)*area,np.max(abs(jn))*area,np.max(abs(jp))*area)
    work=(jn+jp)*e;integrated=np.zeros(len(x))
    integrated[:-1]+=.5*dx*work;integrated[1:]+=.5*dx*work
    volumetric=integrated/volume+(Q*eg(t)+3*KB*t)*srh+generation*(HC/(c['wavelength_nm']*1e-9)-Q*eg(t))
    k=68*(t/300)**-1;kface=2*k[:-1]*k[1:]/(k[:-1]+k[1:]);heatflux=-kface*np.diff(t)/dx
    source=float(np.dot(volume,volumetric))*area
    left=(-heatflux[0]+volume[0]*volumetric[0])*area if c['thermal_option']=='both_fixed' else 0.
    right=(heatflux[-1]+volume[-1]*volumetric[-1])*area if c['thermal_option']!='robin_package' else c['heat_transfer_W_m2K']*(t[-1]-c['ambient_K'])*area
    absorbed=float(np.dot(volume,generation)*area)
    photons=c['optical_power_W']*(1-c['reflectance'])/(HC/(c['wavelength_nm']*1e-9))*(-np.expm1(-c['absorption_m_inv']*x[-1]))
    return {'voltage_V':p['voltage_V'],'absolute_continuity_A':float(absolute),
        'current_floor_relative':float(absolute/max(scale,1e-10)),
        'particle_floor_relative':float(absolute/max(scale,Q)),
        'photon_relative':float(abs(absorbed-photons)/max(photons,1)),
        'absorbed_photons_s':absorbed,'reference_photons_s':float(photons),
        'thermal_enforced':not c['isothermal'],
        'heat_absolute_W':float(abs(left+right-source)) if not c['isothermal'] else None,
        'heat_relative':float(abs(left+right-source)/max(abs(source),abs(left)+abs(right),1e-12)) if not c['isothermal'] else None,
        'peak_temperature_K':float(t.max()),
        'gain_terminal_over_absorbed':float(abs((jn[0]+jp[0])*area)/(Q*photons)) if photons>0 else None,
        'reference_scope':'CV widths, generation, SG flux, SRH and thermal reconstruction use exported x/config only; no native volume/generation arrays'}


def audit_profiles(out):
    rows=[]
    for m in read(R1/'simulator/metrics.json'):
        raw=read(R1/f"simulator/raw/{m['id']}.json.gz")
        for p in raw['profiles']:
            if p is None:continue
            row={'id':m['id'],**independent_balance(raw['config'],p)};rows.append(row)
    result={'points':rows,'count':len(rows),'strict_max':max(x['particle_floor_relative'] for x in rows),
        'photon_max':max(x['photon_relative'] for x in rows),
        'heat_max':max(x['heat_relative'] for x in rows if x['thermal_enforced'])}
    assert len(rows)==183 and result['strict_max']<=1e-5 and result['photon_max']<=1e-11 and result['heat_max']<=1e-4
    write(out/'independent_conservation.json',result)
    return result


def trace_s33(out):
    """Instrument calls externally: no changes to fingerprinted solver source."""
    original=UniformDevice.solve
    summaries=[]
    for mesh in (1,2,4):
        attempts=[]
        def traced(d,*args,**kwargs):
            residual=d.residual;admissible=d._admissible
            record={'voltage_V':d.config.reverse_bias_V,'nodes':d.N,'iterations':[],
                'temperature_admissibility_rejections':0,'other_admissibility_rejections':0,'max_trial_temperature_K':0.}
            latest=[None]
            def watched_residual(y):
                latest[0]=float(np.max(np.exp(y[:,3])*300))
                return residual(y)
            def watched_admissible(y):
                ok=admissible(y)
                temperature=np.exp(np.clip(y[:,3],-100,100))*300
                record['max_trial_temperature_K']=max(record['max_trial_temperature_K'],float(temperature.max()))
                if not ok:
                    key='temperature_admissibility_rejections' if temperature.min()<298 or temperature.max()>448 else 'other_admissibility_rejections'
                    record[key]+=1
                return ok
            def progress(row):record['iterations'].append(dict(row,peak_temperature_K=latest[0]))
            d.residual=watched_residual;d._admissible=watched_admissible
            kwargs['progress']=progress
            try:
                result=original(d,*args,**kwargs)
                record.update(status='converged',peak_temperature_K=float(result['fields'][:,3].max()))
                return result
            except ConvergenceError as error:
                record.update(status='failed_attempt',reason=str(error),peak_temperature_K=record['iterations'][-1]['peak_temperature_K'] if record['iterations'] else None)
                raise
            finally:
                d.residual=residual;d._admissible=admissible;attempts.append(record)
        config=deepcopy(read(R1/'simulator/raw/S33.json.gz')['config']);config['mesh_factor']=mesh
        with patch.object(UniformDevice,'solve',traced):raw=solve_curve(config)
        assert raw['points'][-1]['status']=='nonconverged' and raw['points'][-1]['current_A'] is None
        write(out/f'S33_mesh_{mesh}_trace.json.gz',{'config':config,'attempts':attempts,'curve':raw,
            'scope':'Validation-only instrumentation; frozen numerical source/fingerprint unchanged; timings include instrumentation overhead'})
        converged=[a for a in attempts if a['status']=='converged']
        summaries.append({'mesh_factor':mesh,'last_converged_V':converged[-1]['voltage_V'],
            'last_converged_peak_K':converged[-1]['peak_temperature_K'],
            'max_converged_peak_K':max(a['peak_temperature_K'] for a in converged),
            'failed_attempts':sum(a['status']!='converged' for a in attempts),
            'temperature_rejections':sum(a['temperature_admissibility_rejections'] for a in attempts),
            'final_reason':raw['points'][-1]['reason']})
    write(out/'S33_trace_summary.json',summaries);return summaries
