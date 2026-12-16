"""Offline tests: python -m unittest discover -s tests -v."""

import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch


MODULE_PATH = Path(__file__).resolve().parents[1] / 'library/google_drive_upload.py'
spec = importlib.util.spec_from_file_location('google_drive_upload', MODULE_PATH)
uploader = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uploader)


class DriveUploadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'backup.cfg'
        self.data = b'configuration\x00\xff\n'
        self.path.write_bytes(self.data)
        self.md5 = hashlib.md5(self.data).hexdigest()
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.service = Mock()
        self.files = self.service.files.return_value
        self.files.list.return_value.execute.return_value = {'files': []}
        self.files.create.return_value.execute.return_value = {
            'id': 'created', 'md5Checksum': self.md5,
        }
        self.media = Mock(return_value=object())

    def upload(self, **kwargs):
        return uploader.upload_file(
            self.service, self.media, str(self.path), 'parent', **kwargs)

    def test_import_does_not_require_optional_dependencies(self):
        blocked = {key: None for key in ('ansible', 'google', 'googleapiclient')}
        with patch.dict(sys.modules, blocked):
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.assertEqual(module.local_checksums(self.path), (self.sha, self.md5))

    def test_upload_metadata_and_checksum_fields(self):
        self.assertEqual(self.upload()['file_id'], 'created')
        args = self.files.create.call_args.kwargs
        self.assertEqual(args['body'], {
            'name': 'backup.cfg', 'parents': ['parent'],
            'appProperties': {'sha256': self.sha},
        })
        self.assertTrue(args['supportsAllDrives'])
        self.assertEqual(args['fields'], 'id,md5Checksum')
        self.media.assert_called_once_with(
            str(self.path), mimetype='application/octet-stream', resumable=True)

    def test_verified_retry_is_unchanged_without_upload(self):
        self.files.list.return_value.execute.return_value = {
            'files': [{'id': 'existing', 'md5Checksum': self.md5}]}
        self.assertEqual(self.upload()['changed'], False)
        self.files.create.assert_not_called()
        self.media.assert_not_called()

    def test_query_escapes_exact_folder_and_name_and_is_bounded(self):
        uploader.upload_file(self.service, self.media, str(self.path),
                             "folder\\'x", "name\\'y")
        args = self.files.list.call_args.kwargs
        self.assertEqual(args['q'], (
            "trashed = false and 'folder\\\\\\'x' in parents and "
            "name = 'name\\\\\\'y' and appProperties has "
            "{ key='sha256' and value='" + self.sha + "' }"))
        self.assertEqual(args['pageSize'], 2)
        self.assertTrue(args['supportsAllDrives'])
        self.assertTrue(args['includeItemsFromAllDrives'])

    def test_ambiguous_candidates_and_more_pages_fail(self):
        for listing in ({'files': [{'id': 'a'}, {'id': 'b'}]},
                        {'files': [{'id': 'a'}], 'nextPageToken': 'more'}):
            with self.subTest(listing=listing):
                self.files.list.return_value.execute.return_value = listing
                with self.assertRaisesRegex(uploader.UploadError, 'ambiguous'):
                    self.upload()
        self.files.create.assert_not_called()

    def test_missing_or_wrong_remote_checksum_fails_for_upload_and_retry(self):
        for existing in (False, True):
            for checksum in (None, '', 'wrong'):
                with self.subTest(existing=existing, checksum=checksum):
                    remote = {'id': 'remote', 'md5Checksum': checksum}
                    self.files.list.return_value.execute.return_value = {
                        'files': [remote] if existing else []}
                    self.files.create.return_value.execute.return_value = remote
                    with self.assertRaisesRegex(uploader.UploadError, 'checksum'):
                        self.upload()

    def test_missing_id_is_not_success(self):
        self.files.create.return_value.execute.return_value = {'md5Checksum': self.md5}
        with self.assertRaises(uploader.UploadError):
            self.upload()

    def test_invalid_files_fail_before_drive_or_media_calls(self):
        empty = Path(self.temp.name) / 'empty'
        empty.touch()
        fifo = Path(self.temp.name) / 'fifo'
        os.mkfifo(fifo)
        for path in (empty, fifo, Path(self.temp.name), self.path / 'missing'):
            with self.subTest(path=path):
                with self.assertRaises(uploader.UploadError):
                    uploader.upload_file(self.service, self.media, path, 'parent')
        self.service.files.assert_not_called()
        self.media.assert_not_called()

    def test_check_mode_validates_without_service_or_media(self):
        result = uploader.upload_file(None, None, self.path, 'parent', check_mode=True)
        self.assertFalse(result['changed'])
        self.assertTrue(result['would_upload'])
        self.path.write_bytes(b'')
        with self.assertRaises(uploader.UploadError):
            uploader.upload_file(None, None, self.path, 'parent', check_mode=True)

    def run_main(self, check_mode=True, google_modules=None):
        module = Mock(check_mode=check_mode)
        module.params = dict(service_account_credentials='SECRET', folder_id='parent',
                             file_path=str(self.path), file_name_on_drive=None,
                             mime_type='application/octet-stream')
        basic = types.ModuleType('ansible.module_utils.basic')
        basic.AnsibleModule = Mock(return_value=module)
        modules = {'ansible.module_utils.basic': basic,
                   'google.oauth2.service_account': None}
        modules.update(google_modules or {})
        with patch.dict(sys.modules, modules):
            uploader.main()
        return module, basic.AnsibleModule

    def test_ansible_check_mode_and_sensitive_arguments(self):
        module, factory = self.run_main()
        module.fail_json.assert_not_called()
        self.assertTrue(module.exit_json.call_args.kwargs['would_upload'])
        args = factory.call_args.kwargs
        self.assertTrue(args['supports_check_mode'])
        for name in ('service_account_credentials', 'folder_id', 'file_path',
                     'file_name_on_drive'):
            self.assertTrue(args['argument_spec'][name]['no_log'])

    def test_main_does_not_expose_dependency_error_body(self):
        module, _ = self.run_main(check_mode=False)
        module.fail_json.assert_called_once_with(
            msg='Google Drive upload failed; no verified success.')
        module.exit_json.assert_not_called()

    def test_main_does_not_expose_api_credentials_or_error_body(self):
        credentials = types.ModuleType('google.oauth2.service_account')
        credentials.Credentials = Mock()
        discovery = types.ModuleType('googleapiclient.discovery')
        discovery.build = Mock(return_value=self.service)
        http = types.ModuleType('googleapiclient.http')
        http.MediaFileUpload = self.media
        self.files.list.return_value.execute.side_effect = RuntimeError(
            'SECRET credential and raw response body')
        module, _ = self.run_main(check_mode=False, google_modules={
            'google.oauth2.service_account': credentials,
            'googleapiclient.discovery': discovery,
            'googleapiclient.http': http,
        })
        module.fail_json.assert_called_once_with(
            msg='Google Drive upload failed; no verified success.')
        module.exit_json.assert_not_called()
        self.files.create.assert_not_called()


if __name__ == '__main__':
    unittest.main()
