# PDetector one-layer scientific validation - Round 2

## Executive scope and acceptance

R2 substantially rebuilds the report around a consistent method → configuration → quantitative interpretation → conclusion structure. The implementation is the homogeneous one-layer InP material prototype in PDetector. This is synthetic verification, not real-wafer validation, avalanche-junction APD qualification, a growth-process model, or evidence of manufacturing yield/cost/productivity gains.

**Table 0.1. Evidence and current acceptance**

| Area | Preserved / new evidence | Decision |
| --- | --- | --- |
| Simulator | R1:35 configs,183/184 biases; R2:183 independent profile audits,4 fresh configs,3 S33 trace meshes. | Conditional domain; S33 and fresh T38 failures retained. |
| AI Surrogate | Frozen 25/6/6 split and 32 unseen devices;24 fresh component diagnostics. | Narrow-domain current gates pass; no calibrated ensemble or Newton-field claim. |
| Calibrator | 15 saved independent observations replayed;3 same-observation repeats;CSV/robust/poor-fit checks. | Initial-dependent weighting fixed;11 locally identified,4 nonunique; co-flags separate. |
| Inverse Designer | 54 replay wafers plus48 fresh noncanceling/oracle diagnostic wafers;102 verified proposals. | Learning demonstrated in selected synthetic settings; no universal superiority. |
| Software | 140 full regressions;15 affected tests;actual PowerShell launcher and bilingual desktop browser. | Application commit b9d1253 passed local tests and both CI jobs. |


Release meaning is a controlled engineering demonstration within stated domains. S33 weak-cooling high-bias failure and T38 cold high-doping illuminated initialization failure are supported negative results, not successes. Original evidence, native solver sources, frozen model/dataset and gates remain unchanged. PDF values are rounded; linked raw configuration/measurement files preserve full precision.

![A measured decision loop](figures/en/workflow.png)

**Figure 1. A measured decision loop** Schematic, not a physical factory simulation. Four modules have distinct inputs and outputs. No measured curve is relabelled as a converged solver field.

## 1 Simulator

### 1.1 Method and algorithm

The validated physical object is a steady, one-dimensional homogeneous InP photoconductor with two ohmic contacts. It is the minimum material-workspace prototype, not an avalanche-junction APD. Inputs are geometry, uniform n/p doping, material multipliers, known thermal/optical conditions and an ordered bias grid. Outputs are signed terminal current, potential, electron/hole density, lattice temperature, residuals and explicit convergence status at each requested bias.

#### 1.1.1 Governing equations and constitutive laws

$$
\frac{d}{dx}(\epsilon\,\phi_x)=q(n-p-N_D+N_A),\qquad E=-\phi_x
$$

(1.1)

$$
\frac{dJ_n}{dx}=q(R_{SRH}-G),\qquad\frac{dJ_p}{dx}=-q(R_{SRH}-G)
$$

(1.2)

$$
Q_h=-\kappa T_x,\qquad\frac{dQ_h}{dx}=(J_n+J_p)E+(qE_g+3k_BT)R_{SRH}+G(E_\gamma-qE_g)
$$

(1.3)

E_g is in eV, so q E_g is joules; E_gamma = hc/lambda. SRH uses R=(np-ni²)/[tau_p(n+ni)+tau_n(p+ni)], evaluated through an expm1 mass-action form to avoid cancellation. Geometry uses L and D converted from µm to m, concentration converted from cm⁻³ to m⁻³ by 10⁶, and area A=π(D/2)². All R1 cases disable avalanche; an exposed avalanche flag does not make avalanche part of this validation.

$$
\mu_n=0.5s_\mu(T/300)^{-1},\quad\mu_p=0.015s_\mu(T/300)^{-2.2},\quad\mu_{eff}=\frac{\mu}{\sqrt{1+(\mu E/v_{sat})^2}}
$$

(1.4)

Mobilities are in m²/(V s). Other actual constants: epsilon_r=12.5; tau_n=tau_p=2e-8*s_tau s; kappa=68*(T/300)^(-1) W/(m K); v_sat,n=68000 m/s; v_sat,p=49000 m/s. E_g(T)=1.421-4.9e-4*T²/(T+327) eV. The intrinsic density is 1.3e13*(T/300)^1.5*exp[-qE_g(T)/(2k_BT)+qE_g(300)/(2k_B*300)] m⁻³. The material interval is 298-448 K. These illustrative material laws have not been fitted to measured wafers.

#### 1.1.2 Finite volumes, contacts and nonlinear solution

Uniform nodes number 81*mesh_factor. For exported coordinates x_i, control-volume faces are x_0, adjacent-node midpoints and x_last; endpoints have half volumes. Four unknowns per node are u=phi/Vref, v_n=ln(n/Nref)-u, v_p=ln(p/Nref)+u, and w=ln(T/300), with Vref=k_B*300/q and Nref=1e21 m⁻³. Scharfetter-Gummel fluxes use the Bernoulli function B(z)=z/(exp(z)-1); the native implementation uses equivalent log differences/expm1. Thermal conductivity uses the harmonic face mean.

$$
\overline{G}_i=\frac{P(1-R_{opt})}{A E_\gamma\Delta x_i}\left(e^{-\alpha b_i}-e^{-\alpha b_{i+1}}\right)
$$

(1.5)

Ohmic contacts enforce mass-action neutral reservoirs, zero external anode voltage and cathode voltage V, including their neutral electrostatic offset. Both-fixed means T_left=T_right=T_ambient; right-fixed has an insulated left end; Robin-package has an insulated left end and right heat loss h*(T_right-T_ambient). Isothermal runs use an implicit bath and are not heat-closure tests. Optical generation is cell averaged, including endpoint half volumes.

The native residual divides each integrated equation by a row scale. Let c_i be the sum of inverse adjacent spacings (one face at endpoints). Initial scales are epsilon*Vref*c_i + q*volume_i*max(abs(ND-NA),ni), q*mu_n*Vref*c_i*max(n0,ni), q*mu_p*Vref*c_i*max(p0,ni), and kappa*300*c_i. Carrier scales are enlarged using the continuation initial fields and then frozen for that Newton solve. The reported maximum is max(abs(r_scaled)), not a dimensional residual.

Damped Newton uses a sparse 12-color central-difference Jacobian, perturbation 3e-6*max(1,abs(y)), sparse direct spsolve, maximum 120 iterations, tolerance 1e-10, step caps 3 for potential/log-carriers and 0.08 for log-temperature, and up to 45 Armijo halvings. Bias continuation starts at 0 V, takes steps at most 0.1 V and recursively halves failures to depth 8 or voltage separation below 1e-5 V. The scientific acceptance residual limit remains the looser 1e-8; it is not the Newton stopping tolerance.

#### 1.1.3 Independent references versus implemented algorithm

$$
n-p=N_D-N_A,\quad np=n_i^2,\qquad I_{dark}=-qA(\mu_n n+\mu_p p)V/L
$$

(1.6)

The closed form is independently coded, using the majority quadratic root and minority mass action, temperature laws and optional saturated mobilities. It applies only to homogeneous dark isothermal states. Illuminated/heated profiles instead use independently reconstructed SG fluxes, SRH, control volumes, Beer-Lambert generation and Joule/SRH/optical heat. Strict continuity is normalized by max(abs(pair current), transported electron current, transported hole current, q*1 particle/s); a separate 1e-10 A diagnostic floor is also retained. These reference reconstructions do not call native volume or generation arrays in R2.

Implementation references: `pdetector/one_layer.py:UniformDevice,solve`, `apd 1dsolver/solver.py:Device.residual,jacobian,solve`, `reference/model.py:APDDevice`, `validation/one_layer/run.py:reference`, and `validation/one_layer/r2/science.py:independent_balance,trace_s33`. The frozen physics files are unchanged. Extra trace instrumentation lives in validation code to preserve the released model fingerprint.

### 1.2 Test case configuration and criteria

The three linked R1 tables together define each distinct case. All cases share workspace=one_layer, material={}, avalanche=False, ionization_scale=1 and ionization_law=quay_temperature_table (inactive), electron/hole saturation speeds 68000/49000 m/s, and base mesh_factor=1. The lifetime multiplier scales both SRH lifetimes. Exact voltage lists are printed, not just point counts. Additional meshes are separately identified.

**Table 1.1. Case purposes**

| IDs | Purpose / reference |
| --- | --- |
| S01-S04 | n-type dark unsaturated independent closed form |
| S05-S08 | Same n-type contrast with saturation |
| S09-S12 | p-type dark unsaturated independent closed form |
| S13-S16 | Same p-type contrast with saturation |
| S17-S28 | Mixed/boundary illumination, photon and continuity conservation |
| S29-S34 | Both-fixed/right-fixed/Robin electrothermal boundaries; S33 failure retained |
| S35 | Post-R1-discovery weak-cooling subgrid through0.5 V; S33 unchanged |


**Table 1.2. R1 electrical and geometry settings**

| ID | n/p | L µm | D µm | N cm⁻³ | μ scale | T K | Sat? |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S01 | n | 2 | 5 | 1e+12 | 0.5 | 298 | No |
| S02 | n | 10 | 20 | 1e+14 | 1 | 300 | No |
| S03 | n | 50 | 100 | 1e+16 | 1.5 | 448 | No |
| S04 | n | 7 | 33 | 3.7e+13 | 0.83 | 373 | No |
| S05 | n | 2 | 5 | 1e+12 | 0.5 | 298 | Yes |
| S06 | n | 10 | 20 | 1e+14 | 1 | 300 | Yes |
| S07 | n | 50 | 100 | 1e+16 | 1.5 | 448 | Yes |
| S08 | n | 7 | 33 | 3.7e+13 | 0.83 | 373 | Yes |
| S09 | p | 2 | 5 | 1e+12 | 0.5 | 298 | No |
| S10 | p | 10 | 20 | 1e+14 | 1 | 300 | No |
| S11 | p | 50 | 100 | 1e+16 | 1.5 | 448 | No |
| S12 | p | 7 | 33 | 3.7e+13 | 0.83 | 373 | No |
| S13 | p | 2 | 5 | 1e+12 | 0.5 | 298 | Yes |
| S14 | p | 10 | 20 | 1e+14 | 1 | 300 | Yes |
| S15 | p | 50 | 100 | 1e+16 | 1.5 | 448 | Yes |
| S16 | p | 7 | 33 | 3.7e+13 | 0.83 | 373 | Yes |
| S17 | n | 2 | 20 | 1e+12 | 0.5 | 298 | Yes |
| S18 | p | 10 | 20 | 1e+12 | 0.5 | 373 | Yes |
| S19 | n | 50 | 20 | 1e+14 | 0.5 | 448 | Yes |
| S20 | p | 2 | 20 | 1e+14 | 1 | 298 | Yes |
| S21 | n | 10 | 20 | 1e+16 | 1 | 373 | Yes |
| S22 | p | 50 | 20 | 1e+16 | 1 | 448 | Yes |
| S23 | n | 2 | 20 | 1e+12 | 1.5 | 298 | Yes |
| S24 | p | 10 | 20 | 1e+12 | 1.5 | 373 | Yes |
| S25 | n | 50 | 20 | 1e+14 | 1.5 | 448 | Yes |
| S26 | p | 2 | 20 | 1e+14 | 0.5 | 298 | Yes |
| S27 | n | 10 | 20 | 1e+16 | 0.5 | 373 | Yes |
| S28 | p | 50 | 20 | 1e+16 | 0.5 | 448 | Yes |
| S29 | n | 10 | 20 | 1e+14 | 1 | 300 | Yes |
| S30 | n | 10 | 20 | 1e+15 | 1 | 373 | Yes |
| S31 | n | 10 | 20 | 1e+14 | 1 | 300 | Yes |
| S32 | n | 10 | 20 | 1e+15 | 1 | 373 | Yes |
| S33 | n | 10 | 20 | 1e+14 | 1 | 300 | Yes |
| S34 | n | 10 | 20 | 1e+15 | 1 | 373 | Yes |
| S35 | n | 10 | 20 | 1e+14 | 1 | 300 | Yes |


**Table 1.3. R1 optical and lifetime settings**

| ID | P W | λ nm | α m⁻¹ | Reflectance | τ scale |
| --- | --- | --- | --- | --- | --- |
| S01 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S02 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S03 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S04 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S05 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S06 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S07 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S08 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S09 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S10 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S11 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S12 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S13 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S14 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S15 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S16 | 0 | 650 | 1e+06 | 0.3 | 1 |
| S17 | 1e-10 | 400 | 10000 | 0 | 0.2 |
| S18 | 1e-08 | 650 | 10000 | 0 | 1 |
| S19 | 1e-07 | 850 | 1e+06 | 0 | 5 |
| S20 | 1e-10 | 400 | 1e+06 | 0 | 0.2 |
| S21 | 1e-08 | 650 | 1e+07 | 0.3 | 1 |
| S22 | 1e-07 | 850 | 1e+07 | 0.3 | 5 |
| S23 | 1e-10 | 400 | 10000 | 0.3 | 0.2 |
| S24 | 1e-08 | 650 | 10000 | 0.3 | 1 |
| S25 | 1e-07 | 850 | 1e+06 | 0.95 | 5 |
| S26 | 1e-10 | 400 | 1e+06 | 0.95 | 0.2 |
| S27 | 1e-08 | 650 | 1e+07 | 0.95 | 1 |
| S28 | 1e-07 | 850 | 1e+07 | 0.95 | 5 |
| S29 | 1e-08 | 650 | 1e+06 | 0.3 | 1 |
| S30 | 1e-07 | 650 | 1e+06 | 0.3 | 1 |
| S31 | 1e-08 | 650 | 1e+06 | 0.3 | 1 |
| S32 | 1e-07 | 650 | 1e+06 | 0.3 | 1 |
| S33 | 1e-08 | 650 | 1e+06 | 0.3 | 1 |
| S34 | 1e-07 | 650 | 1e+06 | 0.3 | 1 |
| S35 | 1e-08 | 650 | 1e+06 | 0.3 | 1 |


**Table 1.4. R1 thermal and exact voltage settings**

| ID | Isothermal | Thermal mode | h W/(m² K) | Requested V |
| --- | --- | --- | --- | --- |
| S01 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S02 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S03 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S04 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S05 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S06 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S07 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S08 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S09 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S10 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S11 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S12 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S13 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S14 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S15 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S16 | Yes | both_fixed | 1e+05 | [0.0,0.01,0.1,0.5,1.0,2.0] |
| S17 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S18 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S19 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S20 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S21 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S22 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S23 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S24 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S25 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S26 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S27 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S28 | Yes | both_fixed | 1e+05 | [0.0,0.1,0.5,1.0,2.0] |
| S29 | No | both_fixed | 1000 | [0.0,0.1,0.5,1.0] |
| S30 | No | both_fixed | 1e+07 | [0.0,0.1,0.5,1.0] |
| S31 | No | right_fixed | 1000 | [0.0,0.1,0.5,1.0] |
| S32 | No | right_fixed | 1e+07 | [0.0,0.1,0.5,1.0] |
| S33 | No | robin_package | 1000 | [0.0,0.1,0.5,1.0] |
| S34 | No | robin_package | 1e+07 | [0.0,0.1,0.5,1.0] |
| S35 | No | robin_package | 1000 | [0.0,0.1,0.3,0.5] |


**Table 1.5. Preregistered fresh diagnostic settings**

| ID | n/p;L;D | N cm⁻³;μ | Thermal mode;h | Sat;bias V |
| --- | --- | --- | --- | --- |
| T36 | p;5;20 | 1e+15;1 | robin_package;1000 | Yes;[0.0,0.1,0.3,0.5] |
| T37 | n;20;20 | 1e+14;1 | robin_package;1000 | Yes;[0.0,0.1,0.3,0.5] |
| T38 | n;50;20 | 1e+16;1 | right_fixed;1e+05 | Yes;[0.0,0.1,0.5,1.0,2.0] |
| T39 | n;7;33 | 3.7e+13;0.83 | both_fixed;1e+05 | No;[0.0,0.1,0.5,1.0,2.0] |


Fresh cases otherwise use the complete one-layer defaults printed in Chapter 2:300 K,1e-8 W,650 nm,alpha 1e6 m⁻¹,R0.3,lifetime scale 1. T36/T37/T38 are nonisothermal; T39 is isothermal. T36/T37/T39 use meshes 1/2/4; T38 uses mesh 1. Two dark S06 clones use meshes 2/4. These added cases are separate from the frozen R1 matrix; failed cases are not replaced.

**Table 1.6. Unchanged scientific criteria**

| Quantity | Criterion |
| --- | --- |
| Native solve | max scaled residual<=1e-8; finite positive carriers |
| Dark analytic current | relative<=1e-6 above1e-10 A; otherwise absolute<=1e-12 A |
| Dark fields | carrier relative<=1e-5; potential<=1e-6 V; T<=1e-8 K |
| Continuity | strict particle-floor defect<=1e-5 |
| Photon accounting | relative defect<=1e-11 |
| Coupled heat | relative defect<=1e-4; power floor1e-12 W; isothermal excluded |
| Last-two-grid difference | curve RMS<=1%; potential<=.01 V; carrier log10 RMS<=.05 decade; T<=.1 K; full grid must converge |


### 1.3 Quantitative results and interpretation

The 35-case R1 matrix has 183/184 requested base biases converged. The largest dark analytical relative error is 7.52353e-15. The fully independent R2 reconstruction gives strict continuity maximum 1.61276e-07, photon defect 3.56597e-16, and coupled-heat defect 4.44909e-06; each stays below its predeclared gate. Failed states never enter these maxima.

**Table 1.7. Every R1 case: status and independent balances**

| ID | Conv/req | Max residual | Strict continuity | Photon defect | Heat defect | Peak K |
| --- | --- | --- | --- | --- | --- | --- |
| S01 | 6/6 | 6.9651e-14 | 3.2028e-14 | 0 | - | 298 |
| S02 | 6/6 | 7.125e-14 | 4.752e-14 | 0 | - | 300 |
| S03 | 6/6 | 4.9355e-14 | 4.4792e-14 | 0 | - | 448 |
| S04 | 6/6 | 5.1596e-14 | 2.9502e-10 | 0 | - | 373 |
| S05 | 6/6 | 6.0154e-14 | 3.0966e-14 | 0 | - | 298 |
| S06 | 6/6 | 5.7268e-14 | 3.6611e-14 | 0 | - | 300 |
| S07 | 6/6 | 4.4033e-14 | 4.1033e-14 | 0 | - | 448 |
| S08 | 6/6 | 5.1596e-14 | 2.9502e-10 | 0 | - | 373 |
| S09 | 6/6 | 2.4703e-14 | 3.4931e-13 | 0 | - | 298 |
| S10 | 6/6 | 2.8422e-14 | 3.7016e-13 | 0 | - | 300 |
| S11 | 6/6 | 1.7268e-14 | 3.6211e-14 | 0 | - | 448 |
| S12 | 6/6 | 3.0261e-14 | 2.9502e-10 | 0 | - | 373 |
| S13 | 6/6 | 2.3788e-14 | 3.4917e-13 | 0 | - | 298 |
| S14 | 6/6 | 2.8422e-14 | 3.6993e-13 | 0 | - | 300 |
| S15 | 6/6 | 1.6704e-14 | 3.6089e-14 | 0 | - | 448 |
| S16 | 6/6 | 3.0261e-14 | 2.9502e-10 | 0 | - | 373 |
| S17 | 5/5 | 8.7055e-11 | 4.6379e-08 | 2.3357e-16 | - | 298 |
| S18 | 5/5 | 2.3373e-11 | 9.1776e-13 | 0 | - | 373 |
| S19 | 5/5 | 7.525e-12 | 2.6462e-12 | 1.4264e-16 | - | 448 |
| S20 | 5/5 | 1.6005e-11 | 9.6709e-10 | 0 | - | 298 |
| S21 | 5/5 | 8.7885e-13 | 5.2606e-08 | 0 | - | 373 |
| S22 | 5/5 | 1.3197e-11 | 1.2528e-11 | 0 | - | 448 |
| S23 | 5/5 | 1.749e-11 | 1.1833e-07 | 3.3368e-16 | - | 298 |
| S24 | 5/5 | 1.7747e-11 | 1.8525e-12 | 2.1876e-16 | - | 373 |
| S25 | 5/5 | 1.8885e-11 | 1.1485e-11 | 3.566e-16 | - | 448 |
| S26 | 5/5 | 5.7785e-11 | 9.9397e-08 | 2.1396e-16 | - | 298 |
| S27 | 5/5 | 3.5464e-11 | 1.6128e-07 | 2.9145e-16 | - | 373 |
| S28 | 5/5 | 8.193e-12 | 1.7412e-09 | 1.783e-16 | - | 448 |
| S29 | 4/4 | 2.1799e-11 | 8.5665e-10 | 1.6655e-16 | 2.3058e-06 | 300.012 |
| S30 | 4/4 | 6.0825e-11 | 1.5735e-10 | 1.3324e-16 | 1.4564e-07 | 373.127 |
| S31 | 4/4 | 2.1805e-11 | 1.0579e-09 | 1.6655e-16 | 4.4491e-06 | 300.047 |
| S32 | 4/4 | 6.141e-11 | 7.0896e-11 | 1.3324e-16 | 3.1739e-08 | 373.507 |
| S33 | 3/4 | 3.1272e-12 | 1.5852e-09 | 1.6655e-16 | 8.7851e-12 | 434.169 |
| S34 | 4/4 | 5.5042e-11 | 2.7909e-10 | 1.3324e-16 | 3.4982e-09 | 374.061 |
| S35 | 4/4 | 3.1272e-12 | 1.5852e-09 | 1.6655e-16 | 8.7851e-12 | 434.169 |


**Table 1.8. Observed mesh ratios**

| ID | Fine I RMS % | I ratio | φ ratio | Carrier ratio | T ratio |
| --- | --- | --- | --- | --- | --- |
| S18 | 0.00027427 | 4.0447 | 4.0426 | 3.6799 | - |
| S21 | 6.0634e-07 | 3.076 | 4.9729 | 3.9895 | - |
| S29 | 3.1221e-05 | 4.0124 | 4.223 | 4.0151 | 4.0241 |
| S33 | failed | - | - | - | - |
| S35 | 3.1175e-05 | 4.0127 | 4.0794 | 4.0157 | 3.8978 |


Ratios divide the 81→162 difference by the 162→324 difference; spacings are L/80,L/161,L/323 rather than exactly halved. Ratios near 4 are consistent with second-order behavior in these cases, but do not establish an asymptotic order. S21 current ratio differs from 4 and no order is forced. The S33 full-grid comparison fails on every mesh, while S35 verifies the lower-bias weak-cooling subgrid.

**Table 1.9. S33 traced stopping evidence**

| Mesh | Last converged V | Peak K | T-bound rejections | Final reason |
| --- | --- | --- | --- | --- |
| 1 | 0.533984375 | 447.9882164 | 20742 | Newton limit: residual 3.64e-05 |
| 2 | 0.533984375 | 447.9882091 | 19254 | Newton limit: residual 1.66e-05 |
| 4 | 0.533984375 | 447.9882073 | 19487 | Newton limit: residual 8.62e-06 |


The trace now directly supports proximity to the 448 K admissibility ceiling. The final message remains a Newton-iteration limit, not a thermodynamic nonexistence theorem. Native source and tolerances were not altered to force convergence. Instrumentation timings are not performance benchmarks.

**Table 1.10. Fresh diagnostic outcomes including failures**

| ID | Mesh | Conv/req | Max peak K | Conservation | Failed V |
| --- | --- | --- | --- | --- | --- |
| T36 | 1 | 4/4 | 373.9875 | Yes | [] |
| T36 | 2 | 4/4 | 373.9875 | Yes | [] |
| T36 | 4 | 4/4 | 373.9875 | Yes | [] |
| T37 | 1 | 4/4 | 378.5598 | Yes | [] |
| T37 | 2 | 4/4 | 378.5599 | Yes | [] |
| T37 | 4 | 4/4 | 378.5599 | Yes | [] |
| T38 | 1 | 0/5 | - | - | [0.0,0.1,0.5,1.0,2.0] |
| T39 | 1 | 5/5 | 300 | Yes | [] |
| T39 | 2 | 5/5 | 300 | Yes | [] |
| T39 | 4 | 5/5 | 300 | Yes | [] |


T38 fails at the initial zero-bias solve with a singular coupled Jacobian, so all five requested points remain null. Exploratory controls isolate the illuminated cold high-doping initialization: dark and lower-doping controls converge; isothermal still fails. At initialization, two minority-carrier equation rows have zero finite-difference sensitivity in their own log-carrier block under large optical forcing; structural sparsity rank remains full. This supports a numerical sensitivity-cancellation/conditioning diagnosis, not absence of a physical solution. Recovery would change the fingerprinted setup/solver and requires separate requalification; it is not silently added to a frozen-model validation round.

**Table 1.11. Photon/current ratios at the last requested bias**

| ID | V | Abs photons/s | Total ratio | Incremental gain | τ/transit scale |
| --- | --- | --- | --- | --- | --- |
| S17 | 2 | 3.9873e+06 | 5.1723e+06 | 0.94167 | 146.33 |
| S18 | 2 | 3.1139e+09 | 94.729 | 0.94854 | 71.086 |
| S19 | 2 | 4.279e+11 | 490.15 | 0.87011 | 13.577 |
| S20 | 2 | 1.7411e+08 | 2.623e+06 | 0.95563 | 163.85 |
| S21 | 2 | 2.2905e+10 | 7.1222e+06 | 0.25593 | 107.57 |
| S22 | 2 | 2.9953e+11 | 2604.4 | 0.020418 | 26.777 |
| S23 | 2 | 2.7911e+06 | 7.6231e+06 | 0.96086 | 176.85 |
| S24 | 2 | 2.1797e+09 | 402.16 | 0.95181 | 124.04 |
| S25 | 2 | 2.1395e+10 | 28291 | 0.924 | 39.277 |
| S26 | 2 | 8.7056e+06 | 2.7141e+07 | 0.94548 | 146.33 |
| S27 | 2 | 1.6361e+09 | 6.6466e+07 | 0.34127 | 71.086 |
| S28 | 2 | 2.1395e+10 | 18231 | 0.020049 | 13.577 |


The very large total-current/photon ratios include dark conduction in a doped biased slab. They must not be interpreted as quantum efficiency or avalanche gain. Incremental gain subtracts the independent dark analytic current. The mobility/lifetime transit expression is only a scale estimate: contact reservoirs, diffusion, injection and recombination can change it. Tiny differences at weak illumination can approach cancellation precision. No gain threshold is invented.

![Independent dark reference and errors](figures/en/dark_reference.png)

**Figure 2. Independent dark reference and errors** Representative n/p and unsaturated/saturated cases; symbols can overlap because the solutions agree. Zero plotted errors use a display floor of 1e-17 only. Acceptance still uses the declared absolute/relative rules.

![Thermal boundaries without flat-line occlusion](figures/en/thermal_boundaries.png)

**Figure 3. Thermal boundaries without flat-line occlusion** Only the boundary mode differs. Left zoom is in millikelvin and clips weak-cooling S33 intentionally; the logarithmic right panel includes all three. Zero-rise endpoints are omitted only on the log panel.

![New heating cases and traced S33 limitation](figures/en/thermal_extension.png)

**Figure 4. New heating cases and traced S33 limitation** T36 and T37 converge with substantial heating. S33 reaches about 447.988 K at 0.533984375 V on all meshes; temperature-bound trial rejections accompany a Newton-limit stop. This is not a proof of nonexistence of an unconstrained physical solution.

![Independent residual and conservation gates](figures/en/conservation.png)

**Figure 5. Independent residual and conservation gates** Control-volume widths and Beer-Lambert generation are reconstructed from exported coordinates/configuration. Isothermal energy closure is not evaluated. S33 failed points stay unavailable.

![Three-resolution comparison and observed refinement](figures/en/meshes.png)

**Figure 6. Three-resolution comparison and observed refinement** Differences are between successive grids, not exact-solution errors. Observed ratios are tabulated separately; three meshes alone do not prove asymptotic order. S33 is retained as a failed full-grid case.

### 1.4 Validation conclusion and limits

**Table 1.12. Validation conclusions and reasons**

| Claim | Conclusion | Why / limit |
| --- | --- | --- |
| Dark homogeneous isothermal reference | Validated on stated cases | Independent formula, n/p and saturation contrasts; added dark meshes2/4 pass. |
| Illuminated conservation and selected thermal states | Validated for converged samples | 183 independent R1 balances; fresh p-type/geometry cases extend finite coverage. |
| Weak-cooling high bias and T38 | Not supported | S33 reaches near448 K then fails; T38 optical initialization is numerically singular. Failures retained. |
| Arbitrary UI combinations, avalanche, external heat, real wafers | Not validated | Finite matrix; frozen prototype lacks a qualified process/wafer model. No range-wide inference. |


## 2 AI Surrogate

### 2.1 Method and algorithm

The released v1 model is an interpolating discrete physics-informed neural surrogate for two inputs only: n-type doping N in [0.9e14,1.1e14] cm⁻³ and common mobility multiplier in [0.9,1.1]. All geometry, temperature, optical settings, mesh and six biases are fixed. It returns an ensemble mean/current spread and approximate decoded fields; a guard routes unsupported conditions or stale fingerprints to a fresh native solve.

#### 2.1.1 Actual architecture, transformations and field basis

$$
u_j=(\theta_j-a_j)/(b_j-a_j),\quad x=2u-1,\quad P(x)=[1,x_1,x_2,x_1^2,x_1x_2,x_2^2]
$$

(2.1)

$$
z^{(m)}=P(x)\beta+MLP_m(x),\qquad \widehat I_k^{(m)}=10^{-10}\sinh(\bar z_k+s_k z_k^{(m)})
$$

(2.2)

The polynomial trend is least squares with rcond=1e-10. Three float64 residual MLP members each use Linear(2,32)-Tanh-Linear(32,32)-Tanh-Linear(32,22), with zero-initialized output layers and seeds 814,815,816. Width 32 is the frozen bundle value, not the current default 48. Twenty-two outputs comprise six standardized asinh(I/1e-10 A) currents and sixteen standardized SVD field coefficients. Current standard deviations are floored at 0.05.

Training fields flatten six biases ×81 nodes ×4 fields into 1944 coordinates. Normalized fields are phi/2.5, ln(n/1e21)/30, ln(p/1e21)/30 and (T-300)/10. Subtract the training mean, retain sixteen right-singular vectors and normalize each coefficient by max(training coefficient std,1e-9). The stored variance retention is 1.0 and normalized reconstruction RMS is 8.976e-15 for this smooth narrow training set. They do not imply full-field completeness over a wider physical domain. Decoding exponentiates carrier channels, enforcing positivity but not PDE convergence.

#### 2.1.2 Exact frozen training and discrete physics objective

Data training uses Adam lr=0.004 for 800 epochs, then L-BFGS strong-Wolfe max_iter=200, tolerance_grad=1e-10 and tolerance_change=1e-13. Physics refinement uses twenty Adam steps at lr=1e-5, gradient norm clip 1, and objective 30*L_data+0.001*L_physics. balanced=False and broad_collocation=False. The six collocation pairs use training-device indices 0,12,24 and bias indices 3,5 (0.3,0.5 V). No validation or final-test device enters the field basis, trend or neural training.

$$
L_{phys}=\operatorname{mean}[\operatorname{asinh}(r_{scaled})^2]+0.2L_{BC}+0.01L_{current}
$$

(2.3)

L_BC is the mean squared transformed boundary residual. L_current is asinh[(I_from_decoded_fields-I_head)/max(abs(I_train),1e-8 A)]². Autograd differentiates through the native sparse residual Jacobian. `constraints.device_for` enlarges row scales from target training fields. The small mean-squared, transformed training loss (~1e-12) is therefore not the same quantity as an unseen maximum native residual reconstructed with the default row scales (~6.87e-3). Neither number is a Newton convergence certificate for decoded fields.

#### 2.1.3 Splits, guards, error measures and diagnostic controls

$$
e_k=\frac{|\widehat I_k-I_k|}{\max(|I_k|,10^{-10}\ A)},\quad e_{RMS}=\sqrt{\operatorname{mean}(e_k^2)},\quad e_{max}=\max(e_k)
$$

(2.4)

Original whole-device splits are 25 training (5×5 grid), 6 validation (LHS seed 4719 with two near-corner replacements), and 6 original final-test devices (seed 91731 with distinct near-corners). R1 adds 32 disjoint devices, seed 261226: eight intermediate edge points and 24 interior points. Freeze the model/configuration hashes before accessing final labels. The existing per-device gates stay 2% RMS and 5% maximum; validation decides released-model acceptance, not the new final tests. Rechecking frozen final outputs is an audit, not model selection.

Fresh R2 diagnostics use 24 preregistered disjoint devices, seed 261327. Compare the released bundle, its stored polynomial trend alone, and an isolated clone with identical original training/validation data and settings except physics_steps=0. This is a finite component diagnostic, not wall-time-matched statistical evidence, and no diagnostic model replaces the released bundle. Warm speed uses fifty single-device calls per case; ZIP loading and fresh full native curves are timed separately. Ensemble two-sigma coverage is reported empirically, never asserted to be calibrated.

Implementation references: `pdetector/pinn.py:Model,prepare,fit_arrays,errors,curve`, `pdetector/constraints.py:NativeConstraints,constraint_loss`, `pdetector/dataset.py:generate,assert_disjoint`, the frozen `model/validation.json`, and R2 `run.py:surrogate,derived`. Input/output normalizations and training settings above come from the actual bundle and source, not library defaults.

![Actual frozen surrogate architecture](figures/en/architecture.png)

**Figure 7. Actual frozen surrogate architecture** Width 32 is read from the frozen bundle, not the software default 48. A polynomial trend and residual ensemble jointly predict currents and reduced fields.

### 2.2 Test case configuration and criteria

**Table 2.1. Complete frozen base configuration**

| Input | Actual value |
| --- | --- |
| workspace | one_layer |
| thickness_um | 10 |
| doping_cm3 | 1e+14 |
| doping_type | n |
| diameter_um | 20 |
| ambient_K | 300 |
| optical_power_W | 1e-08 |
| wavelength_nm | 650 |
| absorption_m_inv | 1e+06 |
| reflectance | 0.3 |
| mobility_scale | 1 |
| lifetime_scale | 1 |
| mesh_factor | 1 |
| voltages_V | [0.0,0.1,0.2,0.3,0.4,0.5] |
| avalanche | No |
| isothermal | Yes |
| saturation | Yes |
| material | {} |
| ionization_scale | 1 |
| ionization_law | quay_temperature_table |
| electron_vsat_m_s | 68000 |
| hole_vsat_m_s | 49000 |
| thermal_option | both_fixed |
| heat_transfer_W_m2K | 1e+05 |


Only doping_cm3 and mobility_scale vary in U01-U32 and V01-V24. Fixed biases are 0,0.1,0.2,0.3,0.4,0.5 V; n-type,10 µm thickness,20 µm diameter,300 K,1e-8 W,650 nm,alpha 1e6 m⁻¹,R0.3,mesh 81,isothermal,saturated. The broad Simulator inputs do not expand this trained domain.

**Table 2.2. All frozen unseen device settings**

| ID | N cm⁻³ | μ scale | Unit N | Unit μ |
| --- | --- | --- | --- | --- |
| U01 | 9e+13 | 0.9274 | 0 | 0.137 |
| U02 | 9e+13 | 1.0746 | 0 | 0.873 |
| U03 | 1.1e+14 | 0.9438 | 1 | 0.219 |
| U04 | 1.1e+14 | 1.0462 | 1 | 0.731 |
| U05 | 9.346e+13 | 0.9 | 0.173 | 0 |
| U06 | 1.0678e+14 | 0.9 | 0.839 | 0 |
| U07 | 9.594e+13 | 1.1 | 0.297 | 1 |
| U08 | 1.0826e+14 | 1.1 | 0.913 | 1 |
| U09 | 9.27110855e+13 | 1.03825385 | 0.135554274 | 0.691269243 |
| U10 | 1.04340407e+14 | 0.900934321 | 0.717020355 | 0.00467160359 |
| U11 | 9.92985036e+13 | 1.04141704 | 0.464925179 | 0.707085194 |
| U12 | 1.04097362e+14 | 0.961489768 | 0.704868084 | 0.30744884 |
| U13 | 1.04792528e+14 | 0.962826142 | 0.739626386 | 0.31413071 |
| U14 | 9.14237188e+13 | 1.00895177 | 0.0711859411 | 0.544758858 |
| U15 | 1.07409543e+14 | 1.09661654 | 0.870477127 | 0.983082708 |
| U16 | 1.03080233e+14 | 0.99246454 | 0.654011674 | 0.462322698 |
| U17 | 1.02478467e+14 | 0.975299709 | 0.62392334 | 0.376498543 |
| U18 | 9.32648674e+13 | 1.09875882 | 0.16324337 | 0.993794083 |
| U19 | 9.60781468e+13 | 1.0520544 | 0.30390734 | 0.760272024 |
| U20 | 9.86161886e+13 | 0.915604326 | 0.430809432 | 0.078021628 |
| U21 | 1.05224385e+14 | 0.995562046 | 0.761219245 | 0.477810229 |
| U22 | 9.83287236e+13 | 1.05703131 | 0.41643618 | 0.785156574 |
| U23 | 1.03774442e+14 | 1.00312197 | 0.688722106 | 0.515609853 |
| U24 | 1.09034172e+14 | 0.930413154 | 0.951708617 | 0.152065771 |
| U25 | 1.04348713e+14 | 0.923257234 | 0.717435669 | 0.11628617 |
| U26 | 1.09748812e+14 | 0.937842094 | 0.987440596 | 0.189210472 |
| U27 | 1.02825443e+14 | 1.08762306 | 0.641272172 | 0.938115289 |
| U28 | 1.07607778e+14 | 1.05474437 | 0.880388902 | 0.773721862 |
| U29 | 1.01053828e+14 | 0.93745875 | 0.552691401 | 0.187293751 |
| U30 | 1.03939216e+14 | 1.07780051 | 0.696960802 | 0.88900256 |
| U31 | 1.03263642e+14 | 1.00874473 | 0.663182114 | 0.54372364 |
| U32 | 9.26386182e+13 | 1.02467135 | 0.131930909 | 0.623356772 |


**Table 2.3. All incompatible/OOD probes**

| Changed input | Guard reason | Returned engine |
| --- | --- | --- |
| {"doping_cm3":89000000000000.0} | doping_cm3 is outside the trained domain | physics |
| {"mobility_scale":1.101} | mobility_scale is outside the trained domain | physics |
| {"ambient_K":301} | A fixed design, material or operating condition differs from training | physics |
| {"doping_type":"p"} | A fixed design, material or operating condition differs from training | physics |
| {"thickness_um":11} | A fixed design, material or operating condition differs from training | physics |
| {"optical_power_W":0} | A fixed design, material or operating condition differs from training | physics |
| {"voltages_V":[0,0.15]} | Voltage points are outside the verified grid | physics |


**Table 2.4. Current and field criteria**

| Quantity | Unchanged threshold / role |
| --- | --- |
| Every current curve | RMS<=2%; maximum point<=5%; denominator floor1e-10 A |
| Decoded field discrepancy | max potential<=.01 V; carrier log10 RMS<=.05 decade; max T<=.1 K |
| Decoded native residual | Diagnostic only; not a claim of passing Newton1e-8. |
| Uncertainty | Report empirical hits; no calibrated95% gate. |
| Fresh diagnostic | 24 disjoint seed261327 devices; no production selection or gate retuning. |


### 2.3 Quantitative results and interpretation

**Table 2.5. Split benchmarks with whole-device separation**

| Split | Devices | Worst RMS % | Worst point % | Role |
| --- | --- | --- | --- | --- |
| train | 25 | 0.00030313 | 0.00048531 | Training |
| val | 6 | 0.0080924 | 0.0090499 | Validation gate |
| test | 6 | 0.0056172 | 0.006429 | Original final test |
| new U01-U32 | 32 | 0.007606 | 0.0085579 | Frozen final audit only |


**Table 2.6. Every unseen current result**

| ID | RMS % | Max % | Global NRMSE % | Abs max A | Zero abs A |
| --- | --- | --- | --- | --- | --- |
| U01 | 0.0043744 | 0.0050665 | 0.0047891 | 5.0371e-09 | 1.2695e-15 |
| U02 | 0.0041499 | 0.0048222 | 0.004669 | 5.4585e-09 | 1.0508e-15 |
| U03 | 0.0014627 | 0.0016959 | 0.001655 | 2.0316e-09 | 3.0911e-16 |
| U04 | 0.00076863 | 0.0010445 | 0.00079462 | 1.0759e-09 | 1.0764e-16 |
| U05 | 0.0031974 | 0.0036463 | 0.0035443 | 3.6644e-09 | 8.2145e-16 |
| U06 | 0.0025266 | 0.0029766 | 0.0026948 | 3.0734e-09 | 8.3922e-16 |
| U07 | 0.001608 | 0.0019285 | 0.0018357 | 2.3744e-09 | 5.8303e-16 |
| U08 | 0.0037152 | 0.0042866 | 0.0041364 | 5.9554e-09 | 3.5356e-16 |
| U09 | 0.0049709 | 0.0056296 | 0.0054695 | 6.1438e-09 | 5.5638e-16 |
| U10 | 0.0017339 | 0.0020085 | 0.0019773 | 2.2462e-09 | 4.8373e-16 |
| U11 | 0.0013393 | 0.0014822 | 0.0013932 | 1.8014e-09 | 1.4437e-15 |
| U12 | 0.000522 | 0.0011537 | 0.00027216 | 3.6565e-10 | 1.1537e-15 |
| U13 | 0.002021 | 0.0021981 | 0.0021136 | 2.6311e-09 | 1.8576e-15 |
| U14 | 0.0020571 | 0.0022508 | 0.0021306 | 2.204e-09 | 1.575e-15 |
| U15 | 0.0051179 | 0.0058688 | 0.0056783 | 8.0682e-09 | 2.0981e-16 |
| U16 | 0.0067313 | 0.0076042 | 0.007349 | 8.8566e-09 | 2.6018e-18 |
| U17 | 0.0068668 | 0.0076918 | 0.0073986 | 8.8126e-09 | 2.0778e-15 |
| U18 | 0.0012833 | 0.0014943 | 0.0013144 | 1.467e-09 | 1.0342e-15 |
| U19 | 0.0026438 | 0.0031221 | 0.0029975 | 3.704e-09 | 7.1544e-16 |
| U20 | 0.00080421 | 0.0019452 | 0.00018191 | 2.6111e-10 | 1.9452e-15 |
| U21 | 0.00080181 | 0.001149 | 0.00079198 | 8.9879e-10 | 6.3471e-16 |
| U22 | 0.0070844 | 0.0081169 | 0.007899 | 9.8959e-09 | 1.0523e-15 |
| U23 | 0.001776 | 0.0021314 | 0.0018829 | 2.1831e-09 | 1.0797e-15 |
| U24 | 0.0024718 | 0.0029858 | 0.0028413 | 3.6066e-09 | 3.8878e-17 |
| U25 | 0.0072315 | 0.0082559 | 0.0080812 | 9.4784e-09 | 6.1766e-18 |
| U26 | 0.0023092 | 0.0026854 | 0.0026238 | 3.2884e-09 | 2.5041e-16 |
| U27 | 0.00057055 | 0.0012967 | 0.00025118 | 4.4648e-10 | 1.2967e-15 |
| U28 | 0.0050128 | 0.0057771 | 0.0055664 | 7.6934e-09 | 5.1917e-17 |
| U29 | 0.007606 | 0.0085579 | 0.0084185 | 9.6458e-09 | 6.3867e-16 |
| U30 | 0.00283 | 0.0033664 | 0.0031196 | 4.4121e-09 | 1.569e-15 |
| U31 | 0.0022671 | 0.0025607 | 0.0024061 | 2.8544e-09 | 1.5468e-15 |
| U32 | 0.0048215 | 0.0053482 | 0.0052869 | 5.9147e-09 | 1.2684e-15 |


**Table 2.7. Every unseen field, residual and coverage result**

| ID | Max φ V | Carrier log10 RMS | Max T K | Native residual | Face spread % | 2σ hits/6 |
| --- | --- | --- | --- | --- | --- | --- |
| U01 | 2.5239e-07 | 8.7886e-06 | 0 | 0.0049197 | 0.25665 | 1 |
| U02 | 2.7696e-07 | 8.4993e-06 | 0 | 0.0039715 | 0.19744 | 1 |
| U03 | 3.2955e-07 | 5.4256e-06 | 0 | 0.0021862 | 0.043314 | 3 |
| U04 | 8.3084e-08 | 2.1106e-06 | 0 | 0.00098623 | 0.055488 | 5 |
| U05 | 8.4017e-07 | 1.0409e-05 | 0 | 0.0013839 | 0.27328 | 1 |
| U06 | 7.4967e-07 | 9.0503e-06 | 0 | 0.00050139 | 0.11427 | 1 |
| U07 | 3.4173e-07 | 4.7008e-06 | 0 | 0.00093253 | 0.053515 | 5 |
| U08 | 1.1012e-06 | 1.3206e-05 | 0 | 0.00021211 | 0.5369 | 1 |
| U09 | 9.7269e-07 | 1.4478e-05 | 0 | 0.0044604 | 0.18679 | 1 |
| U10 | 3.7938e-07 | 4.9175e-06 | 0 | 0.0011146 | 0.065213 | 1 |
| U11 | 1.0359e-06 | 1.2785e-05 | 0 | 0.001297 | 0.171 | 3 |
| U12 | 6.615e-07 | 9.8571e-06 | 0 | 0.0033724 | 0.053412 | 6 |
| U13 | 1.307e-06 | 1.7043e-05 | 0 | 0.0038208 | 0.0508 | 6 |
| U14 | 6.2419e-07 | 9.1542e-06 | 0 | 0.0022351 | 0.18411 | 6 |
| U15 | 9.9784e-07 | 1.2175e-05 | 0 | 0.0011891 | 0.65302 | 1 |
| U16 | 1.1871e-06 | 1.4586e-05 | 0 | 0.0017893 | 0.42265 | 1 |
| U17 | 2.2977e-07 | 3.2197e-06 | 0 | 0.00092593 | 0.42509 | 5 |
| U18 | 4.1897e-07 | 5.6025e-06 | 0 | 0.00072069 | 0.029977 | 6 |
| U19 | 6.6011e-07 | 8.7218e-06 | 0 | 0.0017663 | 0.11959 | 1 |
| U20 | 4.1772e-07 | 8.0837e-06 | 0 | 0.0031349 | 0.10499 | 5 |
| U21 | 3.7449e-07 | 4.7141e-06 | 0 | 0.00070898 | 0.021399 | 6 |
| U22 | 1.3894e-06 | 1.8716e-05 | 0 | 0.004217 | 0.32262 | 1 |
| U23 | 9.4942e-07 | 1.1423e-05 | 0 | 0.0002984 | 0.21594 | 5 |
| U24 | 5.851e-08 | 1.0914e-05 | 0 | 0.0064957 | 0.044748 | 6 |
| U25 | 1.2838e-06 | 1.92e-05 | 0 | 0.006872 | 0.1237 | 1 |
| U26 | 3.4015e-07 | 8.3447e-06 | 0 | 0.0043095 | 0.034187 | 4 |
| U27 | 1.1345e-06 | 1.6086e-05 | 0 | 0.0043569 | 0.1615 | 6 |
| U28 | 1.1757e-06 | 1.4289e-05 | 0 | 0.0012501 | 0.52958 | 1 |
| U29 | 1.6889e-06 | 2.1747e-05 | 0 | 0.0046753 | 0.29035 | 1 |
| U30 | 9.1527e-07 | 1.5174e-05 | 0 | 0.0053798 | 0.062991 | 3 |
| U31 | 1.5457e-06 | 1.8599e-05 | 0 | 0.00034789 | 0.32106 | 5 |
| U32 | 1.0355e-06 | 1.6385e-05 | 0 | 0.0055037 | 0.16434 | 5 |


All 32 cases pass current and field-discrepancy gates. Worst current RMS is 0.007605996%, maximum point 0.008557878%; median RMS 0.002499201%. Yet reconstructed native residual reaches 0.00687202, far above 1e-8. Small decoded error must not be presented as a fresh converged PDE solution. Ensemble two-sigma hits are 104/192; device biases are correlated.

**Table 2.8. Explicit R1 timing scopes**

| Measurement | Value | Scope |
| --- | --- | --- |
| ZIP model load | 30.0657 ms | One local load; excludes Python/Torch startup |
| Warm median single-device call | 8.55932 ms | 50 calls/case including validate/guard overhead |
| Fresh native median curve | 1.50424 s | Complete six-bias curve, same case |
| Median paired compute ratio | 173.688 | Machine-local compute, not productivity |


**Table 2.9. Fresh diagnostic model comparison**

| Model | Worst RMS % | Worst point % | Max native residual |
| --- | --- | --- | --- |
| released | 0.0081706 | 0.0093432 | 0.0050972 |
| polynomial_only | 0.017184 | 0.019061 | 0.010643 |
| pure_data | 0.0079363 | 0.0090482 | 0.0050612 |


**Table 2.10. Every fresh diagnostic current RMS**

| ID | N cm⁻³ | μ | Released % | Polynomial % | Pure data % |
| --- | --- | --- | --- | --- | --- |
| V01 | 1.0681745e+14 | 0.95326128 | 0.0039841 | 0.0016391 | 0.0037734 |
| V02 | 9.345361e+13 | 0.9796707 | 0.0054135 | 0.013735 | 0.0054356 |
| V03 | 1.0852873e+14 | 0.981157 | 0.0020325 | 0.0016658 | 0.0020684 |
| V04 | 1.0387269e+14 | 1.0584657 | 0.00059874 | 0.017184 | 0.00054247 |
| V05 | 9.9800379e+13 | 0.90755213 | 0.0022269 | 0.00030253 | 0.0022521 |
| V06 | 1.0744135e+14 | 1.0137048 | 0.0045649 | 0.010139 | 0.0043925 |
| V07 | 9.1276917e+13 | 0.98746356 | 0.0051436 | 0.0056924 | 0.0051262 |
| V08 | 9.636939e+13 | 0.96923316 | 0.0035806 | 0.015106 | 0.0034589 |
| V09 | 1.0877073e+14 | 1.0716575 | 0.0081706 | 0.0089801 | 0.0079363 |
| V10 | 9.8069323e+13 | 0.91540457 | 0.00097231 | 0.0084896 | 0.00095131 |
| V11 | 9.9773852e+13 | 0.97493521 | 0.0011845 | 0.0062596 | 0.0012857 |
| V12 | 9.2490236e+13 | 1.0945305 | 0.00056843 | 0.0084241 | 0.00054547 |
| V13 | 9.5814518e+13 | 1.0288139 | 0.0016404 | 0.0017856 | 0.0017307 |
| V14 | 9.2568574e+13 | 0.90577972 | 0.006979 | 0.0062745 | 0.0068356 |
| V15 | 1.0183084e+14 | 1.0918348 | 0.0014204 | 0.0047718 | 0.0015378 |
| V16 | 1.0767615e+14 | 0.97845033 | 0.0025815 | 0.00056677 | 0.0025478 |
| V17 | 1.0919149e+14 | 1.0136945 | 0.0034456 | 0.0037174 | 0.0033369 |
| V18 | 1.0637401e+14 | 1.0276979 | 0.0009012 | 0.015067 | 0.0012272 |
| V19 | 1.0816345e+14 | 1.0132447 | 0.004679 | 0.0078962 | 0.0045346 |
| V20 | 1.065274e+14 | 0.90790941 | 0.0012855 | 0.0078414 | 0.001347 |
| V21 | 9.0425866e+13 | 0.91329793 | 0.006331 | 0.0011501 | 0.0061914 |
| V22 | 1.0615099e+14 | 1.0239831 | 0.00046436 | 0.014604 | 0.00072874 |
| V23 | 9.057529e+13 | 0.96254336 | 0.00029311 | 0.0073142 | 0.00033779 |
| V24 | 9.1614042e+13 | 1.008682 | 0.0021327 | 0.0016071 | 0.0021346 |


The isolated pure-data clone slightly outperforms the released model on current error in this fresh seed, while the stored polynomial is already highly accurate in this narrow box. Field residuals are separately tabulated. This does not establish a general superiority ranking or a physics-loss benefit. Different compute budgets, one small fresh sample and a smooth near-bilinear response prevent a causal performance claim; the production bundle remains unchanged.

![Sampling geometry and current gates](figures/en/surrogate_domain.png)

**Figure 8. Sampling geometry and current gates** The 32 new test devices are disjoint from all original whole-device splits. The plot does not expand the two-feature trained domain or certify changed conditions.

![All pointwise unseen errors](figures/en/surrogate_heatmap.png)

**Figure 9. All pointwise unseen errors** Denominator max(abs(reference),1e-10 A). The display scale resolves errors far below the unchanged 5% maximum-point gate.

![Small field error is not PDE convergence](figures/en/surrogate_fields.png)

**Figure 10. Small field error is not PDE convergence** Worst current-RMS device U29 illustrates field accuracy. All decoded fields remain approximate: their unrescaled maximum residual exceeds the native convergence gate, despite small potential/carrier errors.

![Timing and uncalibrated ensemble spread](figures/en/surrogate_timing_coverage.png)

**Figure 11. Timing and uncalibrated ensemble spread** R1 single-machine timing separates warm inference, fresh full curves and ZIP load, excluding Python/Torch startup. Only 54.2% of 192 correlated bias points lie inside the ensemble two-sigma band.

![Fresh polynomial and pure-data diagnostics](figures/en/ablation.png)

**Figure 12. Fresh polynomial and pure-data diagnostics** Same original training data and data-training settings; only the isolated pure-data clone omits physics steps. No production model is changed or selected. This finite diagnostic does not establish a causal or general accuracy benefit from the physics term.

### 2.4 Validation conclusion and limits

**Table 2.11. Validation conclusions and reasons**

| Claim | Conclusion | Why / limit |
| --- | --- | --- |
| Frozen narrow-domain currents | Validated | 32 disjoint frozen cases meet unchanged2%/5%; original split/guard provenance is checked. |
| Decoded fields | Approximate only | Small discrepancies coexist with residuals above Newton tolerance; native rechecks remain necessary. |
| Ensemble confidence or physics-term advantage | Not established | 54.2% empirical ensemble coverage; fresh diagnostics do not show a consistent current benefit. |
| Wider conditions/materials or productivity | Not validated | Seven probes fall back to physics; no expanded training domain or engineering economics evidence. |


## 3 Calibrator

### 3.1 Method and algorithm

Calibration estimates selected bounded material properties from signed measured currents, positive absolute instrument uncertainties, known conditions and optional independent Gaussian material measurements. Known properties remain fixed. A compatible response model is required for every supplied condition. The output is a candidate with residuals, local sensitivity/covariance and explicit co-flags, followed by a fresh native recheck; it is not a unique material determination from an arbitrary I-V curve.

#### 3.1.1 Weighted objective and deterministic uncertainty

$$
\min_{0\leq u\leq1}\ \frac{1}{2}\sum_j\rho(r_j^2),\qquad \theta=a+(b-a)u
$$

(3.1)

$$
r_k=(\widehat I_k(\theta)-I_{obs,k})/\sigma_{eff,k},\quad r_{prior,m}=(\theta_m-\mu_m)/\sigma_m
$$

(3.2)

SciPy linear loss uses rho(z)=z; Huber/soft-L1 apply to squared residual arguments, including any prior residuals. The R1 bug evaluated ensemble spread at the declared initial guess and removed the 1e-10 A conversion floor. R2 fixes weights once before optimization using validation data only. Define a_k=RMS_val(Ihat-Iref), r_val,k=RMS_val[(Ihat-Iref)/max(abs(Iref),1e-10 A)], and e_k=RMS_val(ensemble_std).

$$
d_k=\max\{a_k,\ \max(|I_{obs,k}|,10^{-10}\ A)\ r_{val,k}\}
$$

(3.3)

$$
\sigma_{emu,k}^2=d_k^2+e_k^2,\qquad\sigma_{eff,k}^2=\sigma_{inst,k}^2+\sigma_{emu,k}^2
$$

(3.4)

The maximum retains the larger absolute/relative discrepancy estimate; validation-RMS ensemble spread is a separate conservative component. This fixed empirical error budget is independent of initial guesses, fitted parameters and final-test labels. It is an engineering uncertainty approximation, not an exact generative Gaussian likelihood or a calibrated coverage guarantee. The rule was registered before replaying the saved R1 measurements; thresholds were not retuned to make C01 pass.

#### 3.1.2 Multistart optimizer and local sensitivity

Each scientific fit uses four starts: the declared initial unit point plus three uniform points in [0.05,0.95]^p from RNG seed 814. least_squares settings are bounds [0,1], diff_step=1e-4, max_nfev=160, ftol=1e-10, xtol=1e-9 and gtol=1e-8. Choose the successful minimum-cost solution. Other solutions within Δ(2*cost)<=1 but farther than 0.05 in unit-coordinate Euclidean distance are retained as near-equivalent alternatives.

$$
J_{ij}=\partial r_i/\partial u_j,\qquad C_u=(J^TJ)^+,\qquad C_\theta=D C_u D,\quad D=\operatorname{diag}(b-a)
$$

(3.5)

Sensitivity uses central differences of the unmodified residual at step 1e-5, with the optimizer Jacobian near a bound. Rank counts singular values above max(1e-4*s_max,1e-7). Covariance uses pinv(JᵀJ,rcond=1e-12). At full rank, local intervals are estimate ±1.96*sqrt(diag(C_theta)), untruncated even beyond fit bounds. These linearized intervals are approximate, especially with robust loss, model discrepancy or a boundary; they do not prove global uniqueness or experimental 95% coverage.

#### 3.1.3 Classification, residual interpretation and native recheck

non_unique is true when rank<p, a distant near-equivalent multistart alternative exists, or any unit-coordinate 95% half-width exceeds 0.5. Separate co-flags are high_correlation (any off-diagonal |rho|>0.95), ill_conditioned (condition number>20), and bound_limited (unit value<0.005 or>0.995). High correlation alone is not proof of nonidentifiability: small known noise and bias-dependent nonlinear response can yield local full rank with narrow intervals. Conversely local full rank is not a global uniqueness proof. Co-flags remain visible even when the primary status is non_unique.

Raw chi-square uses instrument sigma only. Effective chi-square excludes prior penalties; degrees of freedom are number of current observations minus selected unknowns, with reduced effective chi-square>9 flagged poor_fit. A robust fit still undergoes this unrobustified residual check. Every fitted candidate is independently rerun by the native solver; surrogate-versus-native 2% RMS /5% maximum gates remain unchanged. Near zero, report amperes and instrument/effective standardized residuals; the old floored point-relative percentage is retained only for traceability.

Implementation references: `pdetector/calibrator.py:prepare,emulator_error_budget,fit,read_csv`, `pdetector/test_validation_r2.py:CalibrationR 2Tests`, and R2 `run.py:calibrator,interfaces`. The actual browser displays correlation, conditioning and bound warnings separately. Multi-measurement concatenation is tested only with duplicated compatible observations; distinct operating-condition generalization still requires separate validated models.

### 3.2 Test case configuration and criteria

Fifteen independent hidden-device measurements from R1 are replayed verbatim, seed 261227. Noise levels 0%,0.5%,1% each contain two single-unknown cases, two independent two-unknown cases with different initial fractions, and one two-unknown case with noisy independent mobility sigma 0.002. Different-initial-fraction fixture groups use different devices; only the separately listed C01/C13/C15 repeats hold observations fixed. Zero-noise measurements add no noise but retain 1e-10 A instrument uncertainty.

**Table 3.1. Complete unknown/known/initial/noise/prior configuration**

| ID | Unknown | Initial unit | Known N cm⁻³ | Known μ | Noise % | μ prior |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | N | [0.25] | fit | 0.94448083 | 0 | - |
| C02 | μ | [0.25] | 9.5773365e+13 | fit | 0 | - |
| C03 | N,μ | [0.12,0.12] | fit | fit | 0 | - |
| C04 | N,μ | [0.88,0.88] | fit | fit | 0 | - |
| C05 | N,μ | [0.65,0.65] | fit | fit | 0 | 1.037145 ±.002 |
| C06 | N | [0.25] | fit | 1.0517273 | 0.5 | - |
| C07 | μ | [0.25] | 9.9128774e+13 | fit | 0.5 | - |
| C08 | N,μ | [0.12,0.12] | fit | fit | 0.5 | - |
| C09 | N,μ | [0.88,0.88] | fit | fit | 0.5 | - |
| C10 | N,μ | [0.65,0.65] | fit | fit | 0.5 | 1.0404829 ±.002 |
| C11 | N | [0.25] | fit | 0.99351763 | 1 | - |
| C12 | μ | [0.25] | 9.7076641e+13 | fit | 1 | - |
| C13 | N,μ | [0.12,0.12] | fit | fit | 1 | - |
| C14 | N,μ | [0.88,0.88] | fit | fit | 1 | - |
| C15 | N,μ | [0.65,0.65] | fit | fit | 1 | 1.0537083 ±.002 |


All fits use the complete fixed condition/base table in Chapter 2 and six biases 0-0.5 V. Unknown bounds are N=[9e13,1.1e14] cm⁻³ and μ=[0.9,1.1]; known N/μ above are fixed to the measurement specification. Inputs passed to fitting contain no hidden truth. The next tables print observed signed currents and supplied sigmas separately; the raw files retain full precision and source IDs.

**Table 3.2. All observed currents (µA)**

| ID | 0 V | 0.1 V | 0.2 V | 0.3 V | 0.4 V | 0.5 V |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | -2.495636e-08 | -23.42051 | -46.5039 | -68.94191 | -90.468 | -110.8711 |
| C02 | -2.52532e-08 | -24.09739 | -47.80537 | -70.77056 | -92.69333 | -113.3441 |
| C03 | -2.228018e-08 | -26.93439 | -53.38671 | -78.92238 | -103.1801 | -125.8926 |
| C04 | -2.580025e-08 | -23.55698 | -46.74412 | -69.22521 | -90.71369 | -110.9881 |
| C05 | -2.336741e-08 | -25.81959 | -51.19474 | -75.72371 | -99.06993 | -120.9808 |
| C06 | 3.678126e-05 | -26.64577 | -53.19619 | -78.71296 | -102.4438 | -124.566 |
| C07 | 5.068018e-06 | -24.15524 | -48.18024 | -71.30913 | -93.17405 | -114.4003 |
| C08 | -8.32474e-05 | -25.59361 | -51.21517 | -76.30853 | -98.64248 | -121.3995 |
| C09 | -0.0001217837 | -22.90037 | -45.69451 | -67.35221 | -88.35523 | -108.6611 |
| C10 | 1.705504e-06 | -26.42632 | -52.09132 | -77.81786 | -101.4106 | -123.4468 |
| C11 | 3.913149e-05 | -24.29253 | -47.83673 | -70.59892 | -92.60187 | -113.3306 |
| C12 | -3.19122e-06 | -24.88103 | -49.48047 | -73.46191 | -96.23228 | -116.991 |
| C13 | -0.0001308233 | -23.62872 | -45.79206 | -68.13759 | -90.08334 | -110.2527 |
| C14 | -5.315699e-05 | -25.12986 | -50.69383 | -74.54939 | -98.10209 | -120.2969 |
| C15 | 3.421197e-05 | -27.13589 | -53.22138 | -78.83979 | -102.1866 | -127.6404 |


**Table 3.3. All instrument sigmas (nA)**

| ID | 0 V | 0.1 V | 0.2 V | 0.3 V | 0.4 V | 0.5 V |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| C02 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| C03 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| C04 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| C05 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| C06 | 0.1 | 133.994 | 265.61 | 392.706 | 513.494 | 626.65 |
| C07 | 0.1 | 121.373 | 240.887 | 356.847 | 467.803 | 572.627 |
| C08 | 0.1 | 129.44 | 256.855 | 380.403 | 498.512 | 609.967 |
| C09 | 0.1 | 114.368 | 227.022 | 336.398 | 441.155 | 540.24 |
| C10 | 0.1 | 132.341 | 262.387 | 388.065 | 507.638 | 619.81 |
| C11 | 0.1 | 242.15 | 480.453 | 711.414 | 932.059 | 1140.1 |
| C12 | 0.1 | 250.295 | 496.348 | 734.321 | 960.989 | 1173.92 |
| C13 | 0.1 | 232.199 | 460.851 | 682.727 | 895.06 | 1095.7 |
| C14 | 0.1 | 255.001 | 505.715 | 748.26 | 979.369 | 1196.57 |
| C15 | 0.1 | 270.312 | 535.791 | 792.082 | 1035.56 | 1263.55 |


**Table 3.4. Calibration criteria and additional interface probes**

| Test | Criterion / interpretation |
| --- | --- |
| Noiseless single-unknown | recovery error<=2%; unchanged |
| Noisy/two-unknown | Residuals and identifiability; no forced recovery pass |
| Poor fit | reduced effective chi-square>9 flags rejection |
| Native recheck | surrogate/native RMS<=2%; max<=5% |
| Same observation repeats | C01 init.85;C13 init.88;C15 init.12; identical effective weights |
| Incompatible guards | 301 K;651 nm;untrained thickness unknown: all rejected |
| Additional API diagnostics | CSV roundtrip;20σ outlier with linear/Huber/soft-L1;duplicated compatible observations;poor-fit injection |


### 3.3 Quantitative results and interpretation

**Table 3.5. Every fit: status, sensitivity and independent discrepancy**

| ID | Status | Rank | Cond | ρ N,μ | High ρ / ill / bound | Global NRMSE % |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | identified | 1 | 1 | - | 0/0/0 | 0.0039839 |
| C02 | identified | 1 | 1 | - | 0/0/0 | 0.002358 |
| C03 | identified | 2 | 42.428 | -0.99888 | 1/1/0 | 0.0034842 |
| C04 | identified | 2 | 47.927 | -0.99912 | 1/1/0 | 0.0036895 |
| C05 | identified | 2 | 42.674 | -0.99889 | 1/1/0 | 0.00047979 |
| C06 | identified | 1 | 1 | - | 0/0/0 | 0.33863 |
| C07 | identified | 1 | 1 | - | 0/0/0 | 0.1571 |
| C08 | non_unique | 2 | 47.691 | -0.99912 | 1/1/0 | 0.46907 |
| C09 | non_unique | 2 | 51.062 | -0.99923 | 1/1/0 | 0.20262 |
| C10 | identified | 2 | 2.3335 | -0.62919 | 0/0/0 | 0.28379 |
| C11 | identified | 1 | 1 | - | 0/0/0 | 0.24143 |
| C12 | identified | 1 | 1 | - | 0/0/0 | 0.24426 |
| C13 | non_unique | 2 | 47.833 | -0.99912 | 1/1/0 | 0.48457 |
| C14 | non_unique | 2 | 54.597 | -0.99932 | 1/1/1 | 0.24725 |
| C15 | identified | 2 | 2.7204 | -0.37098 | 0/0/0 | 1.0214 |


**Table 3.6. Every fit: raw/effective and near-zero residuals**

| ID | χ² raw | χ² effective | Absolute RMS A | Zero / inst σ | Legacy RMS % |
| --- | --- | --- | --- | --- | --- |
| C01 | 2.7138 | 0.0016169 | 2.7186e-09 | -1.5608e-08 | 0.0036366 |
| C02 | 17.407 | 0.010252 | 1.6482e-09 | -3.9864e-09 | 0.002226 |
| C03 | 4.3135 | 0.0038867 | 2.71e-09 | 8.539e-09 | 0.0032448 |
| C04 | 3.3155 | 0.0017344 | 2.524e-09 | 1.1447e-08 | 0.0034128 |
| C05 | 84.059 | 0.039871 | 3.5836e-10 | -2.2802e-08 | 0.0004849 |
| C06 | 2.5252 | 2.525 | 2.6138e-07 | -0.36804 | 15.028 |
| C07 | 0.76516 | 0.76509 | 1.1064e-07 | -0.050924 | 2.0866 |
| C08 | 6.2577 | 6.2572 | 3.5086e-07 | 0.83225 | 33.98 |
| C09 | 2.5323 | 2.5322 | 1.3532e-07 | 1.2176 | 40.817 |
| C10 | 2.2112 | 2.211 | 2.1672e-07 | -0.017282 | 0.7684 |
| C11 | 0.90201 | 0.90199 | 1.6866e-07 | -0.39157 | 15.989 |
| C12 | 0.34983 | 0.34983 | 1.7673e-07 | 0.031668 | 1.3153 |
| C13 | 5.0896 | 5.0895 | 3.2847e-07 | 1.308 | 40.824 |
| C14 | 1.476 | 1.4759 | 1.8296e-07 | 0.53136 | 21.697 |
| C15 | 3.475 | 3.4749 | 7.9687e-07 | -0.34234 | 13.996 |


**Table 3.7. Doping recovery; N in10¹⁴ cm⁻³**

| ID | Truth | Recovered | Error % | Local1σ | Untruncated local95% | Truth in? |
| --- | --- | --- | --- | --- | --- | --- |
| C01 | 0.98742836 | 0.98738901 | -0.0039843 | 2.2569e-05 | [0.98734478,0.98743325] | Yes |
| C03 | 1.0157524 | 1.0157687 | 0.0016055 | 0.00045339 | [1.01488,1.0166573] | Yes |
| C04 | 0.95022515 | 0.95024608 | 0.0022027 | 0.00051465 | [0.94923737,0.9512548] | Yes |
| C05 | 0.99341111 | 0.99330424 | -0.010757 | 0.0004499 | [0.99242243,0.99418606] | Yes |
| C06 | 1.0152504 | 1.0131242 | -0.20942 | 0.0022753 | [1.0086647,1.0175837] | Yes |
| C08 | 1.0459068 | 1.0460523 | 0.01392 | 0.055954 | [0.93638329,1.1557214] | Yes |
| C09 | 0.94477919 | 0.96242074 | 1.8673 | 0.054644 | [0.85531772,1.0695238] | Yes |
| C10 | 1.0144313 | 1.0112775 | -0.31089 | 0.0029249 | [1.0055448,1.0170103] | Yes |
| C11 | 0.97078643 | 0.96665411 | -0.42567 | 0.0043331 | [0.95816132,0.97514689] | Yes |
| C13 | 0.94989527 | 0.94661704 | -0.34511 | 0.10028 | [0.75007063,1.1431635] | Yes |
| C14 | 0.99300751 | 1.1 | 10.775 | 0.13382 | [0.83770889,1.3622911] | Yes |
| C15 | 1.020028 | 1.0199428 | -0.0083522 | 0.0049218 | [1.010296,1.0295895] | Yes |


**Table 3.8. Mobility multiplier recovery**

| ID | Truth | Recovered | Error % | Local1σ | Untruncated local95% | Truth in? |
| --- | --- | --- | --- | --- | --- | --- |
| C02 | 1.002212 | 1.0021862 | -0.002577 | 2.3499e-05 | [1.0021401,1.0022323] | Yes |
| C03 | 1.0565594 | 1.0565813 | 0.0020727 | 0.00049932 | [1.0556026,1.05756] | Yes |
| C04 | 0.98739546 | 0.98741147 | 0.0016219 | 0.00056436 | [0.98630533,0.98851761] | Yes |
| C05 | 1.0354756 | 1.0355957 | 0.011595 | 0.00049445 | [1.0346266,1.0365648] | Yes |
| C07 | 0.97527487 | 0.97297845 | -0.23546 | 0.0023095 | [0.96845187,0.97750504] | Yes |
| C08 | 0.98584514 | 0.98014302 | -0.5784 | 0.055617 | [0.87113336,1.0891527] | Yes |
| C09 | 0.96415564 | 0.94866584 | -1.6066 | 0.056606 | [0.83771882,1.0596129] | Yes |
| C10 | 1.0395228 | 1.040481 | 0.092181 | 0.0019986 | [1.0365638,1.0443983] | Yes |
| C12 | 1.0271506 | 1.0247636 | -0.23238 | 0.0048798 | [1.0151991,1.0343281] | Yes |
| C13 | 0.97352982 | 0.98166194 | 0.83532 | 0.10998 | [0.7661073,1.1972166] | Yes |
| C14 | 1.0230071 | 0.91673363 | -10.388 | 0.11658 | [0.68822818,1.1452391] | Yes |
| C15 | 1.0559074 | 1.0536932 | -0.2097 | 0.0019996 | [1.0497739,1.0576124] | Yes |


**Table 3.9. True same-observation repeats**

| Case | New initial | Weights identical? | Status before/after | Max curve shift A |
| --- | --- | --- | --- | --- |
| C01 | 0.85 | Yes | identified/identified | 0 |
| C13 | 0.88 | Yes | non_unique/non_unique | 5.8684e-13 |
| C15 | 0.12 | Yes | identified/identified | 1.446e-15 |


**Table 3.10. Descriptive interval inclusion, not calibrated coverage**

| Group | Parameters | Truth included | Scope |
| --- | --- | --- | --- |
| identified | 16 | 16 | Descriptive only; correlated/small sample |
| non_unique | 8 | 8 | Descriptive only; correlated/small sample |


The initial-guess weighting defect is closed by identical saved effective sigmas. Original R1 C01 truth falls just outside its very narrow local interval; the preregistered R2 budget includes it, but a small sample of local intervals is not a coverage validation. C03-C05 retain high-correlation/conditioning warnings even when locally identified. C14 remains nonunique and now also exposes its boundary-limited fit. C05 raw chi-square is 119.879 in R1 and 84.0593 in R2; these large values reflect emulator discrepancy relative to a1e-10 A instrument floor, not necessarily poor physical data. Effective and raw chi-square answer different questions.

C13 illustrates why an arbitrary relative denominator must not decide fit quality: its legacy percentage is large while global NRMSE and zero-bias standardized residual are modest; material separation still remains nonunique. Robust loss reduces parameter sensitivity to one 20σ outlier but all three fits correctly remain poor_fit under the unrobustified residual check. Duplicated compatible observations test API concatenation, not independent information or new-condition accuracy.

![All calibration residuals across all biases](figures/en/calibration_residuals.png)

**Figure 13. All calibration residuals across all biases** Both panels use fresh native rechecks, not surrogate residuals. Their color scales differ intentionally because effective uncertainty includes validation discrepancy. C05 raw high-bias mismatch is visible; zero bias is not judged by a point-relative percentage.

![Curve agreement and resolved residuals](figures/en/calibration_curves.png)

**Figure 14. Curve agreement and resolved residuals** C05 illustrates emulator discrepancy relative to a very small instrument floor; C13 illustrates a good noisy curve fit with nonunique material inference. Error bars may be smaller than markers.

![Parameter recovery and untruncated local intervals](figures/en/calibration_intervals.png)

**Figure 15. Parameter recovery and untruncated local intervals** Amber marks nonunique fits; stars indicate independent mobility information. Intervals can exceed the fit bounds and do not establish global uniqueness or calibrated experimental coverage.

![The weighting defect and its deterministic correction](figures/en/weighting_fix.png)

**Figure 16. The weighting defect and its deterministic correction** R1 effective weights changed with the initial guess. R2 weights are exactly equal across the saved repeat. The original C01 interval miss remains preserved; one corrected interval covering truth is not a coverage validation.

![C15 I-V objective](figures/en/objective_iv.png)

**Figure 17. C15 I-V objective** Same recorded C15 observation and fixed R2 uncertainty. Contours at 2.30/5.991/9.21 are diagnostic objective differences, not certified confidence regions. No new training labels are used.

![C15 objective with mobility information](figures/en/objective_prior.png)

**Figure 18. C15 objective with mobility information** Same recorded C15 observation and fixed R2 uncertainty. Contours at 2.30/5.991/9.21 are diagnostic objective differences, not certified confidence regions. No new training labels are used.

![Robust losses do not hide poor fit](figures/en/robust_checks.png)

**Figure 19. Robust losses do not hide poor fit** Huber and soft-L1 improve parameter resistance to this controlled outlier, while the independent unrobustified residual check still flags poor fit. This is one API diagnostic, not general robust-estimation validation.

### 3.4 Validation conclusion and limits

**Table 3.11. Validation conclusions and reasons**

| Claim | Conclusion | Why / limit |
| --- | --- | --- |
| Fixed weighting and co-flags | Validated | Identical weights on three fixed-observation repeats; regression tests cover floor, correlation and boundary co-flags. |
| Single-unknown recovery and guarded fitting | Validated in tested domain | Noiseless recovery meets2%; every fit independently rechecked; incompatible settings rejected. |
| Unique two-property inference /95% coverage | Not established | Four cases nonunique; full-rank high-correlation cases are only locally identified; intervals approximate. |
| Distinct conditions, thickness and real lab data | Not validated | Frozen model supports only two features and fixed operating conditions; CSV tests are synthetic. |


## 4 Inverse Designer and measured closed loop

### 4.1 Method and algorithm

This chapter tests a separate measured-fabrication campaign, not legacy exact-simulator assimilation. The terminal-response model is frozen. Only nominal material designs, signed measured I-V, declared instrument uncertainty, known conditions and optional independent material measurements cross the production boundary. Hidden realized properties, clean curves and factory bias are audit-only. The learned quantity is an additive nominal-to-material bias, not a growth recipe and not a retrained response surrogate.

#### 4.1.1 Bounded proposals and independent verification

$$
a_{expected}=u_{nominal}+b,\qquad f(u)=\frac{RMS(\widehat I(a_{expected})-I_{target})}{RMS(I_{target})}
$$

(4.1)

Nominal unit bounds correspond to N=[0.92e14,1.08e14] cm⁻³ and mobility=[0.92,1.08]. The optimizer uses eight L-BFGS-B starts: bound center and seven uniform draws with seed 814+number_of_observations; maxiter=80. Expected material outside the trained unit box is penalized by 1000+squared out-of-domain distance, then rejected if still outside. Frozen train/validation/original-test designs are reserved. Every issued proposal receives a fresh native solve of its expected material, and must pass unchanged 2% RMS/5% maximum response-agreement gates.

#### 4.1.2 Calibration eligibility and Kalman update actually applied

Initial bias mean is zero, P0=diag(0.25²,0.25²). Default scatter S=diag(0.015²,0.015²), random-walk Q=diag(0.01²,0.01²). R2 exposes validated process standard deviations and an optional instrument plan as create inputs. The filter assumes zero-mean random-walk drift; the held-out factory has deterministic linear drift and possibly different scatter. This intentional mismatch remains a limitation. An eligible fit must have status=identified, non_unique=False and reduced effective chi-square<=9; a bound-limited status is not eligible.

$$
P^- = P + \Delta k Q,\qquad z=\widehat a_{actual}-u_{nominal},\qquad R=C_{cal,unit}+S
$$

(4.2)

$$
K=P^-(P^-+R)^+,\quad b^+=b+K(z-b),\quad P^+=(I-K)P^-
$$

(4.3)

Delta k counts rounds since the last actually applied update. The new covariance is symmetrized. A fit is applied only when eligible AND feedback is enabled for that policy. Otherwise save the observation and reason, retaining the stored mean/covariance. Elapsed Q still grows the next forecast. R2 records calibration_accepted and feedback_update_applied separately; no-feedback and random policies never mutate the learned bias. Earlier R1 baseline fits could mutate an unused audit filter, so their accepted counts were not counts of feedback used by design decisions.

#### 4.1.3 Latent response versus noisy observation bands

$$
\Sigma_{device}=J_I(P^-+S)J_I^T+\operatorname{diag}(\sigma_{ensemble}^2)
$$

(4.4)

$$
\sigma_{obs,k}^2=\sigma_{device,k}^2+\max(|\widehat I_k|s_{plan},\sigma_{floor})^2
$$

(4.5)

J_I uses unit-feature differences of 1e-5, clipped at domain edges. The latent-device band excludes instrument noise by definition. A prospective observation band adds a declared relative instrument plan and absolute floor>=1e-10 A, before seeing realized material. A separate conditional observation band adds the actual supplied sigma after measurement. Never compare a latent band directly to noisy measurements as though that were latent coverage. All bands remain heuristic: local linearization, non-Gaussian/domain-boundary effects, uncalibrated ensemble error and filter/factory mismatch prevent a nominal 95% claim.

#### 4.1.4 Held-out factory, equal-budget controls and oracle scope

$$
a_{realized,k}=u_{nominal,k}+b_{factory}+(k-1)d+\eta_k,\qquad\eta_k\sim N(0,S_{factory})
$$

(4.6)

$$
I_{measured}=I_{native}(a_{realized})+\epsilon,\quad \epsilon_k\sim N(0,\max(|I_{clean,k}|s,10^{-10}A)^2)
$$

(4.7)

Fabrication deviation and measurement noise are independent draws, not interchangeable labels. An independent noisy mobility observation has sigma=0.002 where available. Feedback, fixed/no-feedback and random policies share the first design, manufacturing bounds, six-round budget and per-round process/current/material draws; the random-design RNG is separate. All rounds are retained; record first measured global NRMSE<=2% but do not stop early. Observed and audit-only clean errors are reported separately. Parameter distance is to one chosen target realization, not a unique I-V optimum.

Two additional preregistered noncanceling seeds include a validation-only oracle of the true mean bias/drift after the common first design. It does not know future scatter or measurement noise. Oracle truth-aware code stays outside production and receives separate audit-only verification; it is a privileged benchmark, not an available app policy. Two seeds are not a powered comparison. Implementation references: `pdetector/fabrication.py:create,propose,forecast_covariance,ingest`, R2 `factory.py:run,analyze`, and `pdetector/test_validation_r2.py:FabricationR 2Tests`.

### 4.2 Test case configuration and criteria

**Table 4.1. Complete held-out factory scenarios**

| Scenario | Seed | Target N cm⁻³;μ | Bias unit | Drift/round | Scatter σ | Noise%;μ info |
| --- | --- | --- | --- | --- | --- | --- |
| principal | 261228 | 1.023e+14; 1.017 | [0.1,0.17] | [0.004,-0.003] | [0.012,0.015] | 0.5;Yes/.002 |
| opposite_drift | 261229 | 9.81e+13; 1.032 | [-0.09,0.12] | [-0.003,0.004] | [0.015,0.018] | 1;Yes/.002 |
| iv_only_ambiguous | 261230 | 1.011e+14; 0.993 | [0.11,-0.13] | [0.003,0.004] | [0.015,0.015] | 1;No |
| noncanceling_261328 | 261328 | 1.023e+14; 1.017 | [-0.12,-0.14] | [-0.003,-0.002] | [0.012,0.015] | 0.5;Yes/.002 |
| noncanceling_261329 | 261329 | 1.023e+14; 1.017 | [-0.12,-0.14] | [-0.003,-0.002] | [0.012,0.015] | 0.5;Yes/.002 |


**Table 4.2. Fixed target curves (signed µA)**

| Scenario | 0 V | 0.1 V | 0.2 V | 0.3 V | 0.4 V | 0.5 V |
| --- | --- | --- | --- | --- | --- | --- |
| principal | -2.25604e-08 | -26.1168 | -51.7996 | -76.6549 | -100.351 | -122.636 |
| opposite_drift | -2.38843e-08 | -25.412 | -50.3894 | -74.5392 | -97.5317 | -119.119 |
| iv_only_ambiguous | -2.33251e-08 | -25.2048 | -50.0096 | -74.0511 | -97.0198 | -118.678 |
| noncanceling_261328 | -2.25604e-08 | -26.1168 | -51.7996 | -76.6549 | -100.351 | -122.636 |
| noncanceling_261329 | -2.25604e-08 | -26.1168 | -51.7996 | -76.6549 | -100.351 | -122.636 |


**Table 4.3. Decision model settings, shared by policies**

| Setting | Actual value / boundary |
| --- | --- |
| Nominal manufacturing bounds | N=[.92e14,1.08e14] cm⁻³;μ=[.92,1.08] |
| Operating conditions | All fixed base settings of Chapter2 |
| Filter prior | mean=[0,0];P0=diag(.25²,.25²) |
| Assumed process standard deviations | scatter=[.015,.015];random-walk drift=[.01,.01] |
| Instrument forecast plan | Known scenario relative noise;floor1e-10 A;independent of hidden realized material |
| Budget / stopping | 6 observations/policy;first2% crossing recorded;no early stop |
| Random candidate seed | factory seed+72;same first design |
| Proposal verification | Fresh native expected-material response;2% RMS/5% point gates |
| Update eligibility | identified AND not non_unique AND reduced effective chi-square<=9 |
| Oracle policy | Fresh diagnostic only;true mean bias after shared first design;no future scatter/noise |


R1 scenario definitions and exogenous draws are replayed unchanged into R2; updated calibration and band semantics may change recommendations or audit fields. The fresh two-seed noncanceling protocol is deliberately small. Every policy has identical per-round exogenous process/current/mobility draws, but different nominal designs can yield different actual instrument sigma because current magnitudes differ. This is a fair experiment-budget comparison, not wall-time matching. The oracle has explicitly privileged information and is not an achievable production baseline.

### 4.3 Quantitative results and interpretation

**Table 4.4. Every policy: observed/clean outcomes and applied feedback**

| Scenario / policy | Obs best % | Clean best % | Clean last % | Cal eligible | Updates applied | Later used |
| --- | --- | --- | --- | --- | --- | --- |
| principal / feedback | 0.46488 | 0.22778 | 0.90036 | 6 | 6 | 5 |
| principal / no_feedback | 4.8402 | 4.5917 | 6.2243 | 6 | 0 | 0 |
| principal / random | 0.22268 | 0.059964 | 10.07 | 5 | 0 | 0 |
| opposite_drift / feedback | 0.49779 | 0.09085 | 0.29837 | 6 | 6 | 5 |
| opposite_drift / no_feedback | 0.49779 | 0.088779 | 0.79684 | 6 | 0 | 0 |
| opposite_drift / random | 0.49779 | 0.13683 | 3.807 | 6 | 0 | 0 |
| iv_only_ambiguous / feedback | 0.55173 | 0.087488 | 0.39729 | 0 | 0 | 0 |
| iv_only_ambiguous / no_feedback | 0.55173 | 0.087488 | 0.39729 | 0 | 0 | 0 |
| iv_only_ambiguous / random | 0.565 | 0.087488 | 7.8426 | 0 | 0 | 0 |
| noncanceling_261328 / feedback | 0.25739 | 0.10795 | 0.10795 | 6 | 6 | 5 |
| noncanceling_261328 / no_feedback | 4.6277 | 4.6344 | 4.9248 | 6 | 0 | 0 |
| noncanceling_261328 / random | 5.0072 | 4.7491 | 11.097 | 5 | 0 | 0 |
| noncanceling_261328 / oracle_bias | 0.36422 | 0.045753 | 0.34649 | 6 | 0 | 0 |
| noncanceling_261329 / feedback | 0.32115 | 0.22034 | 0.24738 | 6 | 6 | 5 |
| noncanceling_261329 / no_feedback | 4.0449 | 4.5988 | 5.2221 | 6 | 0 | 0 |
| noncanceling_261329 / random | 2.7827 | 2.9768 | 2.9768 | 6 | 0 | 0 |
| noncanceling_261329 / oracle_bias | 0.33305 | 0.045413 | 0.045413 | 6 | 0 | 0 |


**Table 4.5. Feedback policy bias/property audit at last round**

| Scenario | Bias RMS unit | Inferred property RMS unit | Actual distance to chosen target unit |
| --- | --- | --- | --- |
| principal | 0.020723 | 0.0069936 | 0.025485 |
| opposite_drift | 0.006524 | 0.011011 | 0.013467 |
| iv_only_ambiguous | 0.11774 | 0.31161 | 0.11663 |
| noncanceling_261328 | 0.0065115 | 0.015298 | 0.018172 |
| noncanceling_261329 | 0.0024929 | 0.023662 | 0.0074306 |


Principal feedback reduces clean error from about 4.592% to a best near 0.228%, supporting real synthetic bias learning rather than measurement noise alone. The final round worsens, and random search still finds the best single observed/clean wafer in this seed. Opposite-drift initially succeeds because property effects nearly cancel; its parameter-space bias tracking is not evidence of target-error improvement. The I-V-only case rejects all six updates; its better best measured value is noise/experiment variation, not a learned bias model.

The reviewer described ambiguous feedback/no-feedback curves as byte-identical. Direct audit finds a maximum difference 3.176e-13 A in both R1 and R2, from numerical optimizer-start variation; the saved bias model is unchanged. The scientifically relevant conclusion is no learning, not exact byte identity. The random principal third wafer leaves the surrogate domain in actual mobility; native physics still generates its clean curve, while calibration is bounded and its feedback is rejected. This is retained as a safety-limit example.

**Table 4.6. R2 empirical two-sigma counts, rounds2-6**

| Scenario / policy | Latent vs clean | Prospective vs observed | Conditional vs observed |
| --- | --- | --- | --- |
| principal/feedback | 30/30 (100%) | 28/30 (93.333%) | 28/30 (93.333%) |
| principal/no_feedback | 30/30 (100%) | 29/30 (96.667%) | 29/30 (96.667%) |
| principal/random | 30/30 (100%) | 29/30 (96.667%) | 29/30 (96.667%) |
| opposite_drift/feedback | 25/30 (83.333%) | 30/30 (100%) | 30/30 (100%) |
| opposite_drift/no_feedback | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| opposite_drift/random | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| iv_only_ambiguous/feedback | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| iv_only_ambiguous/no_feedback | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| iv_only_ambiguous/random | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |


These counts compare different uncertainty objects. The prospective observation band uses the declared instrument plan before the wafer is realized; the conditional band uses supplied instrument sigma afterward. R1 latent-versus-noisy coverage is not a valid latent-coverage assessment by itself. Correlated biases, local linearization, few seeds and uncalibrated model/factory errors forbid interpreting any high percentage as certified 95% coverage.

**Table 4.7. All rounds: principal**

| Policy | Round | Obs % | Clean % | Stored bias RMS | Cal? | Applied? | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| feedback | 1 | 4.8402 | 4.5917 | 0.017998 | Yes | Yes | identified |
| feedback | 2 | 0.96046 | 0.99635 | 0.0069044 | Yes | Yes | identified |
| feedback | 3 | 0.64173 | 0.34144 | 0.012943 | Yes | Yes | identified |
| feedback | 4 | 0.48011 | 0.22778 | 0.013723 | Yes | Yes | identified |
| feedback | 5 | 0.46488 | 0.44773 | 0.0059838 | Yes | Yes | identified |
| feedback | 6 | 0.92435 | 0.90036 | 0.020723 | Yes | Yes | identified |
| no_feedback | 1 | 4.8402 | 4.5917 | 0.13946 | Yes | No | identified |
| no_feedback | 2 | 5.5656 | 5.6169 | 0.13911 | Yes | No | identified |
| no_feedback | 3 | 5.698 | 5.4939 | 0.13885 | Yes | No | identified |
| no_feedback | 4 | 5.8169 | 5.1078 | 0.13868 | Yes | No | identified |
| no_feedback | 5 | 5.109 | 5.0323 | 0.1386 | Yes | No | identified |
| no_feedback | 6 | 6.2065 | 6.2243 | 0.13861 | Yes | No | identified |
| random | 1 | 4.8402 | 4.5917 | 0.13946 | Yes | No | identified |
| random | 2 | 0.22268 | 0.059964 | 0.13911 | Yes | No | identified |
| random | 3 | 5.6211 | 5.4312 | 0.13885 | No | No | bound_limited |
| random | 4 | 4.7048 | 5.3371 | 0.13868 | Yes | No | identified |
| random | 5 | 3.122 | 3.0456 | 0.1386 | Yes | No | identified |
| random | 6 | 10.047 | 10.07 | 0.13861 | Yes | No | identified |


**Table 4.8. All rounds: opposite_drift**

| Policy | Round | Obs % | Clean % | Stored bias RMS | Cal? | Applied? | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| feedback | 1 | 0.49779 | 0.13683 | 0.013752 | Yes | Yes | identified |
| feedback | 2 | 0.88557 | 0.20972 | 0.0065909 | Yes | Yes | identified |
| feedback | 3 | 1.0118 | 0.53004 | 0.0050212 | Yes | Yes | identified |
| feedback | 4 | 0.6545 | 0.31241 | 0.008674 | Yes | Yes | identified |
| feedback | 5 | 1.3689 | 0.09085 | 0.0065657 | Yes | Yes | identified |
| feedback | 6 | 0.62843 | 0.29837 | 0.006524 | Yes | Yes | identified |
| no_feedback | 1 | 0.49779 | 0.13683 | 0.10607 | Yes | No | identified |
| no_feedback | 2 | 0.98948 | 0.088779 | 0.1096 | Yes | No | identified |
| no_feedback | 3 | 1.0482 | 0.52571 | 0.11314 | Yes | No | identified |
| no_feedback | 4 | 0.86962 | 0.5923 | 0.11667 | Yes | No | identified |
| no_feedback | 5 | 1.593 | 0.59243 | 0.12021 | Yes | No | identified |
| no_feedback | 6 | 0.8228 | 0.79684 | 0.12374 | Yes | No | identified |
| random | 1 | 0.49779 | 0.13683 | 0.10607 | Yes | No | identified |
| random | 2 | 1.0435 | 0.15028 | 0.1096 | Yes | No | identified |
| random | 3 | 3.7974 | 3.5715 | 0.11314 | Yes | No | identified |
| random | 4 | 3.2142 | 3.4325 | 0.11667 | Yes | No | identified |
| random | 5 | 1.5237 | 1.6311 | 0.12021 | Yes | No | identified |
| random | 6 | 3.7051 | 3.807 | 0.12374 | Yes | No | identified |


**Table 4.9. All rounds: iv_only_ambiguous**

| Policy | Round | Obs % | Clean % | Stored bias RMS | Cal? | Applied? | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| feedback | 1 | 1.6424 | 0.087488 | 0.12042 | No | No | non_unique |
| feedback | 2 | 0.95509 | 0.1426 | 0.11968 | No | No | non_unique |
| feedback | 3 | 2.3812 | 1.0768 | 0.11904 | No | No | non_unique |
| feedback | 4 | 0.55173 | 0.16087 | 0.1185 | No | No | non_unique |
| feedback | 5 | 1.0367 | 0.20332 | 0.11807 | No | No | non_unique |
| feedback | 6 | 1.1128 | 0.39729 | 0.11774 | No | No | non_unique |
| no_feedback | 1 | 1.6424 | 0.087488 | 0.12042 | No | No | non_unique |
| no_feedback | 2 | 0.95509 | 0.1426 | 0.11968 | No | No | non_unique |
| no_feedback | 3 | 2.3812 | 1.0768 | 0.11904 | No | No | non_unique |
| no_feedback | 4 | 0.55173 | 0.16087 | 0.1185 | No | No | non_unique |
| no_feedback | 5 | 1.0367 | 0.20332 | 0.11807 | No | No | non_unique |
| no_feedback | 6 | 1.1128 | 0.39729 | 0.11774 | No | No | non_unique |
| random | 1 | 1.6424 | 0.087488 | 0.12042 | No | No | non_unique |
| random | 2 | 3.0666 | 2.2633 | 0.11968 | No | No | non_unique |
| random | 3 | 3.6524 | 4.7017 | 0.11904 | No | No | non_unique |
| random | 4 | 0.565 | 0.23274 | 0.1185 | No | No | non_unique |
| random | 5 | 1.5959 | 1.0826 | 0.11807 | No | No | non_unique |
| random | 6 | 8.4741 | 7.8426 | 0.11774 | No | No | non_unique |


**Table 4.10. All rounds: noncanceling_261328**

| Policy | Round | Obs % | Clean % | Stored bias RMS | Cal? | Applied? | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| feedback | 1 | 5.0072 | 4.7491 | 0.0042028 | Yes | Yes | identified |
| feedback | 2 | 0.63323 | 0.20288 | 0.0053037 | Yes | Yes | identified |
| feedback | 3 | 0.56234 | 1.0564 | 0.012444 | Yes | Yes | identified |
| feedback | 4 | 0.70233 | 0.59776 | 0.018081 | Yes | Yes | identified |
| feedback | 5 | 0.25739 | 0.40099 | 0.016083 | Yes | Yes | identified |
| feedback | 6 | 0.51842 | 0.10795 | 0.0065115 | Yes | Yes | identified |
| no_feedback | 1 | 5.0072 | 4.7491 | 0.13038 | Yes | No | identified |
| no_feedback | 2 | 5.0525 | 4.9392 | 0.13284 | Yes | No | identified |
| no_feedback | 3 | 5.4389 | 5.9465 | 0.1353 | Yes | No | identified |
| no_feedback | 4 | 4.6277 | 4.6344 | 0.13776 | Yes | No | identified |
| no_feedback | 5 | 4.9503 | 5.3071 | 0.14023 | Yes | No | identified |
| no_feedback | 6 | 5.4034 | 4.9248 | 0.1427 | Yes | No | identified |
| random | 1 | 5.0072 | 4.7491 | 0.13038 | Yes | No | identified |
| random | 2 | 11.735 | 11.643 | 0.13284 | No | No | non_unique |
| random | 3 | 8.2533 | 8.7479 | 0.1353 | Yes | No | identified |
| random | 4 | 6.2897 | 6.2984 | 0.13776 | Yes | No | identified |
| random | 5 | 8.7339 | 9.0788 | 0.14023 | Yes | No | identified |
| random | 6 | 11.54 | 11.097 | 0.1427 | Yes | No | identified |
| oracle_bias | 1 | 5.0072 | 4.7491 | 0.13038 | Yes | No | identified |
| oracle_bias | 2 | 0.58038 | 0.045753 | 0.13284 | Yes | No | identified |
| oracle_bias | 3 | 0.49482 | 0.98109 | 0.1353 | Yes | No | identified |
| oracle_bias | 4 | 0.58386 | 0.45931 | 0.13776 | Yes | No | identified |
| oracle_bias | 5 | 0.36422 | 0.13765 | 0.14023 | Yes | No | identified |
| oracle_bias | 6 | 0.3666 | 0.34649 | 0.1427 | Yes | No | identified |


**Table 4.11. All rounds: noncanceling_261329**

| Policy | Round | Obs % | Clean % | Stored bias RMS | Cal? | Applied? | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| feedback | 1 | 4.0449 | 4.5988 | 0.043147 | Yes | Yes | identified |
| feedback | 2 | 0.64403 | 0.53256 | 0.015281 | Yes | Yes | identified |
| feedback | 3 | 1.2942 | 1.4525 | 0.01177 | Yes | Yes | identified |
| feedback | 4 | 0.32115 | 0.3879 | 0.0093988 | Yes | Yes | identified |
| feedback | 5 | 0.42469 | 0.22034 | 0.011816 | Yes | Yes | identified |
| feedback | 6 | 0.43091 | 0.24738 | 0.0024929 | Yes | Yes | identified |
| no_feedback | 1 | 4.0449 | 4.5988 | 0.13038 | Yes | No | identified |
| no_feedback | 2 | 4.7512 | 4.7213 | 0.13284 | Yes | No | identified |
| no_feedback | 3 | 5.617 | 6.0011 | 0.1353 | Yes | No | identified |
| no_feedback | 4 | 5.1833 | 5.4858 | 0.13776 | Yes | No | identified |
| no_feedback | 5 | 5.4953 | 5.4692 | 0.14023 | Yes | No | identified |
| no_feedback | 6 | 5.4522 | 5.2221 | 0.1427 | Yes | No | identified |
| random | 1 | 4.0449 | 4.5988 | 0.13038 | Yes | No | identified |
| random | 2 | 9.8111 | 9.7858 | 0.13284 | Yes | No | identified |
| random | 3 | 17.008 | 17.381 | 0.1353 | Yes | No | identified |
| random | 4 | 12.997 | 13.281 | 0.13776 | Yes | No | identified |
| random | 5 | 17.327 | 17.311 | 0.14023 | Yes | No | identified |
| random | 6 | 2.7827 | 2.9768 | 0.1427 | Yes | No | identified |
| oracle_bias | 1 | 4.0449 | 4.5988 | 0.13038 | Yes | No | identified |
| oracle_bias | 2 | 0.35736 | 0.17534 | 0.13284 | Yes | No | identified |
| oracle_bias | 3 | 1.012 | 1.0348 | 0.1353 | Yes | No | identified |
| oracle_bias | 4 | 0.33305 | 0.41443 | 0.13776 | Yes | No | identified |
| oracle_bias | 5 | 0.47864 | 0.30231 | 0.14023 | Yes | No | identified |
| oracle_bias | 6 | 0.46256 | 0.045413 | 0.1427 | Yes | No | identified |


Stored-filter bias RMS is not an oracle-decision error: the oracle policy deliberately leaves the production filter unused, while its audit-only sidecar supplies true mean bias for benchmark decisions. Non-feedback baselines likewise retain the prior by design. Property distance is audit-only and is not a unique I-V optimum criterion.

**Table 4.12. All102 independent proposal verifications**

| Campaign / scenario | Policy | Round | RMS % | Max point % |
| --- | --- | --- | --- | --- |
| fabrication/principal | feedback | 1 | 0.0056077 | 0.0062741 |
| fabrication/principal | feedback | 2 | 0.0056077 | 0.0062741 |
| fabrication/principal | feedback | 3 | 0.0056077 | 0.0062741 |
| fabrication/principal | feedback | 4 | 0.0056077 | 0.0062741 |
| fabrication/principal | feedback | 5 | 0.0056077 | 0.0062741 |
| fabrication/principal | feedback | 6 | 0.0056077 | 0.0062741 |
| fabrication/principal | no_feedback | 1 | 0.0056077 | 0.0062741 |
| fabrication/principal | no_feedback | 2 | 0.0056077 | 0.0062741 |
| fabrication/principal | no_feedback | 3 | 0.0056077 | 0.0062741 |
| fabrication/principal | no_feedback | 4 | 0.0056077 | 0.0062741 |
| fabrication/principal | no_feedback | 5 | 0.0056077 | 0.0062741 |
| fabrication/principal | no_feedback | 6 | 0.0056077 | 0.0062741 |
| fabrication/principal | random | 1 | 0.0056077 | 0.0062741 |
| fabrication/principal | random | 2 | 0.0026419 | 0.0030071 |
| fabrication/principal | random | 3 | 0.0079052 | 0.0090773 |
| fabrication/principal | random | 4 | 0.0051372 | 0.005839 |
| fabrication/principal | random | 5 | 0.0030854 | 0.0034074 |
| fabrication/principal | random | 6 | 0.0043282 | 0.0048768 |
| fabrication/opposite_drift | feedback | 1 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | feedback | 2 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | feedback | 3 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | feedback | 4 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | feedback | 5 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | feedback | 6 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | no_feedback | 1 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | no_feedback | 2 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | no_feedback | 3 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | no_feedback | 4 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | no_feedback | 5 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | no_feedback | 6 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | random | 1 | 0.0022866 | 0.0027027 |
| fabrication/opposite_drift | random | 2 | 0.0023623 | 0.0026058 |
| fabrication/opposite_drift | random | 3 | 0.0059052 | 0.0066016 |
| fabrication/opposite_drift | random | 4 | 0.0037324 | 0.0043684 |
| fabrication/opposite_drift | random | 5 | 0.001336 | 0.0015686 |
| fabrication/opposite_drift | random | 6 | 0.0031075 | 0.0036935 |
| fabrication/iv_only_ambiguous | feedback | 1 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | feedback | 2 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | feedback | 3 | 0.0073843 | 0.0082845 |
| fabrication/iv_only_ambiguous | feedback | 4 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | feedback | 5 | 0.0073843 | 0.0082845 |
| fabrication/iv_only_ambiguous | feedback | 6 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | no_feedback | 1 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | no_feedback | 2 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | no_feedback | 3 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | no_feedback | 4 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | no_feedback | 5 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | no_feedback | 6 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | random | 1 | 0.0073843 | 0.0082844 |
| fabrication/iv_only_ambiguous | random | 2 | 0.0035526 | 0.0039904 |
| fabrication/iv_only_ambiguous | random | 3 | 0.010684 | 0.01203 |
| fabrication/iv_only_ambiguous | random | 4 | 0.0063742 | 0.0071419 |
| fabrication/iv_only_ambiguous | random | 5 | 0.0027552 | 0.003357 |
| fabrication/iv_only_ambiguous | random | 6 | 0.003773 | 0.0044996 |
| fresh_factory/noncanceling_261328 | feedback | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | feedback | 2 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | feedback | 3 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | feedback | 4 | 0.0056077 | 0.006274 |
| fresh_factory/noncanceling_261328 | feedback | 5 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | feedback | 6 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | no_feedback | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | no_feedback | 2 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | no_feedback | 3 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | no_feedback | 4 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | no_feedback | 5 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | no_feedback | 6 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | random | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | random | 2 | 0.0069801 | 0.0079817 |
| fresh_factory/noncanceling_261328 | random | 3 | 0.0023378 | 0.0027116 |
| fresh_factory/noncanceling_261328 | random | 4 | 0.0055683 | 0.006483 |
| fresh_factory/noncanceling_261328 | random | 5 | 0.0097925 | 0.010907 |
| fresh_factory/noncanceling_261328 | random | 6 | 0.00099352 | 0.0022683 |
| fresh_factory/noncanceling_261328 | oracle_bias | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261328 | oracle_bias | 2 | 0.0018174 | 0.0022247 |
| fresh_factory/noncanceling_261328 | oracle_bias | 3 | 0.001576 | 0.0019696 |
| fresh_factory/noncanceling_261328 | oracle_bias | 4 | 0.0013356 | 0.0017151 |
| fresh_factory/noncanceling_261328 | oracle_bias | 5 | 0.0010966 | 0.0014614 |
| fresh_factory/noncanceling_261328 | oracle_bias | 6 | 0.00085964 | 0.0012085 |
| fresh_factory/noncanceling_261329 | feedback | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | feedback | 2 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | feedback | 3 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | feedback | 4 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | feedback | 5 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | feedback | 6 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | no_feedback | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | no_feedback | 2 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | no_feedback | 3 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | no_feedback | 4 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | no_feedback | 5 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | no_feedback | 6 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | random | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | random | 2 | 0.00074212 | 0.0011338 |
| fresh_factory/noncanceling_261329 | random | 3 | 0.0018565 | 0.0021822 |
| fresh_factory/noncanceling_261329 | random | 4 | 0.0065787 | 0.0075998 |
| fresh_factory/noncanceling_261329 | random | 5 | 0.001387 | 0.0017483 |
| fresh_factory/noncanceling_261329 | random | 6 | 0.0059933 | 0.0069312 |
| fresh_factory/noncanceling_261329 | oracle_bias | 1 | 0.0056077 | 0.0062741 |
| fresh_factory/noncanceling_261329 | oracle_bias | 2 | 0.0018174 | 0.0022247 |
| fresh_factory/noncanceling_261329 | oracle_bias | 3 | 0.001576 | 0.0019696 |
| fresh_factory/noncanceling_261329 | oracle_bias | 4 | 0.0013356 | 0.0017151 |
| fresh_factory/noncanceling_261329 | oracle_bias | 5 | 0.0010966 | 0.0014614 |
| fresh_factory/noncanceling_261329 | oracle_bias | 6 | 0.00085964 | 0.0012085 |


All 102 proposals pass the unchanged 2% RMS/5% maximum gates; maxima are 0.01068436% and 0.01202953%. This validates response-consistency screening of issued candidates, not real-wafer accuracy. Fresh noncanceling seeds show feedback improving over its initial mismatch and a privileged oracle often lowering clean error, but two seeds cannot establish sample-efficiency superiority or a universal ranking.

![Campaign Principal](figures/en/campaign_principal.png)

**Figure 20. Campaign Principal** All six rounds and all policies are retained. The four panels share a y-range within this scenario; measured and independently clean errors are different quantities. Dashed horizontal line: 2% criterion, not a guaranteed improvement gate.

![Campaign Opposite drift](figures/en/campaign_opposite_drift.png)

**Figure 21. Campaign Opposite drift** All six rounds and all policies are retained. The four panels share a y-range within this scenario; measured and independently clean errors are different quantities. Dashed horizontal line: 2% criterion, not a guaranteed improvement gate.

![Campaign I-V ambiguity](figures/en/campaign_iv_only_ambiguous.png)

**Figure 22. Campaign I-V ambiguity** All six rounds and all policies are retained. The four panels share a y-range within this scenario; measured and independently clean errors are different quantities. Dashed horizontal line: 2% criterion, not a guaranteed improvement gate.

![Principal curve differences and independent clean audit](figures/en/principal_responses.png)

**Figure 23. Principal curve differences and independent clean audit** Error bars use supplied instrument sigma. Subtracting the fixed target reveals changes hidden by overlapping raw I-V curves. Hidden clean curves are used only for validation audit.

![Principal material history](figures/en/properties_principal.png)

**Figure 24. Principal material history** Nominal, realized and inferred values are distinct; realized values are audit-only. N and mobility have separate axes and units. Wide local intervals do not establish global uncertainty coverage.

![Principal bias learning audit](figures/en/bias_principal.png)

**Figure 25. Principal bias learning audit** Dashed hidden mean bias/drift is not an optimizer input. Each parameter is plotted separately to avoid band occlusion. Rejected ambiguous updates preserve prior mean/covariance; best measured noise realizations are not learning.

![Opposite drift material history](figures/en/properties_opposite_drift.png)

**Figure 26. Opposite drift material history** Nominal, realized and inferred values are distinct; realized values are audit-only. N and mobility have separate axes and units. Wide local intervals do not establish global uncertainty coverage.

![Opposite drift bias learning audit](figures/en/bias_opposite_drift.png)

**Figure 27. Opposite drift bias learning audit** Dashed hidden mean bias/drift is not an optimizer input. Each parameter is plotted separately to avoid band occlusion. Rejected ambiguous updates preserve prior mean/covariance; best measured noise realizations are not learning.

![I-V ambiguity material history](figures/en/properties_iv_only_ambiguous.png)

**Figure 28. I-V ambiguity material history** Nominal, realized and inferred values are distinct; realized values are audit-only. N and mobility have separate axes and units. Wide local intervals do not establish global uncertainty coverage.

![I-V ambiguity bias learning audit](figures/en/bias_iv_only_ambiguous.png)

**Figure 29. I-V ambiguity bias learning audit** Dashed hidden mean bias/drift is not an optimizer input. Each parameter is plotted separately to avoid band occlusion. Rejected ambiguous updates preserve prior mean/covariance; best measured noise realizations are not learning.

![Latent-device versus observation uncertainty](figures/en/prediction_bands.png)

**Figure 30. Latent-device versus observation uncertainty** Forecast includes elapsed process drift. Instrument noise is added only to the observation band using the declared plan, independently of hidden realized properties. The right panel avoids the broad first prior hiding later detail. These are heuristic bands.

![Empirical coverage with the correct comparison target](figures/en/coverage.png)

**Figure 31. Empirical coverage with the correct comparison target** Counts include correlated biases and very few seeds; no nominal 95% calibration claim. R1 latent-versus-measured coverage mixes device variation with instrument noise, so it is not a valid latent-coverage test. Conditional bands use sigma supplied after observation.

![Every proposal verification](figures/en/proposal_verification.png)

**Figure 32. Every proposal verification** All 54 R2 replay proposals and 48 fresh diagnostic proposals receive a fresh native solve. Gates remain 2% RMS and 5% maximum point error. Oracle benchmark decisions remain audit-only.

![Campaign Seed 261328](figures/en/campaign_noncanceling_261328.png)

**Figure 33. Campaign Seed 261328** All six rounds and all policies are retained. The four panels share a y-range within this scenario; measured and independently clean errors are different quantities. Dashed horizontal line: 2% criterion, not a guaranteed improvement gate.

![Campaign Seed 261329](figures/en/campaign_noncanceling_261329.png)

**Figure 34. Campaign Seed 261329** All six rounds and all policies are retained. The four panels share a y-range within this scenario; measured and independently clean errors are different quantities. Dashed horizontal line: 2% criterion, not a guaranteed improvement gate.

### 4.4 Validation conclusion and limits

**Table 4.13. Validation conclusions and reasons**

| Claim | Conclusion | Why / limit |
| --- | --- | --- |
| Observable-only feedback and independent verification | Validated | 102 proposals, strict schema, same budget/draws, independent native rechecks and rollback audit. |
| Bias learning in selected noncanceling synthetic cases | Demonstrated | Clean target error and audit-only true-bias/property metrics distinguish learning from noise. |
| Universal efficiency / calibrated uncertainty | Not established | Random wins a single R1/R2 case; two fresh seeds and correlated bands are insufficient. |
| Recipe kinetics, nonlinear/spatial factory, real yield/cost | Not validated | Only an additive material-bias prototype; process-to-material mapping requires real process/metrology data. |


## Appendix A - Independent review disposition

The review targets 304544e, while R2 starts from e7b6a97, which already includes strict continuity/CI follow-ups. All 39 findings are tracked below. Correlation is not automatically nonidentifiability; latent and noisy-observation bands need different targets; ambiguous campaigns are numerically equivalent but not byte-identical. Those review inferences are qualified rather than repeated as facts.

**Table 5.1. Finding resolutions: S**

| ID | Disposition | Resolution / evidence |
| --- | --- | --- |
| S-1 | Addressed before R2; independently rechecked | R1 strict audit already exists at e7b6a97. R2 independently reconstructs all 183 converged profiles with the unchanged one-particle/s floor. Evidence: evidence/simulator/independent_conservation.json |
| S-2 | Addressed | Complete grouped tables print all distinguishing electrical, optical, thermal, geometry and voltage settings, linked by case ID. Evidence: REPORT_R2.md, Chapter 1.2 |
| S-3 | Addressed | Method section separates governing equations, FVM/Newton/continuation, row scales and 1e-10 solver tolerance from the 1e-8 acceptance gate. Evidence: methods.py:SIMULATOR |
| S-4 | Addressed | New reconstruction derives control-volume widths and Beer-Lambert generation from exported x/config, without native volume/generation arrays. Evidence: science.py:independent_balance |
| S-5 | Extended with retained failure | Fresh p-type/high-heating T36 and changed-thickness T37 converge; T39 tests unsaturated illuminated transport with different diameter. T38 fails and stays unsupported. Evidence: evidence/simulator/supplementary_cases.json |
| S-6 | Addressed without breaking frozen fingerprint | External validation instrumentation records peak T, iteration residuals and temperature-bound rejections on all three S33 meshes. Last converged peak is 447.988 K; no claim of physical nonexistence. Evidence: evidence/simulator/S33_trace_summary.json |
| S-7 | Addressed | Thermal plots use millikelvin/log-rise detail; independent dark errors and mesh figures resolve formerly hidden differences. Evidence: figures/*/thermal_boundaries.png, dark_reference.png, meshes.png |
| S-8 | Addressed | Observed adjacent-grid ratios are tabulated with grid spacings. Ratios near four are evidence, not proof of asymptotic second order. Evidence: REPORT_R2.md, Chapter 1.3 |
| S-9 | Addressed in versioned R2 audit | R1 records stay unchanged. R2 isothermal heat metrics are null and thermal_enforced=False. Evidence: evidence/simulator/independent_conservation.json |
| S-10 | Addressed with interpretation correction | Total current/photon ratio includes dark conduction and is not quantum efficiency. Also report incremental light-minus-independent-dark gain and a heuristic lifetime/transit scale; no new acceptance gate. Evidence: evidence/derived/photo_gain_diagnostics.json |
| S-11 | Partly extended; explicit gap | Dark S06 refinements at meshes 2/4 pass; S33 fine-mesh traces retained. Nonzero external heat is not a one-layer UI input and remains outside this workspace qualification. Evidence: evidence/simulator/dark_refinements.json |


**Table 5.2. Finding resolutions: U**

| ID | Disposition | Resolution / evidence |
| --- | --- | --- |
| U-1 | Addressed | Actual frozen width 32, 3 members, 22 heads, 16 SVD modes, scaling and 800/200/20 training are documented from bundle/source, including original splits and validation/test results. Evidence: methods.py:SURROGATE; REPORT_R2.md, Chapter 2 |
| U-2 | Added preregistered fresh diagnostic | 24 new devices compare released, polynomial-only and an isolated physics_steps=0 clone. Pure-data slightly wins current error in this seed; no PINN advantage or production replacement is claimed. Evidence: evidence/surrogate/metrics.json; evidence/derived/surrogate_field_diagnostics.json |
| U-3 | Addressed | Explain transformed squared mean training loss, target-based row scaling and current scale versus unrescaled maximum residual on new fields. These are not interchangeable convergence quantities. Evidence: methods.py:SURROGATE; figures/*/surrogate_fields.png |
| U-4 | Addressed | Expanded per-device diagnostics, split benchmarks and seven fallback probes are printed; stored R1 outputs are re-audited with the unchanged model. Evidence: REPORT_R2.md, Chapter 2.2-2.3; audit.py |
| U-5 | Addressed by scope and guard tests | 2D split map and boundary tests are provided. Domain guards reject extrapolation; broad-domain surrogate accuracy is not claimed or relabelled as a fallback success. Evidence: figures/*/surrogate_domain.png; ../evidence/surrogate/guards.json |
| U-6 | Addressed | 2D error map, full bias heatmap, log error/gate plot and resolved field residuals replace aggregate-only visual emphasis. Evidence: figures/*/surrogate_domain.png, surrogate_heatmap.png |
| U-7 | Addressed | Separate ZIP-load milliseconds, warm 50-call timings and fresh full-curve solver timing; these are R1 single-machine compute measurements, not productivity. Evidence: figures/*/surrogate_timing_coverage.png |
| U-8 | Explicit limitation | Empirical counts are reported with correlated biases and uncalibrated ensemble spread. Conformal/jackknife or externally calibrated prediction intervals remain future work. Evidence: REPORT_R2.md, Chapter 2.4 |


**Table 5.3. Finding resolutions: C**

| ID | Disposition | Resolution / evidence |
| --- | --- | --- |
| C-1 | Reproduced, fixed, regression tested | C01 changed-initial weights differed by up to 5.87% before the fix. Validation-fixed error-budget weights are now exactly identical on three same-observation repeats. Evidence: evidence/development/before/weighting_defect.json; evidence/calibrator/initial_guess_repeats.json |
| C-2 | Co-flags added; review inference corrected | High correlation and cond>20 warn separately. They do not automatically prove nonidentifiability: C03 can remain locally full-rank with narrow intervals at negligible noise. Global uniqueness is still unproven. Evidence: pdetector/test_validation_r2.py:CalibrationR2Tests; methods.py:CALIBRATOR |
| C-3 | Original miss preserved; interpretation strengthened | R1 C01 local interval misses truth; R2 covers it under the preregistered budget, without tuning to final truth. C05 raw chi-square is explained by emulator discrepancy relative to the small instrument floor; coverage remains unqualified. Evidence: figures/*/weighting_fix.png; REPORT_R2.md, Chapter 3.3 |
| C-4 | Fixed and regression tested | Relative discrepancy conversion uses max(abs(observed),1e-10 A), with absolute validation RMS retained; zero-current weighting no longer drops the floor. Evidence: pdetector/calibrator.py:emulator_error_budget |
| C-5 | Addressed | Print objective/settings, complete unknown/known/initial/bounds/prior configurations, covariance diagnostics, local intervals, raw/effective residuals, repeats and guards. Evidence: REPORT_R2.md, Chapter 3 |
| C-6 | Fixed and regression tested | C14 simultaneously exposes bound_limited=True and non_unique=True while preserving the original primary status precedence. Evidence: pdetector/test_validation_r2.py:test_boundary_and_nonunique_flags_coexist |
| C-7 | Added bounded API diagnostics; distinct-condition gap retained | CSV roundtrip, controlled linear/Huber/soft-L1 outlier, duplicated compatible multi-measurement concatenation and poor-fit rejection were run. No new operating-condition model or general robustness/coverage is claimed. Evidence: evidence/interfaces/summary.json |
| C-8 | Addressed by stratified reporting and scope | Report interval inclusion counts separately for locally identified and nonunique fits. Wide untruncated intervals and the small correlated sample do not validate nominal 95% coverage. Evidence: REPORT_R2.md, Chapter 3.3-3.4 |
| C-9 | Addressed | All 15×6 bias residuals, selected instrument-error-bar curves and native/effective residual comparisons are visible. Independent fixtures are distinguished from true same-observation repeats. Evidence: figures/*/calibration_residuals.png, calibration_curves.png |
| C-10 | Documented unchanged rule | Near-equivalent alternatives use delta(2*cost)<=1 and unit distance>0.05. Robust objective and unrobustified chi-square are distinguished. Evidence: methods.py:CALIBRATOR |


**Table 5.4. Finding resolutions: F**

| ID | Disposition | Resolution / evidence |
| --- | --- | --- |
| F-1 | Addressed | Full scenario, target, bias/drift/scatter, noise, seed, optimizer, P0/Q/R, bounds and budget tables accompany the Kalman equations. Evidence: methods.py:FABRICATION; REPORT_R2.md, Chapter 4.2 |
| F-2 | Fixed and tested | R2 baseline calibration can be eligible without updating the filter. Counts distinguish calibration eligibility, applied updates and later proposals using an applied update. Evidence: pdetector/fabrication.py:ingest; FabricationR2Tests |
| F-3 | Confirmed cancellation; precise equivalence correction | Retain both original canceling cases and add two fresh noncanceling seeds. No learning in ambiguous case. Review byte-identical assertion is not exact: max measured difference is 3.176e-13 A from optimizer numerics, not learned bias. Evidence: evidence/derived/ambiguous_strategy_equivalence.json; evidence/fresh_factory |
| F-4 | Fixed semantics and elapsed drift; review comparison qualified | Forecast includes elapsed Q. Latent and prospective/conditional observation bands are distinct. Empirical counts are reported for the correct clean/measured target; latent-versus-noisy coverage alone is not a latent-calibration test. Evidence: pdetector/fabrication.py:forecast_covariance,propose; figures/*/coverage.png |
| F-5 | Limited fresh benchmark; powered study deferred | Two preregistered noncanceling seeds add a mean-bias oracle and property/bias metrics. A 20-30 seed study remains explicitly deferred; no universal efficiency claim is made. Evidence: evidence/fresh_factory/factory_protocol.json; PLAN_R2.md |
| F-6 | Addressed | Independently recompute every clean/observed NRMSE, inferred-property error, true-mean-bias error and target-property distance using audit-only truth. These never enter production choices. Evidence: factory.py:analyze; evidence/*factory*/**/audit_metrics.json |
| F-7 | Addressed | Plots separate N/mobility units, show target differences with instrument error bars, hidden true bias lines, zoomed later-round prediction bands and explicit overlaps. Evidence: figures/*/principal_responses.png, properties_*.png, bias_*.png, prediction_bands.png |
| F-8 | Added guard regression and retained actual-OOD example | Expected-material out-of-domain rejection leaves state unchanged. Principal random round 3 actual material leaves the surrogate domain; native factory still solves and calibration rejects bounded feedback. Evidence: FabricationR2Tests:test_invalid_assumptions_and_expected_outside_domain_are_rejected; evidence/fabrication/principal/random |
| F-9 | Addressed and independently audited | All 102 R2 proposal agreements are printed and checked against stored native verification outputs; maximum remains far below unchanged 2%/5% gates. Evidence: evidence/proposal_verifications.json; figures/*/proposal_verification.png |
| F-10 | Implemented validated API inputs | create accepts finite two-dimensional process scatter/drift standard deviations and an optional instrument plan. Existing defaults stay intact; dedicated advanced UI editors are not added. Evidence: pdetector/fabrication.py:create; FabricationR2Tests |


## Appendix B - Software, provenance and reproduction

The affected 15-test suite and full 140-test inventory passed. The first full run failed only manifest subchecks because the manifest was generated before staged changes; that failure is retained, then corrected by staging and rebuilding the index-based manifest. Final full local run:140 tests in 120.974 s. Native/five-layer behavior and Windows launcher/updater fixtures are included. Actual offline PowerShell launcher plus desktop in-app browser exercised all four modules, separate co-flags, measured feedback, accepted/applied counts, a changed next verified proposal and Chinese labels/custom-bound retention. The browser reused a delivered synthetic target/observation as an interface fixture, not evidence of fabrication gains. Mobile usability was not comprehensively tested.

**Table 5.5. Frozen/versioned identifiers**

| Record | Identifier |
| --- | --- |
| R1 parent | e7b6a97455634759f560d385d861393ff20e3d8c |
| R2 protocol | c161ac3 |
| Tested application | b9d125354fd3f90bbad5fc9b34dd5dd85c300d61 |
| Frozen model SHA256 | a717fd538dda0bc01d7e45d38709a51141d87eeced11c87102094249d3e799f2 |
| Frozen dataset SHA256 | 54c4bf0dbfab5181a47ec2a03a2c45b31be819593531293df9d2ae7632c92daf |
| Frozen physics fingerprint | 03d28779b1bd4cb81a24e2e00319b0c2201fa7edd6dceaf2f284aeab0d3e8846 |
| R2 protocol SHA256 | f739e7967da31b8010dcd7af2454f01ce5d2d768a1842d97ef48131f3a703efe |
| Review SHA256 | da4d500333aa3beaf83c05fe980e8650e1db0e13afeb666a8df491bb309b510a |


Application CI run 51985162761 passed both tests and windows-launcher for b9d1253. This report is generated after that tested application revision; final publication checks and final branch head are recorded in RELEASE_R2.md. No merge or deployment is performed. Main and the original installed checkout stay at 431a89d7c37bc56fe4a8e350aa656628b86569a2.

**Table 5.6. Runtime versions**

| Component | Recorded version |
| --- | --- |
| Python | 3.12.14 |
| NumPy | 2.5.2 |
| scipy | 1.18.0 |
| torch | 2.16.0+cpu |
| matplotlib | 3.11.1 |


Run from repository root with Python 3.12 and pdetector requirements installed. Report creation additionally needs reportlab,pypdf,fonttools,Pillow and Matplotlib. The Chinese font loader uses installed licensed Deng.ttf/Dengb.ttf on Windows; it embeds subsets and does not commit system font files. Set PDETECTOR_CJK_FONT_DIR if those TrueType faces are in a different directory. Poppler renders PDF pages for visual checks.

```powershell
python -m pip install -r pdetector/requirements.txt
python -m pip install -r validation/one_layer/r2/report_requirements.txt
python -m validation.one_layer.r2.run
python -m validation.one_layer.r2.diagnose_t38
python -m validation.one_layer.r2.audit --inventory
python -m validation.one_layer.r2.figures
python -m validation.one_layer.r2.report
python -m pdetector test
node validation/one_layer/ui_contracts.cjs
.\run_PDetector.ps1 --offline serve --no-browser --port 8783
```

Execute the sequence above in a disposable checkout of this R2 branch: the default commands regenerate its R2 evidence and reports, while the separate R1 evidence tree is read-only. For a numerical-only rerun without replacing the committed R2 tree, use run --output tmp/r2-reproduction/evidence, then audit --output tmp/r2-reproduction/evidence --inventory; the T38 exploratory controls and document builders consume the canonical tree and are omitted in that variant. reproduce_before.py imports the pinned parent calibrator directly from Git into an isolated diagnostic module without editing released files. Runtime values vary by machine; numerical histories should reproduce to floating-point tolerance. Do not tune a future model on these final devices.

## Appendix C - Remaining work and release limits

**Table 5.7. Explicit outstanding gaps**

| Gap | Why still open / next evidence |
| --- | --- |
| T38 illuminated high-doping initialization | Frozen numerical sources preserve model compatibility. A recovery/setup change needs a separate fingerprinted revision and full requalification; no success claimed here. |
| 20-30 seed strategy comparison | Only two fresh noncanceling seeds plus three original scenarios. A powered preregistered repeated-seed study is still needed. |
| Calibrated predictive/parameter coverage | Local Gaussian/ensemble approximations and correlated bias points; require independent calibration and coverage study. |
| Distinct-condition and external-heat models | Frozen surrogate has fixed conditions; replicated-condition API and native generic heat tests do not qualify a new workspace domain. |
| Real process-to-material-to-response loop | Requires measured process recipes, wafer/metrology and response data, spatial/nonlinear models and external validation. |


The evidence supports an inspectable synthetic engineering prototype and explicitly bounded decisions. It does not establish real manufacturing accuracy, yield, savings, profitability, a complete APD avalanche model, or a broad PIC/process platform. Collaboration with device engineers and simulation developers should begin with a small measured-data pilot and an independently defined validation protocol.
