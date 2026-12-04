"""Read-only Git verification; write ignored, local handoff artifacts only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


def verify_evidence(root):
    digest = hashlib.sha256()
    for path in sorted((root / 'src/yubi_mm').glob('*.py')):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    fingerprint = digest.hexdigest()
    paths = [root / f'artifacts/{split}/evaluation.json' for split in ('development', 'heldout', 'stress')]
    paths.append(root / 'artifacts/benchmark/benchmark.json')
    paths.append(root / 'artifacts/benchmark-garch/benchmark.json')
    for path in paths:
        data = json.loads(path.read_text())
        if data['metadata']['source_sha256'] != fingerprint:
            raise ValueError(f'stale source evidence: {path}')
        config_hash = hashlib.sha256(json.dumps(data['config'], sort_keys=True).encode()).hexdigest()
        if data['config_sha256'] != config_hash:
            raise ValueError(f'inconsistent config hash: {path}')
        config_file = 'stress.json' if path.parent.name == 'stress' else 'default.json'
        if data['config'] != json.loads((root / 'configs' / config_file).read_text()):
            raise ValueError(f'evidence differs from frozen config: {path}')
        rows = data.get('results', data.get('workloads', []))
        if not rows or any(row['risk_breaches'] != 0 for row in rows):
            raise ValueError(f'missing or breached replay evidence: {path}')
    report = (root / 'SUBMISSION.md').read_text()
    words = len(report.split())
    if words > 800 or re.findall(r'^## ([1-8])\.', report, re.M) != list('12345678'):
        raise ValueError('submission report must have eight sections and <=800 words')
    return {'source_sha256': fingerprint, 'evidence_files': len(paths), 'report_words': words}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default=str(ROOT / 'artifacts/local-verification'))
    args = parser.parse_args()
    if git('status', '--porcelain'):
        raise SystemExit('Commit or preserve working changes before verifying an exact committed checkout.')
    sha = git('rev-parse', 'HEAD')
    output = Path(args.output).resolve()
    # Custom output must not accidentally create tracked/unignored workspace changes.
    if output.is_relative_to(ROOT):
        if not subprocess.run(['git', 'check-ignore', '-q', str(output) + '/'], cwd=ROOT).returncode == 0:
            raise SystemExit('Output inside the repository must be git-ignored.')
    output.mkdir(parents=True, exist_ok=True)
    evidence = verify_evidence(ROOT)
    with tempfile.TemporaryDirectory(prefix='yubi-verify-') as directory:
        checkout = Path(directory) / 'checkout'
        start = time.perf_counter()
        subprocess.run(['git', 'clone', '--no-local', '--quiet', str(ROOT), str(checkout)], check=True)
        subprocess.run(['git', 'checkout', '--quiet', '--detach', sha], cwd=checkout, check=True)
        clone_seconds = time.perf_counter() - start
        verify_evidence(checkout)
        env = dict(os.environ, PYTHON=sys.executable, PYTHONPATH='src')
        start = time.perf_counter()
        with (output / 'make-run.log').open('w') as log:
            subprocess.run(['make', 'run'], cwd=checkout, env=env, stdout=log, stderr=subprocess.STDOUT, check=True)
        run_seconds = time.perf_counter() - start
        if git('status', '--porcelain', cwd=checkout):
            raise SystemExit('make run modified the clean checkout')
        if run_seconds >= 180:
            raise SystemExit('clean checkout make run exceeded 180 seconds')
    if git('rev-parse', 'HEAD') != sha or git('status', '--porcelain'):
        raise SystemExit('source repository changed during verification; retry')
    archive = output / f'yubi-mm-{sha}.tar.gz'
    subprocess.run(['git', 'archive', '--format=tar.gz', f'--output={archive}', sha], cwd=ROOT, check=True)
    checklist = (ROOT / 'docs/SUBMISSION_CHECKLIST.md').read_text()
    message = checklist.split('## Prepared message — do not send automatically\n', 1)[1].split('## Local evidence versus submission freeze', 1)[0]
    message = message.replace('[FULL SHA FROM git rev-parse HEAD AFTER AUTHORIZED FINAL FREEZE]', sha)
    message = 'LOCAL HANDOFF DRAFT — NOT SENT; REMOTE ACCESS NOT VERIFIED\n\n' + message.strip() + '\n'
    (output / 'coordinator-draft.txt').write_text(message)
    result = {'local_commit_sha': sha, **evidence, 'python': platform.python_version(),
              'machine': platform.platform(), 'clone_seconds': clone_seconds,
              'make_run_seconds': run_seconds, 'clone_plus_run_seconds': clone_seconds + run_seconds,
              'clean_checkout_after_run': True, 'archive': archive.name,
              'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
              'docker_cold_build': 'not verified by this command',
              'remote_access': 'not verified', 'submission_sent': False}
    (output / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))
    print(f'Local handoff artifacts: {output}')


if __name__ == '__main__':
    main()
