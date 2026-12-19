"""Mathematical verification of the independent solver, not output mirroring."""
import unittest
import numpy as np

from .solver import Model,Boundary,ohmic,bernoulli,Q
from .validation import manufactured


class SolverTests(unittest.TestCase):
    def test_sg_equilibrium_identity_and_cutoff_continuity(self):
        g=np.r_[np.linspace(-50,50,201),-.010000001,-.009999999,.009999999,.010000001]
        b,db=bernoulli(g);bn,_=bernoulli(-g)
        np.testing.assert_allclose(b-bn,-g,atol=5e-15,rtol=2e-15)
        self.assertAlmostEqual(float(bernoulli(0.)[0]),1.)
        self.assertAlmostEqual(float(bernoulli(0.)[1]),-.5)
        self.assertLess(abs(bernoulli(.010000001)[0]-bernoulli(.009999999)[0]),2e-9)

    def test_uniform_neutral_and_insulating_half_control_volume(self):
        z=np.linspace(0,1e-4,51);b=ohmic(1e16,1.05494e10)
        result=Model(z,1e16,0.,b,Boundary()).solve()
        expected=np.array([b.potential_V,b.electron_cm3,b.hole_cm3])
        np.testing.assert_allclose(result['fields'],np.broadcast_to(expected,result['fields'].shape),rtol=2e-12,atol=1e-12)
        self.assertTrue(result['report']['positive_carriers'])

    def test_exact_biased_constant_density_current(self):
        ni=1.05494e10;z=np.linspace(0,1e-4,51);v=.02
        model=Model(z,0.,0.,Boundary('dirichlet',0.,ni,ni),Boundary('dirichlet',v,ni,ni))
        initial=np.column_stack((v*z/z[-1],np.full(len(z),ni),np.full(len(z),ni)))
        r=model.solve(initial);current=Q*(r['face_fluxes'][:,1]-r['face_fluxes'][:,2])
        exact=-Q*(1471+470.5)*ni*v/z[-1]
        np.testing.assert_allclose(current,exact,rtol=5e-13)

    def test_manufactured_solution_second_order(self):
        errors=[]
        for nodes in (41,81,161):
            _,e=manufactured(nodes);errors.append(e['field_relative_L2'])
        rates=np.log2(np.array(errors[:-1])/np.array(errors[1:]))
        self.assertTrue(np.all(rates>1.8))

    def test_srh_jacobian_directional_finite_difference(self):
        ni=1.05494e10;z=np.linspace(0,1e-4,7)
        model=Model(z,1e11,0.,Boundary('dirichlet',0.,ni,ni),Boundary(),recombination='srh')
        x=np.column_stack((np.linspace(0,.3,7),np.linspace(.1,.4,7),np.linspace(-.2,.2,7)))
        _,jac=model.assemble(x);direction=np.random.default_rng(42).normal(size=x.shape);step=1e-6
        fd=(model.assemble(x+step*direction,False)-model.assemble(x-step*direction,False))/(2*step)
        jv=(jac@direction.ravel()).reshape(x.shape)
        self.assertLess(np.linalg.norm(jv-fd)/np.linalg.norm(fd),1e-7)

    def test_biased_junction_srh_current_conservation(self):
        ni=1.05494e10;z=np.linspace(0,1e-4,201)
        donor=5e15*(1-np.tanh((z-5e-5)/8e-6));acceptor=1e16-donor
        model=Model(z,donor,acceptor,ohmic(donor[0]-acceptor[0],ni),
            ohmic(donor[-1]-acceptor[-1],ni,applied_V=.05),recombination='srh')
        result=model.solve(tolerance=1e-12)
        self.assertTrue(result['report']['positive_carriers'])
        reaction,_,_=model.reaction(result['fields'][:,1],result['fields'][:,2])
        self.assertGreater(reaction.max(),1e16)
        current=Q*(result['face_fluxes'][:,1]-result['face_fluxes'][:,2])
        self.assertLess(np.ptp(current)/max(abs(current)),1e-3)


if __name__=='__main__':unittest.main()
