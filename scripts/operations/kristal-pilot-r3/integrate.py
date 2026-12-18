"""One batch: current local native pilot, then explicit installation of a NEW folder."""
import argparse,hashlib,json,os,shutil,tempfile,time,uuid,zipfile
from pathlib import Path
import pilot as p
PASS='ORGO_LOCAL_PILOT_ADOPTED_PRODUCTION_BLOCKED'
DEST='Orgo/Orgo/scripts/operations/kristal-pilot-r3'
REQUIRED={'stage_owner','lot11_evidence_and_reviewed_delta','prisma_current_pair','architecture','compile_and_typecheck','module_graph','persistent_postgres','protected_migrate','migration_history','catalog','acl','protected_seed','education_fixture_row','actual_api','actual_worker','local_drained','independent_committed_fence','capture_gate','education_in_capture','authenticated_kristal','read_only_dump','restore_closed','restore_equal','reconciliation_closed','education_row_unchanged','persistent_db_stopped','fresh_process_archive_readback','owner_pins_before','owner_pins_after'}
def accept_native(r):
    c=r['checks']
    p.need(r['format']=='orgo-owner-local-pilot/2' and r['status']==p.NEEDS and REQUIRED<=set(c) and all(v['verdict']=='PASS' for v in c.values()),'current_native_pilot_not_pass')
    p.need(r['production'] is False and r['target_activation'] is False and r['pack_manifest_sha256']==p.digest((p.HERE/'pack_pins.json').read_bytes()),'qualification_binding')
    before=c['owner_pins_before']['evidence'];after=c['owner_pins_after']['evidence'];staged=c['stage_owner']['evidence']
    p.need(before['strict_pins']==after['strict_pins']==551 and before['snapshot_pins']==after['snapshot_pins']==553 and before['source_snapshot_sha256']==after['source_snapshot_sha256']==staged['source_snapshot_sha256']==p.snapshot_id() and staged['editable_files_frozen']==2 and c['pack_integrity']['evidence']==p.pack(),'qualification_pins')
    p.need(before['snapshot_editable_hashes']==after['snapshot_editable_hashes']=={k:p.PINS[k] for k in sorted(p.EDITABLE)},'qualification_snapshot_binding')
    p.need(len(c['migration_history']['evidence'])==3 and c['catalog']['evidence']['tables']==79 and c['source_inventory']['evidence']['tables']==80 and c['source_inventory']['evidence']['education_rows']==1 and c['read_only_dump']['evidence']['table_data_entries']==80 and c['restore_closed']['evidence']['target_business_tables']==79,'qualification_catalog')
    p.need(c['persistent_db_stopped']['evidence']=={'container_stopped':True,'volume_retained':True} and c['education_row_unchanged']['evidence'] is True,'qualification_closed')
def destination(root):
    parent=root/Path(DEST).parent
    for item in (root,*root.parents):p.strict_dir(item)
    part=root
    for item in Path(DEST).parent.parts:
        part=part/item;p.strict_dir(part)
    target=parent/Path(DEST).name
    p.need(not os.path.lexists(target),'existing_pilot_directory_refused')
    return target
def install(root,native):
    accept_native(native);p.current_owners(root)
    dest=destination(root)
    stage=dest.parent/('.kristal-pilot-install-'+uuid.uuid4().hex);stage.mkdir()
    try:
        pins=json.loads((p.HERE/'pack_pins.json').read_text())
        for rel,h in pins.items():
            src=p.g.owner_check.target(p.HERE,rel)
            target=stage/rel;target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src,target);p.need(p.digest(target.read_bytes())==h,'install_hash')
        shutil.copyfile(p.HERE/'pack_pins.json',stage/'pack_pins.json')
        p.current_owners(root);destination(root);stage.rename(dest)
        p.need(all(p.digest((dest/k).read_bytes())==v for k,v in pins.items()),'installed_hash')
        p.current_owners(root)
        return {'directory':DEST,'files':len(pins)+1,'new_directory_only':True,'existing_owner_files_modified':0,'owner_observation_after':p.current_owners(root)}
    finally:
        if stage.exists():shutil.rmtree(stage)
def main():
    cl=argparse.ArgumentParser();cl.add_argument('--workspace',type=Path,default=Path(r'C:\mycode'));cl.add_argument('--data-root',type=Path,required=True);cl.add_argument('--out',type=Path,default=Path.home()/'Downloads');args=cl.parse_args()
    root=args.workspace.absolute();start=time.monotonic();report={'format':'orgo-lot12-integration/1','status':'BLOCKED_OR_INCOMPLETE','production':False,'target_activation':False,'adoption':None};raw=None
    try:
        p.pack();p.current_provenance();p.current_owners(root);destination(root)
        with tempfile.TemporaryDirectory(prefix='orgo12-report-') as tmp:
            rc=p.main(['--workspace',str(root),'--data-root',str(args.data_root),'--out',tmp,'--accept-test-data-only'])
            report_paths=list(Path(tmp).glob('Kristal_Operations_Lot12_Native_*.zip'))
            p.need(len(report_paths)==1,'native_report_missing')
            with zipfile.ZipFile(report_paths[0]) as z:
                p.need(z.testzip() is None,'native_report_crc');raw=z.read('report.json')
            native=json.loads(raw);report['native_status']=native['status'];report['native_checks']=len(native['checks'])
        p.need(rc==0,'native_pilot_failed')
        accept_native(native);p.current_owners(root)
        print('Nouveau repertoire uniquement: '+str(destination(root)),flush=True)
        print('Aucun fichier existant, Compose, base de donnees ou migration modifie. Pilote de test uniquement.',flush=True)
        if input('Adopter le pilote local qualifie (O/N)? ').strip().upper()!='O':
            report['status']='ORGO_CURRENT_PILOT_QUALIFIED_NOT_ADOPTED'
        else:
            report['adoption']=install(root,native);report['status']=PASS
    except (Exception,KeyboardInterrupt,EOFError) as ex:
        report['error']=p.q.error_facts(ex)
    finally:
        report['elapsed_seconds']=round(time.monotonic()-start,3)
        args.out.mkdir(parents=True,exist_ok=True)
        path=args.out/('Kristal_Operations_Lot12_Result_'+uuid.uuid4().hex[:12]+'.zip')
        with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED) as z:
            z.writestr('report.json',p.dumpjson(report))
            if raw:z.writestr('native_report.json',raw)
        print(report['status'],path,sep='\n',flush=True)
    return int(report['status']!=PASS)
if __name__=='__main__':raise SystemExit(main())
