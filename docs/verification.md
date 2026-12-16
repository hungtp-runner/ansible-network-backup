# Verification evidence

## Checks exercised in this revision

Local run on 2026-12-16: 23 unit tests passed; full-playbook syntax passed;
tagged offline play completed with `failed=0`, `unreachable=0`, `rescued=3`.
The three rescues deliberately exercise transfer, empty-artifact and unsafe
sidecar rejection. No network devices or remote destinations were contacted.

- Python 3.12 unittest suite for report classification, exact retention scoping,
  checksum validation, Drive retry lookup/ambiguity and check-mode behavior.
- Ansible 10.7.0 / Core 2.17.14 syntax check of the full live playbook with its
  packaged network collections installed.
- Real localhost Ansible execution of the publish and summary roles using
  temporary synthetic files and no live transfers.
- Empty artifacts fail validation; the offline test deliberately rescues that
  expected assertion. A failing local SFTP adapter tests upload failure without
  reaching a file server. A rescued failure in test output is intentional.
- Retention excludes empty files from its quota and rejects a directory at a
  checksum-sidecar path before deleting any old artifact; sentinel files survive.
- Tagged offline execution checks role inclusion under play tags; unattempted
  inventory hosts do not become false unreachable entries.
- A device-only limit is rejected before any device connection if controller
  initialization was excluded, even when a run ID was supplied manually.

Run the README commands to reproduce these checks. The workflow configuration
does not itself establish that GitHub Actions has run successfully.

## Not verified by offline checks

Device reachability, login/enable permissions, exact controller firmware output,
Unix SFTP configuration, Google folder access/quota, Slack delivery, backup
freshness, decrypted archive structure and restoration all require lab testing.
A nonempty artifact with a checksum is not proof that the device can be restored.

The Aruba network_cli connector in this dependency baseline is deprecated;
future collection upgrades may require a different connection adapter. Version
pins document the tested baseline rather than current vendor support.

Before recording live evidence, capture a synthetic lab backup from each family,
verify enabled destinations and checksums, and perform a separate controlled
restore test. Record environment, date and sanitized outcomes here after actual
execution. Historical claims from an earlier README are not deployment evidence
for this revision.
