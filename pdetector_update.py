"""Standard-library updater used by run_PDetector.ps1 before importing the app.

Maintainers: stage release changes, run ``python pdetector_update.py --write-manifest``,
then stage pdetector-release.json too. Never include user data in the manifest.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
from urllib.request import Request, urlopen
import uuid
import zipfile

REPO = 'ZhenwenWan/PDetector'
MANIFEST = 'pdetector-release.json'
STATE = '.pdetector-update'
MAX_DOWNLOAD = 256 * 1024 * 1024
PROTECTED = ('.git', '.venv', STATE, '.pdetector-launch.lock', 'pdetector/workspace')


class UpdateError(Exception):
    pass


class RecoveryError(UpdateError):
    pass


def sha(data):
    return hashlib.sha256(data).hexdigest()


def entry(data):
    value = {'sha256': sha(data)}
    try:
        if b'\0' not in data:
            data.decode('utf-8')
            value['text_sha256'] = sha(data.replace(b'\r\n', b'\n'))
    except UnicodeDecodeError:
        pass
    return value


def matches(data, expected):
    actual = entry(data)
    return actual['sha256'] == expected['sha256'] or (
        'text_sha256' in expected and actual.get('text_sha256') == expected['text_sha256'])


def safe_path(root, name):
    path = PurePosixPath(name)
    if (not name or '\\' in name or ':' in name or path.is_absolute()
            or any(part in ('', '.', '..') for part in name.split('/'))
            or any(part.endswith(('.', ' ')) or part.split('.')[0].casefold() in
                   {'con', 'prn', 'aux', 'nul', *(f'com{i}' for i in range(1, 10)), *(f'lpt{i}' for i in range(1, 10))}
                   for part in path.parts)
            or any(name.casefold() == p.casefold() or name.casefold().startswith(p.casefold() + '/')
                   for p in PROTECTED)):
        raise UpdateError('Unsafe release path: ' + name)
    target = root.joinpath(*path.parts)
    for parent in (target, *target.parents):
        if parent == root:
            break
        if parent.is_symlink() or (hasattr(parent, 'is_junction') and parent.is_junction()):
            raise UpdateError('Release path contains a link: ' + name)
    if not target.resolve().is_relative_to(root.resolve()):
        raise UpdateError('Release path escapes installation: ' + name)
    return target


def validate_manifest(root, manifest):
    if manifest.get('schema') != 1 or manifest.get('repository') != REPO or not manifest.get('files'):
        raise UpdateError('Invalid PDetector release manifest.')
    names = set()
    for name, value in manifest['files'].items():
        safe_path(root, name)
        if name == MANIFEST or name.casefold() in names:
            raise UpdateError('Duplicate or reserved release path: ' + name)
        names.add(name.casefold())
        if not isinstance(value, dict) or not re.fullmatch('[0-9a-f]{64}', value.get('sha256', '')):
            raise UpdateError('Invalid file checksum: ' + name)
        if 'text_sha256' in value and not re.fullmatch('[0-9a-f]{64}', value['text_sha256']):
            raise UpdateError('Invalid text checksum: ' + name)
    for required in ('run_PDetector.ps1', 'pdetector_update.py', 'pdetector/requirements.txt'):
        if required not in manifest['files']:
            raise UpdateError('Incomplete release: ' + required)
    return manifest


def fetch(url, limit=MAX_DOWNLOAD):
    request = Request(url, headers={'User-Agent': 'PDetector-updater', 'Accept': 'application/vnd.github+json'})
    with urlopen(request, timeout=8) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise UpdateError('Release download exceeds size limit.')
    return data


def latest_release():
    commit = json.loads(fetch(f'https://api.github.com/repos/{REPO}/git/ref/heads/main', 1024 * 1024))['object']['sha']
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise UpdateError('Invalid GitHub revision.')
    return commit


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    temp.replace(path)


def git(root, *args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='Never')
    return subprocess.run(['git', '-C', str(root), *args], env=env,
                          capture_output=True, text=True, timeout=45)


def git_install(root):
    # A ZIP may sit inside another repository: only update this exact checkout.
    if not (root / '.git').exists():
        return False
    result = git(root, 'rev-parse', '--show-toplevel')
    if result.returncode or Path(result.stdout.strip()).resolve() != root.resolve():
        raise UpdateError('Cannot identify this Git checkout.')
    if git(root, 'branch', '--show-current').stdout.strip() != 'main':
        raise UpdateError('Automatic updates require the main branch; keeping this development branch.')
    remote = git(root, 'remote', 'get-url', 'origin')
    if remote.returncode or remote.stdout.strip().removesuffix('.git').rstrip('/') not in (
            f'https://github.com/{REPO}', f'git@github.com:{REPO}'):
        raise UpdateError('Origin is not the official PDetector repository.')
    status = git(root, 'status', '--porcelain', '--untracked-files=no')
    if status.returncode or status.stdout.strip():
        raise UpdateError('Local tracked files have changed; keeping your edits. Commit or stash them before updating.')
    before = git(root, 'rev-parse', 'HEAD').stdout.strip()
    result = git(root, 'fetch', '--no-tags', 'origin', 'main')
    if result.returncode:
        raise UpdateError('GitHub is unavailable; using the installed version.')
    ahead = git(root, 'rev-list', '--count', 'origin/main..HEAD')
    if ahead.returncode or ahead.stdout.strip() != '0':
        raise UpdateError('This checkout has local commits; keeping them. Update it manually with Git.')
    # merge --ff-only preserves local commits and rejects divergent histories.
    result = git(root, 'merge', '--ff-only', 'origin/main')
    if result.returncode:
        raise RecoveryError('Git could not finish the fast-forward. Check git status before starting the app. '
                            + result.stderr.strip())
    return before != git(root, 'rev-parse', 'HEAD').stdout.strip()


def unpack_release(root, data):
    payload = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        total = 0
        prefix = None
        for info in archive.infolist():
            if info.is_dir():
                continue
            parts = info.filename.split('/', 1)
            if len(parts) != 2 or not parts[0] or not parts[1]:
                raise UpdateError('Malformed release archive.')
            if prefix is None:
                prefix = parts[0]
            if prefix != parts[0]:
                raise UpdateError('Release archive has multiple roots.')
            name = parts[1]
            safe_path(root, name)
            if (info.external_attr >> 16) & 0o170000 == 0o120000 or name in payload:
                raise UpdateError('Release contains a link or duplicate path.')
            total += info.file_size
            if total > MAX_DOWNLOAD:
                raise UpdateError('Expanded release exceeds size limit.')
            payload[name] = archive.read(info)
    incoming = validate_manifest(root, json.loads(payload[MANIFEST]))
    if set(payload) != set(incoming['files']) | {MANIFEST}:
        raise UpdateError('Archive files differ from the release manifest.')
    for name, expected in incoming['files'].items():
        if sha(payload[name]) != expected['sha256']:
            raise UpdateError('Downloaded file failed its checksum: ' + name)
    return incoming, payload


def replace_bytes(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.pdetector-' + uuid.uuid4().hex + '.tmp')
    # Do not overwrite an unrelated local file with this temporary name.
    with temp.open('xb') as stream:
        stream.write(data)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def recover(root):
    journal = root / STATE / 'pending.json'
    if not journal.exists():
        return
    try:
        record = json.loads(journal.read_text(encoding='utf-8'))
        backup = root / STATE / 'backups' / record['backup']
        if backup.parent != root / STATE / 'backups' or not backup.is_dir():
            raise UpdateError('Invalid recovery backup.')
        for name, existed in record['paths'].items():
            target = safe_path(root, name)
            if existed:
                replace_bytes(target, (backup / name).read_bytes())
            else:
                target.unlink(missing_ok=True)
        journal.unlink()
        print('PDetector: restored the previous version after an interrupted update.', flush=True)
    except Exception as exc:
        raise RecoveryError('Update recovery needs attention; backup retained at ' + str(root / STATE / 'backups')) from exc


def apply_release(root, previous, incoming, payload):
    old, new = previous['files'], incoming['files']
    changes = {}
    conflicts = []
    aliases = {}
    for name in sorted(set(old) | set(new)):
        target = safe_path(root, name)
        if name.casefold() in aliases:
            raise UpdateError('A case-only rename needs a manual update: ' + name)
        aliases[name.casefold()] = name
        if any(parent.is_file() for parent in target.parents if parent != root):
            raise UpdateError('A file-to-directory change needs a manual update: ' + name)
        data = target.read_bytes() if target.is_file() else None
        if name in old and (data is None or not matches(data, old[name])):
            conflicts.append(name)
        elif name not in old and target.exists() and (data is None or not matches(data, new[name])):
            conflicts.append(name)
        elif name not in new or data is None or not matches(data, new[name]):
            changes[name] = target.exists()
    if conflicts:
        raise UpdateError('Local files differ from the installed release; update skipped to preserve edits: '
                          + ', '.join(conflicts[:5]))
    changes[MANIFEST] = (root / MANIFEST).exists()
    backup_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:8]
    backup = root / STATE / 'backups' / backup_id
    for name, existed in changes.items():
        if existed:
            destination = backup / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / name, destination)
    # All backups exist before the first installed file is changed.
    write_json(root / STATE / 'pending.json', {'backup': backup_id, 'paths': changes})
    try:
        for name in changes:
            if name in payload:
                replace_bytes(safe_path(root, name), payload[name])
            else:
                safe_path(root, name).unlink()
        (root / STATE / 'pending.json').unlink()
    except Exception:
        recover(root)
        raise
    print('PDetector: update installed; previous files saved in ' + str(backup), flush=True)


def update(root):
    root = root.resolve()
    recover(root)
    if (root / '.git').exists():
        return git_install(root)
    manifest_path = root / MANIFEST
    if not manifest_path.exists():
        raise UpdateError('This older ZIP lacks a release manifest. Install the current launcher release once to enable updates.')
    previous = validate_manifest(root, json.loads(manifest_path.read_text(encoding='utf-8')))
    commit = latest_release()
    state_path = root / STATE / 'version.json'
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    if state.get('commit') == commit:
        return False
    incoming_bytes = fetch(f'https://raw.githubusercontent.com/{REPO}/{commit}/{MANIFEST}', 1024 * 1024)
    incoming = validate_manifest(root, json.loads(incoming_bytes))
    changed = incoming != previous
    if changed:
        print('PDetector: downloading the latest version from GitHub ...', flush=True)
        incoming, payload = unpack_release(root, fetch(f'https://codeload.github.com/{REPO}/zip/{commit}'))
        apply_release(root, previous, incoming, payload)
    write_json(state_path, {'commit': commit, 'repository': REPO})
    return changed


def staged_manifest(root):
    # Use index bytes so CRLF checkout settings cannot alter the ZIP checksums.
    listing = subprocess.check_output(['git', '-C', str(root), 'ls-files', '--stage', '-z'])
    objects = []
    for item in listing.decode('utf-8').split('\0'):
        if not item:
            continue
        meta, name = item.split('\t', 1)
        mode, oid, stage = meta.split()
        if name == MANIFEST:
            continue
        safe_path(root, name)
        if stage != '0' or mode not in ('100644', '100755'):
            raise UpdateError('Only resolved ordinary files belong in a release: ' + name)
        objects.append((name, oid))
    # One Git process for the whole distribution, including large evidence files.
    content = subprocess.check_output(['git', '-C', str(root), 'cat-file', '--batch'],
                                      input=''.join(oid + '\n' for _, oid in objects).encode('ascii'))
    files = {}
    offset = 0
    for name, oid in objects:
        end = content.index(b'\n', offset)
        object_id, kind, size = content[offset:end].split()
        if object_id.decode('ascii') != oid or kind != b'blob':
            raise UpdateError('Cannot read staged file: ' + name)
        offset = end + 1
        size = int(size)
        files[name] = entry(content[offset:offset + size])
        offset += size + 1
    return validate_manifest(root, {'schema': 1, 'repository': REPO, 'files': files})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--strict', action='store_true')
    parser.add_argument('--write-manifest', action='store_true')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    if args.write_manifest:
        write_json(root / MANIFEST, staged_manifest(root))
        print('Updated ' + MANIFEST)
        return 0
    print('PDetector: checking GitHub for updates ...', flush=True)
    try:
        changed = update(root)
        print('PDetector: latest version installed.' if changed else 'PDetector: already up to date.', flush=True)
        return 20 if changed else 0
    except Exception as exc:
        print('PDetector update: ' + str(exc), flush=True)
        if args.strict or isinstance(exc, RecoveryError):
            return 1
        print('PDetector: starting the installed version. Use --offline to skip update checks.', flush=True)
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
