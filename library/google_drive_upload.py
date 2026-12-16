#!/usr/bin/env python3

"""Upload backups with checksum verification and bounded retry deduplication."""

import hashlib
import os
import stat


class UploadError(Exception):
    """An error whose fixed message is safe to return to Ansible."""


def local_checksums(path):
    """Validate a regular, nonempty file and hash its bytes with bounded memory."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise UploadError('Local file must be a regular, nonempty file.')
        sha256 = hashlib.sha256()
        md5 = hashlib.md5()
        size = 0
        with open(path, 'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise UploadError('Local file must be a regular, nonempty file.')
            for chunk in iter(lambda: source.read(1024 * 1024), b''):
                size += len(chunk)
                sha256.update(chunk)
                md5.update(chunk)
        if not size:
            raise UploadError('Local file must be a regular, nonempty file.')
        return sha256.hexdigest(), md5.hexdigest()
    except (OSError, ValueError, TypeError):
        raise UploadError('Local file could not be read.') from None


def quote_query(value):
    """Quote a Drive query literal, escaping backslashes before apostrophes."""
    return "'" + value.replace('\\', '\\\\').replace("'", "\\'") + "'"


def verify_remote(remote, md5):
    if not remote.get('id') or remote.get('md5Checksum') != md5:
        raise UploadError('Remote file checksum is missing or does not match.')


def upload_file(service, media_factory, path, folder_id, name=None,
                mime_type='application/octet-stream', check_mode=False):
    sha256, md5 = local_checksums(path)
    name = name or os.path.basename(path)
    if check_mode:
        return dict(changed=False, would_upload=True,
                    msg='Local file validated; upload skipped in check mode.')

    query = (
        'trashed = false and {folder} in parents and name = {name} and '
        'appProperties has {{ key={key} and value={sha} }}'
    ).format(folder=quote_query(folder_id), name=quote_query(name),
             key=quote_query('sha256'), sha=quote_query(sha256))
    files = service.files()
    listing = files.list(
        q=query, pageSize=2, spaces='drive', supportsAllDrives=True,
        includeItemsFromAllDrives=True,
        fields='nextPageToken,files(id,md5Checksum)',
    ).execute()
    candidates = listing.get('files', [])
    if len(candidates) > 1 or listing.get('nextPageToken'):
        raise UploadError('Multiple matching remote files; upload is ambiguous.')
    if candidates:
        verify_remote(candidates[0], md5)
        return dict(changed=False, file_id=candidates[0]['id'],
                    msg='Existing remote file checksum verified.')

    remote = files.create(
        body=dict(name=name, parents=[folder_id], appProperties={'sha256': sha256}),
        media_body=media_factory(path, mimetype=mime_type, resumable=True),
        supportsAllDrives=True, fields='id,md5Checksum',
    ).execute()
    verify_remote(remote, md5)
    return dict(changed=True, file_id=remote['id'],
                msg='File uploaded and remote checksum verified.')


def main():
    from ansible.module_utils.basic import AnsibleModule

    module = AnsibleModule(
        argument_spec=dict(
            service_account_credentials=dict(required=True, type='str', no_log=True),
            folder_id=dict(required=True, type='str', no_log=True),
            file_path=dict(required=True, type='str', no_log=True),
            file_name_on_drive=dict(type='str', no_log=True),
            mime_type=dict(type='str', default='application/octet-stream'),
        ),
        supports_check_mode=True,
    )
    params = module.params
    try:
        # Validate before importing optional dependencies or authenticating.
        local_checksums(params['file_path'])
        if module.check_mode:
            result = upload_file(None, None, params['file_path'],
                                 params['folder_id'], check_mode=True)
        else:
            from google.oauth2.service_account import Credentials
            from googleapiclient.discovery import build
            from googleapiclient.http import MediaFileUpload

            credentials = Credentials.from_service_account_file(
                params['service_account_credentials'],
                scopes=['https://www.googleapis.com/auth/drive'],
            )
            service = build('drive', 'v3', credentials=credentials)
            result = upload_file(
                service, MediaFileUpload, params['file_path'], params['folder_id'],
                params['file_name_on_drive'], params['mime_type'],
            )
    except UploadError as error:
        module.fail_json(msg=str(error))
        return
    except Exception:
        module.fail_json(msg='Google Drive upload failed; no verified success.')
        return
    module.exit_json(**result)

if __name__ == '__main__':
    main()
