"""Pinned path/integrity primitives from 10C4B1 (no installer entrypoint)."""
import hashlib,json,os,re,stat
from pathlib import Path,PurePosixPath
HEX=re.compile(r'[0-9a-f]{64}\Z')
def require(x,reason):
    if not x:raise ValueError(reason)
def digest(data):return hashlib.sha256(data).hexdigest()
def sha(path):return digest(path.read_bytes())
def read(path):return json.loads(path.read_text(encoding='utf8'))
def parse_rel(rel):
    require(isinstance(rel,str) and '\\' not in rel and ':' not in rel,'invalid relative path')
    p=PurePosixPath(rel)
    require(not p.is_absolute() and bool(p.parts) and '..' not in p.parts and p.as_posix()==rel,'invalid relative path')
    return p.parts
def clean_path(path):
    st=path.lstat()
    require(not stat.S_ISLNK(st.st_mode) and not getattr(st,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',1024),'linked/reparse path refused')
    return st
def target(root,rel,missing=False):
    parts=parse_rel(rel);clean_path(root);require(root.is_dir(),'invalid root')
    p=root
    for i,component in enumerate(parts):
        p=p/component
        if missing and i==len(parts)-1 and not os.path.lexists(p):return p
        st=clean_path(p)
        require(stat.S_ISDIR(st.st_mode) if i<len(parts)-1 else stat.S_ISREG(st.st_mode),'unexpected path type')
    return p
def safe_directory(root,relative,create=False):
    p=root;clean_path(root)
    for component in parse_rel(relative):
        p=p/component
        if create and not os.path.lexists(p):p.mkdir()
        st=clean_path(p);require(stat.S_ISDIR(st.st_mode),'backup path not a directory')
    return p
def write_new(path,data):
    with path.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
def verify_manifest(base):
    manifest=read(base/'pack_pins.json')
    require(isinstance(manifest,dict) and manifest,'pack manifest absent')
    actual={p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and p!=base/'pack_pins.json' and '__pycache__' not in p.parts}
    require(actual==set(manifest),'pack file inventory mismatch')
    require(all(HEX.fullmatch(h) and sha(target(base,k))==h for k,h in manifest.items()),'pack hash mismatch')
    return len(manifest)
