# Security boundaries

Network configuration backups can contain passwords, keys and internal topology.
Keep artifacts outside Git and restrict controller directories/files to 0700/0600.
Local artifacts and SFTP transfers are not application-level encrypted archives;
there is no automatic claim of encryption at rest on the file server or Drive.

Use a dedicated lab inventory and scoped device, SFTP and Drive accounts. Keep
credentials outside Git using an ignored local file, protected environment or
Ansible Vault. Never commit plaintext Vault passwords, service-account JSON,
SSH private keys, webhook URLs or real configuration exports. Ignore patterns
reduce accidents; they do not validate that content is safe to publish.

SSH/SFTP host-key checking stays enabled. Populate known_hosts deliberately.
SFTP uses key authentication, BatchMode and an argument list. Do not weaken
host-key checking or embed passwords in a shell command to make a run pass.

The Drive adapter requests https://www.googleapis.com/auth/drive and uses the
service account's actual folder permissions. Restrict it to the intended backup
destination. Upload tasks hide credentials/IDs, and failures do not print raw
Google API errors. SHA256 app properties support retry lookup; remote MD5 is
used for byte-integrity comparison, not as a cryptographic authentication method.

Slack Incoming Webhook URLs are credentials. Notification tasks suppress their
arguments/results. Reports contain host identifiers but no configuration bodies;
channel access and retention policies must suit those identifiers.

The uploader's lookup and creation are not a transaction. Concurrent jobs can
still create duplicates. Serialize runs for a device and inspect duplicate
candidates instead of deleting objects automatically.

This repository has offline regression evidence, not a production security
assessment. Report issues privately using sanitized examples; never include
credentials, device configs or personal information in a public issue.
