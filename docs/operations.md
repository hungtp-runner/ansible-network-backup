# Operational notes

## Request selection

Use a single device family per host. Tags preserve initialization and reporting
through the always tag. Include localhost in any host limit, and do not skip
always; the controller must generate run metadata and compute final outcomes.

By default, only capture is enabled after backup_live_enabled=true. Enable SFTP,
Drive and Slack independently. Prepare local paths, known_hosts, remote SFTP
directories and Google folder access before attempting a live run.

## Failure handling

Each attempted host starts as failed. The role records its current stage:
preflight, capture, artifact, sftp, drive or retention. Success is written only
at the end. Check hostvars/role output for backup_failure_stage when investigating.
A final assertion after the summary makes backup failures produce nonzero exit
status even when per-host rescue allowed other devices to continue.

An explicit network-unreachable result is distinct from missing output, a failed
command or an absent UniFi auto-backup. The latter cases are failures. Failure
during a required transfer prevents retention for that host; preserve the local
artifact and inspect the failed destination.

If Google acknowledged an upload but the response was lost, retry lookup can
recognize the same name/folder/SHA256 and verify MD5 before skipping creation.
Ambiguous duplicate candidates fail rather than choosing an arbitrary object.
Do not run concurrent jobs for the same device: there is no distributed lock.

SFTP may leave a partially uploaded remote object if a transfer fails. The next
attempt sends the same run filename again; sidecars are useful for manual
verification but the runner does not verify remote bytes independently.

## Retention and restore

Retention is per artifact/run, not per calendar day. It keeps the configured
number of recognized local backups for the current host. This revision does not
prune remote SFTP or Google Drive storage. Plan remote retention separately.

UniFi artifacts are copied as binary .unf files. Do not assume they are ordinary
ZIP or tar archives; test restoration using a compatible UniFi controller.
Raw Cisco/Aruba text output is retained without automatically deleting headers.
Keep secure restore procedures and suitable controller/software versions.

There is no automated restore task or backup-age SLA check in this repository.
