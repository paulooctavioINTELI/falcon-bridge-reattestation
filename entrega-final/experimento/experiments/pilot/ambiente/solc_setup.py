from urllib.request import urlopen
from pathlib import Path
import json,hashlib,os,shutil,tempfile
root=Path(__file__).resolve().parent
prefix='https://binaries.soliditylang.org/linux-amd64/'
archive='https://raw.githubusercontent.com/ethereum/solc-bin/gh-pages/linux-amd64/'
for base in [prefix,archive]:
 try:
  manifest=json.load(urlopen(base+'list.json',timeout=40))
  break
 except Exception as e: print('Retrying manifest:',repr(e),flush=True)
name=manifest['releases']['0.8.25'];release=next(item for item in manifest['builds'] if item['path']==name)
print(release,flush=True)
(root/'solc-release.json').write_text(json.dumps(release,indent=2)+'\n')
for base in [prefix,archive]:
 try:
  with urlopen(base+name,timeout=60) as resp, tempfile.NamedTemporaryFile(delete=False,dir=root) as tmp:
   shutil.copyfileobj(resp,tmp); download=Path(tmp.name)
  digest=hashlib.sha256(download.read_bytes()).hexdigest()
  assert digest==release['sha256'].removeprefix('0x')=='c42aada7a52057ddbed93ec011235e256c564c440b68dbaac5ae482babbb3d6d',(digest,release)
  os.replace(download,root/'solc');os.chmod(root/'solc',0o755)
  print('Verified solc',digest,flush=True);break
 except Exception as e: print('Retrying binary:',repr(e),flush=True)
else: raise RuntimeError('Could not obtain solc binary.')
