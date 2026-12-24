#!/usr/bin/env python3
"""Self-scheduled reminder knocks: resident adds future wake times;
a poller hook wakes only when due. Data: $SPARK_IGNITION_DATA/house/reminder-knocks/reminders.jsonl"""
import json,os,sys
from datetime import datetime,timedelta
from pathlib import Path
P=Path(os.environ.get('SPARK_IGNITION_DATA','data'))/'house/reminder-knocks/reminders.jsonl'
def load():return [json.loads(l) for l in P.read_text().splitlines() if l.strip()] if P.exists() else []
def save(r):P.parent.mkdir(parents=True,exist_ok=True);P.write_text('\n'.join(json.dumps(x) for x in r)+'\n')
if __name__=='__main__':
 cmd=sys.argv[1] if len(sys.argv)>1 else 'due'
 if cmd=='due':
  now=datetime.now().astimezone();print(json.dumps([r for r in load() if not r.get('done') and datetime.fromisoformat(r['at'])<=now]))
 elif cmd=='add':
  r=load();room=sys.argv[5] if len(sys.argv)>5 else 'main';repeat=int(sys.argv[6]) if len(sys.argv)>6 else 0;r.append({'id':sys.argv[2],'at':sys.argv[3],'text':sys.argv[4],'room':room,'repeat_days':repeat,'done':False});save(r);print('added',sys.argv[2])
 elif cmd=='done':
  r=load()
  for x in r:
   if x['id']==sys.argv[2]:
    if x.get('repeat_days'):
     x['at']=(datetime.fromisoformat(x['at'])+timedelta(days=x['repeat_days'])).isoformat();x['done']=False
    else:x['done']=True
  save(r);print('done',sys.argv[2])
