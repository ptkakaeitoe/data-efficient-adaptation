"""Lock behavior checked without model imports or live project artifacts."""
import subprocess
import sys

import pytest
from backend.research.operation_lock import OperationBusyError, model_operation


def test_nested_lock_rejects_and_releases(tmp_path):
    path = tmp_path / 'operation.lock'
    with model_operation(path):
        with pytest.raises(OperationBusyError, match='Another local model operation'):
            with model_operation(path):
                pytest.fail('Concurrent operation entered')
    with model_operation(path):
        pass


def test_lock_releases_after_exception(tmp_path):
    path = tmp_path / 'operation.lock'
    with pytest.raises(ValueError):
        with model_operation(path):
            raise ValueError('operation failed')
    with model_operation(path):
        pass


def test_lock_excludes_separate_process(tmp_path):
    path = tmp_path / 'operation.lock'
    code = '''
import sys
from pathlib import Path
from backend.research.operation_lock import model_operation, OperationBusyError
try:
    with model_operation(Path(sys.argv[1])):
        pass
except OperationBusyError:
    raise SystemExit(7)
'''
    with model_operation(path):
        assert subprocess.run([sys.executable, '-c', code, str(path)]).returncode == 7
    assert subprocess.run([sys.executable, '-c', code, str(path)]).returncode == 0


def test_api_rejects_before_creating_job(tmp_path, monkeypatch):
    from fastapi import HTTPException
    from backend import app
    from backend.research import operation_lock
    path = tmp_path / 'operation.lock'
    monkeypatch.setattr(operation_lock, 'LOCK_PATH', path)
    monkeypatch.setattr(app.store, 'create', lambda *a: pytest.fail('A blocked request must not create a job'))
    with model_operation(path):
        for kind in ('research', 'train', 'generate'):
            with pytest.raises(HTTPException) as error:
                app.launch(kind, 'Blocked test', {})
            assert error.value.status_code == 409


def test_cli_rejects_before_loading_model(tmp_path):
    import os
    path = tmp_path / 'research' / 'model-operation.lock'
    with model_operation(path):
        for args in [['prepare'], ['run', '--protocol', 'invalid']]:
            result = subprocess.run([sys.executable, 'scripts/research.py', *args],
                                    env={**os.environ, 'STUDIO_ARTIFACTS': str(tmp_path)},
                                    capture_output=True, text=True)
            assert result.returncode == 2
            assert 'Another local model operation' in result.stderr


def test_worker_atomically_rejects_competing_model_job(tmp_path, monkeypatch):
    from backend import worker
    from backend.research import operation_lock
    path = tmp_path / 'operation.lock'
    monkeypatch.setattr(operation_lock, 'LOCK_PATH', path)
    monkeypatch.setattr(sys, 'argv', ['worker', 'test-job'])
    monkeypatch.setattr(worker.store, 'get', lambda _: {'kind':'research', 'cancel_requested':False})
    updates = []
    monkeypatch.setattr(worker.store, 'update', lambda identifier, **fields: updates.append(fields))
    with model_operation(path):
        with pytest.raises(SystemExit) as error:
            worker.main()
    assert error.value.code == 1
    assert updates[-1]['status'] == 'failed'
    assert 'Another local model operation' in updates[-1]['error']
