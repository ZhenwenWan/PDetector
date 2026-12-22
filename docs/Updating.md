# Updating PDetector on Windows

After installing this launcher once, run the usual command:

```powershell
.\run_PDetector.ps1
```

It checks the official `ZhenwenWan/PDetector` `main` branch, installs newer code,
reloads the launcher, installs changed requirements if necessary, and starts the
local app. Stop an existing server with Ctrl+C first. Refresh the browser with
Ctrl+F5 after an update. The update applies on the next launch, not during a
running simulation. Python 3.12+ is required; Git is optional for ZIP installs.

| Command | Behavior |
| --- | --- |
| `.\run_PDetector.ps1` or `serve` | Check for updates, then start |
| `.\run_PDetector.ps1 --offline` | Start installed app without a GitHub check |
| `.\run_PDetector.ps1 update` | Update code and dependencies without starting; return failure if update is blocked |
| `.\run_PDetector.ps1 setup` | Install/repair dependencies only |
| `.\run_PDetector.ps1 test` and other numerical commands | Use installed code; no automatic update |

Offline mode skips code updates. Dependencies must already be installed to run
without an internet connection. If GitHub is unreachable or rate-limits a normal
launch, the installed app starts with an explanatory message. An interrupted ZIP
transaction is recovered before starting; an unrecoverable transaction blocks
startup and retains its backups rather than starting partially updated code.

ZIP installations compare managed files against `pdetector-release.json`, download
a commit-pinned archive, verify its file list and checksums, and replace only
release files. User workspace data, `.venv`, and unrelated files are preserved.
Changes to managed files, including deleted files, block the update; so do new
release files that would collide with local files. Backups of replaced/deleted
files and the old manifest remain in `.pdetector-update/backups/`. Keep these if
you need to inspect or restore an older version. Ordinary text CRLF/LF differences
do not count as local edits. Newer Python requirements that cannot be installed
block startup with installation guidance.

Git installations require the official origin, branch `main`, no modified tracked
files and no local commits. The updater uses `fetch` and `merge --ff-only`; it
does not reset or discard files. A feature branch, local commits or edits cause
the update to be skipped. Use normal Git tools to resolve those deliberately.

Older launchers contain no updater. To enable it once, Git users should pull
`main`, and ZIP users should install the current ZIP. Subsequent launches update
automatically. Do not copy just the launcher without its helper and manifest.

## 发布维护 / Release maintenance

Stage all intended release changes, then regenerate the manifest from index bytes:

```powershell
git add <changed-files>
python pdetector_update.py --write-manifest
git add pdetector-release.json
python -m unittest pdetector.test_update.ReleaseManifestTests -v
git commit
git push origin main
```

The manifest excludes itself and covers all other tracked distribution files.
Do not track `.venv`, `.pdetector-update`, or `pdetector/workspace`. The regression
suite checks that distributed files match the manifest. The updater uses Python's
standard library before scientific dependencies are loaded. Windows CI exercises
fresh-folder setup, offline mode, restart, dependency changes and the launch lock;
Windows/Linux tests exercise ZIP rollback, conflicts and Git fast-forward updates.

新版启动器每次默认启动前检查并安装 main 分支更新。请先按 Ctrl+C 停止服务。
ZIP 安装保留用户工作与虚拟环境，并备份被替换的文件；本地修改会阻止更新。
断网时使用已安装版本，`--offline` 可跳过检查，`update` 可仅更新而不启动。
旧版启动器须先升级一次。维护者应先暂存修改，再生成并提交发布清单；回归测试会检查清单与文件是否一致。
