"""Only bounded ciphertext via stdin. Used by interruption/concurrency tests."""
from pathlib import Path
import sys
from envelope import MAX_ENVELOPE
from publication import publish
if __name__=='__main__':
    try:
        root,name,mode=sys.argv[1:]
        raw=sys.stdin.buffer.read(MAX_ENVELOPE+1)
        publish(Path(root),name,raw,crash=None if mode=='normal' else mode)
    except FileExistsError:sys.exit(73)
    except Exception:sys.exit(1)
