"""Actual short-lived custodian/witness subprocesses, encryption and SQLite files."""
from persistent_cycle import *
import shutil,sqlite3,tempfile,unittest
AEAD=None

class CustodyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.base=Path(cls.tmp.name)
        cls.archive=b'Synthetic recovery data\x00\xff'*64;cls.scope={'instance':'fixture','generation':1,'anchor':'a'*64}
        cls.digest=e.digest(cls.archive)
        work=cls.base/'build';c=Client(AEAD,work,cls.scope,cls.digest)
        cls.k1=c.create()['active'];cls.first=c.seal(cls.archive);c.admit(cls.first)
        shutil.copytree(work,cls.base/'one')
        cls.k2=c.rotate(cls.first)['active'];cls.second=c.seal(cls.archive)
        shutil.copytree(work,cls.base/'rotating')
        c.admit(cls.second);shutil.copytree(work,cls.base/'two')
        c.retire(cls.second,cls.k1);shutil.copytree(work,cls.base/'final')
        cls.addClassCleanup(cls.tmp.cleanup)
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup);self.root=Path(self.folder.name)/'state'
    def use(self,name='final'):
        shutil.copytree(self.base/name,self.root);return Client(AEAD,self.root,self.scope,self.digest)
    def refusal(self,fn,reason=None):
        with self.assertRaises(e.Refused) as cm:fn()
        if reason:self.assertEqual(str(cm.exception),reason)
    def restored(self,c,raw=None):
        self.assertEqual(unb64(c.open(raw or self.second)['archive']),self.archive)
    def test_restart_recovery(self):
        c=self.use();self.restored(c);s=c.call('status')
        self.assertEqual(s['revision'],5);self.assertEqual(s['states'],{self.k1:'RETIRED',self.k2:'ACTIVE'})
        self.restored(Client(AEAD,self.root,self.scope,self.digest))
    def test_key_retirement_persistent(self):
        c=self.use();self.refusal(lambda:c.open(self.first),'key_disabled')
    def test_decrypt_only_after_restart(self):
        c=self.use('rotating');self.assertEqual(c.open(self.first)['key_state'],'DECRYPT_ONLY')
    def test_previous_publication_replay(self):
        c=self.use('two');self.refusal(lambda:c.open(self.first),'publication_not_current')
    def test_old_key_cannot_readmit(self):
        c=self.use('two');self.refusal(lambda:c.admit(self.first),'publication_not_active_key')
    def test_second_admission_same_key_refused(self):
        c=self.use('one');new=c.seal(self.archive)
        self.refusal(lambda:c.admit(new),'publication_already_admitted_for_key')
        self.restored(c,self.first)
    def test_wrong_scope(self):
        self.use();c=Client(AEAD,self.root,{**self.scope,'generation':2},self.digest)
        self.refusal(lambda:c.open(self.second),'witness_binding_mismatch')
    def test_wrong_expected_archive(self):
        self.use();c=Client(AEAD,self.root,self.scope,'0'*64)
        self.refusal(lambda:c.open(self.second),'witness_binding_mismatch')
    def test_lost_master(self):
        c=self.use();(self.root/'key-credential/master.key').unlink();self.refusal(lambda:c.open(self.second))
    def test_wrong_master(self):
        c=self.use();(self.root/'key-credential/master.key').write_bytes(secrets.token_bytes(32));self.refusal(lambda:c.open(self.second),'cipher_authentication_or_execution_failed')
    def test_lost_ring(self):
        c=self.use();(self.root/'key-state/ring.bin').unlink();self.refusal(lambda:c.open(self.second))
    def test_lost_witness(self):
        c=self.use();p=self.root/'witness-state/ledger.db';p.unlink();self.refusal(lambda:c.open(self.second),'witness_missing');self.assertFalse(p.exists())
    def test_lost_witness_credential(self):
        c=self.use();(self.root/'witness-credential/mac.key').unlink();self.refusal(lambda:c.open(self.second))
    def test_wrong_witness_credential(self):
        c=self.use();(self.root/'witness-credential/mac.key').write_bytes(secrets.token_bytes(32));self.refusal(lambda:c.open(self.second),'witness_integrity')
    def test_ring_tamper(self):
        c=self.use();p=self.root/'key-state/ring.bin';raw=p.read_bytes();p.write_bytes(raw[:-1]+bytes([raw[-1]^1]));self.refusal(lambda:c.open(self.second),'ring_witness_mismatch')
    def test_witness_tamper(self):
        c=self.use();db=sqlite3.connect(self.root/'witness-state/ledger.db')
        try:db.execute("UPDATE ledger SET mac=? WHERE seq=0",('0'*64,));db.commit()
        finally:db.close()
        self.refusal(lambda:c.open(self.second),'witness_integrity')
    def test_ring_rollback(self):
        c=self.use();shutil.copyfile(self.base/'two/key-state/ring.bin',self.root/'key-state/ring.bin')
        self.refusal(lambda:c.open(self.second),'ring_witness_mismatch')
    def test_witness_rollback(self):
        c=self.use();shutil.copyfile(self.base/'two/witness-state/ledger.db',self.root/'witness-state/ledger.db')
        self.refusal(lambda:c.open(self.second),'ring_witness_mismatch')
    def test_publication_witness_rollback(self):
        c=self.use('two');shutil.copyfile(self.base/'rotating/witness-state/ledger.db',self.root/'witness-state/ledger.db')
        self.refusal(lambda:c.open(self.first),'ring_witness_mismatch')
    def test_stale_compare_and_set(self):
        c=self.use();h=c.witness('status');self.refusal(lambda:c.witness('begin',expected='0'*64,state=h['state']),'witness_stale_head')
        self.assertEqual(c.witness('status'),h)
    def test_competing_intents(self):
        import concurrent.futures
        c=self.use();h=c.witness('status')
        def begin(i):
            s={**h['state'],'ring_rev':6,'ring_sha':str(i)*64}
            try:return c.witness('begin',expected=h['head'],state=s)['phase']
            except e.Refused as ex:return str(ex)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            out=list(pool.map(begin,(1,2)))
        self.assertEqual(sorted(out),['INTENT','witness_stale_head'])
        self.refusal(lambda:c.open(self.second),'witness_unresolved_intent')
    def test_witness_tail_truncation(self):
        c=self.use();db=sqlite3.connect(self.root/'witness-state/ledger.db')
        try:db.execute('DELETE FROM ledger WHERE seq=(SELECT max(seq) FROM ledger)');db.commit()
        finally:db.close()
        self.refusal(lambda:c.open(self.second),'witness_unresolved_intent')
    def test_wrong_scope_transition(self):
        c=self.use();h=c.witness('status');s={**h['state'],'domain':uuid.uuid4().hex,'ring_rev':6,'ring_sha':'a'*64}
        self.refusal(lambda:c.witness('begin',expected=h['head'],state=s),'witness_scope_changed')
    def test_nonmonotonic_transition(self):
        c=self.use();h=c.witness('status');self.refusal(lambda:c.witness('begin',expected=h['head'],state=h['state']),'witness_transition_refused')
    def test_crash_after_intent(self):
        c=self.use('one');self.refusal(lambda:c.rotate(self.first,crash='after_intent'),'interrupted_91')
        self.assertEqual(c.witness('status')['phase'],'INTENT')
        self.refusal(lambda:c.open(self.first),'witness_unresolved_intent')
        self.refusal(lambda:c.rotate(self.first),'witness_unresolved_intent')
    def test_crash_after_ring(self):
        c=self.use('one');self.refusal(lambda:c.rotate(self.first,crash='after_ring'),'interrupted_92')
        self.assertEqual(c.witness('status')['phase'],'INTENT')
        self.refusal(lambda:c.open(self.first),'witness_unresolved_intent')
    def test_crash_after_commit(self):
        c=self.use('one');self.refusal(lambda:c.rotate(self.first,crash='after_commit'),'interrupted_93')
        s=c.call('status');self.assertEqual(s['revision'],3);self.assertEqual(s['states'][self.k1],'DECRYPT_ONLY')
        self.restored(c,self.first);self.refusal(lambda:c.rotate(self.first),'rotation_without_current_publication')
    def test_corrupt_publication(self):
        c=self.use();raw=self.second[:-1]+bytes([self.second[-1]^1]);self.refusal(lambda:c.open(raw),'publication_not_current')
    def test_retire_before_new_admission_refused(self):
        c=self.use('rotating');self.refusal(lambda:c.retire(self.first,self.k1),'retirement_without_active_publication')
    def test_active_key_retirement_refused(self):
        c=self.use();self.refusal(lambda:c.retire(self.second,self.k2),'retirement_refused')
    def test_joint_rollback_limit_observed(self):
        # Required LIMIT observation, not a security success: if both domains
        # and their common host can be reverted, an old matching state is accepted.
        c=self.use()
        for rel in ('key-state/ring.bin','witness-state/ledger.db'):
            shutil.copyfile(self.base/'one'/rel,self.root/rel)
        self.restored(c,self.first)
        self.assertEqual(c.call('status')['revision'],2)

def run(aead):
    global AEAD;AEAD=aead
    import io
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(CustodyTests)
    names=[x.id().rsplit('.',1)[-1] for x in suite]
    res=unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    failures=[{'name':x.id().rsplit('.',1)[-1],'classification':'TEST_ERROR_OR_ASSERTION'} for x,_ in res.failures+res.errors]
    return {'tests':res.testsRun,'passed':res.testsRun-len(failures)-len(res.skipped),'names':names,'failures':failures,'skips':len(res.skipped),'joint_rollback':'LIMIT_OBSERVED' if res.wasSuccessful() else 'NOT_CONFIRMED','actual_subprocesses':True,'actual_sqlite':True}
