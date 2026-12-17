"""10G R2: bounded replay of the idempotent scoped finish, never close or reopen."""
from __future__ import annotations
import time
ROLES=('fixture_api','fixture_worker')
MAX_ATTEMPTS=3
RETRY_REASON='fence termination incomplete'

def fence_pair(pg,f,q,require,pause=time.sleep):
    """Use only the original SQL executor. Never infer FENCED from a failed call."""
    facts={}
    for role in ROLES:
        old=f.count(role)
        instance,request=f.instance,f.requests[role]
        require(f.step(role,'close')=='CLOSING' and f.phase(role)=='CLOSING' and f.state(role)=='false,false','committed close missing')
        pg.deny_connect(role)
        observations=[]
        def unchanged():
            require(f.instance==instance and f.requests[role]==request,'fence retry identity changed')
            require(f.phase(role)=='CLOSING' and f.state(role)=='false,false','fence retry closure lost')
        for attempt in range(1,MAX_ATTEMPTS+1):
            unchanged()
            before=f.count(role)
            try:
                result=f.step(role,'finish')
            except q.ProbeFailure as err:
                detail=err.facts
                if not (detail.get('reason')=='fence_step_failed' and detail.get('role')==role and detail.get('action')=='finish' and detail.get('sqlstates')==['55000'] and detail.get('fence_reason')==RETRY_REASON):
                    raise
                # Original statement raised an explicit error. The closing
                # transaction remains committed; a retry is not a new approval.
                unchanged()
                pg.deny_connect(role)
                observations.append({'attempt':attempt,'outcome':'TERMINATION_NOT_CONFIRMED','sessions_before':before,'sessions_after_error':f.count(role),'sqlstates':['55000']})
                if attempt==MAX_ATTEMPTS:
                    raise q.ProbeFailure('fence_finish_retry_exhausted',role=role,attempts=observations,sqlstates=['55000'],fence_reason=RETRY_REASON) from err
                pause(.25*attempt)
                continue
            require(result=='FENCED' and f.phase(role)=='FENCED' and f.state(role)=='false,false' and f.count(role)==0,'scoped fence incomplete')
            require(f.instance==instance and f.requests[role]==request,'fence retry identity changed')
            pg.deny_connect(role)
            observations.append({'attempt':attempt,'outcome':'FENCED','sessions_before':before,'sessions_after':0})
            facts[role]={'sessions_before':old,'sessions_after':0,'connect_refused':True,'finish_attempts':observations}
            break
    facts['audit']=f.audit()
    return facts
