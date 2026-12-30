# Samba4 AD DC — Quick Reference

Use the [setup guide](README-SAMBA4-ADDC.md) to deploy and the
[checklist](SAMBA4-DEPLOYMENT-CHECKLIST.md) to verify. Routine user and group
changes are managed by [Ring 0a identity lifecycle](../05-ring0a-automated.md#4-continuous-identity-configuration),
not by rerunning domain bootstrap.

## Health checks

Run service checks on the AD DC. Replace domain, realm and address
placeholders before running client checks:

| Check | Command |
| --- | --- |
| Service | `systemctl status samba` |
| Recent service logs | `journalctl -u samba -n 100` |
| Installed distro package version | `samba --version` |
| AD locator record | `dig @<dc-ip> _ldap._tcp.<dns-domain> SRV` |
| Kerberos ticket | `kinit administrator@<REALM>` and then `klist` |

## Troubleshooting

- **Package installation:** Inspect the Ansible apt failure and access to the Ubuntu 24.04 repositories. The playbook ensures packages are present; it is not an upgrade procedure. See [package version and maintenance](README-SAMBA4-ADDC.md#package-version-and-maintenance).
- **Provisioning:** If the domain is already provisioned, investigate its state before retrying. Do not remove the existing AD database or re-provision to recover a failed check.
- **DNS/Kerberos/LDAP:** See the [setup guide's troubleshooting section](README-SAMBA4-ADDC.md#troubleshooting).
