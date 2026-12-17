"""Deterministic retry policy tests: original native control SQL not simulated as proof."""
import unittest
import fence_resume as r

class Error(RuntimeError):
    def __init__(self,reason,**facts):
        super().__init__(reason);self.facts={'reason':reason,**facts}
class Q:ProbeFailure=Error
def require(b,s):
    if not b:raise ValueError(s)
class Fake:
    def __init__(self,behavior=()):
        self.instance='i';self.requests={x:'request-'+x for x in r.ROLES};self.phases={x:'OPEN' for x in r.ROLES}
        self.states={x:'true,true' for x in r.ROLES};self.sessions={x:2 for x in r.ROLES}
        self.behavior=list(behavior);self.calls=[];self.denials=[];self.audit_calls=0;self.pauses=[]
    def phase(self,role):return self.phases[role]
    def state(self,role):return self.states[role]
    def count(self,role):return self.sessions[role]
    def deny_connect(self,role):
        require(self.states[role]=='false,false','connection still possible');self.denials.append(role)
    def audit(self):
        self.audit_calls+=1;require(all(v=='FENCED' for v in self.phases.values()),'audit incomplete');return {'checked':True}
    def step(self,role,action):
        self.calls.append((role,action,self.requests[role]))
        if action=='close':
            self.phases[role]='CLOSING';self.states[role]='false,false';return 'CLOSING'
        behavior=self.behavior.pop(0) if role=='fixture_api' and self.behavior else 'ok'
        if behavior=='ok':
            self.sessions[role]=0;self.phases[role]='FENCED';return 'FENCED'
        if behavior=='bad_success':
            self.phases[role]='FENCED';return 'FENCED'
        if behavior=='lost_phase':self.phases[role]='OPEN'
        if behavior=='lost_role':self.states[role]='true,true'
        if behavior=='changed_request':self.requests[role]='changed'
        if behavior=='gone':self.sessions[role]=0
        err={'role':role,'action':'finish','sqlstates':['55000'],'fence_reason':r.RETRY_REASON}
        if behavior=='authority':err['fence_reason']='fence authority denied'
        if behavior=='wrong_state':err['sqlstates']=['42501']
        if behavior=='foreign':err['role']='fixture_worker'
        if behavior=='other_error':raise OSError('transport')
        raise Error('fence_step_failed',**err)
    def run(self):
        return r.fence_pair(self,self,Q,require,self.pauses.append)

class ResumeTests(unittest.TestCase):
    def test_normal(self):
        f=Fake();result=f.run()
        self.assertEqual(len(f.calls),4);self.assertEqual(f.pauses,[]);self.assertEqual(f.audit_calls,1)
        self.assertEqual(len(result['fixture_api']['finish_attempts']),1)
    def test_race_then_success(self):
        f=Fake(['gone']);result=f.run()
        observations=result['fixture_api']['finish_attempts']
        self.assertEqual([o['outcome'] for o in observations],['TERMINATION_NOT_CONFIRMED','FENCED'])
        self.assertEqual(observations[0]['sessions_after_error'],0)
        self.assertEqual([x[2] for x in f.calls if x[0]=='fixture_api'],['request-fixture_api']*3)
        self.assertEqual(f.audit_calls,1)
    def test_two_errors_then_success(self):
        f=Fake(['timeout','timeout','ok']);result=f.run()
        self.assertEqual(len(result['fixture_api']['finish_attempts']),3)
        self.assertEqual(f.pauses,[.25,.5])
    def test_exhausted_never_audit(self):
        f=Fake(['timeout']*3)
        with self.assertRaises(Error) as cm:f.run()
        self.assertEqual(cm.exception.facts['reason'],'fence_finish_retry_exhausted')
        self.assertEqual(len(cm.exception.facts['attempts']),3);self.assertEqual(f.audit_calls,0)
        self.assertEqual(f.phases['fixture_api'],'CLOSING');self.assertEqual(f.phases['fixture_worker'],'OPEN')
    def test_authority_refusal_not_retried(self):
        f=Fake(['authority'])
        with self.assertRaises(Error):f.run()
        self.assertEqual(len(f.calls),2);self.assertEqual(f.pauses,[])
    def test_unexpected_sqlstate_not_retried(self):
        f=Fake(['wrong_state'])
        with self.assertRaises(Error):f.run()
        self.assertEqual(len(f.calls),2)
    def test_foreign_role_not_retried(self):
        f=Fake(['foreign'])
        with self.assertRaises(Error):f.run()
        self.assertEqual(len(f.calls),2)
    def test_phase_lost(self):
        f=Fake(['lost_phase'])
        with self.assertRaises(ValueError):f.run()
        self.assertEqual(len(f.calls),2)
    def test_role_reopened(self):
        f=Fake(['lost_role'])
        with self.assertRaises(ValueError):f.run()
        self.assertEqual(len(f.calls),2)
    def test_request_changed(self):
        f=Fake(['changed_request'])
        with self.assertRaises(ValueError):f.run()
        self.assertEqual(len(f.calls),2)
    def test_unexpected_transport_not_retried(self):
        f=Fake(['other_error'])
        with self.assertRaises(OSError):f.run()
        self.assertEqual(len(f.calls),2)
    def test_nonzero_sessions_never_pass(self):
        f=Fake(['bad_success'])
        with self.assertRaises(ValueError):f.run()
        self.assertEqual(len(f.calls),2);self.assertEqual(f.audit_calls,0)
    def test_close_failure_never_retried(self):
        f=Fake()
        def fail(role,action):f.calls.append((role,action));raise Error('fence_step_failed',role=role,action=action,sqlstates=['55000'],fence_reason=r.RETRY_REASON)
        f.step=fail
        with self.assertRaises(Error):f.run()
        self.assertEqual(f.calls,[('fixture_api','close')])
if __name__=='__main__':unittest.main()
