"""Windows byte-range ownership scoped to one resident state directory."""

# SPDX-License-Identifier: Apache-2.0
import errno
import os


class ResidentBusy(RuntimeError):
    """Another process already owns this resident profile."""


def acquire_lease(path):
    if os.name != "nt":
        raise OSError("Resident Runtime ownership requires Windows")
    import msvcrt

    handle = path.open("a+b")
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError as error:
        handle.close()
        if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
            raise ResidentBusy("The resident profile is already owned") from error
        raise
    return handle
