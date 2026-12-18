"""Lot 06: offline, synthetic, pinned native-tool observation; never writes owner repos."""
from __future__ import annotations
import argparse, base64, copy, hashlib, json, os, pathlib, shutil, stat, subprocess, sys, tempfile, uuid, zipfile
from datetime import datetime, timezone
P=pathlib.Path; HERE=P(__file__).resolve().parent
ROOTS={'Framework':'Kristal/Kristal-Framework','Kit':'Kristal/Kristal-Authoring-Kit','Manager':'Kristal/Kristal-Manager','Diag':'Kristal/KristalDiag','Integration':'Kristal/Kristal-Integration-Pack','Arketype':'Kristal/Arketype/arketype'}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def write(p,d): p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def safe(p):
    return p.is_file() and not any(x.is_symlink() or getattr(x.stat(),'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400) for x in (p,*p.parents))
def run(argv,cwd,timeout=90):
    env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP','TMPDIR','HOME','USERPROFILE','LOCALAPPDATA','APPDATA','SYSTEMDRIVE','HOMEDRIVE','HOMEPATH','LANG','LC_ALL')}
    env.update(PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',PYTHONNOUSERSITE='1',PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',NO_PROXY='*')
    return subprocess.run([str(x) for x in argv],cwd=cwd,env=env,capture_output=True,encoding='utf-8',errors='replace',timeout=timeout)
