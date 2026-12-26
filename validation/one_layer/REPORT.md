# PDetector one-layer synthetic validation report

Protocol v1: [PLAN.md](PLAN.md). Baseline official main: `431a89d7c37bc56fe4a8e350aa656628b86569a2`.
Validation branch: `validation/one-layer-scientific-20261226`.
All evidence concerns a 1D homogeneous InP photoconductor with two ohmic contacts.
It is the material-workspace minimum prototype, **not an avalanche-junction APD
validation, a wafer map, a growth-process model, or a real-wafer validation**.
No productivity, yield, profitability or universal search advantage is established.

## Chapter 1 — Simulator

### Rationale and independent references

Use the full native finite-volume Poisson, electron/hole continuity and lattice
heat solver. Dark isothermal homogeneous reservoirs admit a closed-form solution:
`n-p = Nd-Na`, `np = ni(T)^2`; choose the majority root and calculate the minority
by mass action to avoid cancellation. With `L` in metres, `N` in m⁻³ and area in m²,
`I=-q*A*(mu_n*n+mu_p*p)*V/L`. Current is negative for the chosen potential ramp.
`mu_n=0.5*s_mu*(T/300)^(-1)` and
`mu_p=0.015*s_mu*(T/300)^(-2.2)` m²/(V s). For saturation, each mobility is divided
by `sqrt(1+(mu*V/(L*vsat))^2)`; the default velocities are 68000/49000 m/s.
`Eg(T)=1.421-4.9e-4*T²/(T+327)` eV and
`ni(T)=1.3e13*(T/300)^1.5*exp[-q*Eg(T)/(2*k*T)+q*Eg(300)/(2*k*300)]` m⁻³.
Potential is linear plus the neutral-contact offset; carriers and T are constant.
The audit implements these formulas independently rather than calling material
or contact helpers. These references do not apply to illuminated/heated profiles.

For illumination, absorbed photons/s are
`P*(1-R)/(h*c/lambda)*(1-exp(-alpha*L))`. Cell-averaged generation must integrate
to that result at every mesh. Independent ordinary Scharfetter–Gummel fluxes,
SRH sources and boundary transport reconstruct the exported profiles' continuity
balance. Photoconductive gain can exceed unity, so terminal current is not capped
at q times absorbed photons. Independent thermal closure uses Joule work,
`(q*Eg+3*k*T)*R_SRH`, optical excess energy and harmonic-conductivity heat flux.
Both-fixed contacts remove endpoint half-cell heat; right-fixed has an insulated
left boundary; Robin has `h*(T_right-T_ambient)`. Isothermal runs have an implicit
bath and are not counted as heat-balance validations.

### Results and verified applicability

35 configurations, 184 requested biases.
The 16 dark analytical configurations span n/p, unsaturated/saturated transport,
2–50 µm, 1e12–1e16 cm⁻³, mobility scale 0.5–1.5, 298–448 K and 0–2 V.
Twelve illuminated mixed/boundary cases and seven coupled-thermal cases cover
400–850 nm, 1e4–1e7 m⁻¹ absorption, 0–0.95 reflectance and 1e-10–1e-7 W illumination.
This is a finite matrix, **not proof that every combination in the UI ranges is verified**.
Nominal case coverage is complemented by boundary and simultaneous mixed cases.

Largest dark analytical point-relative error: 7.52353e-15;
largest native scaled residual among converged points: 8.7055e-11.
Largest independent photon relative defect: 2.85278e-16;
continuity defect with the diagnostic 1e-10 A current floor: 1.61276e-07.
The protocol's stricter particle-rate normalization (one particle/s floor,
equivalently q A) was separately reconstructed on all 183 converged points:
maximum 1.61276e-07, versus the unchanged 1e-5 limit; no failures.
Both absolute and relative values are retained in `evidence/simulator/conservation_strict.json`.
Largest coupled heat relative defect:
4.44909e-06.
All converged points meet the predeclared conservation/reference gates.

**Retained limitation S33:** Robin cooling at 1000 W/m²/K, ambient 300 K reaches
434.17 K at 0.5 V; continuation approaches the 448 K material ceiling near 0.534 V.
The requested 1 V point fails at all three meshes, remains null, and is excluded
from numerical comparisons rather than assigned zero. Joule heating with weak
cooling, not a demonstrated mesh defect, limits this case. Full 1 V thermal
applicability is unverified. S35 was added after the discovery, preserving S33,
to verify the same weak-cooling case through 0.5 V at all three resolutions.
The application already preserves convergence failure honestly; no temperature
range or solver tolerance was weakened. Existing nonconvergence regressions and
the retained S33 fixture protect this behavior.

![Analytical and thermal results](evidence/figures/simulator.png)

| Case | Kind | n/p | L µm | N cm⁻³ | μ scale | T K | P W | λ nm | α m⁻¹ | Biases | Result | s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S01 | dark_analytic | n | 2 | 1e+12 | 0.5 | 298 | 0 | 650.0 | 1e+06 | 6 | pass | 0.153 |
| S02 | dark_analytic | n | 10 | 1e+14 | 1 | 300 | 0 | 650.0 | 1e+06 | 6 | pass | 0.221 |
| S03 | dark_analytic | n | 50 | 1e+16 | 1.5 | 448 | 0 | 650.0 | 1e+06 | 6 | pass | 0.220 |
| S04 | dark_analytic | n | 7 | 3.7e+13 | 0.83 | 373 | 0 | 650.0 | 1e+06 | 6 | pass | 0.201 |
| S05 | dark_analytic | n | 2 | 1e+12 | 0.5 | 298 | 0 | 650.0 | 1e+06 | 6 | pass | 0.211 |
| S06 | dark_analytic | n | 10 | 1e+14 | 1 | 300 | 0 | 650.0 | 1e+06 | 6 | pass | 0.223 |
| S07 | dark_analytic | n | 50 | 1e+16 | 1.5 | 448 | 0 | 650.0 | 1e+06 | 6 | pass | 0.221 |
| S08 | dark_analytic | n | 7 | 3.7e+13 | 0.83 | 373 | 0 | 650.0 | 1e+06 | 6 | pass | 0.184 |
| S09 | dark_analytic | p | 2 | 1e+12 | 0.5 | 298 | 0 | 650.0 | 1e+06 | 6 | pass | 0.199 |
| S10 | dark_analytic | p | 10 | 1e+14 | 1 | 300 | 0 | 650.0 | 1e+06 | 6 | pass | 0.224 |
| S11 | dark_analytic | p | 50 | 1e+16 | 1.5 | 448 | 0 | 650.0 | 1e+06 | 6 | pass | 0.200 |
| S12 | dark_analytic | p | 7 | 3.7e+13 | 0.83 | 373 | 0 | 650.0 | 1e+06 | 6 | pass | 0.234 |
| S13 | dark_analytic | p | 2 | 1e+12 | 0.5 | 298 | 0 | 650.0 | 1e+06 | 6 | pass | 0.230 |
| S14 | dark_analytic | p | 10 | 1e+14 | 1 | 300 | 0 | 650.0 | 1e+06 | 6 | pass | 0.200 |
| S15 | dark_analytic | p | 50 | 1e+16 | 1.5 | 448 | 0 | 650.0 | 1e+06 | 6 | pass | 0.183 |
| S16 | dark_analytic | p | 7 | 3.7e+13 | 0.83 | 373 | 0 | 650.0 | 1e+06 | 6 | pass | 0.170 |
| S17 | illuminated | n | 2 | 1e+12 | 0.5 | 298 | 1e-10 | 400 | 1e+04 | 5 | pass | 2.861 |
| S18 | illuminated | p | 10 | 1e+12 | 0.5 | 373 | 1e-08 | 650 | 1e+04 | 5 | pass | 1.973 |
| S19 | illuminated | n | 50 | 1e+14 | 0.5 | 448 | 1e-07 | 850 | 1e+06 | 5 | pass | 4.226 |
| S20 | illuminated | p | 2 | 1e+14 | 1 | 298 | 1e-10 | 400 | 1e+06 | 5 | pass | 2.114 |
| S21 | illuminated | n | 10 | 1e+16 | 1 | 373 | 1e-08 | 650 | 1e+07 | 5 | pass | 4.170 |
| S22 | illuminated | p | 50 | 1e+16 | 1 | 448 | 1e-07 | 850 | 1e+07 | 5 | pass | 2.704 |
| S23 | illuminated | n | 2 | 1e+12 | 1.5 | 298 | 1e-10 | 400 | 1e+04 | 5 | pass | 2.554 |
| S24 | illuminated | p | 10 | 1e+12 | 1.5 | 373 | 1e-08 | 650 | 1e+04 | 5 | pass | 2.749 |
| S25 | illuminated | n | 50 | 1e+14 | 1.5 | 448 | 1e-07 | 850 | 1e+06 | 5 | pass | 2.986 |
| S26 | illuminated | p | 2 | 1e+14 | 0.5 | 298 | 1e-10 | 400 | 1e+06 | 5 | pass | 2.464 |
| S27 | illuminated | n | 10 | 1e+16 | 0.5 | 373 | 1e-08 | 650 | 1e+07 | 5 | pass | 4.381 |
| S28 | illuminated | p | 50 | 1e+16 | 0.5 | 448 | 1e-07 | 850 | 1e+07 | 5 | pass | 3.757 |
| S29 | thermal | n | 10.0 | 1e+14 | 1.0 | 300 | 1e-08 | 650.0 | 1e+06 | 4 | pass | 2.551 |
| S30 | thermal | n | 10.0 | 1e+15 | 1.0 | 373 | 1e-07 | 650.0 | 1e+06 | 4 | pass | 2.597 |
| S31 | thermal | n | 10.0 | 1e+14 | 1.0 | 300 | 1e-08 | 650.0 | 1e+06 | 4 | pass | 2.153 |
| S32 | thermal | n | 10.0 | 1e+15 | 1.0 | 373 | 1e-07 | 650.0 | 1e+06 | 4 | pass | 2.501 |
| S33 | thermal | n | 10.0 | 1e+14 | 1.0 | 300 | 1e-08 | 650.0 | 1e+06 | 4 | nonconvergence | 19.592 |
| S34 | thermal | n | 10.0 | 1e+15 | 1.0 | 373 | 1e-07 | 650.0 | 1e+06 | 4 | pass | 2.102 |
| S35 | thermal | n | 10.0 | 1e+14 | 1.0 | 300 | 1e-08 | 650.0 | 1e+06 | 4 | pass | 1.694 |

### Mesh refinement

81, 162 and 324 nodes; compare currents and interpolated profiles on common coarse nodes. All requested voltages must converge for a full-case pass. Three meshes do not establish an asymptotic convergence order.

| Case | Meshes | Current RMS % | Max Δφ V | Carrier log10 RMS | Max ΔT K | Full-grid result |
| --- | --- | --- | --- | --- | --- | --- |
| S18 | [1, 2] | 0.0011093 | 7.835e-08 | 1.908e-05 | 0 | pass |
| S18 | [2, 4] | 0.00027427 | 1.938e-08 | 5.185e-06 | 0 | pass |
| S21 | [1, 2] | 1.8651e-06 | 6.325e-09 | 0.01025 | 0 | pass |
| S21 | [2, 4] | 6.0634e-07 | 1.272e-09 | 0.002569 | 0 | pass |
| S29 | [1, 2] | 0.00012527 | 5.165e-08 | 0.0004711 | 4.583e-07 | pass |
| S29 | [2, 4] | 3.1221e-05 | 1.223e-08 | 0.0001173 | 1.139e-07 | pass |
| S33 | unavailable | unavailable | — | — | — | failed point retained |
| S33 | unavailable | unavailable | — | — | — | failed point retained |
| S35 | [1, 2] | 0.0001251 | 5.516e-08 | 0.000117 | 5.988e-06 | pass |
| S35 | [2, 4] | 3.1175e-05 | 1.352e-08 | 2.913e-05 | 1.536e-06 | pass |

## Chapter 2 — Frozen AI Surrogate

Released numeric model SHA256 `a717fd538dda0bc01d7e45d38709a51141d87eeced11c87102094249d3e799f2`; dataset `54c4bf0dbfab5181a47ec2a03a2c45b31be819593531293df9d2ae7632c92daf`.
The existing 25 training / 6 validation / 6 original final-test whole devices
remain unchanged. Original split disjointness and feature-coordinate hashes are
checked. No label from the new **32-device** final matrix is used for learning,
model selection, threshold adjustment or fabrication-model assimilation.
The new seed is 261226; eight intermediate edge cases are distinct from the
training corners/grid, with 24 additional interior combinations. The final-access
ledger binds model and configuration hashes before generating labels.

**Trained domain only:** n-type, N=0.9e14–1.1e14 cm⁻³, μ scale=0.9–1.1;
10 µm slab, diameter 20 µm, 300 K, 1e-8 W, 650 nm, alpha=1e6 m⁻¹,
reflectance 0.3, isothermal, saturated transport, 81 nodes, fixed biases
0/0.1/0.2/0.3/0.4/0.5 V. Other inputs are locked. The wider simulator matrix does
not expand this domain. Seven changed-condition/OOD probes explicitly rejected
neural substitution and returned fresh physics; these are not surrogate successes.

Every case passes the unchanged 2% RMS / 5% maximum current gates with a 1e-10 A
point-relative denominator floor. Worst RMS 0.007606%,
median 0.002499%, worst point
0.008558%. Absolute zero-current errors and
global NRMSE are recorded separately. Decoded fields pass max potential 0.01 V,
carrier log RMS 0.05 decade and T 0.1 K diagnostics. Native reconstructed PDE
residuals and field-current spread are retained, **not presented as Newton convergence**.
Worst decoded-field potential error is 1.68889e-06 V,
carrier log10 RMS 2.17471e-05 decade;
worst reconstructed native scaled residual is 0.00687202,
and floored face-current spread is 0.6530%.
These field residuals exceed the native solver's convergence gate despite small
field errors, reinforcing the need for independent physical rechecks.

Timing separates model ZIP load (see summary), 50 warm single-device calls per
case, and fresh full-curve native solves. Median warm speed ratio on this machine:
173.7×. This is measured local compute timing,
not an engineering productivity claim. Ensemble ±2σ covers only
54.2% of the 192 test
points. Its uncertainty is **not calibrated**; do not call it a 95% confidence
band. Calibration adds validation-label emulator discrepancy, and every important
candidate receives fresh independent native verification.

![Frozen surrogate final-test results](evidence/figures/surrogate.png)

| Device | N cm⁻³ | μ | RMS % | Max % | Zero-bias abs A | Max φ V | Carrier log RMS | Warm ms | Native s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| U01 | 9e+13 | 0.927400 | 0.004374 | 0.005066 | 1.27e-15 | 2.52e-07 | 8.79e-06 | 8.207 | 1.366 |
| U02 | 9e+13 | 1.074600 | 0.004150 | 0.004822 | 1.05e-15 | 2.77e-07 | 8.5e-06 | 7.719 | 1.627 |
| U03 | 1.1e+14 | 0.943800 | 0.001463 | 0.001696 | 3.09e-16 | 3.3e-07 | 5.43e-06 | 8.542 | 1.405 |
| U04 | 1.1e+14 | 1.046200 | 0.000769 | 0.001044 | 1.08e-16 | 8.31e-08 | 2.11e-06 | 8.624 | 1.566 |
| U05 | 9.346e+13 | 0.900000 | 0.003197 | 0.003646 | 8.21e-16 | 8.4e-07 | 1.04e-05 | 7.755 | 1.504 |
| U06 | 1.0678e+14 | 0.900000 | 0.002527 | 0.002977 | 8.39e-16 | 7.5e-07 | 9.05e-06 | 7.529 | 1.507 |
| U07 | 9.594e+13 | 1.100000 | 0.001608 | 0.001928 | 5.83e-16 | 3.42e-07 | 4.7e-06 | 7.531 | 1.391 |
| U08 | 1.0826e+14 | 1.100000 | 0.003715 | 0.004287 | 3.54e-16 | 1.1e-06 | 1.32e-05 | 7.884 | 1.472 |
| U09 | 9.27111e+13 | 1.038254 | 0.004971 | 0.005630 | 5.56e-16 | 9.73e-07 | 1.45e-05 | 7.379 | 1.214 |
| U10 | 1.0434e+14 | 0.900934 | 0.001734 | 0.002008 | 4.84e-16 | 3.79e-07 | 4.92e-06 | 10.002 | 1.397 |
| U11 | 9.92985e+13 | 1.041417 | 0.001339 | 0.001482 | 1.44e-15 | 1.04e-06 | 1.28e-05 | 10.862 | 1.787 |
| U12 | 1.04097e+14 | 0.961490 | 0.000522 | 0.001154 | 1.15e-15 | 6.62e-07 | 9.86e-06 | 9.714 | 1.667 |
| U13 | 1.04793e+14 | 0.962826 | 0.002021 | 0.002198 | 1.86e-15 | 1.31e-06 | 1.7e-05 | 8.628 | 1.504 |
| U14 | 9.14237e+13 | 1.008952 | 0.002057 | 0.002251 | 1.58e-15 | 6.24e-07 | 9.15e-06 | 9.098 | 1.327 |
| U15 | 1.0741e+14 | 1.096617 | 0.005118 | 0.005869 | 2.1e-16 | 9.98e-07 | 1.22e-05 | 7.677 | 1.655 |
| U16 | 1.0308e+14 | 0.992465 | 0.006731 | 0.007604 | 2.6e-18 | 1.19e-06 | 1.46e-05 | 8.873 | 1.474 |
| U17 | 1.02478e+14 | 0.975300 | 0.006867 | 0.007692 | 2.08e-15 | 2.3e-07 | 3.22e-06 | 9.215 | 1.515 |
| U18 | 9.32649e+13 | 1.098759 | 0.001283 | 0.001494 | 1.03e-15 | 4.19e-07 | 5.6e-06 | 9.014 | 1.505 |
| U19 | 9.60781e+13 | 1.052054 | 0.002644 | 0.003122 | 7.15e-16 | 6.6e-07 | 8.72e-06 | 9.177 | 1.588 |
| U20 | 9.86162e+13 | 0.915604 | 0.000804 | 0.001945 | 1.95e-15 | 4.18e-07 | 8.08e-06 | 8.098 | 1.634 |
| U21 | 1.05224e+14 | 0.995562 | 0.000802 | 0.001149 | 6.35e-16 | 3.74e-07 | 4.71e-06 | 8.577 | 1.483 |
| U22 | 9.83287e+13 | 1.057031 | 0.007084 | 0.008117 | 1.05e-15 | 1.39e-06 | 1.87e-05 | 9.069 | 1.519 |
| U23 | 1.03774e+14 | 1.003122 | 0.001776 | 0.002131 | 1.08e-15 | 9.49e-07 | 1.14e-05 | 8.971 | 1.624 |
| U24 | 1.09034e+14 | 0.930413 | 0.002472 | 0.002986 | 3.89e-17 | 5.85e-08 | 1.09e-05 | 7.864 | 1.489 |
| U25 | 1.04349e+14 | 0.923257 | 0.007231 | 0.008256 | 6.18e-18 | 1.28e-06 | 1.92e-05 | 7.778 | 1.275 |
| U26 | 1.09749e+14 | 0.937842 | 0.002309 | 0.002685 | 2.5e-16 | 3.4e-07 | 8.34e-06 | 7.603 | 1.396 |
| U27 | 1.02825e+14 | 1.087623 | 0.000571 | 0.001297 | 1.3e-15 | 1.13e-06 | 1.61e-05 | 7.983 | 1.444 |
| U28 | 1.07608e+14 | 1.054744 | 0.005013 | 0.005777 | 5.19e-17 | 1.18e-06 | 1.43e-05 | 8.736 | 1.470 |
| U29 | 1.01054e+14 | 0.937459 | 0.007606 | 0.008558 | 6.39e-16 | 1.69e-06 | 2.17e-05 | 7.632 | 1.644 |
| U30 | 1.03939e+14 | 1.077801 | 0.002830 | 0.003366 | 1.57e-15 | 9.15e-07 | 1.52e-05 | 9.086 | 1.528 |
| U31 | 1.03264e+14 | 1.008745 | 0.002267 | 0.002561 | 1.55e-15 | 1.55e-06 | 1.86e-05 | 8.800 | 1.645 |
| U32 | 9.26386e+13 | 1.024671 | 0.004821 | 0.005348 | 1.27e-15 | 1.04e-06 | 1.64e-05 | 7.897 | 1.513 |

## Chapter 3 — Calibrator

Fifteen independent hidden-device measurements, seed 261227: six single unknown
fits (N-only or μ-only), six paired-unknown fits with two different initial
fractions, and three paired-unknown fits with an independently noisy mobility
measurement (sigma 0.002). Each has a fresh native truth, a separately drawn
noise vector, 0%, 0.5% or 1% current noise, and a declared 1e-10 A absolute floor.
The 0% cases contain no added noise but retain that instrument floor. Paired
initial-guess groups deliberately use distinct independently generated devices;
each fit also uses four reproducible multistarts. Three additional repeats
(C01, C13, C15) hold the measured data fixed while changing the initial guess.
Their full fits and before/after curve/parameter comparisons are in
`evidence/calibrator/initial_guess_repeats.json`; repeats are not counted as new
independent devices. See also the alternatives retained in every fit.

Only selected unknowns are hidden from the optimizer; known parameters remain
fixed. Independent material measurements enter as Gaussian priors, never exact
truth. The effective sigma combines instrument uncertainty, per-bias validation
discrepancy and ensemble spread. The report retains raw chi-square using only
instrument sigma and effective chi-square separately. Rank uses singular values
above max(1e-4*s_max,1e-7) in normalized coordinates. Local covariance is the
pseudoinverse of JᵀJ, with 1.96-sigma intervals only at full rank. Strong N/μ
correlation, distant near-equivalent multistart fits or very wide intervals flag
nonuniqueness. Full local rank does not prove global physical uniqueness.

Noiseless single-parameter cases satisfy the predeclared 2% recovery gate.
Noisy/two-parameter cases are interpreted by residuals and identifiability,
not forced to recover a chosen truth. Three incompatible settings (temperature,
wavelength, untrained thickness unknown) are rejected. The narrow surrogate
cannot infer thickness; a separately trained condition model is required.

The application now exposes absolute RMS, whole-curve NRMSE and zero-bias
residuals in amperes and instrument/effective sigma. Its historical floored
point-relative metric remains available for reproducibility but is labelled as
unsuitable on its own for judging noisy zero current. Every fit is rechecked by
fresh native physics. Full covariance, priors, alternate starts, measurements,
residual CSV, profiles and two representative likelihood surfaces are retained.

![Calibration curves and zero-current residuals](evidence/figures/calibration.png)

| Case | Unknowns | Noise % | Init fraction | Independent μ? | Status | Rank | Truth → recovered (error %) | Abs RMS A | Zero residual/σ | χ² raw/effective |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C01 | doping_cm3 | 0 | 0.25 | False | identified | 1 | doping_cm3: 9.87428e+13 → 9.87389e+13 (-0.004%) | 2.718e-09 | -0.0000 | 2.715/0.002 |
| C02 | mobility_scale | 0 | 0.25 | False | identified | 1 | mobility_scale: 1.00221 → 1.00219 (-0.003%) | 1.647e-09 | -0.0000 | 17.598/0.013 |
| C03 | doping_cm3,mobility_scale | 0 | 0.12 | False | identified | 2 | doping_cm3: 1.01575e+14 → 1.01577e+14 (0.002%); mobility_scale: 1.05656 → 1.05658 (0.002%) | 2.709e-09 | 0.0000 | 4.395/0.004 |
| C04 | doping_cm3,mobility_scale | 0 | 0.88 | False | identified | 2 | doping_cm3: 9.50225e+13 → 9.50247e+13 (0.002%); mobility_scale: 0.987395 → 0.987411 (0.002%) | 2.525e-09 | 0.0000 | 3.239/0.002 |
| C05 | doping_cm3,mobility_scale | 0 | 0.65 | True | identified | 2 | doping_cm3: 9.93411e+13 → 9.93286e+13 (-0.013%); mobility_scale: 1.03548 → 1.03562 (0.014%) | 4.339e-10 | -0.0000 | 119.879/0.047 |
| C06 | doping_cm3 | 0.5 | 0.25 | False | identified | 1 | doping_cm3: 1.01525e+14 → 1.01312e+14 (-0.209%) | 2.614e-07 | -0.3680 | 2.525/2.525 |
| C07 | mobility_scale | 0.5 | 0.25 | False | identified | 1 | mobility_scale: 0.975275 → 0.972978 (-0.235%) | 1.106e-07 | -0.0509 | 0.765/0.765 |
| C08 | doping_cm3,mobility_scale | 0.5 | 0.12 | False | non_unique | 2 | doping_cm3: 1.04591e+14 → 1.04605e+14 (0.014%); mobility_scale: 0.985845 → 0.980143 (-0.578%) | 3.509e-07 | 0.8323 | 6.258/6.257 |
| C09 | doping_cm3,mobility_scale | 0.5 | 0.88 | False | non_unique | 2 | doping_cm3: 9.44779e+13 → 9.62421e+13 (1.867%); mobility_scale: 0.964156 → 0.948665 (-1.607%) | 1.353e-07 | 1.2176 | 2.532/2.532 |
| C10 | doping_cm3,mobility_scale | 0.5 | 0.65 | True | identified | 2 | doping_cm3: 1.01443e+14 → 1.01128e+14 (-0.311%); mobility_scale: 1.03952 → 1.04048 (0.092%) | 2.167e-07 | -0.0173 | 2.211/2.211 |
| C11 | doping_cm3 | 1.0 | 0.25 | False | identified | 1 | doping_cm3: 9.70786e+13 → 9.66654e+13 (-0.426%) | 1.687e-07 | -0.3916 | 0.902/0.902 |
| C12 | mobility_scale | 1.0 | 0.25 | False | identified | 1 | mobility_scale: 1.02715 → 1.02476 (-0.232%) | 1.767e-07 | 0.0317 | 0.350/0.350 |
| C13 | doping_cm3,mobility_scale | 1.0 | 0.12 | False | non_unique | 2 | doping_cm3: 9.49895e+13 → 9.46617e+13 (-0.345%); mobility_scale: 0.97353 → 0.981662 (0.835%) | 3.285e-07 | 1.3080 | 5.090/5.089 |
| C14 | doping_cm3,mobility_scale | 1.0 | 0.88 | False | non_unique | 2 | doping_cm3: 9.93008e+13 → 1.1e+14 (10.775%); mobility_scale: 1.02301 → 0.916734 (-10.388%) | 1.83e-07 | 0.5314 | 1.476/1.476 |
| C15 | doping_cm3,mobility_scale | 1.0 | 0.65 | True | identified | 2 | doping_cm3: 1.02003e+14 → 1.01994e+14 (-0.008%); mobility_scale: 1.05591 → 1.05369 (-0.210%) | 7.969e-07 | -0.3423 | 3.475/3.475 |

Joint-objective illustrations: [I–V-only C04](evidence/calibrator/C04/identifiability.png) and [independent mobility C05](evidence/calibrator/C05/identifiability.png). Contours are local/asymptotic diagnostics, not a proof of global uniqueness or experimental coverage.

## Chapter 4 — Inverse Designer and full measured closed loop

### Application defect, change and provenance boundary

Before: inverse ingestion required `engine=physics`, the native fingerprint and
converged profiles. It was an exact-simulator assimilation workflow; relabelling
a noisy fabricated curve as a native result would be scientifically false.
After: a **separate one-layer measured-fabrication campaign** accepts only
proposal/experiment/source IDs, known conditions, signed measured currents,
absolute sigma and optional independent N/μ measurements. Extra hidden realized
properties/profiles are rejected. Existing five-layer/simulator assimilation is
unchanged and cannot consume the new campaign type.

The four modules work together: the frozen **AI Surrogate** screens bounded
nominal candidates after an uncertain bias mapping; **Inverse Designer** minimizes
target global NRMSE; **Simulator** independently verifies the expected material
response before issuing a proposal; **Calibrator** uses each measured response
and available material measurement to infer likely actual properties. An additive
two-dimensional Gaussian nominal-to-property bias model is updated only when
the fit is identified, unbounded and compatible (reduced effective chi-square <=9).
Declared process scatter and drift keep uncertainty nonzero. Ambiguous updates
retain the prior mean/covariance and the observation with a rollback reason.
The response surrogate and its train/validation/test data never change.

This bias mapping is a restricted prototype, not a learned epitaxy recipe.
It assumes a common additive bias with gradual drift. Nonlinear, spatial,
correlated or abrupt process behavior needs a richer model and real measurements.
Local inferred material properties are candidates, not privileged true values.

### Fixed experimental design and matched baselines

Three independently generated native target curves; six experiments per strategy.
Target truth is audit-only. Nominal bounds are N=0.92e14–1.08e14 cm⁻³ and μ=0.92–1.08.
Held-out factory: normalized realized properties = nominal + systematic bias +
(round-1)*drift + independent Gaussian scatter. Each realized device gets a fresh
native solve, then independent measurement noise. Fabrication deviation is thus
distinct from instrument noise. Factory code is isolated in the validation
package and never imported by the optimizer. Observed data alone crosses the
production interface. Saved truth enables an independent audit, not a decision input.

All strategies use the same first design, manufacturing bounds, six-round budget,
per-round exogenous process/noise draws and available material measurement.
No-feedback repeats the original frozen-model recommendation; random samples
the same bounds using a separate fixed RNG. Their observations may be calibrated
for audit but do not influence their design choices. All proposed candidates
receive the same solver verification; this comparison is experiment-budget
matched, not wall-clock matched. First 2% NRMSE success is recorded without early
termination. Individual round error can worsen; best-so-far is reported separately.

NRMSE = RMS(measured-target)/RMS(target), with target RMS required above 1e-10 A.
Zero-bias absolute/standardized errors remain separate. This does not change the
surrogate's stricter existing per-bias current gates.

![All strategies, current and best errors](evidence/figures/campaign_comparison.png)

| Scenario | Strategy | Initial % | Best at 6 % | Last % | First <=2% | Accepted/6 | Worsening steps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| principal | feedback | 4.8402 | 0.4649 | 0.9244 | 2 | 6 | 1 |
| principal | no_feedback | 4.8402 | 4.8402 | 6.2065 | None | 6 | 4 |
| principal | random | 4.8402 | 0.2227 | 10.0474 | 2 | 5 | 2 |
| opposite_drift | feedback | 0.4978 | 0.4978 | 0.6284 | 1 | 6 | 3 |
| opposite_drift | no_feedback | 0.4978 | 0.4978 | 0.8228 | 1 | 6 | 3 |
| opposite_drift | random | 0.4978 | 0.4978 | 3.7051 | 1 | 6 | 3 |
| iv_only_ambiguous | feedback | 1.6424 | 0.5517 | 1.1128 | 1 | 0 | 3 |
| iv_only_ambiguous | no_feedback | 1.6424 | 0.5517 | 1.1128 | 1 | 0 | 3 |
| iv_only_ambiguous | random | 1.6424 | 0.5650 | 8.4741 | 1 | 0 | 4 |

The principal feedback loop improves through round five and worsens at round
six. Random search finds a better single wafer in this particular small seeded
campaign: **no universal superiority claim is supported**. The second target
already succeeds on round one; later observations fluctuate and do not improve
the initial best. The I–V-only target rejects all ambiguous updates: variation
in its best measured curve is not evidence that the bias model learned.
These are three fixed illustrative scenarios, not a statistical power study.

![Principal full-loop observations and properties](evidence/figures/campaign_detail.png)

![Candidate uncertainty and bias-update history](evidence/figures/campaign_uncertainty.png)

The candidate band is a heuristic propagated bias/process/ensemble spread,
not a validated 95% interval. Bias panels show local ±1-sigma covariance.
The ambiguous I–V-only scenario retains its prior mean and covariance through
all six rejected updates: improved best observations alone do not imply learning.

### Release criteria, reproducibility and remaining limits

Scientific acceptance is conditional on the demonstrated domain: converged
simulator reference/conservation cases, frozen narrow-domain current gates,
explicit identifiability, protected measurement provenance and independent
candidate verification. S33 at 1 V is an explicit unsupported thermal case;
uncertainty bands lack calibrated coverage; no real manufacturing validation is
claimed. Five-layer behavior and user data remain protected.

See [DEVELOPMENT.md](DEVELOPMENT.md) for before/after failures, fixes and exact
regression/browser/launcher/manifest evidence. The first sandbox regression run
was not a release pass: Windows authorization and temporary Git constraints
blocked launcher/updater fixtures, and the staged release manifest was stale.
Final full local regressions passed **132 tests** in a normal Windows process,
including launcher/updater and the regenerated manifest. Subsequent report/log
finalization is followed by another manifest/hash check. See RELEASE.md for the
exact results; remote CI status is checked separately after branch push.
No merge or deployment is authorized.

Reproduce from repository root with Python 3.12 and requirements installed:

```powershell
python -m pip install -r pdetector/requirements.txt
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -m validation.one_layer.run --output tmp/one-layer-reproduction/evidence
python -m validation.one_layer.report --output tmp/one-layer-reproduction/evidence
python -m validation.one_layer.audit --output tmp/one-layer-reproduction/evidence
python -m pdetector test
.\run_PDetector.ps1 --offline serve --no-browser --port 8781
```

The launcher is deliberately offline on a feature branch so the default updater
cannot replace validation work with main. The actual launcher was exercised
using an isolated local venv pointing at already installed compatible packages;
first-install/download behavior is covered by launcher fixtures, not a new live
network installation. User's original installed checkout was not modified.
The ignored `tmp/one-layer-reproduction` output keeps reruns from changing the
committed runtime evidence and invalidating its release-manifest hashes. The
reproduced report is at `tmp/one-layer-reproduction/REPORT.md`. Default output
refreshes tracked evidence for maintainers and needs a new release manifest.

Artifacts: `evidence/inventory.json` binds model/dataset/physics/source hashes,
dependency versions and seeds; each chapter has full configs, metrics and gzip
raw curves/profiles. Calibration fit JSON includes full covariance and residual
CSV. Factory folders distinguish observable specifications/measurements from
hidden truth and retain every proposal, screening trial, update and rollback.
The ZIP model and original dataset are already tracked and referenced by hashes.
Large private media, user workspace data, environments and unrelated files are
excluded. Gzip uses deterministic mtime=0; numeric histories should reproduce to
floating-point tolerance, while runtime and timestamps are machine dependent.
Do not silently regenerate and retune against this frozen final-test matrix:
future models require a new protocol and new independent test devices.
