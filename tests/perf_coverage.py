"""Synthetic coverage-statistic benchmark; not an end-to-end page benchmark."""
import sys
import tempfile
import threading
import time
from pathlib import Path
from flask import Flask

sys.path.insert(0, '/app')
from duplicates import ALGORITHM, Duplicates

with tempfile.TemporaryDirectory() as directory:
    catalog = {str(i): {'id': str(i), 'version': 'v1'} for i in range(100_000)}
    service = Duplicates(Flask(__name__), {
        'DATA_DIR': Path(directory), 'items': catalog, 'lock': threading.Lock()})
    with service.db() as db:
        db.executemany('INSERT INTO fingerprints(id,version,algorithm) VALUES (?,?,?)',
                       ((key, 'v1', ALGORITHM) for key in catalog))
        db.commit()
    for cached in (False, True):
        service.coverage(catalog)
        start = time.perf_counter()
        for _ in range(20):
            if not cached:
                service.coverage_cache = None
            assert service.coverage(catalog)['indexed'] == len(catalog)
        print(f'cached={cached}: {(time.perf_counter()-start)*1000:.3f} ms / 20 calls')
