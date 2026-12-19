# APD1DSolver

Registered subtask: **APD1DSolver**. A conservative, steady 1D Poisson + electron
and hole drift-diffusion + lattice heat solver in **SI units**. Four fields are
solved together by damped Newton. This implements the reduced steady/local
closure in the APD formulation. It does not claim general transient thermodynamics
or calibrated avalanche-photodiode predictions.

## Run

From the APD root, using the existing independent APD Python environment:

```powershell
.\run_apd1dsolver.ps1 solve
.\run_apd1dsolver.ps1 solve --config apd1dsolver/examples/inp_junction.json
.\run_apd1dsolver.ps1 validate --report
.\.venv\Scripts\python.exe -m unittest apd1dsolver.test_solver
```

The portable equivalent is `python -m apd1dsolver ...`; dependencies are listed
in `requirements.txt`. Keep the sibling `fvm_carriers_1d` package: its existing
Poisson-Boltzmann initializer supplies the initial potential. The four-field
assembly, coupling, Newton Jacobian, energy ledger and verification are new.
Neither reference solutions nor the historical 2D results initialize a solve.

The report is in [output/pdf/APD1DSolver_Validation.pdf](output/pdf/APD1DSolver_Validation.pdf).
The full acceptance table is `results/checks.csv`, with details and environment
versions in `results/validation.json`. A run returns 2 on failure, and failed
states are not exported as accepted solutions. Voltage continuation retains
each converged point; no curve is filled across a failure.

## Equations and signs

Coordinate x increases left to right. Conventional current is positive along +x:

```text
E = -phi';  (epsilon phi')' + q(p - n + ND - NA) = 0
Jn = q mu_n n E + q Dn n';   Jp = q mu_p p E - q Dp p'
Jn' = q(R - G);             Jp' = -q(R - G)
D = mu kB T/q;              J = Jn + Jp
R = (np - ni(T)^2) / [tau_p(n + ni(T)) + tau_n(p + ni(T))]
jQ = -kappa T';             jQ' = QL
QL = (Jn + Jp) E + [q Eg_eV(T) + 3 kB T] R + Q_external
```

`voltage_V` is the **right electrical-reservoir offset relative to the left**.
It is distinct from the electrostatic contact-potential difference. For the
n-left/p-right junction positive offset is forward bias. For a uniform resistor,
positive offset gives negative current. Terminal input power per unit area is
`-J * voltage_V`, not `J * (phi_right - phi_left)`.

QL is signed: negative net SRH describes thermal generation and its energy
cost, without a second thermal-generation term. External pair generation is
an independently prescribed source; callers must separately account for the
external optical/energy supply through their specified heat and boundary model.
Radiative, Auger, avalanche and tunneling laws are not included.

This reduced closure omits carrier/contact energy fluxes, thermoelectric terms,
band-edge driving terms, trap energies and photon transport. In the 0.8 V
junction it produces a small cooling of about 10 microkelvin, despite positive
terminal input power. The report shows the signed lattice ledger and unresolved
terminal/contact energy difference. A balanced lattice equation is **not** a
complete device first-law validation. Predictive junction thermal behavior
needs a more complete energy closure and applicable measurements.

## Numerical method

Nodal finite volumes include endpoint half cells on strictly increasing,
possibly nonuniform grids. SG fluxes freeze mobility and temperature at the
arithmetic face temperature; harmonic thermal conductivity yields the heat
flux. Exactly half of each face's electrical work is assigned to each neighboring
control volume. Its sum equals the discrete integral of JE.

Unknowns are `u=phi/Vref`, `a=ln(n/Nref)-u`, `b=ln(p/Nref)+u`,
`theta=ln(T/300)`, where `Vref=kB*300/q` and `Nref=1e21 m^-3`. Logarithms
preserve positive n, p and T. SG and mass action use `expm1` to avoid equilibrium
cancellation. Temperature updates mobility, diffusion, ni, bandgap, SRH and
the optional thermal-conductivity law at every residual evaluation.

The sparse four-field Jacobian uses 12 central-difference colors on the
three-node stencil. A direct sparse linear solve and Armijo backtracking update
all four fields together. Fixed row scales are equilibrated to the initial
continuation state, including injected minority densities. Default normalized
residual tolerance is 1e-11; verification uses 2e-13 to 1e-11 according to the
case. Independent current, Gauss, species and lattice balances are also exported.

No density or temperature is clipped into an accepted solution. Steps outside
the declared 250-450 K computational interval are rejected. This interval is a
guard, not evidence that every material law is accurate across it. There is no
automatic mesh adaptation or guarantee of convergence for arbitrary inputs.

## Inputs and outputs

JSON examples supply uniform doping or a smooth n-left/p-right junction. Optional
`mesh_m`, spatial donor/acceptor arrays, `generation_m3_s`,
`external_heat_W_m3`, material overrides and thermal boundaries are supported.
Unknown keys are rejected. Contact carrier reservoirs are fixed at the stated
boundary reference temperatures. With a Robin boundary those reservoirs remain
fixed while lattice endpoint temperature can change: no contact thermopower is
modeled. Dirichlet electrical contacts are required at both ends.

| Quantity | Unit |
| --- | --- |
| Length, mesh | m |
| n, p, donors, acceptors, ni | m^-3 |
| Mobility | m^2/(V s) |
| SRH lifetime | s |
| Thermal conductivity | W/(m K) |
| Heat-transfer coefficient h | W/(m^2 K) |
| Generation | m^-3 s^-1 |
| Volumetric heat | W/m^3 |
| Current density | A/m^2 |

Thermal boundaries accept `fixed`, `robin` (`jQ * outward_normal = h(T-Tamb)`)
or `insulated`; at least one thermal sink is required. `isothermal: true`
is an explicitly labeled control that fixes the entire lattice at one common
temperature; its unconstrained heat ledger does not pass as a solved heat balance.

Each accepted solution includes NPZ arrays, SI-labeled node/face CSV files and
convergence JSON. Fixed-temperature exterior heat fluxes are reconstructed from
the adjacent face plus endpoint half-cell heat; Robin fluxes follow the stated
boundary law. The lattice balance therefore covers the entire domain. Carrier
and Gauss integrals cover interior electrical control volumes, with terminal
face fluxes; contact reservoir cells are excluded from those two balances.

## Material provenance and limitations

The illustrative InP preset uses epsilon_r=12.5, kappa=68 W/(m K),
ni(300)=1.3e13 m^-3, electron mobility 0.50 m^2/(V s), and hole mobility
0.015 m^2/(V s). The near-300 K powers are mu_n proportional to T^-1 and
mu_p proportional to T^-2.2. The hole reference is a Hall-mobility approximation,
used here as an illustrative drift coefficient. These are starting values,
not a device-calibrated transport model. Constant kappa is the default;
its optional power exponent is an explicit user assumption.

Eg_eV(T)=1.421-4.9e-4 T^2/(T+327). ni follows the effective-DOS T^1.5
and bandgap exponential, normalized to the tabulated 300 K ni. The normalization
avoids presenting independently rounded density-of-states constants as exactly
consistent with the tabulated ni. Lifetimes 20 ns are synthetic sensitivity
parameters, not inferred InP sample data. Complete dopant ionization and
Boltzmann statistics are assumed; no high-field mobility saturation, degeneracy,
interface, surface or trap-occupancy model is provided. The manufactured case
deliberately changes ni to 1e19 m^-3 to exercise all four couplings and is
explicitly synthetic.

Sources consulted 18 December 2026:

1. [Ioffe: InP basic parameters](https://www.ioffe.ru/SVA/NSM/Semicond/InP/basic.html).
2. [Ioffe: InP electrical properties](https://www.ioffe.ru/SVA/NSM/Semicond/InP/electric.html).
3. [Ioffe: InP band structure](https://www.ioffe.ru/SVA/NSM/Semicond/InP/bandstr.html).
4. [Ioffe: InP thermal properties](https://www.ioffe.ru/SVA/NSM/Semicond/InP/thermal.html).
5. [COMSOL 6.3: simplified nonisothermal heat model](https://doc.comsol.com/6.3/doc/com.comsol.help.semicond/semicond_ug_modeling.5.18.html).
6. [Ayalew: lattice heat-flow equation](https://www.iue.tuwien.ac.at/phd/ayalew/node52.html).

No experimental I-V or temperature data were supplied. Verification establishes
accuracy for the implemented equations; physical validation and avalanche
prediction remain open.
