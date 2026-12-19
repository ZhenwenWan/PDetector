"""Differentiable discrete PINN constraints from the actual APD1DSolver.

Autograd uses the backend's sparse residual Jacobian. This is a discrete
finite-volume PINN, with trainable neural reduced-order fields, not an RBF or
a claim of coordinate-autodifferentiated continuous PDE derivatives.
"""
import numpy as np
import torch
from apd1dsolver.solver import Q, VREF, NREF, TREF
from reference.model import APDDevice
from .config import reference


def fields_to_normalized(profiles, phi_scale, ambient):
    return np.array([np.column_stack((np.array(p['potential_V'])/phi_scale,
        np.log(np.array(p['electron_m3'])/NREF)/30.,
        np.log(np.array(p['hole_m3'])/NREF)/30.,
        (np.array(p['temperature_K'])-ambient)/10.)) for p in profiles])


def normalized_to_unknowns(f, phi_scale, ambient):
    u=f[:,0]*phi_scale/VREF
    return torch.stack((u,f[:,1]*30-u,f[:,2]*30+u,
                        torch.log(torch.clamp(f[:,3]*10+ambient,min=1.)/TREF)),dim=1)


def device_for(c, voltage, target_normalized, phi_scale):
    d=APDDevice(reference(c,voltage))
    f=np.asarray(target_normalized)
    carriers=NREF*np.exp(np.clip(f[:,1:3]*30,-150,150))
    weights=np.r_[1/d.dx[0],1/d.dx[:-1]+1/d.dx[1:],1/d.dx[-1]]
    for field,mobility in [(1,d.material.mu_n),(2,d.material.mu_p)]:
        d.scales[:,field]=np.maximum(d.scales[:,field],Q*mobility*VREF*weights*carriers[:,field-1])
    return d


class NativeConstraints(torch.autograd.Function):
    @staticmethod
    def forward(ctx,y,current_log,device,current_scale):
        a=y.detach().cpu().numpy().copy()
        log=float(current_log.detach())
        raw=device.residual(a).ravel()
        edge,_=device.fluxes_and_heat(a)
        terminal=(edge[0,1]+edge[0,2])*device.config.area
        consistency=(terminal-1e-10*np.sinh(log))/current_scale
        ctx.device=device;ctx.a=a;ctx.raw=raw;ctx.log=log
        ctx.current_scale=current_scale;ctx.consistency=consistency
        return torch.as_tensor(np.r_[np.arcsinh(raw),np.arcsinh(consistency)],dtype=y.dtype,device=y.device)

    @staticmethod
    def backward(ctx,grad):
        d=ctx.device;a=ctx.a
        g=grad.detach().cpu().numpy()
        derivative=d.jacobian(a).T@(g[:-1]/np.sqrt(1+ctx.raw**2))
        terminal_gradient=np.zeros(a.size)
        # Terminal face depends on just its two adjacent nodal states.
        for j in range(8):
            step=3e-6*max(1.,abs(a.ravel()[j]))
            plus=a.copy();minus=a.copy();plus.ravel()[j]+=step;minus.ravel()[j]-=step
            ep,_=d.fluxes_and_heat(plus);em,_=d.fluxes_and_heat(minus)
            terminal_gradient[j]=((ep[0,1]+ep[0,2])-(em[0,1]+em[0,2]))*d.config.area/(2*step)
        factor=g[-1]/np.sqrt(1+ctx.consistency**2)
        derivative+=factor*terminal_gradient/ctx.current_scale
        log_gradient=-factor*1e-10*np.cosh(ctx.log)/ctx.current_scale
        return torch.as_tensor(derivative.reshape(a.shape),dtype=grad.dtype),torch.as_tensor(log_gradient,dtype=grad.dtype),None,None


def constraint_loss(y, current_log, d, current_scale):
    r=NativeConstraints.apply(y,current_log,d,float(current_scale))
    field=r[:-1].reshape(-1,4)
    components=field.square().mean(dim=0)
    bc=field[[0,-1]].square().mean()
    current=r[-1].square()
    total=components.mean()+.2*bc+.01*current
    return total,{'poisson':float(components[0].detach()),'electron':float(components[1].detach()),
        'hole':float(components[2].detach()),'heat':float(components[3].detach()),
        'boundary':float(bc.detach()),'current_consistency':float(current.detach())}
