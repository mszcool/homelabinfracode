# Samba4 AD DC — Deployment Checklist

Use with the [setup guide](README-SAMBA4-ADDC.md#quick-start). This is a
sign-off checklist, not a standalone runbook.

## Before deployment

- [ ] The selected Ring 0 workspace, tfvars, inventory overlay, Incus project and 1Password vault all belong to the intended environment.
- [ ] The VM image is based on Ubuntu 24.04 LTS and the plan shows the expected remote, sizing, network and MAC. The entire plan was reviewed.
- [ ] The Ring 0a DHCP reservation matches the VM's MAC and the AD DC address in inventory.
- [ ] The VM has the expected IP; SSH access, DNS forwarders and time synchronization are available.
- [ ] This is a new domain deployment, not a replica join or recovery. The authorized Ring 0 playbook completed without failed or unreachable hosts.

## Post-deployment verification

Run the [verification in the setup guide](README-SAMBA4-ADDC.md#post-deployment-verification)
on the intended DC and from a client that uses its DNS.

- [ ] The `samba` service is active. Record `samba --version` for the deployed Ubuntu 24.04 package; see [package version and maintenance](README-SAMBA4-ADDC.md#package-version-and-maintenance).
- [ ] AD DNS returns the expected A record and LDAP and Kerberos SRV records.
- [ ] Kerberos issues a ticket for the intended realm and LDAP root DSE responds.
- [ ] An authenticated SMB client can list the domain shares, including `netlogon` and `sysvol`.
- [ ] Recovery ownership and backup verification are recorded before relying on the DC for other services.

## Common issues and quick fixes

- **Package installation fails:** Check the Ansible error, Ubuntu release and access to its configured package repositories. Do not turn a failed install into a bulk upgrade.
- **DNS or Kerberos fails:** Check service status, AD DNS, client resolver configuration and clock synchronization. See [troubleshooting](README-SAMBA4-ADDC.md#troubleshooting).
- **The VM cannot be reached:** Recheck the selected Incus project, NIC, MAC and DHCP reservation before retrying Samba setup.
