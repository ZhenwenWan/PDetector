"""Uniform InP photoconductor with two ohmic contacts, using native FVM physics."""
import numpy as np
from apd1dsolver.solver import Device,Material,Contact,ThermalBoundary,ConvergenceError
from reference.model import APDDevice,HC
from .workspaces import device,reference,fingerprint


class UniformDevice(APDDevice):
    def __init__(self,c):
        self.config=c
        # A fixed number of nodes keeps the neural field decoder compatible as
        # thickness varies. No internal junction or artificial contact layers.
        x=np.linspace(0,c.thickness_um*1e-6,81*c.mesh_factor)
        m=Material(name='Uniform InP / illustrative',mu_n=.5*c.mobility_scale,
            mu_p=.015*c.mobility_scale,tau_n=2e-8*c.lifetime_scale,
            tau_p=2e-8*c.lifetime_scale,kappa_exponent=1.,temperature_min=298.,temperature_max=448.)
        net=c.doping_cm3*1e6*(1 if c.doping_type=='n' else -1)
        left=Contact.ohmic(net,m,0.,c.ambient_K)
        right=Contact.ohmic(net,m,c.reverse_bias_V,c.ambient_K)
        self.anode_voltage_V=0.;self.cathode_voltage_V=c.reverse_bias_V
        if c.thermal_option=='both_fixed':tl=tr=ThermalBoundary('fixed',c.ambient_K)
        else:
            tl=ThermalBoundary('insulated',c.ambient_K)
            tr=ThermalBoundary('robin' if c.thermal_option=='robin_package' else 'fixed',c.ambient_K,c.heat_transfer_W_m2K)
        boundaries=np.r_[x[0],(x[:-1]+x[1:])/2,x[-1]]
        photons=c.optical_power_W*(1-c.reflectance)/(c.area*HC/(c.wavelength_nm*1e-9))
        generation=photons*(np.exp(-c.absorption_m_inv*boundaries[:-1])-np.exp(-c.absorption_m_inv*boundaries[1:]))/np.diff(boundaries)
        Device.__init__(self,x,max(net,0),max(-net,0),left,right,material=m,
            thermal_left=tl,thermal_right=tr,generation=generation,isothermal=c.isothermal)

    def initial(self):
        n,p=self.left.electron,self.left.hole
        f=np.column_stack((np.linspace(self.left.potential,self.right.potential,self.N),
            np.full(self.N,n),np.full(self.N,p),np.full(self.N,self.config.ambient_K)))
        return self.unknowns(f)


def solve(c,progress=None):
    previous=None;last=0.;points=[];profiles=[];trace=[]
    def advance(v,depth=0):
        nonlocal previous,last
        d=device(c,v);initial=None
        if previous is not None:
            initial=previous['fields'].copy()
            initial[:,0]+=(v-last)*d.x/d.x[-1]
        try:r=d.solve(initial=initial,tolerance=1e-10,max_iterations=120)
        except ConvergenceError as e:
            trace.append({'voltage_V':v,'status':'failed_attempt','reason':str(e)})
            if previous is None or depth>=8 or abs(v-last)<1e-5:raise
            advance((v+last)/2,depth+1)
            return advance(v,depth+1)
        previous=r;last=float(v);trace.append({'voltage_V':last,'status':'converged'})
        return d,r
    for v in c['voltages_V']:
        try:
            if previous is None:advance(0.)
            while v-last>.1+1e-12:advance(last+.1)
            d,r=advance(v) if abs(v-last)>1e-12 else (device(c,v),previous)
            f=r['fields'];report=r['report']
            points.append({'voltage_V':v,'current_A':report['current_A'],'status':'converged',
                'maximum_residual':report['maximum_residual'],'peak_temperature_K':float(f[:,3].max()),
                'current_relative_spread':report['current_relative_spread']})
            profiles.append({'voltage_V':v,'x_m':d.x.tolist(),'potential_V':f[:,0].tolist(),
                'electron_m3':f[:,1].tolist(),'hole_m3':f[:,2].tolist(),'temperature_K':f[:,3].tolist(),
                'field_x_m':((d.x[:-1]+d.x[1:])/2).tolist(),'electric_field_V_m':(-np.diff(f[:,0])/d.dx).tolist()})
        except ConvergenceError as e:
            points.append({'voltage_V':v,'current_A':None,'status':'nonconverged','reason':str(e)});profiles.append(None)
        if progress:progress(f'Physics: {v:g} V / {points[-1]["status"]}')
    return {'config':c,'layers':reference(c,0).layers,'engine':'physics','points':points,'profiles':profiles,
        'continuation':trace,'solver_fingerprint':fingerprint(c),'framework':'PDetector',
        'model':'1D uniform InP photoconductor / two ohmic contacts / native FVM',
        'scope':'Ideal homogeneous slab; no junction, wafer map, process kinetics or measured yield validation'}
