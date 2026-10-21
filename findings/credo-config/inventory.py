"""Strict serial Credo inventory, retaining skipped/excluded and CR in names."""
import collections,hashlib,json,re
from pathlib import Path
H=Path(__file__).resolve().parent;R=H.parents[1]
HEADER=re.compile(r'^([A-Z][\w.]*) \[(?:[^\n]*?/)?test/[^\n]+\]$')
DONE=re.compile(r'^\s+\* (test|doctest) (.*?) \((excluded|skipped|\d+(?:\.\d+)?ms)\) \[L#\d+\]$')
FAIL=re.compile(r'^\s*\d+\) (test|doctest) (.*?) \(([A-Z][\w.]*)\)$')
SUMMARY=re.compile(r'^(?:(\d+) doctests?, )?(\d+) tests?, (\d+) failures?(?:, (\d+) excluded)?(?:, (\d+) skipped)?$')
def parse(text):
 # Progress redraws are CR followed by a trace prefix. A literal CR inside a
 # test name is significant and must NOT be normalized with splitlines().
 text=text.replace('\r  * ', '\n  * ')
 rows={};failures=set();module=None;summaries=[]
 for line in text.split('\n'):
  m=HEADER.fullmatch(line)
  if m:module=m[1];continue
  m=DONE.fullmatch(line)
  if m:
   if module is None:raise ValueError('Completion without module')
   key=(module,m[1],m[2])
   if key in rows:raise ValueError('Duplicate identity')
   rows[key]={'excluded':'EXCLUDED','skipped':'SKIPPED'}.get(m[3],'PASSED');continue
  m=FAIL.fullmatch(line)
  if m:failures.add((m[3],m[1],m[2]));continue
  m=SUMMARY.fullmatch(line)
  if m:summaries.append(tuple(int(x or 0) for x in m.groups()))
 if len(summaries)!=1:raise ValueError('Expected one summary')
 for key in failures:
  if key not in rows or rows[key]!='PASSED':raise ValueError('Failure without executed completion')
  rows[key]='FAILED'
 docs,tests,failed,excluded,skipped=summaries[0]
 observed=collections.Counter(rows.values())
 if (len(rows)!=docs+tests or sum(k[1]=='doctest' for k in rows)!=docs
     or observed['FAILED']!=failed or observed['EXCLUDED']!=excluded or observed['SKIPPED']!=skipped):
  raise ValueError('Inventory disagrees with summary')
 return [{'module':k[0],'kind':k[1],'test':k[2],'status':v} for k,v in sorted(rows.items())]

def main():
 task=next(t for t in json.loads((R/'validation_inputs/tasks.json').read_text()) if t['instance_id']=='rrrene__credo-1095')
 report={'model_calls':0,'runs':{},'upstream_mapping':{}}
 for phase in ['base','gold']:
  raw=(R/f'validation_runs/credo-nested-1095/{phase}.log').read_bytes();rows=parse(raw.decode())
  report['runs'][phase]={'log_sha256':hashlib.sha256(raw).hexdigest(),'counts':dict(collections.Counter(x['status'] for x in rows)),'tests':rows}
 base={ (x['module'],x['kind'],x['test']):x['status'] for x in report['runs']['base']['tests']}
 gold={ (x['module'],x['kind'],x['test']):x['status'] for x in report['runs']['gold']['tests']}
 assert base.keys()==gold.keys()
 report['transitions']=[{'module':k[0],'kind':k[1],'test':k[2],'base':v,'gold':gold[k]} for k,v in base.items() if v!=gold[k]]
 report['same_nonexecuted_set']=all(gold[k]==v for k,v in base.items() if v in ['SKIPPED','EXCLUDED'])
 for field in ['FAIL_TO_PASS','PASS_TO_PASS']:
  names=task[field];names=json.loads(names) if isinstance(names,str) else names
  mappings=[]
  for name in names:
   suffix=re.search(r' \((excluded|skipped)\)$',name)
   lookup=name[:suffix.start()] if suffix else name
   wanted={'excluded':'EXCLUDED','skipped':'SKIPPED'}[suffix[1]] if suffix else None
   matches=[{'module':k[0],'kind':k[1],'exact_name':k[2],'base':v,'gold':gold[k]} for k,v in base.items()
            if k[2].strip()==lookup and (wanted is None or v==wanted)]
   mappings.append({'name':name,'normalization':'status suffix extracted; outer whitespace stripped for matching only','matches':matches})
  report['upstream_mapping'][field]=mappings
 report['parser_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
 (H/'inventory-1095.json').write_text(json.dumps(report,indent=2)+'\n')
 for phase,v in report['runs'].items():print(phase,v['counts'])
 for field,items in report['upstream_mapping'].items():
  print(field,'names',len(items),'unmatched',sum(not x['matches'] for x in items),'ambiguous',sum(len(x['matches'])>1 for x in items))
 print('transitions',report['transitions'])
if __name__=='__main__':main()
