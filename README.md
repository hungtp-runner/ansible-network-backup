# Ansible Network Backup

Multi-platform configuration backup using Ansible, with optional SFTP and Google
Drive destinations and Slack reporting. The portfolio separates implemented code
from the checks that can be reproduced offline.

## Workflow

```mermaid
flowchart LR
  Inventory[Selected inventory and vendor tags] --> Capture[Capture device configuration]
  Capture --> Validate[Require regular nonempty artifact]
  Validate --> Hash[SHA256 sidecar and private permissions]
  Hash --> SFTP[Optional SFTP upload]
  SFTP --> Drive[Optional checksum-verified Drive upload]
  Drive --> Retain[Scoped per-device retention]
  Retain --> Status[Record outcome]
  Capture -->|Failure| Failed[Record failed or unreachable stage]
  Failed --> Report[Summary of attempted hosts]
  Status --> Report
  Report --> Slack[Optional Slack webhook]
  Report --> Exit[Nonzero run status on backup failures]
```

| Device family | Capture adapter |
| --- | --- |
| Cisco Catalyst / IOS | `cisco.ios.ios_config` backup |
| Cisco Nexus / NX-OS | `cisco.nxos.nxos_config` backup |
| Aruba wireless controller | `ansible.netcommon.cli_command`: show running-config |
| UniFi controller | Fetch latest existing `.unf` auto-backup through SSH |

UniFi fetches an existing artifact; it does not trigger a new backup or prove
that the controller's backup schedule is healthy.

## Reproduce offline checks

Use Python 3.12 and a virtual environment:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
python3 -m unittest discover -s tests -v
.venv/bin/ansible-playbook playbook-backup-config.yml --syntax-check
.venv/bin/ansible-playbook -i tests/inventory.yml tests/offline.yml --tags offline
```

Unit tests cover report/retention rules and the real Drive helper with a fake
API service. The offline playbook exercises the actual publish/summary roles
using synthetic files in an isolated temporary directory. It checks scoped
retention, checksums, empty-file rejection and an injected SFTP failure.
It disables actual SFTP, Drive and Slack access and cleans up its test directory.

CI runs the same offline checks. These results do not establish that a device
can be contacted or its configuration restored.

## Configure a lab run

Committed inventories and host variables are examples. Adapt them for a lab you
control, set an ignored local vars file, configure SSH keys/known_hosts, and review
permissions before enabling capture. Live operations are disabled by default.

```bash
.venv/bin/ansible-playbook -i inventory/site_a.yml playbook-backup-config.yml \
  -e @local/lab.yml -e backup_live_enabled=true
```

Use `--tags switch-catalyst`, `switch-nexus`, `wlc-aruba` or
`wlc-unifi-controller` for a device subset. Initialization/reporting carry
`always` tags. If using `--limit`, include `localhost` so those plays can run,
for example `--limit 'switch_catalyst:localhost'`. Do not skip `always`.
A host must belong to only one top-level device family.

This playbook deliberately rejects Ansible check mode for live backup runs.
Use syntax checks and the offline suite instead; check mode alone cannot prove
that a vendor module will avoid live device access.

| Setting | Default / purpose |
| --- | --- |
| backup_live_enabled | false; explicit opt-in to device capture |
| backup_upload_sftp | false; enable the configured file-server destination |
| backup_upload_drive | false; enable the configured Drive destination |
| slack_notify_enabled | false; enable summary delivery |
| backup_keep | 3 artifacts per device |
| local_backup_base / local_backup_folder | Private controller paths; defaults under repo backups/ |
| file_server_backup_folder | Existing remote SFTP directory; no whitespace or traversal |
| sftp_server / sftp_user | File-server endpoint and account |
| sftp_ssh_private_key_file | Controller key for batch-mode SFTP |
| service_account_credentials | Path to an uncommitted service-account JSON |
| folder_id | Destination folder per device, set in host_vars |
| slack_webhook_url | Vault value or SLACK_WEBHOOK_URL environment variable |

Enable each destination explicitly in local/lab.yml. A successful local-only
backup means only the configured local stages passed. It does not imply off-site
replication. Parent SFTP directories must already exist; host-key verification
is enforced, and the runner does not enroll host keys automatically.

Use a dedicated Shared Drive folder accessible to the service account for Drive
tests. Authentication/quota behavior depends on your Google Workspace setup.
The uploader currently requests the Drive scope; restrict the service account's
actual folder permissions accordingly. This adapter is independent of the
Google Workspace device automation projects.

## Outcome and retention rules

- Run IDs include UTC time and microseconds, preventing normal same-day overwrites.
- Each device is marked attempted before its first remote capture task.
- Capture, validation, enabled transfers and retention must complete before a
  device is marked successful. Errors keep the artifact for investigation.
- Explicit unreachable results are reported separately from ordinary failures.
  A missing UniFi artifact is a failure, not evidence of a network outage.
- Reports include attempted devices only; tagged-out inventory is not counted
  as unreachable.
- Retention considers only that device's recognized backup filenames in the
  configured directory, excluding empty captures. Other hosts, sidecars and
  unrelated files are not counted. A non-file checksum sidecar blocks pruning
  instead of allowing recursive deletion. Nonempty does not prove restorability.
- Drive retries look for the same folder, filename and SHA256 app property.
  Existing/new objects require a matching remote MD5 checksum before success.
  This reduces retry duplicates but is not atomic exactly-once upload.
- The SFTP task checks the transfer process exit status and sends a checksum
  sidecar. It does not independently read back a remote checksum.
- Slack failures do not turn backup failures into successes; persistent issues
  still produce a failed Ansible run.

## Layout and limitations

`roles/backup-config/` contains four capture adapters and a shared publish role.
`roles/notify-slack/` produces the report. `filter_plugins/` holds pure report
and retention rules; `library/google_drive_upload.py` is the Drive adapter.

See [verification](docs/verification.md), [operations](docs/operations.md) and
[security](SECURITY.md) for test evidence, run failures and credential boundaries.
The pinned Ansible baseline includes the deprecated community.network Aruba
connector; verify compatibility with your controller before adopting it.
This revision has no live-device, remote-transfer or restore-test evidence.
No device-count, time-saving or production uptime metric is asserted here.

## Author

Tran Phu Hung · [hungtp-runner](https://github.com/hungtp-runner)
