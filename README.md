# PDetector

**Closed-loop, model-based photodetector design and optimization in a local browser app.**

[English project page](https://zhenwenwan.github.io/Pages/Projects/PDetector/index.html) · [中文项目介绍](https://zhenwenwan.github.io/Pages/Projects/PDetector/index_CN.html) · [English guide](docs/User_Guide_EN.md) · [中文指南](docs/User_Guide_CN.md) · [English report](output/pdf/PDetector_Framework_Implementation_Report.pdf) · [中文实现报告](output/pdf/PDetector_Framework_Implementation_Report_CN.pdf)

PDetector connects a **simulator**, **physics-informed neural surrogate**, **calibrator**, and **inverse designer**. The sidebar selects either a one-dimensional five-layer all-InP photodetector or a one-layer uniform InP wafer photoconductor. Simulator-generated experiments close the loop between proposed design options and accepted model updates.

![Closed-loop PDetector workflow](docs/assets/overview.svg)

## Reproducible one-layer validation

The [four-chapter scientific report](validation/one_layer/REPORT.md) retains a
35-configuration simulator matrix, 32 unseen frozen-surrogate tests, 15 independent
calibration cases plus three initial-guess repeats, and three matched six-round
synthetic fabrication comparisons. See the [protocol](validation/one_layer/PLAN.md),
[development log](validation/one_layer/DEVELOPMENT.md) and
[release checks](validation/one_layer/RELEASE.md). A failed weak-cooling thermal
case and non-unique calibrations remain visible. This is synthetic validation,
not real-wafer validation or a demonstrated manufacturing productivity gain.

In **One-layer wafer → Inverse designer**, the separate **One-layer measured
feedback** panel proposes a nominal specification, independently verifies it,
then accepts observed I–V and optional independent material measurements.
It updates an uncertain manufacturing-bias model while keeping the response
surrogate frozen. The existing simulator-assimilation workflow remains separate.
For a reproducible browser example, import the target from
`validation/one_layer/evidence/fabrication/principal/observable_spec.json`, set
the bounds from its `options`, create a measured campaign and propose its first
design. Import the corresponding saved `feedback/proposal-001/measurement.json`
as **synthetic** observed data, calibrate, then propose again. Later measurements
must match the pending proposal and have unique experiment IDs. Never submit
predictions as measured observations.

On a validation branch, launch with `./run_PDetector.ps1 --offline serve` to keep
the main-branch updater from replacing branch work. Do not merge or deploy this
validation branch automatically.

## English / 中文 interface

Use **Language** directly below the PDetector name in the sidebar for **English / 中文**. Navigation, titles,
captions, parameter tables, chart axes/legends and accessibility labels switch
together. The preference persists; edited inputs and plot selections are retained.
The report link selects the matching language PDF. Scientific units and JSON/CSV
keys remain stable.

Each launch opens a versioned localhost URL and fresh UI scripts, preventing an
older cached interface from hiding the language switch after an update. Open the
URL printed by the launcher; an already-open tab needs to be refreshed. The app
manages its own translations and disables automatic browser page translation.

The app includes the isolated 25/10/14 dataset, pure-data/physics ablations,
robust CSV calibration and identifiability diagnostics from Round 1.
**No new v2 model passed the unchanged validation gate.** Physics fine-tuning
showed no consistent practical advantage. See the [Round 1 report and exact
reproduction commands](pdetector/results/ROUND1.md), [ablation comparison](pdetector/results/ablation/COMPARISON.md),
and [measurement stress report](pdetector/results/calibration_stress/STRESS.md).
The 25/8 model below is archived legacy evidence.

```powershell
git clone https://github.com/ZhenwenWan/PDetector.git
cd PDetector
.\run_PDetector.ps1
# First run automatically creates .venv and installs dependencies.
# Full numerical, workflow, language and updater regression suite:
.\run_PDetector.ps1 test
```

[Download the current app as ZIP](https://github.com/ZhenwenWan/PDetector/archive/refs/heads/main.zip).

Once this launcher is installed, **`.\run_PDetector.ps1` checks GitHub `main`,
installs newer code, then starts the app**, for both ZIP downloads and Git clones.
Stop the server with Ctrl+C before launching again; refresh the browser with
Ctrl+F5 after an update. Saved work in `pdetector/workspace/` and `.venv` is retained.
If GitHub is unavailable, the installed app starts. Local source edits block updates.
ZIP updates retain backups in `.pdetector-update/backups/`; Git updates require
a clean `main` branch and only fast-forward. Other numerical CLI commands do not
automatically update, so benchmarks remain reproducible.

```powershell
.\run_PDetector.ps1           # Check for updates, install them, then launch
.\run_PDetector.ps1 --offline # Launch installed version without checking GitHub
.\run_PDetector.ps1 update    # Update code/dependencies without launching
```

Older launchers need a one-time upgrade: Git users can run
`git pull --ff-only origin main`; ZIP users can download this release once.
See [update behavior and maintainer instructions](docs/Updating.md).

## Run locally

Install Python 3.12 or newer first. A downloaded ZIP does not include `.venv`;
the Windows launcher creates it and installs dependencies automatically on first
use. Internet access is needed for that installation, including CPU PyTorch,
which can take a few minutes. Run the command from the extracted project folder.


```powershell
git clone https://github.com/ZhenwenWan/PDetector.git
cd PDetector
python3.12 -m venv .venv
# Fallback: .\run_PDetector.ps1
# First run automatically creates .venv and installs dependencies.
```

To install or repair dependencies without starting the app, run
`.\run_PDetector.ps1 setup`. If automatic Python discovery fails, install Python
3.12+, reopen PowerShell and retry. Manual setup remains available:
`python -m venv .venv`, followed by
`.\.venv\Scripts\python.exe -m pip install -r pdetector/requirements.txt`.

On Linux/macOS, create and activate a Python 3.12 virtual environment, install the same requirements, then run `python -m pdetector serve`. Open http://127.0.0.1:8766. The public website is documentation; the numerical Python app runs on your computer.

## One-layer wafer workspace

Choose **Material workspace → One-layer wafer** in the sidebar. Simulator, Surrogate, Calibrator and Inverse Designer share a uniform, n-type or p-type InP slab with two ohmic contacts. Wafer thickness, doping, mobility and lifetime are explicit inputs. Cases, models, learning data and campaign history are scoped to the selected workspace; switching retains edited session inputs.

The delivered 25/6/6 whole-device demonstration passes the original 2% RMS / 5% maximum acceptance limits. Validation worst RMS is **0.00809%**, and the frozen test worst RMS is **0.0056%** for the base model. Calibration rechecks the fitted doping with physics; two feedback experiments narrow the heuristic candidate pool **116 → 62 → 53**. These are simulator-generated results for a narrow ideal-material domain. Measured yield, process recipes and fabrication savings remain open.

Read the [detailed task, acceptance evidence and fabrication handoff](docs/One_Layer_Workspace.md), inspect the [machine-readable wafer results](pdetector/results/one_layer/acceptance.json), or watch the [3:56 Chinese immersive wafer demo](https://zhenwenwan.github.io/Pages/Projects/PDetector/index_CN.html#wafer-film). Reproduce in a new directory with `python -m pdetector.wafer_demo --output pdetector/workspace/wafer-reproduction`.

## Four connected components

| Component | Workflow |
| --- | --- |
| Simulator | Configure the selected structure and operating conditions; solve the coupled native physics; visualize I-V and depth profiles; export evidence. |
| Surrogate | Generate whole-device data splits; train a discrete PINN ensemble; inspect held-out errors and losses; verify cases; import/export numeric models. |
| Calibrator | Supply measured I-V and known options; fit selected unknown trained options; inspect local identifiability and uncertainty; recheck with physics. |
| Inverse designer | Supply target I-V and bounds; propose and independently simulate experiments; assimilate evidence; retain only validated model updates; narrow a persistent candidate pool. |

## Delivered numerical evidence

- 25 training devices and 8 whole-device holdouts, each at 8 bias values; no excluded configurations.
- Delivered PINN: **1.633% worst curve RMS** and **4.616% maximum point relative error**, within the agreed 2% / 5% limits.
- Fresh 8-device benchmark: **289.9x** aggregate speedup including model loading, excluding data generation, training and exports.
- Model-based calibration recovers hidden ionization scale 1.045 as 1.03429 with the n-layer thickness known; physics recheck differs from the synthetic measurement by 1.044% RMS.
- Three independent inverse-design simulator experiments; best verified target match **0.101% RMS**; retained candidates 266 initially, then 220, 211 and 209. One model update accepted and two rejected.
- **124 regression tests** cover the 48 original checks, Round 1, bilingual UI, first-run setup and automatic updates. See [acceptance audit](pdetector/results/ACCEPTANCE.md), [machine-readable evidence](pdetector/results/validation/acceptance.json), and [training/model bundle](pdetector/results/pinn/).

The delivered PINN varies n-layer thickness 1.1–1.3 um and ionization scale 0.9–1.1, at 0,20,40,60,70,75,80,85 V. Other inputs remain fixed. Predictions outside that scope fall back to physics. Calibration and inverse design require a compatible accepted model.

## Reproduce

```powershell
.\run_PDetector.ps1 test
.\run_PDetector.ps1 validate
.\run_PDetector.ps1 verify-case
```

The full regression command is documented in the [user guide](docs/User_Guide_EN.md). The source includes the original APD1DSolver and Reference model, complete learning data, numeric-only model bundles, synthetic calibration/target cases, a saved design campaign and the 19-page report. Original native solver source hashes are preserved.

## Scientific scope

This is a numerical prototype, with simulator-generated experiments rather than measured-device validation. Its neural reduced-order field decoder is constrained by native finite-volume residual, boundary and terminal-current losses; it is a **discrete PINN**, not a continuous-coordinate PDE network. Physics-loss ablation benefit, global parameter uniqueness and global optimality are not established. Candidate envelopes and ensemble spread are heuristic. The archived model uses eight holdouts for adaptive selection. Round 1 adds distinct validation and frozen final test sets, one-time SHA-logged final access, and rejection of validation/test assimilation. No heterojunction, tunneling, Geiger/transient or 2D/3D device model is claimed.

## 中文简介

PDetector 是面向光电探测器的闭环建模、设计与优化浏览器框架，包含仿真器、物理信息神经网络代理、校准器和逆向设计器。侧栏可在一维五层全 InP 探测器与单层均匀 InP 晶圆光电导体之间切换。四个工具均支持单层材料，工作区数据分别保留。详见[单层晶圆任务与验证记录](docs/One_Layer_Workspace.md)。代理模型预测候选设计，原生仿真器独立产生实验 I-V 曲线；新增证据用于更新代理，只有通过留出验证的版本才能启用。详见[中文项目页](https://zhenwenwan.github.io/Pages/Projects/PDetector/index_CN.html)和[中文用户指南](docs/User_Guide_CN.md)。

侧栏“语言”可切换 English / 中文，并保留编辑中的输入和图表选项。main 分支提供 112 项回归测试和 Round 1 的完整数值证据。新的 24 个试验模型均未通过既定验证门限，因此未替换已接受模型。

安装新版启动器后，运行 `.\run_PDetector.ps1` 会先检查 GitHub 的 main 分支，安装更新后启动应用；ZIP 和 Git 安装均支持。保存的工作和虚拟环境会保留，本地源码修改会阻止自动更新。断网时启动已安装的版本；可用 `--offline` 跳过更新检查，用 `update` 仅更新而不启动。请先按 Ctrl+C 停止旧服务，再重新运行命令。

Windows 首次运行 `.\run_PDetector.ps1` 时会自动创建 `.venv` 并安装依赖（包括 CPU PyTorch），请等待安装完成。ZIP 不含虚拟环境。可用 `.\run_PDetector.ps1 setup` 单独安装或修复依赖。

The [Chinese immersive demo record](docs/wafer-demo-cn/README.md) documents a separate electrothermal two-factor training domain, two-unknown calibration, and eight noisy feedback experiments. Its results are distinct from the original narrow-domain acceptance figures above.
