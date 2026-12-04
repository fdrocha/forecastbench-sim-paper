"""Check the data folder against its SHA256SUMS.txt, package it for publication, and check the scorers' pin."""
import datetime, hashlib, json, shutil, zipfile
from pathlib import Path

SUMS = 'SHA256SUMS.txt'   # at the top of the data folder; covers every file except itself
PIN = Path(__file__).parent/'assets'/'benchmark-pin.json'
SKIP = {'.DS_Store', SUMS}


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
    return h.hexdigest()


def _files(data):
    return sorted(p.relative_to(data).as_posix() for p in data.rglob('*') if p.is_file() and p.name not in SKIP)


def write(data):
    """Write data/SHA256SUMS.txt for every file in the data folder; return the number of files."""
    files = _files(data)
    (data/SUMS).write_text(''.join(f'{sha(data/rel)}  {rel}\n' for rel in files))
    return len(files)


def _listed(data):
    if not (data/SUMS).is_file():
        raise ValueError(f'Missing {data/SUMS}; --data-root must be the data folder (write it with --write)')
    return dict(reversed(line.rstrip('\n').split('  ', 1)) for line in open(data/SUMS) if '  ' in line)


def check(data):
    """{files, missing, changed, added} relative to data/SHA256SUMS.txt."""
    listed = _listed(data)
    missing = [rel for rel in sorted(listed) if not (data/rel).is_file()]
    changed = [rel for rel in sorted(listed) if (data/rel).is_file() and sha(data/rel) != listed[rel]]
    added = [rel for rel in _files(data) if rel not in listed]
    return dict(files=len(listed), missing=missing, changed=changed, added=added)


def package(data, out=None):
    """Check the data folder, then zip SHA256SUMS.txt and the files it lists under data/; never overwrites."""
    out = Path(out) if out else data.parent/f'fbsim-paper-data-{datetime.date.today():%Y%m%d}.zip'
    if out.exists(): raise ValueError(f'{out} exists; it is never overwritten')
    if data.resolve() in out.resolve().parents: raise ValueError('The zip must be outside the data folder')
    result = check(data)
    problems = [f'{len(result[k])} {k}' for k in ('missing', 'changed', 'added') if result[k]]
    if problems: raise ValueError(f'The data folder does not match {SUMS} ({", ".join(problems)}); see check-data')
    expected = {**_listed(data), SUMS: sha(data/SUMS)}
    # Fixed dates and modes, in sorted order: the same data always gives the same zip.
    with zipfile.ZipFile(out, 'x', zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(expected):
            info = zipfile.ZipInfo(f'data/{rel}', (1980, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o644 << 16
            info.file_size = (data/rel).stat().st_size   # lets zipfile choose zip64 for large files
            with open(data/rel, 'rb') as src, z.open(info, 'w') as dst: shutil.copyfileobj(src, dst, 1 << 20)
    with zipfile.ZipFile(out) as z:   # read it back: every member matches the sums
        for info in z.infolist():
            h = hashlib.sha256()
            with z.open(info) as f:
                for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
            if h.hexdigest() != expected.pop(info.filename.removeprefix('data/'), None):
                raise ValueError(f'{out}: {info.filename} does not match {SUMS}')
    if expected: raise ValueError(f'{out}: {len(expected)} files missing from the zip')
    md5 = hashlib.md5(usedforsecurity=False)
    with open(out, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): md5.update(chunk)
    return dict(zip=str(out), files=result['files'] + 1, bytes=out.stat().st_size, sha256=sha(out), md5=md5.hexdigest())


def pin():
    """Scoring files of the installed fbsim-benchmark whose hash differs from the pin (empty when they match)."""
    from fbsim_benchmark.scoring import pandemic
    scoring = Path(pandemic.__file__).parent
    pinned = json.loads(PIN.read_text())['scoring_hashes']
    return sorted(name for name, h in pinned.items() if not (scoring/name).is_file() or sha(scoring/name) != h)
