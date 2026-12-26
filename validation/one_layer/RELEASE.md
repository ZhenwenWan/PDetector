# Validation branch release checks

Branch: `validation/one-layer-scientific-20261226` in official
`ZhenwenWan/PDetector`. Baseline main: `431a89d7c37bc56fe4a8e350aa656628b86569a2`.
No merge or deployment. Original installed checkout and user workspace untouched.

Scientific runs: 35 simulator configurations (184 requested bias points),
32 new unseen surrogate devices, 15 independent calibration cases and three
same-measurement initial-guess repeats, 54 measured virtual-fabrication runs.
The protocol's gates remain unchanged. S33 at 1 V remains an explicit failed
thermal-domain case. Surrogate uncertainty is not calibrated; I–V-only material
inference may be non-unique. No real-wafer validation.

Actual local launcher and Chrome checks completed Simulator, Surrogate,
Calibrator and measured fabrication create → verified proposal → observed
measurement → accepted calibration/bias update → next verified proposal.
Browser job regressions cover rejection/rollback and five-layer isolation.
Windows launcher/updater fixtures: 10 passed in a normal process; initial sandbox
failure evidence is retained. Node syntax and manufacturing-bound runtime checks
passed. **Final complete regression: 132 tests passed in 199.447 seconds**,
using the actual CLI `python -m pdetector test` in a normal Windows process.
Full output is retained as `evidence/development/full-regression-final.log`.
This includes five-layer native/reference regression coverage, one-layer,
measured-feedback schema/rollback/persistence, browser API workflows, localization,
real Windows launcher fixtures and temporary-repository updater fixtures.

After the final report/log additions, the release manifest is regenerated and
checked again before commit. Core application source is unchanged from the
132-test pass. Valid custom bounds were also confirmed to survive an actual
Chrome catalog refresh after loading the updated JS. Report plots were inspected
for legibility and consistent axes/units; matched reference/prediction markers
use the same color. Original installed checkout remains clean at the baseline.
GitHub Actions starts on branch push; consult the branch's Actions result for
remote-run status. Local validation does not assert an unobserved remote pass.

Implementation commit `304544e073372db02d9d17f8400a1ef126a53db2` passed both
GitHub Actions jobs (`tests`, `windows-launcher`):
[Numerical regression run 51938455907](https://github.com/ZhenwenWan/PDetector/actions/runs/51938455907).
The selected public CI result is retained in `evidence/development/ci-304544e.json`.
Subsequent reproduction-package/documentation commits trigger their own run;
check the latest branch run as well. Application core is unchanged from that pass.

Reproduce scientific evidence:

```powershell
python -m pip install -r pdetector/requirements.txt
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
python -m validation.one_layer.run --output tmp/one-layer-reproduction/evidence
python -m validation.one_layer.report --output tmp/one-layer-reproduction/evidence
python -m validation.one_layer.audit --output tmp/one-layer-reproduction/evidence
node validation/one_layer/ui_contracts.cjs
python -m pdetector test
```

Maintainer manifest workflow: stage intended files, run
`python pdetector_update.py --write-manifest`, stage `pdetector-release.json`,
then run `python -m unittest pdetector.test_update.ReleaseManifestTests -v`.
Gzip raw outputs and artifact-manifest hashes are tracked; private media,
environments and user workspace files are excluded.

Use the ignored reproduction directory above to preserve the committed evidence
and release-manifest checks. Reproduced report:
`tmp/one-layer-reproduction/REPORT.md`. The runner's default output is intended
for maintainers deliberately refreshing the delivered evidence; regenerating
tracked runtime logs/results requires staging and rebuilding the release manifest.
