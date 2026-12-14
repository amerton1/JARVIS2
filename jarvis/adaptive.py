"""Local, opt-in experience and bounded recovery helpers."""
import json
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from .planner import _validate_args, ALLOWED_ACTIONS, MAX_STEPS

def validated(steps):
    if not isinstance(steps,list) or not 0 < len(steps) <= MAX_STEPS: raise ValueError('Некорректный план')
    return [dict(action=s['action'], args=_validate_args(s['action'],s['args']), reason=str(s.get('reason',''))[:240]) for s in steps if s['action'] in ALLOWED_ACTIONS] if all(s['action'] in ALLOWED_ACTIONS for s in steps) else (_ for _ in ()).throw(ValueError('Запрещённое действие'))

def candidate(memory, task):
    matches=[(SequenceMatcher(None,task.casefold(),n.casefold()).ratio(),n,v) for k,n,v in memory.items() if k in ('skill','verified_plan')]
    best=max(matches,default=(0,'',''))
    return best if best[0]>=0.75 else None

def next_due(value, now):
    date, sep, period=value.partition('|')
    due=datetime.fromisoformat(date)
    if due>now: return False,value
    if not sep: return True,None
    delta={'daily':timedelta(days=1),'weekly':timedelta(days=7)}[period]
    return True,(due+delta*((now-due)//delta+1)).isoformat()+'|'+period

def safe_auto(steps):
    return all(s['action'] in ('wait','verify_text') for s in steps)
