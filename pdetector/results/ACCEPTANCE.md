# PDetector acceptance evidence

Overall audit: PASS

- PASS: dataset_complete_without_exclusions
- PASS: source_fingerprint_current
- PASS: original_three_solver_sources_preserved
- PASS: whole_configuration_disjoint_split
- PASS: heldout_rms_at_most_2_percent
- PASS: heldout_max_at_most_5_percent
- PASS: all_reported_reference_currents_above_floor
- PASS: fresh_verification_used_PINN
- PASS: all_48_regression_tests_passed
- PASS: calibration_used_trained_model_and_physics_recheck
- PASS: three_independent_simulator_experiments
- PASS: solver_verified_target_met
- PASS: accepted_feedback_model_validated
- PASS: rejected_trial_models_preserve_prior_accepted_model
- PASS: heldout_configurations_not_assimilated
- PASS: existing_simulator_experiment_imported

Fresh benchmark: 295.9x, 127.544s physics / 0.431s model load plus inference.

- Five-layer 1D all-InP prototype only; no experimental-device validation.
- Discrete finite-volume physics-informed field decoder, not a continuous-coordinate PINN.
- Delivered model covers two trained options and eight discrete voltages only.
- Eight holdouts also gate iterative model selection; no independent post-selection test set.
- Candidate envelopes and ensemble spread are heuristic; no global uniqueness or optimum proof.
- Physics fine tuning has no demonstrated ablation benefit.
