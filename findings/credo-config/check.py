"""Test an unchanged Credo suite from a nested checkout; no models."""
import hashlib,json,os,subprocess,tempfile,uuid
from pathlib import Path
R=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
D='/Applications/Docker.app/Contents/Resources/bin/docker';os.environ['PATH']=str(Path(D).parent)+os.pathsep+os.environ.get('PATH','')
t=next(t for t in json.loads((R/'validation_inputs/tasks.json').read_text()) if t['instance_id']=='rrrene__credo-1095')
p=next(x for x in json.loads((R/'validation_runs/remaining-56/report.json').read_text())['items'] if x['instance_id']==t['instance_id'])
out=R/'validation_runs/credo-nested-1095';out.mkdir(exist_ok=False)
sha=lambda b:hashlib.sha256(b).hexdigest()
with (out/'pull.log').open('w') as log:subprocess.run([D,'pull','--platform','linux/amd64',p['repo_digests'][0]],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=600)
image=json.loads(subprocess.check_output([D,'image','inspect',p['repo_digests'][0]]))[0];assert image['Id']==p['image_id']
r={'complete':False,'model_calls':0,'instance_id':t['instance_id'],'image_id':image['Id'],'base_commit':t['base_commit'],'workdir':'/workspace/project/credo','seed':42,'patch_sha256':sha(t['patch'].encode()),'test_patch_sha256':sha(t['test_patch'].encode()),'runs':{}}
with tempfile.TemporaryDirectory() as temp:
 temp=Path(temp);(temp/'gold.patch').write_text(t['patch']);(temp/'tests.patch').write_text(t['test_patch'])
 for phase in ['base','gold']:
  name='exbench-credo-'+uuid.uuid4().hex[:10];cmd=['set -e','mkdir -p /workspace/project','mv /credo /workspace/project/credo','cd /workspace/project/credo',f'test "$(git rev-parse HEAD)" = {t["base_commit"]}']
  if phase=='gold':cmd+=['git apply /patches/gold.patch']
  cmd+=['git apply /patches/tests.patch','mix test --trace --max-cases 1 --seed 42']
  print(phase,'started',flush=True);code=None
  try:
   with (out/(phase+'.log')).open('w') as log:code=subprocess.run([D,'run','--rm','--name',name,'--platform','linux/amd64','--network','none','-e','ERL_FLAGS=+JMsingle true','-v',str(temp)+':/patches:ro','-w','/',image['Id'],'bash','-c','\n'.join(cmd)],stdout=log,stderr=subprocess.STDOUT,timeout=300).returncode
  except subprocess.TimeoutExpired:pass
  finally:subprocess.run([D,'rm','-f',name],capture_output=True,timeout=30)
  r['runs'][phase]={'exit_code':code,'log_sha256':sha((out/(phase+'.log')).read_bytes())};(out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print(phase,code,flush=True)
r['complete']=True
for path in [out/'report.json',H/'results-1095.json']:path.write_text(json.dumps(r,indent=2)+'\n')
