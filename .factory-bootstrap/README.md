# .factory-bootstrap

Managed: `lock.json` (factory and skills pins, overwritten by the installer).
Your settings: `config.json` (preserved) and `checks.sh` (generated once from the project, then yours; copied to `factory/checks.sh` on the VM, which refuses jobs while it is still a placeholder).
The bootstrap version is the commit after `uses:` in `.github/workflows/factory-*.yml`.
