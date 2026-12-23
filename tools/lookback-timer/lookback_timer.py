#!/usr/bin/env python3
"""Quiet-conversation lookback timers: one per chat, set refreshes.
Data dir: $SPARK_IGNITION_DATA/house/lookback-timer or ./data/house/lookback-timer.
A poller (hook/cron) runs `check` and wakes the resident with due timers;
`check --dry` reports without claiming."""
import json,os,sys
from datetime import datetime,timedelta
from pathlib import Path
BASE=Path(os.environ.get('SPARK_IGNITION_DATA','data'))/'house/lookback-timer'
P=BASE/'timers.json'
def load():
 try:return json.loads(P.read_text())
 except Exception:return {}
def save(d):BASE.mkdir(parents=True,exist_ok=True);P.write_text(json.dumps(d,indent=2)+'\n')
def now():return datetime.now().astimezone()
if __name__=='__main__':
 cmd=sys.argv[1] if len(sys.argv)>1 else 'status';d=load()
 if cmd in ('set','refresh'):
  chat=sys.argv[2];secs=int(sys.argv[3]) if len(sys.argv)>3 else 120
  note=' '.join(sys.argv[4:]) or 'Look back; carry forward what matters, silence valid.'
  t=now();d[chat]={'chat_id':chat,'set_at':t.isoformat(),'fire_at':(t+timedelta(seconds=secs)).isoformat(),'seconds':secs,'note':note}
  save(d);print(f"lookback {chat} fires {d[chat]['fire_at']} ({secs}s)")
 elif cmd=='cancel':print('cancelled' if d.pop(sys.argv[2],None) else 'none');save(d)
 elif cmd=='status':print(json.dumps(d,indent=2))
 elif cmd=='check':
  due=[v for v in d.values() if datetime.fromisoformat(v['fire_at'])<=now()]
  if due and '--dry' not in sys.argv:
   for v in due:d.pop(v['chat_id'],None)
   save(d)
  print(json.dumps(due))
