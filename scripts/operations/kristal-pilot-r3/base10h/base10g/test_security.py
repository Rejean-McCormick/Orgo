"""Real Node crypto and real local filesystem, including actual process exits."""
from pathlib import Path
import copy,json,os,struct,subprocess,sys,tempfile,unittest,uuid
import envelope as e
import publication as p
from security_cycle import protect

AEAD=None
ENV=None

def altered_header(raw,change):
    header,h,wrap,data=e.split(raw)
    change(header)
    b=e.canon(header)
    return e.MAGIC+struct.pack('>I',len(b))+b+wrap+data

def flip(raw,offset):
    x=bytearray(raw);x[offset]^=1;return bytes(x)

class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys=e.Keyring();cls.kid=cls.keys.rotate()
        cls.archive=b'PK\x03\x04'+b'fixture plaintext, NOT a real archive\0\xff'*13
        cls.scope={'instance':'test','generation':1,'checkpoint_id':'synthetic'}
        cls.hash=e.digest(cls.archive)
        cls.raw=e.seal(AEAD,cls.keys,cls.archive,cls.scope)
        cls.header,cls.h,cls.wrap,cls.data=e.split(cls.raw)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.name=uuid.uuid4().hex+'.kops'
    def dec(self,raw=None,keys=None,scope=None,expected_hash=None):
        return e.open_envelope(AEAD,self.keys if keys is None else keys,self.raw if raw is None else raw,self.scope if scope is None else scope,self.hash if expected_hash is None else expected_hash)
    def refuse(self,raw):
        with self.assertRaises(e.Refused):self.dec(raw)
    def child(self,mode,name=None,data=None):
        return subprocess.run([sys.executable,'-B',str(e.HERE/'publish_child.py'),str(self.root),name or self.name,mode],input=self.raw if data is None else data,capture_output=True,timeout=30,env=ENV)
    def test_known_answer(self):
        key=bytes(32);nonce=bytes(12)
        tag=bytes.fromhex('530f8afbc74536b9a963b4f1c4cb738b')
        self.assertEqual(AEAD.encrypt(key,nonce,b'',b''),tag)
        self.assertEqual(AEAD.decrypt(key,nonce,b'',tag),b'')
    def test_roundtrip(self):
        self.assertEqual(self.dec(),self.archive)
    def test_no_plaintext_in_envelope(self):
        self.assertNotIn(self.archive,self.raw)
    def test_randomized_encryptions(self):
        other=e.seal(AEAD,self.keys,self.archive,self.scope)
        h=e.split(other)[0]
        self.assertNotEqual(self.raw,other)
        for field in ['wrap_nonce','data_nonce','envelope_id']:self.assertNotEqual(h[field],self.header[field])
        self.assertEqual(self.dec(other),self.archive)
    def test_wrong_scope(self):
        with self.assertRaises(e.Refused):self.dec(scope={**self.scope,'generation':2})
    def test_wrong_expected_hash(self):
        with self.assertRaises(e.Refused):self.dec(expected_hash='0'*64)
    def test_missing_key(self):
        with self.assertRaises(e.Refused):self.dec(keys=e.Keyring())
    def test_wrong_key_same_identifier(self):
        ring=e.Keyring();ring._keys[self.kid]=(os.urandom(32),'ACTIVE')
        with self.assertRaises(e.Refused):self.dec(keys=ring)
    def test_ciphertext_tamper(self):self.refuse(flip(self.raw,-17))
    def test_tag_tamper(self):self.refuse(flip(self.raw,-1))
    def test_wrapped_key_tamper(self):self.refuse(flip(self.raw,len(e.MAGIC)+4+len(self.h)))
    def test_wrap_tag_tamper(self):self.refuse(flip(self.raw,len(e.MAGIC)+4+len(self.h)+47))
    def test_wrap_nonce_tamper(self):self.refuse(altered_header(self.raw,lambda h:h.update(wrap_nonce='11'*12)))
    def test_data_nonce_tamper(self):self.refuse(altered_header(self.raw,lambda h:h.update(data_nonce='22'*12)))
    def test_authenticated_header_tamper(self):self.refuse(altered_header(self.raw,lambda h:h.update(envelope_id='33'*16)))
    def test_unsupported_algorithm(self):self.refuse(altered_header(self.raw,lambda h:h.update(algorithm='none')))
    def test_unsupported_format(self):self.refuse(altered_header(self.raw,lambda h:h.update(format='future')))
    def test_unknown_header_field(self):self.refuse(altered_header(self.raw,lambda h:h.update(extra=True)))
    def test_bad_size(self):self.refuse(altered_header(self.raw,lambda h:h.update(archive_bytes=True)))
    def test_truncated_and_appended(self):
        for raw in (self.raw[:-1],self.raw+b'x',self.raw[:5],self.raw[:len(e.MAGIC)]+b'\xff'*4+self.raw[len(e.MAGIC)+4:]):
            self.refuse(raw)
    def test_duplicate_header_field(self):
        h=self.h[:-1]+b',"key_id":"'+self.header['key_id'].encode()+b'"}'
        self.refuse(e.MAGIC+struct.pack('>I',len(h))+h+self.wrap+self.data)
    def test_swapped_encrypted_payload(self):
        other=e.seal(AEAD,self.keys,self.archive,self.scope)
        self.refuse(self.raw[:-len(self.data)]+e.split(other)[3])
    def test_no_auth_plaintext_release(self):
        with self.assertRaises(e.Refused):AEAD.decrypt(bytes(32),bytes(12),b'bad',bytes(64))
    def test_rotation_and_retirement(self):
        recovered,ev=protect(AEAD,self.root/'publication',self.archive,self.scope)
        self.assertEqual(recovered,self.archive)
        self.assertTrue(ev['old_decrypt_only_tested'] and ev['retired_key_refused'] and ev['old_envelope_preserved'])
    def test_retire_active_refused(self):
        ring=e.Keyring();kid=ring.rotate()
        with self.assertRaises(e.Refused):ring.retire(kid)
    def test_no_active_key_refused(self):
        with self.assertRaises(e.Refused):e.seal(AEAD,e.Keyring(),self.archive,self.scope)
    def test_publication_readback(self):
        ev=p.publish(self.root,self.name,self.raw)
        self.assertTrue(ev['file_fsync'] and ev['readback'])
        self.assertEqual(self.dec(p.read_committed(self.root,self.name)),self.archive)
        self.assertEqual(p.partials(self.root),[])
    def test_create_only_conflict(self):
        p.publish(self.root,self.name,self.raw)
        other=e.seal(AEAD,self.keys,self.archive,self.scope)
        with self.assertRaises(FileExistsError):p.publish(self.root,self.name,other)
        self.assertEqual(p.read_committed(self.root,self.name),self.raw)
        self.assertEqual(p.partials(self.root),[])
    def test_invalid_input_not_published(self):
        with self.assertRaises(e.Refused):p.publish(self.root,self.name,b'not ciphertext')
        self.assertEqual(list(self.root.iterdir()),[])
    def test_publication_unsafe_name(self):
        with self.assertRaises(e.Refused):p.publish(self.root,'../bad.kops',self.raw)
    def test_missing_publication(self):
        with self.assertRaises(FileNotFoundError):p.read_committed(self.root,self.name)
    def test_altered_published_file_refused(self):
        p.publish(self.root,self.name,self.raw)
        (self.root/self.name).write_bytes(flip(self.raw,-1))
        self.refuse(p.read_committed(self.root,self.name))
    def check_crash(self,mode,code,exists):
        proc=self.child(mode)
        self.assertEqual(proc.returncode,code)
        self.assertEqual(proc.stdout,b'');self.assertEqual(proc.stderr,b'')
        self.assertEqual((self.root/self.name).exists(),exists)
        parts=p.partials(self.root);self.assertEqual(len(parts),1)
        if exists:self.assertEqual(self.dec(p.read_committed(self.root,self.name)),self.archive)
        else:
            with self.assertRaises(FileNotFoundError):p.read_committed(self.root,self.name)
        p.discard_partial(self.root,parts[0]);self.assertEqual(p.partials(self.root),[])
        if exists:
            self.assertEqual(p.read_committed(self.root,self.name),self.raw)
            with self.assertRaises(FileExistsError):p.publish(self.root,self.name,self.raw)
        else:
            p.publish(self.root,self.name,self.raw)
            self.assertEqual(self.dec(p.read_committed(self.root,self.name)),self.archive)
    def test_crash_during_write(self):self.check_crash('partial',81,False)
    def test_crash_before_link(self):self.check_crash('before_link',82,False)
    def test_crash_after_link(self):self.check_crash('after_link',83,True)
    def test_competing_publishers(self):
        other=e.seal(AEAD,self.keys,self.archive,self.scope)
        args=[sys.executable,'-B',str(e.HERE/'publish_child.py'),str(self.root),self.name,'normal']
        a=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV)
        b=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=ENV)
        try:
            # Both writers are launched before either is fed; input fits the pipe.
            for proc,raw in [(a,self.raw),(b,other)]:
                proc.stdin.write(raw);proc.stdin.close();proc.stdin=None
            results=[proc.communicate(timeout=30) for proc in (a,b)]
            self.assertEqual(sorted((a.returncode,b.returncode)),[0,73])
            self.assertEqual(results,[(b'',b''),(b'',b'')])
            self.assertEqual(p.read_committed(self.root,self.name),self.raw if a.returncode==0 else other)
            self.assertEqual(self.dec(p.read_committed(self.root,self.name)),self.archive)
            self.assertEqual(p.partials(self.root),[])
        finally:
            for proc in (a,b):
                if proc.poll() is None:proc.kill()
                proc.wait(timeout=10)
    def test_partial_cleanup_rejects_final_name(self):
        p.publish(self.root,self.name,self.raw)
        with self.assertRaises(e.Refused):p.discard_partial(self.root,self.name)
        self.assertEqual(p.read_committed(self.root,self.name),self.raw)
    def test_archive_size_limit(self):
        with self.assertRaises(e.Refused):e.seal(AEAD,self.keys,b'',self.scope)
    def test_readback_directory(self):
        (self.root/self.name).mkdir()
        with self.assertRaises(e.Refused):p.read_committed(self.root,self.name)

def run(aead,env):
    global AEAD,ENV
    AEAD=aead;ENV=env
    import io
    names=[t.id().rsplit('.',1)[-1] for t in unittest.defaultTestLoader.loadTestsFromTestCase(SecurityTests)]
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(SecurityTests)
    result=unittest.TextTestRunner(stream=io.StringIO(),verbosity=0).run(suite)
    failed=[t.id().rsplit('.',1)[-1] for t,_ in result.failures+result.errors]
    return {'tests':result.testsRun,'passed':result.testsRun-len(failed)-len(result.skipped),'failures':failed,'skips':len(result.skipped),'test_names':names,'actual_node_crypto':True,'actual_crash_processes':True,'directory_flush':'NOT_QUALIFIED_WINDOWS_DIRECTORY_FLUSH' if os.name=='nt' else 'FSYNC_OBSERVED'}
