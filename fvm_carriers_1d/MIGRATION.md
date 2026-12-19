# Move to APD

Destination: `<local-user>\OneDrive\Documents\ChatGPT\APD\fvm_carriers_1d`.
Source: `<local-user>\Documents\Codex\TLaser\fvm_carriers_1d`.

The entire subtask moves together: solver, examples, archived 2D reference,
tests, metrics, field arrays, figures and the original validation PDF. The
launcher moves to the APD project root. APD receives its own Python environment
using locally available dependencies, with no runtime import from TLaser.

The mathematical solver and original scientific evidence are preserved.
Portability changes make reference re-extraction explicit (`--source`) and
bundle the pure-Python VTU reader. Existing TLaser paths inside historical
reference manifests document the origin of the data; they are not required
to solve or validate from APD. The original PDF is retained byte for byte.

Checks from APD cover the six mathematical tests, a standalone solve and the
full validation workflow. Its expected validation exit is still 2: numerical
verification passes, but the archived 2D central profile is not an equivalent
physical 1D case and does not pass all-field agreement. Migration adds no
avalanche, tunneling or photogeneration model.

See `migration_verification.json` for paths, file hashes and actual test outcomes.
