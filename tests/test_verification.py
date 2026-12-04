"""Readiness checks must reject stale or incomplete review evidence."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('yubi_verify', ROOT / 'scripts/verify.py')
VERIFY = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VERIFY)


class EvidenceVerificationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        for path in (ROOT / 'src/yubi_mm').glob('*.py'):
            destination = self.root / 'src/yubi_mm' / path.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
        shutil.copytree(ROOT / 'configs', self.root / 'configs')
        shutil.copyfile(ROOT / 'SUBMISSION.md', self.root / 'SUBMISSION.md')
        self.evidence_paths = []
        for split, filename in [('development', 'evaluation.json'), ('heldout', 'evaluation.json'),
                                ('stress', 'evaluation.json'), ('benchmark', 'benchmark.json'), ('benchmark-garch', 'benchmark.json')]:
            path = self.root / 'artifacts' / split / filename
            path.parent.mkdir(parents=True)
            shutil.copyfile(ROOT / 'artifacts' / split / filename, path)
            self.evidence_paths.append(path)

    def update_evidence(self, index, update):
        path = self.evidence_paths[index]
        data = json.loads(path.read_text())
        update(data)
        path.write_text(json.dumps(data))

    def test_current_frozen_evidence_verifies(self):
        result = VERIFY.verify_evidence(self.root)
        self.assertEqual(result['evidence_files'], 5)
        self.assertEqual(len(result['source_sha256']), 64)
        self.assertGreater(result['report_words'], 0)
        self.assertLessEqual(result['report_words'], 800)

    def test_source_edit_rejects_stale_fingerprint(self):
        source = self.root / 'src/yubi_mm/engine.py'
        source.write_text(source.read_text() + '\n# changed after measurement\n')
        with self.assertRaisesRegex(ValueError, 'stale source evidence'):
            VERIFY.verify_evidence(self.root)

    def test_changed_frozen_default_config_is_rejected(self):
        path = self.root / 'configs/default.json'
        config = json.loads(path.read_text())
        config['limit'] += 1
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, 'differs from frozen config'):
            VERIFY.verify_evidence(self.root)

    def test_changed_stress_config_is_rejected(self):
        path = self.root / 'configs/stress.json'
        config = json.loads(path.read_text())
        config['limit'] += 1
        path.write_text(json.dumps(config))
        with self.assertRaisesRegex(ValueError, 'differs from frozen config'):
            VERIFY.verify_evidence(self.root)

    def test_tampered_evidence_config_hash_is_rejected(self):
        self.update_evidence(1, lambda data: data['config'].__setitem__('fee_bps', 999))
        with self.assertRaisesRegex(ValueError, 'inconsistent config hash'):
            VERIFY.verify_evidence(self.root)

    def test_report_over_word_limit_is_rejected(self):
        report = self.root / 'SUBMISSION.md'
        report.write_text(report.read_text() + '\n' + 'extra ' * 801)
        with self.assertRaisesRegex(ValueError, 'eight sections and <=800 words'):
            VERIFY.verify_evidence(self.root)

    def test_report_missing_section_is_rejected(self):
        report = self.root / 'SUBMISSION.md'
        report.write_text(report.read_text().replace('## 8.', '### 8.'))
        with self.assertRaisesRegex(ValueError, 'eight sections and <=800 words'):
            VERIFY.verify_evidence(self.root)

    def test_missing_replay_rows_are_rejected(self):
        for index in range(len(self.evidence_paths)):
            path = self.evidence_paths[index]
            original = path.read_text()
            self.update_evidence(index, lambda data: data.__setitem__('workloads' if 'workloads' in data else 'results', []))
            with self.subTest(path=path.parent.name), self.assertRaisesRegex(ValueError, 'missing or breached replay evidence'):
                VERIFY.verify_evidence(self.root)
            path.write_text(original)

    def test_breached_replay_is_rejected(self):
        self.update_evidence(1, lambda data: data['results'][0].__setitem__('risk_breaches', 1))
        with self.assertRaisesRegex(ValueError, 'missing or breached replay evidence'):
            VERIFY.verify_evidence(self.root)

    def test_missing_evidence_file_is_rejected(self):
        self.evidence_paths[-1].unlink()
        with self.assertRaises(FileNotFoundError):
            VERIFY.verify_evidence(self.root)


if __name__ == '__main__':
    unittest.main()
