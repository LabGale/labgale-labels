"""Anonymous inherited pipes: no health-data files, ports or argv values."""

import os
import sys
import threading
from queue import Empty, Queue

from .contract import MAX_BYTES, LabelJob


def _inherited_fd(number):
    if sys.platform != "win32":
        return number
    # A Windows GUI build has sys.stdin/stdout=None. Use the inherited OS handles.
    import ctypes
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.argtypes = [ctypes.c_ulong]
    kernel.GetStdHandle.restype = ctypes.c_void_p
    handle = kernel.GetStdHandle(-10 if number == 0 else -11)
    if handle in (None, ctypes.c_void_p(-1).value):
        raise OSError("Missing inherited pipe")
    mode = (os.O_RDONLY if number == 0 else os.O_WRONLY) | os.O_BINARY
    return msvcrt.open_osfhandle(handle, mode)


def acknowledge_job(job: LabelJob | None = None):
    if job is None or os.environ.get("LABGALE_LABELS_PROTOCOL_ACK") != "1":
        response = b"LABGALE_LABELS_JOB_OK\n"
    else:
        response = f"LABGALE_LABELS_JOB_OK {job.schema_version} {job.job_id}\n".encode("ascii")
    os.write(_inherited_fd(1), response)


def receive_job(timeout=15):
    result = Queue(maxsize=1)

    def worker():
        try:
            fd = _inherited_fd(0)
            chunks, size = [], 0
            while True:
                chunk = os.read(fd, min(65536, MAX_BYTES + 1 - size))
                if not chunk:
                    result.put((LabelJob.from_bytes(b"".join(chunks)), None))
                    return
                chunks.append(chunk)
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("Lavoro troppo grande")
        except OSError, ValueError:
            result.put((None, ValueError("Impossibile leggere il lavoro da LabGale")))

    threading.Thread(target=worker, daemon=True).start()
    try:
        job, error = result.get(timeout=timeout)
    except Empty:
        raise ValueError("Invio lavoro non completato entro il tempo previsto") from None
    if error:
        raise error
    return job
