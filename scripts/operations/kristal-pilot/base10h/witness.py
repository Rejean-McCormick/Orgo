"""Independent-process custody witness. Local SQLite, HMAC-chained records."""
from custody_common import *
import hmac,sqlite3
FIELDS={'domain','binding','ring_rev','ring_sha','publication'}
PUB={'envelope_sha','key_id','binding'}
def snapshot(s):
    need(isinstance(s,dict) and set(s)==FIELDS and e.hexmatch(e.ID,s['domain']) and e.hexmatch(e.HEX,s['binding']) and e.hexmatch(e.HEX,s['ring_sha']) and type(s['ring_rev']) is int and 1<=s['ring_rev']<=128,'witness_snapshot')
    p=s['publication']
    need(p is None or (isinstance(p,dict) and set(p)==PUB and e.hexmatch(e.HEX,p['envelope_sha']) and e.hexmatch(e.ID,p['key_id']) and p['binding']==s['binding']),'witness_publication')
def mac(k,seq,prev,b):return hmac.new(k,b'10H/witness/v1\0'+e.canon({'seq':seq,'prev':prev,'entry':b64(b)}),hashlib.sha256).hexdigest()
def load(db,k):
    rows=db.execute('SELECT seq,prev,entry,mac FROM ledger ORDER BY seq').fetchall()
    need(0<len(rows)<=257,'witness_ledger_size')
    prev='0'*64;last=None
    for i,(seq,p,b,m) in enumerate(rows):
        need(seq==i and p==prev and isinstance(b,bytes) and len(b)<=4096 and isinstance(m,str) and hmac.compare_digest(m,mac(k,seq,p,b)),'witness_integrity')
        last=json_bytes(b);need(e.canon(last)==b and set(last)=={'phase','state'},'witness_entry');snapshot(last['state'])
        need(last['phase'] in ('COMMITTED','INTENT'),'witness_phase')
        prev=m
    return {'seq':seq,'head':prev,**last}
def append(db,k,head,phase,state):
    snapshot(state);seq=head['seq']+1;p=head['head'];b=e.canon({'phase':phase,'state':state});m=mac(k,seq,p,b)
    db.execute('INSERT INTO ledger VALUES(?,?,?,?)',(seq,p,b,m))
    return {'seq':seq,'head':m,'phase':phase,'state':state}
def handle(root,req):
    k=key(root/'witness-credential'/'mac.key')
    path=root/'witness-state'/'ledger.db';op=req['op']
    if op=='init':
        s=req['state'];snapshot(s);need(s['ring_rev']==1 and s['publication'] is None,'invalid_genesis')
        write_new(path,b'')
    else:need(path.is_file(),'witness_missing')
    try:
        db=sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True,timeout=10)
        try:
            need(db.execute('PRAGMA journal_mode=DELETE').fetchone()[0]=='delete','witness_journal_mode')
            db.execute('PRAGMA synchronous=EXTRA');need(db.execute('PRAGMA synchronous').fetchone()[0]==3,'witness_sync_mode')
            db.execute('BEGIN IMMEDIATE')
            if op=='init':
                db.execute('CREATE TABLE ledger(seq INTEGER PRIMARY KEY,prev TEXT NOT NULL,entry BLOB NOT NULL,mac TEXT NOT NULL)')
                result=append(db,k,{'seq':-1,'head':'0'*64},'COMMITTED',s)
            else:
                h=load(db,k)
                if op=='status':result=h
                elif op in ('begin','commit'):
                    need(req['expected']==h['head'],'witness_stale_head');s=req['state'];snapshot(s)
                    if op=='begin':
                        need(h['phase']=='COMMITTED','witness_unresolved_intent');old=h['state']
                        need(s['domain']==old['domain'] and s['binding']==old['binding'],'witness_scope_changed')
                        ringchange=s['ring_rev']==old['ring_rev']+1 and s['ring_sha']!=old['ring_sha']
                        need(ringchange and (s['publication']==old['publication'] or s['publication'] is not None),'witness_transition_refused')
                        result=append(db,k,h,'INTENT',s)
                    else:
                        need(h['phase']=='INTENT' and s==h['state'],'witness_commit_mismatch')
                        result=append(db,k,h,'COMMITTED',s)
                else:raise e.Refused('witness_operation')
            db.commit();return result
        finally:db.close()
    except sqlite3.Error:raise e.Refused('witness_database_unavailable') from None
if __name__=='__main__':
    root=Path(sys.argv[1]);serve(lambda req:handle(root,req))
