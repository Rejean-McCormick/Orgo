"""Fixture local immutable publication via same-directory hard link.

This is not a production filesystem security boundary; a private root and
trusted local process are prerequisites. Windows directory flush is not claimed.
"""
from __future__ import annotations
from pathlib import Path
import os,re,stat,uuid
from envelope import MAX_ENVELOPE,digest,need,split

NAME=re.compile(r'[0-9a-f]{32}\.kops\Z')
TEMP=re.compile(r'\.[0-9a-f]{32}\.partial\Z')

def root_ok(root):
    st=root.lstat()
    need(stat.S_ISDIR(st.st_mode) and not getattr(st,'st_file_attributes',0)&0x400 and not root.is_symlink(),'publication_root')

def sync_dir(root):
    if os.name=='nt':return 'NOT_QUALIFIED_WINDOWS_DIRECTORY_FLUSH'
    fd=os.open(root,os.O_RDONLY|getattr(os,'O_DIRECTORY',0))
    try:os.fsync(fd)
    finally:os.close(fd)
    return 'FSYNC_OBSERVED'

def path_for(root,name):
    root_ok(root);need(isinstance(name,str) and NAME.fullmatch(name),'publication_name')
    return root/name

def read_committed(root,name):
    p=path_for(root,name);st=p.lstat()
    need(stat.S_ISREG(st.st_mode) and not p.is_symlink() and not getattr(st,'st_file_attributes',0)&0x400 and 0<st.st_size<=MAX_ENVELOPE,'publication_not_regular')
    with p.open('rb') as f:raw=f.read(MAX_ENVELOPE+1)
    need(len(raw)==st.st_size,'publication_read_size')
    split(raw)
    return raw

def publish(root,name,raw,*,crash=None):
    """Only valid framed envelopes; link is the single publication point.
    The caller must authenticate published bytes against independent expected facts.
    """
    split(raw)
    final=path_for(root,name)
    token='.'+uuid.uuid4().hex+'.partial';tmp=root/token
    linked=False
    try:
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
        with os.fdopen(fd,'wb') as f:
            if crash=='partial':
                f.write(raw[:max(1,len(raw)//2)]);f.flush();os._exit(81)
            f.write(raw);f.flush();os.fsync(f.fileno())
        if crash=='before_link':os._exit(82)
        # Same directory; no overwrite, even if two publishers race.
        os.link(tmp,final);linked=True
        if crash=='after_link':os._exit(83)
        mode=sync_dir(root)
        need(read_committed(root,name)==raw,'publication_readback_mismatch')
        return {'ciphertext_bytes':len(raw),'envelope_sha256':digest(raw),'file_fsync':True,'directory_fsync':mode,'create_only':True,'readback':True}
    finally:
        # On uncertainty after linking, keep the final name; never report rollback.
        if tmp.exists():
            tmp.unlink()
            if linked:sync_dir(root)

def partials(root):
    root_ok(root)
    return sorted(p.name for p in root.iterdir() if TEMP.fullmatch(p.name))

def discard_partial(root,name):
    """Only for an isolated fixture, after confirmed publisher exit."""
    root_ok(root);need(isinstance(name,str) and TEMP.fullmatch(name),'partial_name')
    p=root/name;st=p.lstat()
    need(stat.S_ISREG(st.st_mode) and not p.is_symlink() and not getattr(st,'st_file_attributes',0)&0x400,'partial_not_regular')
    p.unlink();sync_dir(root)
