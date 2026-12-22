# Whole-device benchmark split

25 train / 10 validation (gate) / 14 frozen test; eight biases per device.

Validation LHS seed 4719; test LHS seed 91731. First two devices in each evaluation split cover thin/high-ionization and thick/low-ionization near-corners. All pairs are disjoint at inclusive 1e-8 L-infinity tolerance.

Training grid curves are reused only when configuration and solver fingerprint match. All validation and test curves are new independent simulator solves. Per-file SHA256 hashes are in dataset.json. Final test access is recorded in final_test_access.json; no test-based tuning is permitted.
