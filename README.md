# Ansible Network Device Backup Automation

> Automated multi-vendor network device configuration backup with Google Drive off-site storage — built for production use across 50+ devices and 3 office sites.

[![Ansible](https://img.shields.io/badge/Ansible-2.15-EE0000?logo=ansible&logoColor=white)](https://docs.ansible.com/)
[![Python](https://img.shields.io/badge/Python-3.10-3776AB?logo=python&logoColor=white)](https://python.org)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## The Problem

Managing configuration backups for **50+ network devices** across **3 office sites** from **4 different vendors** was a painful manual process:

- SSH into each device individually
- Run vendor-specific export commands
- Save and rename files with timestamps
- Upload to file server and off-site storage
- Repeat 50+ times...

This took **2+ hours per session** and was often skipped, leaving the team without recent backups when incidents occurred.

## The Solution

An Ansible-based automation that:

- Backs up all device configs in **~10 minutes** via a single command
- Supports **4 vendor platforms** with vendor-specific roles
- Uploads backups to both a **local file server** (SFTP) and **Google Drive** (off-site)
- Runs **daily at 03:00 AM** via cron with zero human intervention
- Encrypts all credentials using **Ansible Vault + GPG**

## Architecture

```
┌──────────────┐      SSH / HTTPS        ┌────────────────────────┐
│              │ ─────────────────────►  │    Network Devices     │
│   Ansible    │                         │                        │
│   Control    │   1. Connect            │  ┌─ Cisco IOS (SSH)    │
│   Node       │   2. Pull config        │  ├─ Cisco NX-OS (SSH)  │
│              │   3. Save locally       │  ├─ Aruba WLC (SSH)    │
│  (Ubuntu)    │                         │  └─ UniFi (SSH)        │
└──────┬───────┘                         └────────────────────────┘
       │                                    50+ devices × 3 sites
       │
       ├──►  Local file server (SFTP)
       │     Timestamped config files
       │
       └──►  Google Drive (API)
             Per-device folders via custom Ansible module
```

## Supported Devices

| Device Type | Platform | Connection | Backup Method |
|---|---|---|---|
| Core / Access Switches | Cisco IOS | `network_cli` (SSH) | `ios_config backup` |
| Data Center Switches | Cisco NX-OS | `network_cli` (SSH) | `nxos_config backup` |
| Wireless Controllers | Aruba | `network_cli` (SSH) | CLI export |
| Wireless Controllers | Ubiquiti UniFi | SSH | Fetch auto-backup file from controller filesystem |

## Project Structure

```
ansible-network-backup/
│
├── ansible.cfg                          # Ansible configuration
├── .vault_pass.gpg                      # GPG-encrypted vault password (safe to commit)
├── .gitignore
│
├── library/                             # Custom Ansible modules
│   └── google_drive_upload.py           # Google Drive upload via Service Account
│
├── group_vars/
│   ├── all/
│   │   ├── main.yml                     # Global: backup paths, GDrive service account path
│   │   └── vault                        # Encrypted: shared secrets
│   ├── site_a/main.yml                  # Site-specific variables
│   ├── site_b/main.yml
│   ├── site_c/main.yml
│   ├── switch_catalyst/main.yml         # Connection: ansible_network_os, connection type
│   ├── switch_core/
│   │   ├── main.yml                     # Core switch specific vars
│   │   └── vault                        # Encrypted: SSH credentials
│   ├── switch_access/
│   │   ├── main.yml
│   │   └── vault                        # Encrypted: SSH credentials
│   ├── switch_nexus/main.yml
│   ├── wlc_aruba/main.yml
│   └── wlc_unifi_controller/
│       ├── main.yml                     # Controller URL, backup paths
│       └── vault                        # Encrypted: UniFi credentials
│
├── host_vars/                           # Per-host variables (Google Drive folder IDs)
│   ├── 10.0.1.1.yml                     # folder_id, device_name for each host
│   ├── 10.0.1.2.yml
│   ├── 10.0.2.1.yml
│   └── ...
│
├── inventory/
│   ├── site_a.yml                       # Host IPs & group structure only (no app data)
│   ├── site_b.yml
│   └── site_c.yml
│
├── playbook-backup-config.yml           # Main playbook
│
└── roles/
    └── backup-config/
        ├── switch-catalyst/
        │   └── tasks/main.yml           # Cisco IOS backup logic
        ├── switch-nexus/
        │   └── tasks/main.yml           # Cisco NX-OS backup logic
        ├── wlc-aruba/
        │   └── tasks/main.yml           # Aruba WLC backup logic
        └── wlc-unifi-controller/
            └── tasks/main.yml           # UniFi Controller backup logic
```

### Design Decision: `host_vars/` for Google Drive Folder IDs

Each device's Google Drive `folder_id` is stored in `host_vars/<ip>.yml` rather than in inventory files. This cleanly separates **infrastructure data** (IPs, group membership) in `inventory/` from **application data** (GDrive folder IDs, device labels) in `host_vars/`. Benefits:

- Inventory files stay clean and focused on network topology
- Adding/changing a folder ID doesn't touch the inventory
- Each host's metadata is self-contained in one small file
- Ansible automatically merges `host_vars/` into the host at runtime — no extra config needed

## How It Works

### Backup Flow (per device)

```
Connect to device (SSH/API)
    │
    ▼
Pull running configuration
    │
    ▼
Save to local backup directory
(with timestamp: hostname-running-config-YYYYMMDD)
    │
    ▼
Clean up old backups (keep latest 3)
    │
    ▼
Upload to file server via SFTP
    │
    ▼
Upload to Google Drive via custom module
(per-device folder using folder_id)
    │
    ▼
Done ✓
```

### Example: Cisco IOS Backup Role

```yaml
# roles/backup-config/switch-catalyst/tasks/main.yml

# 1. Backup running configuration
- name: Backup Cisco IOS config
  ios_config:
    backup: yes
    backup_options:
      filename: "{{ inventory_hostname }}-running-config-{{ date }}"
      dir_path: "{{ local_backup_folder }}"
  register: backup_result

# 2. Clean config output for restore compatibility
- name: Remove headers before "! Last configuration"
  delegate_to: localhost
  replace:
    path: "{{ local_backup_folder }}/{{ inventory_hostname }}-running-config-{{ date }}"
    before: '!\n! Last configuration'
    regexp: '^(.+)$'
    replace: ''
  when: backup_result is success

# 3. Upload to file server
- name: Upload to file server via SFTP
  delegate_to: localhost
  command: "sftp -b - {{ sftp_user }}@{{ sftp_server }}"
  args:
    stdin: |
      put {{ local_backup_folder }}/{{ inventory_hostname }}-running-config-{{ date }} {{ remote_backup_path }}/
  register: sftp_result
  failed_when: sftp_result.rc != 0
  when: backup_result is success

# 4. Upload to Google Drive
- name: Upload backup to Google Drive
  delegate_to: localhost
  google_drive_upload:
    service_account_credentials: "{{ service_account_credentials }}"
    folder_id: "{{ folder_id }}"
    file_path: "{{ local_backup_folder }}/{{ inventory_hostname }}-running-config-{{ date }}"
    file_name_on_drive: "{{ inventory_hostname }}-running-config-{{ date }}"
    mime_type: text/plain
  register: gdrive_result
  retries: 2
  delay: 10
  until: gdrive_result is success
  when: backup_result is success

# 5. Retain only the 3 most recent local backups
- name: Get backup files list
  delegate_to: localhost
  find:
    paths: "{{ local_backup_folder }}"
    file_type: file
  register: backup_files
  when: backup_result is success

- name: Remove old backups (keep latest 3)
  delegate_to: localhost
  file:
    path: "{{ item.path }}"
    state: absent
  loop: "{{ (backup_files.files | sort(attribute='mtime', reverse=true))[3:] }}"
  when: backup_result is success
```

### Custom Module: `google_drive_upload`

A custom Ansible module that uploads files to Google Drive using a Service Account:

```python
# library/google_drive_upload.py

from ansible.module_utils.basic import AnsibleModule
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError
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

    creds = Credentials.from_service_account_file(
        module.params['service_account_credentials'],
        scopes=['https://www.googleapis.com/auth/drive']
    )
    service = build('drive', 'v3', credentials=creds)

    file_name = module.params['file_name_on_drive'] or module.params['file_path'].split('/')[-1]
    file_metadata = {'name': file_name, 'parents': [module.params['folder_id']]}
    media = MediaFileUpload(module.params['file_path'], mimetype=module.params['mime_type'], resumable=True)

    try:
        result = service.files().create(
            body=file_metadata, media_body=media, supportsAllDrives=True, fields='id'
        ).execute()
        module.exit_json(changed=True, msg=f"Uploaded '{file_name}' — File ID: {result.get('id')}")
    except HttpError as error:
        module.fail_json(msg=f"Upload failed: {error}")

if __name__ == '__main__':
    main()
```

## Secrets Management: SSH Keys + Ansible Vault + GPG

All devices (including UniFi Controller) authenticate via **SSH key** (`~/.ssh/network_backup_key`). The only secret stored in Ansible Vault is:
- `ansible_become_password` — Cisco IOS enable password (entered after SSH key login)

The vault password itself is protected with GPG:

```
.vault_pass.gpg ──► GPG decrypt ──► .vault_pass ──► unlocks vault files
(in Git, safe)       (your key)      (plaintext)     (group_vars/*/vault)
                                     ⚠️ .gitignore    ✅ encrypted in Git
```

```bash
# Decrypt vault password
gpg --decrypt .vault_pass.gpg > .vault_pass

# Edit encrypted credentials
ansible-vault edit group_vars/switch_core/vault

# Clean up after use
rm -f .vault_pass
```

## Usage

### Run Backup

```bash
# Single site
ansible-playbook -i inventory/site_a.yml playbook-backup-config.yml

# All sites
ansible-playbook \
  -i inventory/site_a.yml \
  -i inventory/site_b.yml \
  -i inventory/site_c.yml \
  playbook-backup-config.yml

# Specific device type only
ansible-playbook -i inventory/site_a.yml playbook-backup-config.yml --tags switch-catalyst

# Specific host only
ansible-playbook -i inventory/site_a.yml playbook-backup-config.yml --limit 10.0.1.1

# Dry run (validate without changes)
ansible-playbook -i inventory/site_a.yml playbook-backup-config.yml --check --diff
```

### Automated Scheduling (Cron)

```cron
# Daily backup at 03:00 AM — decrypt vault, run all sites, clean up
0 3 * * * cd /path/to/ansible-network-backup \
  && gpg --batch --yes --decrypt .vault_pass.gpg > .vault_pass 2>/dev/null \
  && ansible-playbook \
       -i inventory/site_a.yml \
       -i inventory/site_b.yml \
       -i inventory/site_c.yml \
       playbook-backup-config.yml \
       >> /var/log/network-backup.log 2>&1 ; \
  rm -f .vault_pass
```

## Results

| Metric | Before (Manual) | After (Automated) |
|---|---|---|
| Backup time | 2+ hours | ~10 minutes |
| Frequency | Weekly (often skipped) | Daily at 03:00 AM |
| Device coverage | ~30 (inconsistent) | 50+ (100%) |
| Off-site backup | None | Google Drive (automated) |
| Failure detection | Next incident | Immediate (logs + alerts) |
| Config file cleanup | Manual | Auto-retain latest 3 |

## Prerequisites

| Tool | Version | Purpose |
|---|---|---|
| Ubuntu | 22.04 LTS | Control node OS |
| Python | 3.10 | Ansible runtime + Google API client |
| Ansible Core | 2.15.6 | Automation engine |
| GPG | Latest | Vault password encryption |
| Google Service Account | — | Drive API authentication |

### Required Ansible Collections

```bash
ansible-galaxy collection install cisco.ios cisco.nxos community.general
```

### Required Python Packages

```bash
pip install ansible-core==2.15.6 google-api-python-client google-auth
```

## Lessons Learned

1. **Start with one vendor, iterate.** I began with Cisco IOS only, then added NX-OS, Aruba, and UniFi one at a time over several months.

2. **Backup first, clean up after.** An earlier version deleted old files before creating new backups — risky if the backup step fails. Now cleanup only runs after a successful backup.

3. **`ignore_errors: true` is dangerous.** Initially used on the entire playbook, masking real failures. Replaced with `ignore_unreachable: true` and per-task error handling.

4. **Custom modules belong in `library/`, not system packages.** Placing the Google Drive module in Ansible's site-packages meant it was lost on every upgrade. The `library/` directory is version-controlled and portable.

5. **Encrypt secrets properly.** Vault password protected by GPG means team members can be added/removed without changing the vault password itself.

6. **Separate infrastructure data from application data.** Initially `folder_id` (Google Drive) was hardcoded in inventory files alongside IPs. Moving it to `host_vars/` made both inventory and folder mappings easier to maintain independently.

## Future Improvements

- [ ] Add Slack/Teams notification on backup failure
- [ ] Implement backup diff detection (alert when config changes)
- [ ] Add backup verification (download from GDrive and compare checksums)
- [ ] Containerize the control node for easier deployment

## License

This project is open source under the [MIT License](LICENSE).

---

> **Note:** This repository is a sanitized version of a production tool I built and maintain at my company. All IP addresses, hostnames, credentials, and company-specific details have been replaced with example values. The architecture, logic, and code patterns are authentic.
