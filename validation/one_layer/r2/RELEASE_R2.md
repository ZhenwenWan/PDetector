# R2 controlled validation release

Branch: `validation/one-layer-scientific-r2-20261226` in the official
[ZhenwenWan/PDetector repository](https://github.com/ZhenwenWan/PDetector/tree/validation/one-layer-scientific-r2-20261226/validation/one_layer/r2).
No merge or deployment. The installed checkout and main stay at
`431a89d7c37bc56fe4a8e350aa656628b86569a2`.

## Deliverables

| Deliverable | Content |
|---|---|
| `reports/PDetector_One_Layer_Validation_Report_R2_EN.pdf` | 89 pages, 34 figures, 55 tables |
| `reports/PDetector_One_Layer_Validation_Report_R2_CN.pdf` | 88 pages, 34 figures, 55 tables |
| `REPORT_R2.md`, `REPORT_R2_CN.md`, `document_model.json` | Common structured bilingual source |
| `report.py`, `methods.py`, `pdf.py`, `figures.py`, `fonts.py`, `qa.py` | Reproducible document/figure/render generators |
| `REVIEW_RESOLUTION_R2.md` | Individual dispositions for all 39 review findings |
| `evidence/`, `run.py`, `factory.py`, `science.py`, `audit.py`, `diagnose_t38.py` | Reproducible numerical evidence, seeds, full configurations and audits |
| `README.md`, `DEVELOPMENT_R2.md`, `PDF_VISUAL_REVIEW_R2.md`, logs | Commands, changes, failures, verification and explicit limits |

PDF copies are delivered separately to `C:\Users\aw4wz\Downloads`, with the same
filenames and hashes as these repository artifacts. Original PDFs/videos remain
untouched. The R2 package retains compact gzip/NPZ/ZIP raw artifacts; temporary page
renders and system fonts are excluded. Raw evidence is approximately14 MB; the
complete package including bilingual PDFs/figures is approximately35 MB.

## Scientific release criteria and limits

The audit preserves667 R1 artifact hashes and nine frozen numerical/model sources;
32 original unseen devices and15 original calibration measurements are rechecked.
183 independent profile balances and102 fabrication observations/proposal checks
pass their stated accounting/gates. Three fixed-observation initial-guess repeats
have identical weights. All102 proposed surrogate/native response checks meet the
unchanged2% RMS/5% point gates. Those are synthetic response-consistency tests,
not real-wafer validation.

S33 and new T38 failures are explicitly retained. T38 remains unsupported pending
separate fingerprinted solver/setup recovery and requalification. Local parameter
intervals and heuristic prediction bands have no certified95% coverage claim.
Two fresh strategy seeds are not a powered superiority study. Complete avalanche
APDs, recipes/process-to-material maps, real-wafer accuracy and economic gains are
not qualified. See each chapter's fourth section and Appendix C.

## Application and publication verification

- Protocol/review preregistration: `c161ac3`.
- Tested application fixes: `b9d125354fd3f90bbad5fc9b34dd5dd85c300d61`.
- Local affected suite:15/15; full suite:140/140 in120.974 s. Native/five-layer,
  one-layer and Windows launcher/updater fixtures are included. Initial manifest
  failure is preserved and corrected, not erased.
- Actual offline PowerShell launcher and desktop in-app bilingual browser workflow
  were exercised. The browser fixture is interface evidence only; no comprehensive
  mobile or real-wafer test was performed.
- [Application CI run51985162761](https://github.com/ZhenwenWan/PDetector/actions/runs/51985162761)
  passed both `tests` and `windows-launcher`; saved job metadata is in
  `evidence/development/application_ci.json`.
- Document QA renders all177 final pages, checks case/finding identifiers, all34
  figure numbers, four chapter structures, source hashes and both font weights.
  Final hashes/render inventory are in `pdf_checks.json`; manual inspection scope
  is recorded in `PDF_VISUAL_REVIEW_R2.md`.

The immutable report/evidence revision is the commit introducing this release file:

```powershell
git log -1 --format=%H -- validation/one_layer/r2/RELEASE_R2.md
git rev-parse origin/validation/one-layer-scientific-r2-20261226
```

Final publication checks must compare that pushed revision with the official
[branch Actions runs](https://github.com/ZhenwenWan/PDetector/actions?query=branch%3Avalidation%2Fone-layer-scientific-r2-20261226).
The delivery message records the final SHA and observed CI outcome, avoiding a
self-referential commit hash inside the report artifact itself. Reproduction commands
are in `README.md`; use a disposable checkout, not the original installation.
