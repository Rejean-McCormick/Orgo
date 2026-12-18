"""Local qualification support; every directory belongs to a disposable fixture."""
from pathlib import Path
import base64,hashlib,json,os,secrets,stat,subprocess,sys,uuid
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/'base10g'))
import envelope as e
import publication as pub
MAX_IPC=48*1024*1024
def need(ok,label):
    if not ok:raise e.Refused(label)
def read_regular(p,limit):
    st=p.lstat()
    need(stat.S_ISREG(st.st_mode) and not p.is_symlink() and not getattr(st,'st_file_attributes',0)&0x400 and 0<st.st_size<=limit,'invalid_local_file')
    raw=p.read_bytes();need(len(raw)==st.st_size,'local_file_changed');return raw
def key(p):
    raw=read_regular(p,32);need(len(raw)==32,'credential_size');return raw
def write_new(p,raw):
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
def replace(p,raw):
    tmp=p.parent/('.'+uuid.uuid4().hex+'.pending')
    try:
        write_new(tmp,raw);os.replace(tmp,p);pub.sync_dir(p.parent)
    finally:
        if tmp.exists():tmp.unlink()
def b64(raw):return base64.b64encode(raw).decode('ascii')
def unb64(raw,maxlen=e.MAX_ENVELOPE):
    need(isinstance(raw,str) and len(raw)<=((maxlen+2)//3)*4,'ipc_blob_size')
    try:b=base64.b64decode(raw,validate=True)
    except (ValueError,TypeError):raise e.Refused('ipc_blob_encoding') from None
    need(len(b)<=maxlen and b64(b)==raw,'ipc_blob_encoding');return b
def json_bytes(raw):
    v=json.loads(raw,object_pairs_hook=e.unique);need(isinstance(v,dict),'ipc_object');return v
def request(script,node,root,env,op,**data):
    nonce=uuid.uuid4().hex
    payload=e.canon({'op':op,'nonce':nonce,**data})
    need(len(payload)<=MAX_IPC,'request_too_large')
    try:r=subprocess.run([sys.executable,'-B',str(HERE/script),str(root),str(node)],input=payload,capture_output=True,env=env,cwd=HERE,timeout=120)
    except (OSError,subprocess.TimeoutExpired):raise e.Refused('service_unavailable') from None
    if r.returncode in (91,92,93):raise e.Refused('interrupted_'+str(r.returncode))
    need(r.returncode==0 and not r.stderr and 0<len(r.stdout)<=MAX_IPC,'service_failed')
    out=json_bytes(r.stdout);need(out.get('nonce')==nonce,'stale_response')
    if out.get('ok') is not True:
        reason=out.get('error');need(isinstance(reason,str) and reason.replace('_','').isalnum() and len(reason)<100,'invalid_service_error')
        raise e.Refused(reason)
    need(isinstance(out.get('result'),dict),'invalid_service_response');return out['result']
def serve(handler):
    # Never echo raw exception or payload. All outputs pass through this boundary.
    try:
        raw=sys.stdin.buffer.read(MAX_IPC+1);need(len(raw)<=MAX_IPC,'request_too_large')
        req=json_bytes(raw);nonce=req.pop('nonce');need(e.hexmatch(e.ID,nonce),'request_nonce')
    except Exception:sys.exit(2)
    try:out={'nonce':nonce,'ok':True,'result':handler(req)}
    except e.Refused as ex:
        reason=str(ex);out={'nonce':nonce,'ok':False,'error':reason if reason.replace('_','').isalnum() and len(reason)<100 else 'refused'}
    except (OSError,ValueError,KeyError,TypeError,RuntimeError):out={'nonce':nonce,'ok':False,'error':'local_state_unavailable'}
    sys.stdout.buffer.write(e.canon(out));sys.stdout.buffer.flush()
