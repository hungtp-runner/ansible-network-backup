# Security Policy

## Credential Management

This project handles network device credentials and cloud service accounts. All secrets are encrypted and never stored in plaintext in the repository.

### Ansible Vault

Sensitive variables (e.g., `ansible_become_password`) are stored in encrypted `vault` files within `group_vars/`:

```
group_vars/
├── switch_core/vault       # Encrypted SSH credentials
├── switch_access/vault     # Encrypted SSH credentials
└── wlc_unifi_controller/vault  # Encrypted UniFi credentials
```

Vault files are encrypted with `ansible-vault` and safe to commit. Never store plaintext credentials in `main.yml` or inventory files.

### Vault Password Protection (GPG)

The vault password itself is encrypted with GPG:

```
.vault_pass.gpg   ← committed to Git (safe)
.vault_pass       ← plaintext, generated at runtime, NEVER committed
```

`.vault_pass` is listed in `.gitignore`. Always remove it after use:

```bash
gpg --decrypt .vault_pass.gpg > .vault_pass
# ... run playbook ...
rm -f .vault_pass
```

### SSH Authentication

All network devices authenticate via SSH key (`~/.ssh/network_backup_key`). Password-based SSH is not used. The only password stored in vault is the Cisco IOS enable password (`ansible_become_password`).

### Google Drive Service Account

The Google Drive service account credentials JSON file is referenced by path at runtime and is **not** committed to this repository. Grant the service account only the `drive.file` scope — do not use full Drive access.

## Files That Must Never Be Committed

| File / Pattern | Reason |
|---|---|
| `.vault_pass` | Plaintext vault password |
| `*.json` (service account) | Google Drive API credentials |
| `~/.ssh/network_backup_key` | SSH private key |
| Any plaintext password | All secrets must go through Vault |

These are enforced via `.gitignore`.

## Repository Notice

This repository is a sanitized portfolio version. All real IP addresses, hostnames, folder IDs, and company-specific details have been replaced with example values. No production credentials or internal network topology are present.

## Reporting a Security Issue

If you discover a security vulnerability, please contact the maintainer directly at **hungtrph@gmail.com**.

Do **NOT** open a public GitHub issue for security vulnerabilities — public issues are visible to everyone and may expose the vulnerability before a fix is available.
