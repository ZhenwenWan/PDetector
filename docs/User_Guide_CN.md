# PDetector 用户指南

## 界面语言与当前版本

在侧栏“语言”中选择 English 或中文。标题、说明、参数表格、图表坐标轴与图例、状态及无障碍标签统一切换。
浏览器会保存语言偏好，切换时保留已编辑的输入与图表选项。实现说明链接会打开相应语言的 PDF。
JSON/CSV 键名、科学单位、文件名及用户输入的名称保持原值。
语言按钮位于侧栏 PDetector 名称下方、导航菜单上方。更新后请打开启动器输出的带版本参数的本地网址；旧标签页在刷新前可能仍显示此前的页面。界面文件禁用缓存，并禁止浏览器自动整页翻译，由应用统一管理语言。
运行 `python -m pdetector test` 可执行全部 112 项回归测试。
更新后的科学局限与复现命令见 [Round 1 报告](../pdetector/results/ROUND1.md)。


PDetector 是面向一维五层全 InP 光电探测器的本地浏览器应用，包含仿真器、PINN 代理、校准器、逆向设计器四个工作区。公开项目页介绍方案，实际数值计算在本机 Python 服务中运行。

## 1. 安装与启动

ZIP 不包含 `.venv`。请先安装 Python 3.12 或更新版本，再运行 `.\run_PDetector.ps1`。
启动器会自动创建虚拟环境并安装依赖，包括 CPU PyTorch；首次安装需要网络，可能耗时几分钟。
如只需安装或修复依赖而暂不启动服务，可运行 `.\run_PDetector.ps1 setup`。下面也提供手动安装步骤。

安装新版启动器后，每次默认运行 `.\run_PDetector.ps1` 都会先检查官方 GitHub 仓库的 main 分支，安装新代码后再启动应用，ZIP 安装也支持。更新前请先按 Ctrl+C 停止旧服务，更新后在浏览器按 Ctrl+F5 刷新。`pdetector/workspace/` 中保存的工作和 `.venv` 虚拟环境会保留；断网时启动已安装的版本；如发现本地源码修改，则跳过更新以保留修改。ZIP 更新会将被替换文件备份到 `.pdetector-update/backups/`。Git 安装须位于干净的 main 分支，且没有本地提交。

运行 `.\run_PDetector.ps1 --offline` 可跳过 GitHub 更新检查；运行 `.\run_PDetector.ps1 update` 可仅更新代码与依赖而不启动应用。`test`、`train`、`ablate` 等数值命令不会自动更新，以便复现实验。旧版启动器须先升级一次才能使用此功能。

```powershell
git clone https://github.com/ZhenwenWan/PDetector.git
cd PDetector
python3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r pdetector/requirements.txt
.\run_PDetector.ps1
```

浏览器打开 http://127.0.0.1:8766。Linux/macOS 可创建并激活 Python 3.12 虚拟环境，安装相同依赖后执行 `python -m pdetector serve`。按 Ctrl+C 关闭服务。

项目已经提供 25 个训练器件、8 个整器件留出样本、训练模型以及三次实验的逆向设计示例，无需先重新训练即可查看和使用。

## 2. 仿真器 Simulator

按五个固定层角色设置厚度与掺杂：p 接触层、p 层、渐变过渡层、n 倍增层、n 衬底。设置光功率、波长、环境温度、反射率、吸收系数、网格和反向偏置序列。厚度单位 um，掺杂单位 cm^-3；输出载流子分布单位 m^-3。

点击 Run simulator。查看各偏置点的 I-V 曲线、收敛状态与可切换的电势、电子、空穴、晶格温度和电场深度分布。JSON/CSV 保留有符号电流，图中可显示幅值。未收敛点电流为 null，不能作为训练或实验真值。

Save case 保存配置；Export inputs 导出 JSON。输入区支持导入与重置。Predict with PINN 用当前代理预测；Verify against physics 用新仿真独立核查代理。

## 3. PINN 代理 Surrogate

在 PINN surrogate 中选择 1–4 个连续特征及其区间，设置每维网格点数和整器件留出数，点击 Generate physics dataset。一个器件的所有偏置点都属于同一数据划分，避免按偏置点拆分造成泄漏。

选择数据集，设置 Adam、L-BFGS、物理约束步数、权重、集成成员数和网络宽度，然后 Train PINN。检查留出 I-V、逐器件误差以及数据与物理残差损失图。

每条留出曲线必须同时满足 RMS 相对误差不超过 2%、最大点相对误差不超过 5%，才可启用。误差分母下限为 1e-10 A；交付的留出电流均高于该下限。

Export active model.zip 导出含元数据、标准化、POD 基、数值网络权重和验证结果的模型包；Import model.zip 导入。导入不执行 pickle 代码。超出训练范围、改变固定条件或使用未验证电压时，预测退回原生仿真并说明原因。

交付模型仅变化 n 层厚度 1.1–1.3 um、碰撞电离缩放 0.9–1.1；偏置为 0、20、40、60、70、75、80、85 V，其他参数固定。扩大范围需要新数据与验证。

## 4. 校准器 Calibrator

载入示例、上一次仿真结果、完整测量 JSON 或 CSV。CSV 列为 `voltage_V,current_A,sigma_A`，其中 sigma_A 是严格为正的绝对电流不确定度。完整规格还必须提供已知器件配置、环境温度和波长。

勾选待推断的已训练选项，设置边界与初值。未勾选选项固定为显示的已知值。点击 Calibrate with PINN，用已接受的代理进行多初值加权拟合，再用原生仿真独立复核。检查参数、残差、局部秩、局部标准差及代理和物理之间的差异。局部可辨识不等于全局唯一。

示例已知 n 层厚度 1.23 um，未知电离缩放真值为 1.045，拟合得到 1.03429。物理复核与合成测量曲线相差 1.044% RMS，体现代理误差对参数恢复的限制。

## 5. 逆向设计器 Inverse designer

载入目标 JSON、交付目标或已有仿真曲线；设置训练范围内的设计选项边界，Create campaign 创建任务。选择保存的任务后，Run simulator iteration 每次运行 1–10 个实验，也可提供显式候选选项。

每轮用代理提出候选，由仿真器独立生成实验 I-V 和场分布，保存检查点，吸收新增证据并训练试验代理。只有通过相同留出门限的模型才被接受，否则保留上一已接受版本。可从已有仿真任务或完整 result.json 导入实验，避免重复求解。

Open campaign 查看目标与实验曲线、最佳物理核实误差、候选数、剩余区间和模型接受/拒绝历史。交付示例三次实验最佳为 0.101% RMS；候选数由初筛 266 变为 220、211、209；一个更新被接受，两个被拒绝。

“实验”在本原型中专指指定设计选项下的独立仿真。剩余区间是启发式搜索包络，不是置信区间；可能扩大，不能证明全局最优或全局不可行。

## 6. 保存、导出与恢复

Cases & history 可重新打开已完成结果。配置、模型、数据集、任务与设计活动保存在 pdetector/workspace；重启后未完成任务会标记为 interrupted。已保存实验但尚未完成训练的设计活动，从检查点恢复更新，不重复实验。

导出包括完整 JSON、有符号 I-V CSV、场分布 CSV、自包含 HTML、模型 ZIP、残差与历史 CSV。内联数值预览会截断，完整数据保留在下载文件。详细的 19 页实现报告位于 output/pdf/PDetector_Framework_Implementation_Report.pdf。

## 7. 命令行复现

```powershell
.\run_PDetector.ps1 test
.\run_PDetector.ps1 validate
.\run_PDetector.ps1 verify-case
.\run_PDetector.ps1 calibrate --measurement pdetector/results/validation/measurement.json
.\run_PDetector.ps1 inverse-create --spec pdetector/examples/target.json
.\run_PDetector.ps1 inverse-step --steps 3
```

完整 48 项回归测试：

```
python -m unittest fvm_carriers_1d.test_solver apd1dsolver.test_solver reference.test_reference simulator.test_workflows pdetector.test_framework -v
```

validate 核查交付证据，复用已保存的八器件计时记录。数值模型含原生有限体积方程、边界与端电流一致性损失；这是离散物理信息降阶神经模型，不是连续坐标 PINN。

## 8. 当前边界

尚未进行真实器件实验验证。未实现异质结、隧穿、非局域雪崩、盖革/瞬态或二维/三维器件模型。集成离散度和搜索包络是启发式量。八个留出器件也用于更新版本的选择，最终性能需要额外独立测试集；尚未通过消融证明物理训练改善泛化。源代码保留历史一维与二维对照中的已知不一致，不将其宣称为通过。


[English implementation report](https://zhenwenwan.github.io/Pages/Projects/PDetector/assets/PDetector_Implementation_Report.pdf) · [中文详细实现报告](https://zhenwenwan.github.io/Pages/Projects/PDetector/assets/PDetector_Implementation_Report_CN.pdf)

## 单层晶圆工作流程

在侧栏选择 **材料工作区 → 单层晶圆**。仿真器、代理模型、参数标定和逆向设计器均切换到具有双欧姆接触的均匀 InP 层。在仿真器中设置厚度、均匀掺杂浓度与 n/p 类型；迁移率和寿命比例位于工作条件中。随附模型固定厚度 10 µm、n 型、300 K、650 nm；训练域为掺杂 0.9–1.1 × 10¹⁴ cm⁻³、迁移率比例 0.9–1.1，使用 0–0.5 V 的六个偏置点。

在代理模型中查看随附均匀晶圆模型和 25/6/6 数据划分，或生成兼容数据并训练。参数标定中的“加载随附示例”在迁移率已知时拟合掺杂，并执行独立物理复核。逆向设计器可加载随附目标，选择均匀晶圆任务并打开两次仿真实验记录。不同工作区分别保留配置、模型、数据与任务；切换时保留本次浏览会话的未保存输入。材料目标需要工艺工程师映射为可行工艺后才能制造。

详见[单层晶圆任务与验证记录](One_Layer_Workspace.md)及[英文旁白演示](https://splain.it/x/x42789c)。原 PDF 报告对应早期五层版本，新任务记录是单层功能的补充说明。当前结果来自理想材料仿真，尚未实测制造良率提升。
