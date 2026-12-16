import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('reporting', Path(__file__).resolve().parents[1] / 'filter_plugins/backup_reporting.py')
reporting = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reporting)


class ReportingTests(unittest.TestCase):
    def test_attempted_hosts_only_and_no_duplicates(self):
        report = reporting.backup_report({
            'a': {'backup_attempted': True, 'backup_status': 'success', 'site_name': 'Site A'},
            'b': {'backup_attempted': False},
            'c': {},
        }, ['a', 'a', 'b', 'c', 'absent'], 100, 110)
        self.assertEqual(report['total'], 1)
        self.assertEqual(report['success'], ['a'])
        self.assertEqual(report['unreachable'], [])
        self.assertEqual(report['duration_seconds'], 10)

    def test_unknown_attempted_outcome_is_failed(self):
        for status in [None, 'skipped', 'invalid']:
            with self.subTest(status=status):
                report = reporting.backup_report({'a': {'backup_attempted': True, 'backup_status': status}}, ['a'], 0, 10)
                self.assertEqual(report['failed'], ['a'])
                self.assertEqual(report['color'], 'danger')

    def test_failure_categories_and_multisite_report(self):
        report = reporting.backup_report({
            'a': {'backup_attempted': True, 'backup_status': 'failed', 'site_name': 'Site A'},
            'b': {'backup_attempted': True, 'backup_status': 'unreachable', 'site_name': 'Site B'},
        }, ['a', 'b'], 10, 0)
        self.assertEqual(report['total'], 2)
        self.assertEqual(report['duration_seconds'], 0)
        self.assertEqual(report['sites'], ['Site A', 'Site B'])
        self.assertIn('\n', report['issues'])

    def test_empty_run_has_no_attempts(self):
        self.assertEqual(reporting.backup_report({}, [], 0, 0)['total'], 0)


class RetentionTests(unittest.TestCase):
    def files(self):
        return [{'path': '/tmp/demo/device-running-config-' + f'20260101T{i:012d}Z', 'mtime': i, 'isreg': True, 'size': 10} for i in range(5)]

    def test_keeps_newest_three(self):
        self.assertEqual(reporting.backup_retention_candidates(self.files(), '/tmp/demo', 'device', 3),
                         ['/tmp/demo/device-running-config-20260101T000000000001Z', '/tmp/demo/device-running-config-20260101T000000000000Z'])

    def test_other_hosts_sidecars_and_unrelated_files_are_preserved(self):
        entries = self.files() + [
            {'path': '/tmp/demo/device-running-config-running-config-20260101T000000000000Z', 'mtime': -1, 'isreg': True, 'size': 10},
            {'path': '/tmp/demo/device-running-config-0.sha256', 'mtime': -1, 'isreg': True, 'size': 10},
            {'path': '/tmp/demo/device-notes', 'mtime': -1, 'isreg': True, 'size': 10},
        ]
        self.assertEqual(len(reporting.backup_retention_candidates(entries, '/tmp/demo', 'device', 3)), 2)

    def test_outside_paths_and_symlinks_are_not_retention_candidates(self):
        entries = self.files() + [
            {'path': '/tmp/other/device-running-config-0', 'mtime': -1, 'isreg': True, 'size': 10},
            {'path': '/tmp/demo/sub/../device-running-config-0', 'mtime': -1, 'isreg': True, 'size': 10},
            {'path': '/tmp/demo/device-running-config-link', 'mtime': -1, 'isreg': False, 'size': 10},
        ]
        self.assertEqual(len(reporting.backup_retention_candidates(entries, '/tmp/demo', 'device', 3)), 2)

    def test_invalid_scope_or_keep_fails(self):
        for root, host, keep in [('/', 'device', 3), ('relative', 'device', 3), ('/tmp/a/..', 'device', 3),
                                 ('/tmp/demo', '*', 3), ('/tmp/demo', 'device', 0), ('/tmp/demo', 'device', True)]:
            with self.subTest(root=root, host=host, keep=keep), self.assertRaises(ValueError):
                reporting.backup_retention_candidates(self.files(), root, host, keep)

    def test_nonfinite_mtime_is_rejected(self):
        entries = self.files(); entries[0]['mtime'] = float('nan')
        with self.assertRaises(ValueError):
            reporting.backup_retention_candidates(entries, '/tmp/demo', 'device', 3)

    def test_empty_files_do_not_displace_valid_backups_or_get_deleted(self):
        entries = self.files()
        entries[-1]['size'] = 0  # Newest artifact cannot consume a retained slot.
        entries[0]['size'] = 0  # Old empty artifacts are also ineligible for deletion.
        self.assertEqual(
            reporting.backup_retention_candidates(entries, '/tmp/demo', 'device', 3), [])
        self.assertEqual(
            reporting.backup_retention_candidates(entries, '/tmp/demo', 'device', 2),
            ['/tmp/demo/device-running-config-20260101T000000000001Z'])

    def test_missing_and_negative_sizes_are_ineligible(self):
        entries = self.files()
        entries[-1].pop('size')
        entries[-2]['size'] = -1
        self.assertEqual(
            reporting.backup_retention_candidates(entries, '/tmp/demo', 'device', 3), [])


if __name__ == '__main__':
    unittest.main()
