"""First-boot settings for the preview server."""


def user_data() -> str:
    """Cloud-init script: key-only SSH, and rsync for copying the project over."""
    return "\n".join(
        [
            "#cloud-config",
            "ssh_pwauth: false",
            "package_update: true",
            "packages:",
            "  - rsync",
            "",
        ]
    )
