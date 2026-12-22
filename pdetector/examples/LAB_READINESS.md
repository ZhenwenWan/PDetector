# Lab ingestion checklist

- Copy lab_measurement.csv and lab_measurement.json together, with the same basename.
- Replace every placeholder with finite numeric values. Supply signed current in A,
  reverse-bias magnitude in V, and positive absolute one-sigma measurement uncertainty
  in A. Empty, NaN and infinite cells are rejected. Preserve increasing bias order.
- Record device ID, instrument/range, timestamp, current sign, integration time,
  compliance, dark subtraction, sweep direction, temperature sensor uncertainty,
  illumination power/wavelength/reflectance calibration, and any omitted points
  in provenance or a separate instrument record.
- Set known geometry, doping, operating conditions and material in the sidecar.
  Select only genuinely unknown trained features, bounds and initial values.
- Use a compatible validated model for each operating condition; a model trained
  at 300 K cannot silently predict at 310 K. A joint JSON specification accepts
  measurements with their own model_path, config, conditions and arrays, plus a
  shared unknowns list. All models must support those unknowns and bounds.
- Optional independent SEM/C-V geometry information is supplied as
  `"priors": {"n_layer_um": {"mean": 1.23, "sigma": 0.002}}` (units: um).
  Do not derive the prior from the same I-V sweep and call it independent.
- Compare raw and emulator-inflated chi-squared, inspect residual structure,
  sensitivity singular values/correlation, objective contours and the independent
  physics recheck. Robust fitting does not repair systematic emulator error.
- Local intervals assume the stated error model; few synthetic replicates do not
  validate coverage on real devices. Confirm repeatability, mesh/physics adequacy,
  thermal stability and parameter stability across independently measured conditions.

```powershell
.\run_PDetector.ps1 calibrate --csv pdetector/examples/lab_measurement.csv --metadata pdetector/examples/lab_measurement.json --loss soft_l1 --profile --output pdetector/results/lab_fit
```

The placeholder template deliberately fails until real measurements are supplied.
