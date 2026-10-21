"""Pin the nested-checkout Credo default-suite variant and its nonexecuted set."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parents[1]
sha=lambda b:hashlib.sha256(b).hexdigest()
ref=lambda p:{'path':p,'sha256':sha((R/p).read_bytes())}
h=R/'findings/credo-config';e=json.loads((h/'results-1095.json').read_text());i=json.loads((h/'inventory-1095.json').read_text());a=json.loads((h/'exclusion-review-1095.json').read_text())
t=next(t for t in json.loads((R/'validation_inputs/tasks.json').read_text()) if t['instance_id']==e['instance_id'])
assert e['complete'] and e['base_commit']==t['base_commit']
assert e['test_patch_sha256']==sha(t['test_patch'].encode()) and e['patch_sha256']==sha(t['patch'].encode())
for phase in ['base','gold']:assert i['runs'][phase]['log_sha256']==e['runs'][phase]['log_sha256']
assert i['parser_sha256']==sha((h/'inventory.py').read_bytes())
b=i['runs']['base']['tests'];g=i['runs']['gold']['tests']
assert [(x['module'],x['kind'],x['test']) for x in b]==[(x['module'],x['kind'],x['test']) for x in g]
identity=lambda x:{k:x[k] for k in ['module','kind','test']}
nonexecuted=[{**identity(x),'status':x['status']} for x in b if x['status'] in ['SKIPPED','EXCLUDED']]
assert nonexecuted==[{**identity(x),'status':x['status']} for x in g if x['status'] in ['SKIPPED','EXCLUDED']]
assert {(x['module'],x['kind'],x['test'],x['status']) for x in nonexecuted}=={(x['module'],x['kind'],x['test'],x['status']) for x in a['checks']}
assert len(nonexecuted)==67 and sum(x['status']=='PASSED' for x in g)==1425
v={'variant_id':e['instance_id']+'--nested-default-suite-v1','upstream_instance_id':e['instance_id'],'status':'candidate_pending_integration_checks','selected_for_final_sample':False,'dataset':json.loads((R/'dataset_config.json').read_text()),'base_commit':e['base_commit'],'image_id':e['image_id'],'workdir':'/','checkout_relocation':{'from':'/credo','to':e['workdir']},'include_distributed':False,'erl_flags_override':'+JMsingle true','platform':'linux/amd64','network':'none','parser':ref('findings/credo-config/inventory.py'),'evidence':[ref('findings/credo-config/results-1095.json'),ref('findings/credo-config/inventory-1095.json'),ref('findings/credo-config/exclusion-review-1095.json')],'test_patch_sha256':e['test_patch_sha256'],'reference_patch_sha256':e['patch_sha256'],'interface_sha256':sha(t['interface'].encode()),'prompt_fields':['problem_statement','interface'],'identity_fields':['module','kind','test'],'variant_expected':{key:[identity(x) for x in b if x['status']==status] for key,status in [('FAIL_TO_PASS','FAILED'),('PASS_TO_PASS','PASSED')]},'expected_nonexecuted':nonexecuted,'raw_test_count':1492,'executed_test_count':1425,'notes':'Unchanged production/test code. Nested checkout resolves ancestor-depth fixture assumption. Exact upstream default exclusions/skips frozen, never counted as passes. Future agents must use the same nested checkout. No final sample promotion.'}
(R/'evaluation_variants'/(v['variant_id']+'.json')).write_text(json.dumps(v,indent=2)+'\n')
print(v['variant_id'])
