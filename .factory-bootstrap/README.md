# .factory-bootstrap

Managed: `lock.json` (the factory pin, overwritten by the installer).
Your settings: `config.json` (preserved), `hooks/` (setup-vm as root on the VM, setup-worktree in each checkout; generated once when the stack is recognized, then yours and the factory's) and `checks.sh` (generated once from the project, then yours; copied to `factory/checks.sh` on the VM, which refuses jobs while it is still a placeholder).
The bootstrap version is the commit after `uses:` in `.github/workflows/factory.yml`.
