import importlib.util
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path
from PIL import Image
sys.path.insert(0, '/app')

root = Path('/benchmark')
photos = root / 'photos'
photos.mkdir(parents=True, exist_ok=True)
for index in range(1200):
    path = photos / f'{index:04}.jpg'
    if not path.exists():
        Image.new('RGB', (800, 600), (index % 255, 100, 150)).save(path)
modules = {}
for name, file in [('old', '/tests/baseline_1_2.py'), ('new', '/app/app.py')]:
    os.environ['PHOTO_DIR'] = str(photos)
    os.environ['DATA_DIR'] = str(root / name)
    spec = importlib.util.spec_from_file_location(name, file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    modules[name] = mod
timings = {name: {'full': [], 'incremental': []} for name in modules}
for repetition in range(4):
    for name in (['old', 'new'] if repetition % 2 == 0 else ['new', 'old']):
        mod = modules[name]
        for mode in ('full', 'incremental'):
            start = time.perf_counter()
            mod.scan(mode)
            timings[name][mode].append(round(time.perf_counter()-start, 3))
            assert len(mod.items) == 1200 and not mod.status['error']
    assert modules['old'].items == modules['new'].items
report = {'files':1200, 'storage':'Windows F drive bind mount; generated 800x600 JPEGs; repeated warm-cache scans',
          'seconds':timings, 'median_seconds':{name:{mode:statistics.median(values) for mode,values in modes.items()} for name,modes in timings.items()}}
(root / 'results.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
