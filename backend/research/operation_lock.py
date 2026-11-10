"""Process-scoped exclusion for local model work; never unlink the lock inode."""
from contextlib import contextmanager
import fcntl

from backend.settings import ARTIFACTS

LOCK_PATH = ARTIFACTS / 'research' / 'model-operation.lock'


class OperationBusyError(RuntimeError):
    pass


@contextmanager
def model_operation(path=None):
    """Acquire immediately or fail, and release even after an operation raises.

    The kernel also releases the lock on process exit, including cancellation.
    All callers must use the same path; this is a local-machine advisory lock.
    """
    target = path or LOCK_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('a+') as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise OperationBusyError('Another local model operation is active. Wait for the app or command-line job to finish before starting another.') from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
