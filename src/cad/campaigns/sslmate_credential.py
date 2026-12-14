"""Prepare a private curl configuration without exposing an API key in argv.

This utility does not enable authenticated collection. Callers must explicitly
bind the configuration to the recorded action and audit the execution before
using it in a campaign.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path


def validate_private_curl_config(path: Path) -> None:
    """Reject unsafe files or options without returning the credential."""
    _read_private_curl_token(path)


def _read_private_curl_token(path: Path) -> bytes:
    """Read a token for the execution guard; never log or serialize it."""
    path = Path(path)
    parent = path.parent.stat(follow_symlinks=False)
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
            or stat.S_IMODE(parent.st_mode) & 0o077):
        raise ValueError("credential directory must be private and owned by the current user")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > 400):
            raise ValueError("credential file must be private and exclusively owned")
        data = source.read(401)
    match = re.fullmatch(rb'header = "Authorization: Bearer ([A-Za-z0-9_-]{16,256})"\n', data)
    if not match:
        raise ValueError("credential file must contain exactly one authorization header")
    return match.group(1)


def write_private_curl_config(path: Path, token: str) -> None:
    """Create one credential file; never replace an existing file or symlink."""
    path = Path(path)
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_-]{16,256}", token):
        raise ValueError("invalid credential format")
    parent = path.parent.stat()
    if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.getuid()
            or stat.S_IMODE(parent.st_mode) & 0o077):
        raise ValueError("credential directory must be private and owned by the current user")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(path, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="ascii") as output:
            output.write(f'header = "Authorization: Bearer {token}"\n')
            output.flush()
            os.fsync(output.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise

