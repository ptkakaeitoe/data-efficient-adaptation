"""Package small reproducibility files without weights, secrets, or environments."""
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUTPUT=ROOT/'research/Data_Efficient_Adaptation_Evidence.zip'
files=set()
for name in ['README.md','.gitignore','requirements.txt','requirements-research.txt','pytest.ini','main.py']:
    files.add(ROOT/name)
for folder in ['backend','src','scripts','tests']:
    files.update((ROOT/folder).rglob('*.py'))
for folder in ['configs','frontend']:
    for path in (ROOT/folder).rglob('*'):
        if not path.is_file() or any(part in {'node_modules','.next','__pycache__'} for part in path.parts):continue
        if path.suffix in {'.ts','.tsx','.css','.json','.yaml','.md'} or path.name=='.env.example':files.add(path)
for path in (ROOT/'research').rglob('*'):
    relative=path.relative_to(ROOT/'research')
    if not path.is_file() or any(part in {'paper_work','private','version1','figures','render','rendered'} for part in relative.parts):continue
    if path.suffix in {'.py','.json','.txt','.md','.csv'}:files.add(path)
for path in (ROOT/'artifacts/research').rglob('*'):
    if path.is_file() and path.suffix in {'.json','.jsonl','.log'}:files.add(path)
files={p for p in files if p.is_file() and '__pycache__' not in p.parts}
manifest={'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
          'exclusions':['model weights','adapter weights','virtual environments','node_modules','private files','document render scratch'],
          'files':{str(p.relative_to(ROOT)):{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(files)}}
with zipfile.ZipFile(OUTPUT,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
    for path in sorted(files):archive.write(path,str(path.relative_to(ROOT)))
    archive.writestr('evidence_manifest.json',json.dumps(manifest,indent=2))
with zipfile.ZipFile(OUTPUT) as archive:
    assert archive.testzip() is None
print(json.dumps({'file':str(OUTPUT),'bytes':OUTPUT.stat().st_size,'files':len(files),'integrity':'passed'}))
