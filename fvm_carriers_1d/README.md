# APD: independent 1D carrier FVM subtask

Moved from TLaser to `<local-user>\OneDrive\Documents\ChatGPT\APD`.
See [migration notes](MIGRATION.md). The existing PDF and benchmark data retain
their TLaser provenance. This is the transport foundation; APD avalanche,
tunneling and photogeneration physics have not been added by this move.

This folder contains a new one-dimensional Poisson/electron/hole solver. It
does not load or invoke an Elmer DLL, executable, source build or Torch. The
solver needs NumPy and SciPy; plots/PDFs also use Matplotlib and ReportLab.

The [PDF validation report](output/pdf/TLaser_FVM1D_Validation_2026-12-18.pdf)
and [machine-readable results](results/validation.json) distinguish numerical
code verification from agreement with the confirmed 2D reference.

## Actual conclusion

* Six mathematical tests pass, including second-order manufactured-solution
  convergence, an independently differentiated Jacobian, exact nonzero current,
  and a biased junction with self-consistent SRH recombination/current balance.
* The 801-to-1601 grid comparison changes potential by 0.0757 mV RMS and
  carrier logs by 0.00127 decades RMS.
* At original mesh **x=0**, unforced 1D vs 2D errors are **1.247 mV potential
  RMS, 3.498 electron decades RMS and 0.0702 hole decades RMS**. The all-field
  agreement screen fails; the working 1D solver is not labeled a full 2D match.
* x=0 is the centered mesh coordinate, corresponding to screenshot x=0.625 um.
  Its top is insulating. Side contacts feed this column in 2D. In 1D with R=0,
  one reservoir and an insulating top instead impose equilibrium/zero current.
* A diagnostic virtual top reservoir taken from the 2D endpoint reduces the
  electron log error to 0.152 decades, but changes the real BC and still fails
  the 0.1-decade screen. It is not independent validation.
* The historical 2D frozen affine source differs from physical SRH. Its
  separately labeled 1D diagnostic did not converge to the requested tolerance;
  the failed output is not accepted. The physical SRH control is self-consistent.

## Run from the APD project root

```powershell
# Uses the existing workstation Python fallback. No Elmer setup is required.
.\run_fvm_carriers_1d.ps1 solve --nodes 801
.\run_fvm_carriers_1d.ps1 solve --config fvm_carriers_1d/examples/uniform_n_type.json
.\run_fvm_carriers_1d.ps1 validate --pdf
.\run_fvm_carriers_1d.ps1 report
```

With a functioning Python environment the equivalent commands are
`python -m fvm_carriers_1d solve`, `python -m fvm_carriers_1d validate --pdf`
and `python -m unittest fvm_carriers_1d.test_solver`.

`solve` returns 0 for convergence and 2 for a nonlinear failure. `validate`
returns 2 for the current case because the all-field 1D/2D screen fails, even
though numerical verification passes and the PDF is successfully generated.
No thresholds are relaxed to make the comparison pass.

The archived reference is already included; validation does not require the
original 2D runtime, TLaser checkout or raw run folder. Only if deliberately
replacing the archive, use `prepare-reference --source PATH_TO_CONFIRMED_CASE`
with the bundled pure-Python VTU reader. It checks the confirmed status and positivity,
archives actual fields/triangles/SIF and records SHA256 provenance. It never
starts Elmer. An isolated-copy solve was also run successfully without the
reference archive, other TLaser modules or an Elmer installation.

## Inputs, units and model

`examples/centerline.json` stores the original four doping functions, evaluated
at raw x=0. The optional JSON inputs are:

| Input | Unit or meaning |
| --- | --- |
| `length_cm` | Vertical length; default 1e-4 cm = 1 um |
| `raw_vertical_origin_cm`, `raw_x_cm` | Map the 1D coordinate to the supplied doping functions |
| `temperature_K` | Temperature; default 300 K |
| `epsilon_relative` | Relative dielectric permittivity; default 12 |
| `electron_mobility`, `hole_mobility` | cm^2/(V s); defaults 1471 and 470.5 |
| `intrinsic_cm3` | Intrinsic density; default 1.05494e10 cm^-3, retained source assumption |
| `profiles` | Ported box/Gaussian donor and acceptor functions; no fit to 2D data |
| `donor_cm3`, `acceptor_cm3` | Constant densities if `profiles` is empty |
| `bottom_applied_V` | Applied ohmic offset, distinct from electrostatic potential |
| `top_boundary` | `zero_flux`, `ohmic` or `dirichlet` |
| `top_applied_V` | Ohmic offset when the top boundary is `ohmic` |
| `top_contact` | `potential_V`, `electron_cm3`, `hole_cm3` for explicit Dirichlet data |
| `recombination` | `none`, physical self-consistent `srh`, or diagnostic `reference_affine` |
| `tau_n_s`, `tau_p_s` | Physical SRH lifetimes; defaults 2e-8 s |

All three fields use the same material region; the model is isothermal,
classical drift-diffusion with the Einstein relation. It omits degeneracy, band
offsets, quantum confinement, heat and optics. `reference_affine` reproduces a
historical algorithmic source with its 1e4 scale ratio and is not physical SRH.

The CLI also accepts `--nodes`, `--tolerance`, `--max-iterations`,
`--recombination` and `--output`. The core `Model` API supports nonuniform grids,
two independently specified end boundaries and mathematical source functions.
At least one contact fixes the potential gauge. Dirichlet carrier values must
be positive. Failed Newton solves raise an error instead of returning a clipped
carrier field as a solution.

The nodal FVM assembles conservative two-point Poisson and smooth
Scharfetter-Gummel transport fluxes, including half-control-volumes at natural
ends. Unknowns `u=Psi/Vt`, `a=ln(n/ni)-u`, `b=ln(p/ni)+u` preserve positivity
and permit cancellation-free equilibrium flux evaluation. A sparse analytic
Jacobian, damped Newton and an independent Poisson-Boltzmann initial guess are
used. Genuine SRH recombination and derivatives are updated at every iterate.

## Outputs and verification gates

Each solved case saves `solution.npz`, `fields.csv` and `convergence.json`.
They include potential, electron/hole densities, doping, face fluxes, nonlinear
history, boundary errors and free-control-volume global balances. The coordinate
`s_cm` increases from bottom to top; plots use `z_um=s_cm*1e4-1`.
Current density is A/cm^2, with `Jn=q*Fn`, `Jp=-q*Fp`. The first face flux
component is `(epsilon/q)*dPsi/ds`, not an electrical current.

The comparison uses actual P1-interpolated 2D densities before log10 transforms.
It also reports interpolation of log densities as a sensitivity check, not an
alternative truth. A CSV for screenshot x=0 (the original left edge) is exported
separately so the two coordinate conventions are not confused.

The 2D agreement gates are potential RMSE <=0.01 V and both carrier log10 RMSEs
<=0.1 decades. Self-refinement gates are relative L2 <=1% for each field and
carrier log10 RMSE <=0.01 decades. Reports retain both majority-weighted L2 and
log errors; global density L2 alone can hide a minority-carrier failure.

This subtask reuses the supplied doping definitions, the confirmed corrected
2D fields and a bundled copy of the pure-Python reader for extraction. All 1D assembly, nonlinear
solution and mathematical verification are new. No original solver or PINN is
modified. The remaining cross-dimensional disagreement requires a justified
lateral-coupling model or an x-invariant 2D case for like-for-like validation.
