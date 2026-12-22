# Measurement stress and identifiability

Empirical fraction over the listed noise draws; small-repeat demonstration, not calibrated frequentist coverage.

Prior is independent synthetic SEM/C-V-like geometry information (sigma=0.002 um). No claim that two I-V conditions alone resolve ambiguity.

| Scenario | Repeat | Loss | Bias | 95% covers truth | Raw chi2 | Effective chi2 | Physics recheck RMS % |
|---|---:|---|---:|---|---:|---:|---:|
| gaussian_0.005_1e-10 | 0 | linear | -0.0100569 | True | 8.367 | 6.904 | 1.0253 |
| gaussian_0.005_1e-10 | 1 | linear | -0.00621625 | True | 19.45 | 17.46 | 1.0357 |
| gaussian_0.005_1e-10 | 2 | linear | -0.00571951 | True | 8.44 | 4.978 | 0.7721 |
| gaussian_0.005_1e-08 | 0 | linear | -0.00973321 | True | 13.73 | 4.906 | 0.7737 |
| gaussian_0.005_1e-08 | 1 | linear | -0.00755243 | True | 4.154 | 3.633 | 0.9682 |
| gaussian_0.005_1e-08 | 2 | linear | 0.00340474 | True | 39.92 | 4.638 | 0.5542 |
| gaussian_0.01_1e-10 | 0 | linear | -0.00428338 | True | 15.5 | 10.36 | 1.1659 |
| gaussian_0.01_1e-10 | 1 | linear | 0.00311788 | True | 9.821 | 8.566 | 1.0710 |
| gaussian_0.01_1e-10 | 2 | linear | -0.00576869 | True | 5.907 | 3.9 | 0.8393 |
| gaussian_0.01_1e-08 | 0 | linear | -0.0119899 | True | 3.777 | 3.72 | 1.3719 |
| gaussian_0.01_1e-08 | 1 | linear | -0.0124227 | True | 5.385 | 5.23 | 1.4021 |
| gaussian_0.01_1e-08 | 2 | linear | -0.0024257 | True | 7.708 | 5.838 | 1.0227 |
| gaussian_0.02_1e-10 | 0 | linear | -0.00491414 | True | 4.893 | 4.6 | 1.6836 |
| gaussian_0.02_1e-10 | 1 | linear | -0.0155016 | True | 7.902 | 7.81 | 2.3506 |
| gaussian_0.02_1e-10 | 2 | linear | -0.0248988 | False | 4.609 | 4.331 | 1.7064 |
| gaussian_0.02_1e-08 | 0 | linear | -0.0113287 | True | 4.089 | 3.796 | 1.5926 |
| gaussian_0.02_1e-08 | 1 | linear | 0.000815001 | True | 2.069 | 1.884 | 1.1298 |
| gaussian_0.02_1e-08 | 2 | linear | -0.0205655 | True | 11.71 | 7.112 | 3.2023 |
| heteroscedastic | 0 | linear | -0.0123773 | True | 13.43 | 12.56 | 2.2398 |
| heteroscedastic | 1 | linear | -0.021997 | True | 3.917 | 3.837 | 1.7840 |
| heteroscedastic | 2 | linear | 0.0223837 | True | 5.409 | 5.347 | 1.5773 |
| outlier | 0 | linear | -0.0658063 | False | 161.3 | 34.81 | 5.4980 |
| outlier | 0 | soft_l1 | -0.0283388 | False | 81.46 | 46.94 | 3.8650 |
| outlier | 1 | linear | -0.0693097 | False | 185.4 | 36.93 | 5.8691 |
| outlier | 1 | soft_l1 | -0.0327263 | False | 93.76 | 47.87 | 4.1761 |
| outlier | 2 | linear | -0.0743207 | False | 193.3 | 26.86 | 6.0633 |
| outlier | 2 | soft_l1 | -0.0650323 | False | 166.3 | 27.69 | 5.5474 |

| Fit | Condition number | Parameter correlation | 95% local area |
|---|---:|---:|---:|
| single | 67.929 | 0.998862 | 0.010357797719222782 |
| geometry_prior | 7.9153 | 0.633490 | 0.0003514129302592894 |

Prior / unconstrained confidence area ratio: 0.033927379138435076

See identifiability/*/likelihood_surface.csv and identifiability.png for joint objective contours.

## Coverage across draws

| Scenario | Loss | Draws | Mean bias | 95% coverage fraction |
|---|---|---:|---:|---:|
| gaussian_0.005_1e-10 | linear | 3 | -0.00733088 | 1.000 |
| gaussian_0.005_1e-08 | linear | 3 | -0.00462697 | 1.000 |
| gaussian_0.01_1e-10 | linear | 3 | -0.0023114 | 1.000 |
| gaussian_0.01_1e-08 | linear | 3 | -0.00894609 | 1.000 |
| gaussian_0.02_1e-10 | linear | 3 | -0.0151049 | 0.667 |
| gaussian_0.02_1e-08 | linear | 3 | -0.0103597 | 1.000 |
| heteroscedastic | linear | 3 | -0.00399686 | 1.000 |
| outlier | linear | 3 | -0.0698122 | 0.000 |
| outlier | soft_l1 | 3 | -0.0420325 | 0.000 |

![Single-condition and prior-constrained joint contours](identifiability/comparison.png)
