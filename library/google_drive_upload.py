#!/usr/bin/env python3.10

from ansible.module_utils.basic import AnsibleModule
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from google.auth.transport.requests import Request
from google.oauth2.service_account import Credentials

def main():
    module = AnsibleModule(
        argument_spec=dict(
            service_account_credentials=dict(required=True, type='str'),
            folder_id=dict(required=True, type='str'),
            file_path=dict(required=True, type='str'),
            file_name_on_drive=dict(required=False, type='str'),
            mime_type=dict(required=False, type='str', default='application/octet-stream')
        )
    )

    # Lấy các tham số từ module
    service_account_credentials = module.params['service_account_credentials']
    folder_id = module.params['folder_id']
    file_path = module.params['file_path']
    file_name_on_drive = module.params['file_name_on_drive'] or module.params['file_path'].split('/')[-1]  # Tên file mặc định là tên file gốc
    mime_type = module.params['mime_type']

    # Xác thực và tạo dịch vụ
    creds = Credentials.from_service_account_file(
        service_account_credentials, scopes=['https://www.googleapis.com/auth/drive']
    )
    service = build('drive', 'v3', credentials=creds)

    # Tạo metadata cho file
    file_metadata = {'name': file_name_on_drive, 'parents': [folder_id]}

    # Upload file
    media = MediaFileUpload(file_path, mimetype=mime_type, resumable=True)
    try:
        file = service.files().create(
            body=file_metadata,
            media_body=media,
            supportsAllDrives=True,
            fields='id'
        ).execute()
        module.exit_json(changed=True, msg=f"File '{file_name_on_drive}' uploaded successfully! File ID: {file.get('id')}")
    except HttpError as error:
        module.fail_json(msg=f"An error occurred: {error}")

if __name__ == '__main__':
    main()
