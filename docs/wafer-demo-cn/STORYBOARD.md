# PDetector Chinese immersive wafer film — 3:56

One continuous, lit virtual optical laboratory; the camera travels among four scientific instruments. It is an immersive 3D movie, not a headset application. On the left are physical semiconductor, neural-network schematic, parameter likelihood terrain, and measured I–V traces; on the right are precisely scaled numerical profiles. Chinese voice and subtitles explain each step.

0–10: approach a single uniform InP slab with two contacts and optical illumination; electron/hole particles are schematic, the numerical profiles are actual steady solutions.

10–80: thickness, uniform doping, n/p type, mobility multiplier, electron saturation speed, lifetime, absorption, reflectance. Carrier density, potential and temperature update simultaneously. Temperature is in actual mK. The n/p switch is discrete. This is interpolation between independently converged steady states, not transient physics.

80–121: move to the neural instrument beside the slab. Actual training-set mean response → fitted quadratic trend → final trained neural correction with physical constraints. Show validation RMS and same-axis Simulator/Surrogate I–V, both carrier species, potential and temperature. Final worst validation curve RMS 0.297%; 25 training devices, 6 validation devices. Training need not be monotonic.

121–164: move into a top view of the actual likelihood terrain. Exactly two unknowns: uniform doping and mobility; all else fixed. One I–V with seeded 0.8% Gaussian noise. Incorporate 3 → 6 → 9 bias points from that same curve. The whole retained approximate 95% region is locally enlarged without clipping it. Red optimizer trace; gold synthetic truth revealed only for the final audit. Independent Simulator recheck RMS 0.734%.

164–224: travel to a wafer and a growing spatial stack of actual experimental I–V traces. Eight experiments: bounded proposal → Simulator → 0.8% noise → append pair → retrain → validation-only promotion. 25 → 33 training pairs. The right plot shows target, noisy best observation and its independent clean Simulator response. Historical best RMS 4.29 → 2.16 → 1.50 → 0.65 → 0.65 → 0.65 → 0.65 → 0.62%. Single experiments fluctuate.

224–236: return to the original wafer with final target comparison. Explicitly label the campaign synthetic and fabrication benefits requiring measurement. No yield claim.

Review priorities: P0 scientific misread, hidden/overlapping labels, false convergence, unrecognizable object; P1 confusing narrative or discontinuity. Scientific axes are intended to be read on a desktop or full-screen video; subtitles must remain readable at phone width. Do not prescribe slide layouts; the user explicitly rejected animated PPT.
