"""Explicit, observable demo router; it does not claim harness auto-routing."""
from __future__ import annotations
import argparse, hashlib, json
from datetime import date
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
RULES = [(('replay','idempot','incremental'), 'data-engineering.skill.data-replay-lab', 'synthetic replay keywords'), (('catalog','skill','practice','playbook','provenance'), 'core.skill.destack-mode', 'catalogue-routing keywords')]
def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='command', required=True); r=sub.add_parser('route'); r.add_argument('--task', required=True); r.add_argument('--log', default='labs/routing-decisions.jsonl'); a=p.parse_args(); text=a.task.lower(); matches=[(node,why) for words,node,why in RULES if any(w in text for w in words)]
    excluded = any(word in text for word in ('production', 'real customer', 'real data', 'producción', 'datos reales', 'customer data'))
    if excluded and any(node == 'data-engineering.skill.data-replay-lab' for node,_ in matches): match, reason, status = None, 'replay lab exclusion: production or real data', 'not-applied'
    elif len(matches) == 1: match, reason, status = matches[0], matches[0][1], 'selected'
    elif len(matches) > 1: match, reason, status = None, 'multiple pilot candidates; request precision', 'ambiguous'
    else: match, reason, status = None, 'no pilot trigger; direct work or request precision', 'not-applied'
    result={'date':str(date.today()),'task':a.task,'selected':match[0] if match else None,'reason':reason,'status':status,'harness_read_observed':False}
    stored={k:v for k,v in result.items() if k != 'task'}; stored['task_fingerprint']='sha256:'+hashlib.sha256(a.task.encode()).hexdigest()
    print(json.dumps(result, ensure_ascii=False, indent=2)); log=ROOT/a.log; log.parent.mkdir(parents=True,exist_ok=True); log.open('a',encoding='utf-8').write(json.dumps(stored,ensure_ascii=False)+'\n')
if __name__=='__main__': main()
