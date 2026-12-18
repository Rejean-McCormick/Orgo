"""Machine-readable unittest result; independent of console formatting/ANSI."""
from __future__ import annotations
import json,re,time,unittest
from pathlib import Path
FORMAT='operations-10e-unittest/1'
class Result(unittest.TestResult):
    def __init__(self):
        super().__init__();self.rows=[];self.begin={}
    def startTest(self,test):
        super().startTest(test);self.begin[test.id()]=time.monotonic()
    def record(self,test,status,error=None):
        name=test.id();row={'id':name,'status':status,'elapsed_ms':round(1000*(time.monotonic()-self.begin.get(name,time.monotonic())),3)}
        if error is not None:row['exception']=error[0].__name__
        self.rows.append(row)
    def addSuccess(self,test):super().addSuccess(test);self.record(test,'PASS')
    def addError(self,test,err):super().addError(test,err);self.record(test,'ERROR',err)
    def addFailure(self,test,err):super().addFailure(test,err);self.record(test,'FAIL',err)
    def addSkip(self,test,reason):super().addSkip(test,reason);self.record(test,'SKIP')
    def addExpectedFailure(self,test,err):super().addExpectedFailure(test,err);self.record(test,'EXPECTED_FAILURE',err)
    def addUnexpectedSuccess(self,test):super().addUnexpectedSuccess(test);self.record(test,'UNEXPECTED_SUCCESS')
    def addSubTest(self,test,subtest,err):
        super().addSubTest(test,subtest,err)
        if err is not None:self.record(test,'SUBTEST_FAIL',err)
    def payload(self):
        return {'format':FORMAT,'tests_run':self.testsRun,'successful':self.wasSuccessful(),'records':self.rows}
def run_suite(suite):
    result=Result();suite.run(result);return result.payload()
def write_report(path,payload):
    with Path(path).open('x',encoding='utf8') as f:
        json.dump(payload,f,ensure_ascii=True,allow_nan=False);f.flush()
def validate(payload,expected,returncode):
    """Reject missing, duplicate, unknown, skipped, failed, incomplete or malformed results."""
    if type(payload) is not dict or set(payload)!={'format','tests_run','successful','records'} or payload['format']!=FORMAT:raise ValueError('structured_envelope')
    if type(payload['tests_run']) is not int or payload['tests_run']!=len(expected) or payload['successful'] is not True or returncode!=0:raise ValueError('structured_run')
    rows=payload['records']
    if type(rows) is not list or len(rows)!=len(expected) or len(expected)!=len(set(expected)):raise ValueError('structured_count')
    result={}
    for row in rows:
        if type(row) is not dict or set(row)!={'id','status','elapsed_ms'}:raise ValueError('structured_record')
        name=row['id'];ms=row['elapsed_ms']
        if type(name) is not str or name not in expected or name in result or row['status']!='PASS' or type(ms) not in (int,float) or not 0<=ms<300000:raise ValueError('structured_test')
        result[name]=ms
    if set(result)!=set(expected):raise ValueError('structured_inventory')
    return result
def safe_facts(payload,expected):
    # Never export test stdout/stderr, traceback messages or arbitrary ids.
    records=payload.get('records',[]) if type(payload) is dict else []
    out=[]
    for row in records if type(records) is list else []:
        if type(row) is not dict:continue
        if row.get('id') not in expected or row.get('status') not in ('PASS','FAIL','ERROR','SKIP','EXPECTED_FAILURE','UNEXPECTED_SUCCESS','SUBTEST_FAIL'):continue
        fact={'id':row['id'],'status':row['status']}
        err=row.get('exception')
        if type(err) is str and re.fullmatch('[A-Za-z_][A-Za-z0-9_]{0,63}',err):fact['exception']=err
        out.append(fact)
    return out
