"""Nodal 1D Poisson + Scharfetter-Gummel electron/hole FVM, in cm/V/s.

No Elmer, executable, DLL loader, Torch, or reference-data dependency. Positive
carriers use log quasi-Fermi unknowns a=log(n/ni)-u, b=log(p/ni)+u. Equilibrium
fluxes are evaluated without subtraction of two large carrier populations.
"""
from dataclasses import dataclass
import time

import numpy as np
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import spsolve

Q=1.60213377e-19
KB=1.3806488e-23
EPS0=8.8541878176204e-14


def bernoulli(g):
    g=np.asarray(g,dtype=float);a=np.abs(g)
    t=np.exp(-a);den=-np.expm1(-a)
    positive=np.divide(a*t,den,out=np.ones_like(a),where=a>0)
    b=np.where(g>=0,positive,positive+a)
    derivative_positive=np.divide(t*(den-a),den*den,out=np.full_like(a,-.5),where=a>0)
    derivative=np.where(g>=0,derivative_positive,-derivative_positive-1)
    small=a<1e-2
    b=np.where(small,1-g/2+g*g/12-g**4/720+g**6/30240,b)
    derivative=np.where(small,-.5+g/6-g**3/180+g**5/5040,derivative)
    return b,derivative


def neutral(net,ni):
    net=np.asarray(net);majority=(np.abs(net)+np.hypot(net,2*ni))/2
    return np.where(net>=0,majority,ni*ni/majority),np.where(net>=0,ni*ni/majority,majority)


@dataclass(frozen=True)
class Boundary:
    kind:str='zero_flux'
    potential_V:float=0.
    electron_cm3:float=1.
    hole_cm3:float=1.

    def __post_init__(self):
        if self.kind not in ('dirichlet','zero_flux'):raise ValueError('Boundary must be dirichlet or zero_flux')
        if not np.isfinite([self.potential_V,self.electron_cm3,self.hole_cm3]).all():raise ValueError('Nonfinite BC')
        if self.kind=='dirichlet' and min(self.electron_cm3,self.hole_cm3)<=0:raise ValueError('Positive reservoirs required')


def ohmic(net,ni,temperature=300.,applied_V=0.):
    n,p=neutral(net,ni);vt=KB*temperature/Q
    return Boundary('dirichlet',float(applied_V+vt*np.log(n/ni)),float(n),float(p))


class Model:
    def __init__(self,z_cm,donor_cm3,acceptor_cm3,left,right,temperature_K=300.,
                 epsilon_relative=12.,electron_mobility=1471.,hole_mobility=470.5,
                 intrinsic_cm3=1.05494e10,recombination='none',tau_n_s=2e-8,tau_p_s=2e-8,
                 source=None):
        self.z=np.asarray(z_cm,dtype=float);self.nd=np.broadcast_to(donor_cm3,self.z.shape).copy()
        self.na=np.broadcast_to(acceptor_cm3,self.z.shape).copy()
        if len(self.z)<3 or not np.isfinite(self.z).all() or np.any(np.diff(self.z)<=0):raise ValueError('Strictly increasing finite grid required')
        if not np.isfinite([*self.nd,*self.na]).all() or min(self.nd.min(),self.na.min())<0:raise ValueError('Invalid doping')
        if min(temperature_K,epsilon_relative,electron_mobility,hole_mobility,intrinsic_cm3,tau_n_s,tau_p_s)<=0:raise ValueError('Positive material parameters required')
        if not any(b.kind=='dirichlet' for b in (left,right)):raise ValueError('At least one contact fixes the potential gauge')
        if recombination not in ('none','srh','reference_affine'):raise ValueError('Unknown recombination mode')
        self.left,self.right=left,right;self.vt=KB*temperature_K/Q;self.eps_q=epsilon_relative*EPS0/Q
        self.ni=intrinsic_cm3;self.dn=electron_mobility*self.vt;self.dp=hole_mobility*self.vt
        self.recombination=recombination;self.tn=tau_n_s;self.tp=tau_p_s
        self.h=np.diff(self.z);self.volume=np.r_[self.h[0]/2,(self.h[:-1]+self.h[1:])/2,self.h[-1]/2]
        self.n0,self.p0=neutral(self.nd-self.na,self.ni)
        self.ns=max(self.nd.max(),self.na.max(),self.ni)
        self.source=np.zeros((len(self.z),3)) if source is None else np.asarray(source,dtype=float)
        if self.source.shape!=(len(self.z),3) or not np.isfinite(self.source).all():raise ValueError('Invalid forcing')
        # Fixed row preconditioners; each species uses its own neutral density.
        conductance=np.r_[1/self.h[0],1/self.h[:-1]+1/self.h[1:],1/self.h[-1]]
        smooth_n=np.maximum(self.n0,self.ni);smooth_p=np.maximum(self.p0,self.ni)
        self.scales=np.column_stack((self.eps_q*self.vt*conductance+self.volume*np.maximum(abs(self.nd-self.na),self.ni),
                                    self.dn*conductance*smooth_n,self.dp*conductance*smooth_p))

    def fields(self,x):
        x=np.asarray(x).reshape(-1,3)
        return np.column_stack((x[:,0]*self.vt,self.ni*np.exp(x[:,0]+x[:,1]),self.ni*np.exp(-x[:,0]+x[:,2])))

    def unknowns(self,fields):
        fields=np.asarray(fields)
        if not np.isfinite(fields).all() or np.any(fields[:,1:]<=0):raise ValueError('Finite positive initial carriers required')
        u=fields[:,0]/self.vt
        return np.column_stack((u,np.log(fields[:,1]/self.ni)-u,np.log(fields[:,2]/self.ni)+u))

    def reaction(self,n,p):
        if self.recombination=='none':return np.zeros_like(n),np.zeros_like(n),np.zeros_like(n)
        if self.recombination=='srh':
            d=self.tp*(n+self.ni)+self.tn*(p+self.ni);a=n*p-self.ni**2
            return a/d,p/d-a*self.tp/d**2,n/d-a*self.tn/d**2
        # Exact effective affine source of the historical SCSolver, explicitly
        # kept apart from physical SRH. Its transport/source scale ratio is 1e4.
        d=2e-8*(self.n0+self.p0)+4.2198e2;ni2=1.1129e20
        r0=(self.n0*self.p0-ni2)/d
        rn=(2e-8*self.p0**2+4.2198e2*self.p0+2e-8*ni2)/d**2
        rp=(2e-8*self.n0**2+4.2198e2*self.n0+2e-8*ni2)/d**2
        return (r0-rn*n-rp*p)/1e4,-rn/1e4,-rp/1e4

    def fluxes(self,x):
        f=self.fields(x);u=f[:,0]/self.vt;n,p=f[:,1],f[:,2];g=np.diff(u)
        be,_=bernoulli(g);bn,_=bernoulli(-g)
        return np.column_stack((self.eps_q*self.vt*np.diff(u)/self.h,
             self.dn/self.h*n[:-1]*bn*np.expm1(np.diff(x[:,1])),
             self.dp/self.h*p[:-1]*be*np.expm1(np.diff(x[:,2]))))

    def assemble(self,x,jacobian=True):
        x=np.asarray(x).reshape(-1,3);f=self.fields(x);n,p=f[:,1],f[:,2];N=len(x)
        g=np.diff(x[:,0]);be,db=bernoulli(g);bn,dbn=bernoulli(-g)
        edge=self.fluxes(x);r=np.zeros((N,3));r[:-1]+=edge;r[1:]-=edge
        reaction,rn,rp=self.reaction(n,p)
        r[:,0]+=self.volume*(-n+p+self.nd-self.na)
        r[:,1:]-=self.volume[:,None]*reaction[:,None]
        r-=self.volume[:,None]*self.source
        rows=[];cols=[];vals=[]
        def add(i,a,j,b,v):rows.append(3*i+a);cols.append(3*j+b);vals.append(v)
        if jacobian:
            for i,h in enumerate(self.h):
                j=i+1
                derivatives=[[(i,0,-self.eps_q*self.vt/h),(j,0,self.eps_q*self.vt/h)],
                    [(i,0,-self.dn/h*(n[j]*db[i]+n[i]*dbn[i])),(j,0,self.dn/h*(n[j]*db[i]+n[i]*dbn[i])),
                     (i,1,-self.dn/h*n[i]*bn[i]),(j,1,self.dn/h*n[j]*be[i])],
                    [(i,0,self.dp/h*(p[j]*dbn[i]+p[i]*db[i])),(j,0,-self.dp/h*(p[j]*dbn[i]+p[i]*db[i])),
                     (i,2,-self.dp/h*p[i]*be[i]),(j,2,self.dp/h*p[j]*bn[i])]]
                for k,terms in enumerate(derivatives):
                    for node,dof,value in terms:add(i,k,node,dof,value);add(j,k,node,dof,-value)
            for i,v in enumerate(self.volume):
                add(i,0,i,1,-v*n[i]);add(i,0,i,2,v*p[i])
                for k in (1,2):add(i,k,i,1,-v*rn[i]*n[i]);add(i,k,i,2,-v*rp[i]*p[i])
        for i,b in ((0,self.left),(N-1,self.right)):
            if b.kind=='dirichlet':
                target=np.array([b.potential_V/self.vt,np.log(b.electron_cm3/self.ni),np.log(b.hole_cm3/self.ni)])
                physical_unknowns=np.array([x[i,0],x[i,0]+x[i,1],-x[i,0]+x[i,2]])
                r[i]=(physical_unknowns-target)*self.scales[i]
                if jacobian:
                    for k in range(3):
                        for at,row in enumerate(rows):
                            if row==3*i+k:vals[at]=0.
                        add(i,k,i,k,self.scales[i,k])
        r=r/self.scales
        if not jacobian:return r
        jac=coo_matrix((vals,(rows,cols)),shape=(3*N,3*N)).tocsr()
        # Chain rule from (u, log n, log p) to (u, a, b).
        ids=np.arange(N)*3
        transform=coo_matrix((np.r_[np.ones(N),np.ones(N),np.ones(N),-np.ones(N),np.ones(N)],
            (np.r_[ids,ids+1,ids+1,ids+2,ids+2],np.r_[ids,ids,ids+1,ids,ids+2])),shape=(3*N,3*N)).tocsr()
        return r,diags(1/self.scales.ravel())@jac@transform

    def initial(self):
        # Independent equilibrium Poisson solve supplies an informed initial
        # guess; it never reads the 2D fields or fits a vertical profile.
        contact=self.left if self.left.kind=='dirichlet' else self.right
        a0=np.log(contact.electron_cm3/self.ni)-contact.potential_V/self.vt
        b0=np.log(contact.hole_cm3/self.ni)+contact.potential_V/self.vt
        u=np.arcsinh((self.nd-self.na)/(2*self.ni))-a0
        N=len(u);i=np.arange(N-1);c=self.eps_q*self.vt/self.h
        lap=coo_matrix((np.r_[c,c,-c,-c],(np.r_[i,i+1,i,i+1],np.r_[i+1,i,i,i+1])),shape=(N,N)).tocsr()
        fixed={i:b.potential_V/self.vt for i,b in ((0,self.left),(N-1,self.right)) if b.kind=='dirichlet'}
        for i,value in fixed.items():u[i]=value
        free=np.array([i for i in range(N) if i not in fixed]);scale=self.scales[:,0]
        def residual(v):
            n=self.ni*np.exp(v+a0);p=self.ni*np.exp(-v+b0)
            return (lap@v+self.volume*(-n+p+self.nd-self.na)-self.volume*self.source[:,0])/scale,n,p
        for _ in range(150):
            r,n,p=residual(u)
            if abs(r[free]).max()<1e-11:break
            jac=diags(1/scale)@(lap-diags(self.volume*(n+p)))
            step=spsolve(jac[free][:,free],-r[free]);step*=min(1.,4/max(abs(step).max(),1e-30))
            factor=1.
            for _ in range(35):
                trial=u.copy();trial[free]+=factor*step
                if np.linalg.norm(residual(trial)[0][free])<np.linalg.norm(r[free]):u=trial;break
                factor*=.5
            else:raise RuntimeError('Equilibrium initialization line search failed')
        x=np.column_stack((u,np.full(N,a0),np.full(N,b0)))
        for i,b in ((0,self.left),(N-1,self.right)):
            if b.kind=='dirichlet':
                ub=b.potential_V/self.vt
                x[i]=[ub,np.log(b.electron_cm3/self.ni)-ub,np.log(b.hole_cm3/self.ni)+ub]
        return x

    def solve(self,initial=None,tolerance=1e-10,max_iterations=120):
        start=time.perf_counter();x=self.initial() if initial is None else self.unknowns(initial)
        history=[]
        for iteration in range(max_iterations+1):
            r,jac=self.assemble(x);maximum=abs(r).max();merit=np.linalg.norm(r)
            history.append(dict(iteration=iteration,maximum_normalized_residual=float(maximum),l2=float(merit)))
            if maximum<=tolerance:break
            if iteration==max_iterations:raise RuntimeError(f'Newton iteration limit: max residual {maximum}')
            step=spsolve(jac,-r.ravel()).reshape(x.shape)
            if not np.isfinite(step).all():raise RuntimeError('Nonfinite Newton step')
            factor=min(1.,2./max(abs(step).max(),1e-30))
            for backtrack in range(50):
                trial=x+factor*step
                if np.max(abs(trial[:,1:]))<200 and np.linalg.norm(self.assemble(trial,False))<(1-1e-4*factor)*merit:
                    x=trial;history[-1]['step_factor']=float(factor);break
                factor*=.5
            else:raise RuntimeError(f'Newton line search stalled at residual {maximum}')
        f=self.fields(x);r=self.assemble(x,False);edge=self.fluxes(x)
        free=np.ones(len(x),dtype=bool)
        for i,b in ((0,self.left),(len(x)-1,self.right)):
            if b.kind=='dirichlet':free[i]=False
        left_flux=edge[0] if self.left.kind=='dirichlet' else np.zeros(3)
        right_flux=edge[-1] if self.right.kind=='dirichlet' else np.zeros(3)
        reaction,_,_=self.reaction(f[:,1],f[:,2])
        source_integrals=np.array([np.sum(self.volume[free]*(-f[free,1]+f[free,2]+self.nd[free]-self.na[free]-self.source[free,0])),
            -np.sum(self.volume[free]*(reaction[free]+self.source[free,1])),
            -np.sum(self.volume[free]*(reaction[free]+self.source[free,2]))])
        global_balance=right_flux-left_flux+source_integrals
        endpoint_errors=[]
        for i,b in ((0,self.left),(len(x)-1,self.right)):
            if b.kind=='dirichlet':
                endpoint_errors.append((abs(f[i]-[b.potential_V,b.electron_cm3,b.hole_cm3])/
                    np.array([1.,b.electron_cm3,b.hole_cm3])).tolist())
        report=dict(converged=True,iterations=iteration,seconds=time.perf_counter()-start,nodes=len(x),
            tolerance=tolerance,history=history,maximum_normalized_residual=abs(r).max(0).tolist(),
            positive_carriers=bool((f[:,1:]>0).all()),field_minimum=f.min(0).tolist(),field_maximum=f.max(0).tolist(),
            field_order=['potential_V','electron_cm3','hole_cm3'],recombination=self.recombination,
            unknown_definition='u=Psi/Vt, a=log(n/ni)-u, b=log(p/ni)+u; all logarithms natural',
            endpoint_normalized_errors=endpoint_errors,
            natural_boundary_flux='Zero exterior Poisson, electron and hole flux; boundary half-control-volumes retained',
            integrated_free_control_volume_balance=global_balance.tolist(),
            global_balance_units=['cm^-2','cm^-2 s^-1','cm^-2 s^-1'],
            volume_integrated_net_charge_per_cm2=float(np.sum(self.volume*(-f[:,1]+f[:,2]+self.nd-self.na))),
            total_current_A_cm2_range=[float((Q*(edge[:,1]-edge[:,2])).min()),float((Q*(edge[:,1]-edge[:,2])).max())])
        return dict(z_cm=self.z.copy(),fields=f,unknowns=x,donor_cm3=self.nd.copy(),acceptor_cm3=self.na.copy(),
                    face_fluxes=edge,report=report)
