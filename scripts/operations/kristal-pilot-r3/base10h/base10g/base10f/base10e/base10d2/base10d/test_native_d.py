import json,unittest
from native_d import checkpoint,events
BASE={k:True for k in ('api_receipt','worker_receipt','processes_exited','no_uncertainty','fence_audit','no_sessions','no_prepared','no_processing','no_running_integration','history_unchanged')}
class Log:
    def __init__(self,lines):self.lines=lines
    def read_text(self):return '\n'.join(self.lines)
class Gate(unittest.TestCase):
    def test_all(self):self.assertTrue(checkpoint(BASE))
    def test_missing(self):
        for k in BASE:self.assertFalse(checkpoint({a:v for a,v in BASE.items() if a!=k}),k)
    def test_false_each(self):
        for k in BASE:self.assertFalse(checkpoint({**BASE,k:False}),k)
    def test_integer_not_bool(self):self.assertFalse(checkpoint({**BASE,'no_sessions':1}))
    def test_unknown_field(self):self.assertFalse(checkpoint({**BASE,'extra':True}))
    def test_emergency(self):self.assertFalse(checkpoint({**BASE,'no_uncertainty':False,'api_receipt':False,'worker_receipt':False}))
    def test_processing(self):self.assertFalse(checkpoint({**BASE,'no_processing':False}))
    def test_external_running(self):self.assertFalse(checkpoint({**BASE,'no_running_integration':False}))
    def test_prepared(self):self.assertFalse(checkpoint({**BASE,'no_prepared':False}))
    def test_no_fence(self):self.assertFalse(checkpoint({**BASE,'fence_audit':False}))
    def test_event_filter(self):self.assertEqual(events(Log(['password=private','{"event":"orgo.drain.closed","purpose":"api","active":1,"secret":"not exported"}'])),[{'event':'orgo.drain.closed','purpose':'api','active':1}])
    def test_event_invalid(self):self.assertEqual(events(Log(['{"event":"orgo.drain.closed","purpose":"api","active":true}','{"event":"orgo.drain.closed","purpose":"bad","active":1}','[]','{'])),[])
    def test_events_order(self):
        a={'event':'orgo.drain.closed','purpose':'worker','active':1};b={'event':'orgo.drain.local_drained','purpose':'worker','active':0}
        self.assertEqual(events(Log([json.dumps(a),json.dumps(b)])),[a,b])
if __name__=='__main__':unittest.main()
