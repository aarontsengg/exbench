"""Check empty/reference patches through the shared grader, without models."""
import hashlib,json,subprocess,sys
from pathlib import Path
R=Path(__file__).resolve().parents[2];H=Path(__file__).resolve().parent
variant='evaluation_variants/rrrene__credo-1095--nested-default-suite-v1.json'
v=json.loads((R/variant).read_text());t=next(t for t in json.loads((R/'validation_inputs/tasks.json').read_text()) if t['instance_id']==v['upstream_instance_id'])
assert hashlib.sha256(t['patch'].encode()).hexdigest()==v['reference_patch_sha256']
out=R/'validation_runs/credo-grader-1095-v1';out.mkdir(exist_ok=False)
(out/'empty.patch').write_text('');(out/'reference.patch').write_text(t['patch'])
r={'complete':False,'model_calls':0,'variant':variant,'runs':{}}
for seed in [42,7]:
 for phase in ['empty','reference']:
  key=f'{seed}-{phase}';dest=out/key;print(key,'started',flush=True)
  subprocess.run([sys.executable,str(R/'grade_patch.py'),'--variant',variant,'--patch',str(out/(phase+'.patch')),'--output',str(dest),'--seed',str(seed)],cwd=R,check=True)
  raw=(dest/'result.json').read_bytes();r['runs'][key]={'result':json.loads(raw),'result_sha256':hashlib.sha256(raw).hexdigest()}
  (out/'report.json').write_text(json.dumps(r,indent=2)+'\n')
expected={(x['module'],x['kind'],x['test']) for x in v['variant_expected']['FAIL_TO_PASS']}
r['complete']=True
r['integration_passed']=all(len(x['result'].get('tests',[]))==1492 and not x['result'].get('missing',[]) and not x['result'].get('unexpected',[]) and not x['result'].get('nonexecuted_status_mismatches',[]) and x['result']['resolved']==k.endswith('reference') and (x['result']['exit_code']==0 if k.endswith('reference') else set(map(tuple,x['result'].get('failed',[])))==expected) for k,x in r['runs'].items())
for p in [out/'report.json',H/'grader-results-1095-v1.json']:p.write_text(json.dumps(r,indent=2)+'\n')
print('integration_passed',r['integration_passed'])
