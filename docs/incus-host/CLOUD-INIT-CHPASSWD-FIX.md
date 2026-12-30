# Cloud-init Password Configuration in the Incus VM Module

The [Terraform VM module](../../terraform/modules/vm/locals.tf) writes `cloud-init.user-data` for image-based VMs. If a password hash is supplied, the module uses `chpasswd.users` rather than `users[].passwd`. This is already implemented; no manual cloud-init patch is required.

The generated user data follows this structure (the hash is a placeholder):

```yaml
ssh_pwauth: false
users:
  - name: vmadmin
    shell: /bin/bash
    lock_passwd: false
chpasswd:
  expire: false
  users:
    - name: vmadmin
      password: "<password-hash>"
```

The password applies to the configured local user, not necessarily `root`. SSH remains key-only: the module also writes an sshd configuration snippet disabling password and keyboard-interactive authentication. Without a hash the module omits `chpasswd`; ISO-based VMs do not receive this user data.

Keep password hashes out of Git. See [yescrypt password hashing](YESCRYPT-HASHING.md) for background and the [cloud-init Set Passwords module](https://docs.cloud-init.io/en/latest/reference/modules.html#set-passwords) for the upstream schema.

**Historical context:** The earlier `users[].passwd` approach did not reliably set yescrypt passwords. The example above describes its replacement, not the former workaround.
