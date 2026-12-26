# Final PDF visual inspection - R2

English:89 pages. Chinese:88 pages. Both contain34 figures and55 tables from the
same structured document. All177 pages were rendered with Poppler; contact sheets
were visually inspected page by page. Scientific figures were also inspected in
both languages before insertion, and selected dense/equation/table pages were
examined separately at the full rendered size.

## Inspection scope

| Pages / content | Checks |
|---|---|
| Covers, contents and executive acceptance | Language, bookmarks/page numbers, scope, synthetic-only meaning |
| All four method sections | Equation typography/numbering, Greek symbols, powers, units, implementation references |
| Simulator configuration/results | All35 rows and settings, no final-row orphan, mesh comparisons, S33 trace and T38 null/failure interpretation |
| Surrogate chapter | Actual width32 architecture, split/domain map, full case tables, tiny-error resolution, separate field residual and timing scopes |
| Calibration chapter | Complete initial/known/unknown configuration, separate current/sigma units, residual color scales, local intervals and co-flags |
| Manufacturing chapter | Target values in scientific notation, all102 round/proposal rows, consistent axes, observed versus clean and eligible versus applied counts |
| All34 paired figures | Legible axes/units, explicit overlapping curves, uncertainty target distinction, audit-only hidden true-bias lines, nonmonotone outcomes |
| Review and provenance appendices | All39 IDs, readable hashes, reproducible commands, justified remaining gaps |

Full-size spot checks included English calibration configuration/interpretation,
Chinese calibration equations and manufacturing configuration, plus dark-reference,
field-error, residual and uncertainty figures. Mathematical equations use sharp
PNG mathtext; body/table CJK TrueType faces are embedded. The text source retains
equations in LaTeX for reproduction and accessibility outside the raster formula.

## Corrections made during inspection

- Fixed a mathtext fraction shorthand and TOC bookmarks that changed on each pass.
- Removed heading-only pages and prevented a one-row final-page split in long
  simulator tables by adjusting cell padding.
- Added missing superscript6 to the locally cached embedded scientific CJK fonts;
  checked glyph coverage in both regular/bold faces.
- Separated actual R1 C05 raw chi-square119.879 from R2 raw chi-square84.0593.
- Rounded displayed initial unit fractions instead of showing binary roundoff;
  full-precision values remain in raw inputs.
- Displayed manufacturing target N in scientific notation so a mobility value no
  longer breaks across lines. Kept its concentration units explicit.
- Corrected the Chinese running header/footer language after ReportLab reset its
  own lang field.
- QA initially counted a stale page from an older, longer PDF. Final page renders
  now use a PDF-hash-specific directory. The failure log is retained, and final
  render counts match actual PDF page counts.

No clipped tables, missing scientific characters or overlapping body/figure
captions were observed in the final rendered edition. Tables are intentionally
dense technical reference material; comprehensive phone reading/accessibility
testing and PDF/UA certification were not performed. High page count reflects
full case tables and independent figure pages, not a claim of broader validation.

Final PDF hashes, byte sizes, identifiers and render directories are recorded in
`pdf_checks.json`, so the inspection record can be tied to the delivered edition.
Prior PDFs remain unchanged: English SHA256
`98c208052b746b4cf6ab242e48272ca875caaec413c63c93285eccf9d5e1756c`;
Chinese SHA256
`1d26ce9f8c003075905ffdd94bb93e752b79986bcf65730269baa874bf36a673`.
