# Reference / visual identity

## Style Prompt
Technical scientific presentation on a dark canvas. Treat the device as a virtual
laboratory instrument: a dimensional layer section anchors the display, while
four synchronized plots and a bias rail show converged operating states. Use
precise labels, restrained motion, and a visible distinction between playback
time and physical time. Thin layers remain visible through a labeled schematic
inset; scientific profile coordinates retain physical scale.

## Colors
- `#101F2B` deep blue-black canvas and background.
- `#E8F0F3` primary type and rules.
- `#64C6C1` teal potential and electron-related accents.
- `#94ABEC` blue hole/field accents.
- `#EDB55D` amber thermal, bias and avalanche accents.

## Typography
Use Segoe UI in strong/light contrast for narrative labels and Consolas for
numerical instrument readouts. Both are local workstation fonts; bundle the
chosen fonts for deterministic rendering if the compiler cannot resolve them.
Data use tabular figures. Headline 64+ px; body 25+ px; axes 18+ px at 1920x1080.

## Motion
One persistent instrument scene. Staggered entrances reveal the stack, then the
four variable plots and a growing I–V chart below it. The device spans the full
1792 px content width, with a 272 px SVG viewport, about 37% larger than the prior
1304×198 viewport. The former side readout panel is removed. Smooth motion
interpolates between accepted steady fields;
logarithmic interpolation is used for n and p. Show sampled bias and illumination
throughout. Carrier markers are schematic direction cues, never calibrated
trajectories. Large white hole bubbles (radius 11 px) move left to the p-side
anode at 0 V; large highlighted red conduction dots (SVG radius 6.3) move right to
the n-side cathode at positive reverse bias. Use 16 source-weighted birth
locations from solved optical plus avalanche generation. The population follows
the square root of normalized active-region mean species currents; the visual
clock advances faster with terminal current. The glow centroid and strength
follow solved avalanche generation, with schematic pulsing. It does not show
carriers meeting or powering avalanche. Label both terminals and their applied
voltages, distinct from electrostatic potential including built-in offsets.
No physical transit time or individual trajectory is claimed. Layer names
remain above the stack, clear of the moving packets.
Small red valence markers (SVG radius 2.1) show occupancy, with only bounded
sub-pixel motion and no free drift. This is a qualitative band illustration;
the solved n field remains the mobile conduction-electron concentration.
The I–V uses a fixed 1–100 µA logarithmic current axis and 0–85 V voltage axis.
The teal trace grows through accepted 10 µW bias-sweep points. During the power
sweep it holds fixed, while an amber dashed 85 V track and the operating point
show the separate light-power experiment. Do not mix variable-power points into
the fixed-power I–V curve. The previous text/metrics side panel is removed.
All on-screen captions, labels and replay controls use Simplified Chinese.
Bundle Microsoft YaHei regular/bold for Chinese and retain Consolas for numbers.
A scrubber and final validation hold explain the reconstruction.

## What NOT to Do
- No fabricated transient response, physical time constant or Geiger avalanche.
- No decorative random carrier bursts or false numerical readouts.
- No neon gradients, flashing labels, tiny legends or changing axis limits.
- No undisclosed geometric compression or amplified temperature scale.
- No interpolation across failed or unconverged states.
