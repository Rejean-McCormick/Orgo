"""Orgo host-side KSM candidate projection; invokes scenario-injector validate/plan only.
Location: tools/scenario-injector/project_kristal_mosaic.py
No request to Orgo, task assignment or workflow publication is executed.
"""
from pathlib import Path
import argparse, json, os, subprocess, sys, tempfile

def project(doc,output,cli):
    from reader import VERSION, UNIVERSE, require, write
    counts={'worlds':0,'checkpoints':0,'planned_create_tasks':0}
    for row in doc['worlds']:
        w=row['world'];source=row['source'];key=w['world_key'];e=w['editorial'];root=output/'world-packs'/key
        order=[];checkpoints={}
        for s in w['scenes']:
            cp=s['checkpoint'];t=s['topic'];topic=t['key'];suffix=VERSION.replace('.','')
            order.append(cp);kind=key.replace('-','_')+'_'+cp.lower();code=kind+'_'+suffix
            name=t['title'].split(' — ',1)[1]
            narrative=' / '.join(a['content'] for a in s['contributions'])
            meta={'synthetic':True,'epistemic_status':'synthetic_demo_fixture','world_key':key,'universe_key':UNIVERSE,
                  'checkpoint':cp,'release':VERSION,'review_only':True,'scenario_topic_ref':topic,'kristal_source':source,'knowledge_references':row['knowledge'],'knowledge_gaps':w['knowledge_gaps']}
            actions=[{'type':'CREATE_CASE','input':{'title':'$signal.title','description':'$signal.description','label':'$signal.label','severity':'$signal.severity','metadata':meta}}]
            for task in s['review_tasks']:
                actions.append({'type':'CREATE_TASK','input':{'title':f'[{key}/{cp}] '+task['title'],'description':task['description'],
                            'label':'$signal.label','type':'scenario','category':'request','case_id':'$case','priority':'MEDIUM',
                            'metadata':{**meta,'step_ref':task['step_ref']}}})
            d={'schema_version':'orgo.scenario.v1','scenario':{'id':topic+'-'+suffix,'title':t['title'],
               'description':narrative,'synthetic':True,'epistemic_status':'synthetic_demo_fixture','correlation_id':'corr.'+topic+'.'+suffix},
               'operations':[{'op':'publish_workflow','ref':'workflow.main','code':code,'content':{'rules':[{'id':code,'enabled':True,'match':{'source':'API','type':kind},'actions':actions}]}},
                {'op':'create_signal','ref':'signal.main','workflow_ref':'workflow.main','input':{'source':'api','external_reference':topic+':'+VERSION,
                 'type':kind,'category':'request','severity':'MODERATE','label':'2.11','title':f'[{key}/{cp}] '+name,'description':narrative,'payload':meta}},
                {'op':'wait_signal','signal_ref':'signal.main','timeout_seconds':30}]}
            rel='scenarios/'+cp+'.scenario.json';f=root/rel;write(f,d)
            for cmd in ('validate','plan'):
                env={k:v for k,v in os.environ.items() if k not in ('NODE_OPTIONS','NODE_PATH')}
                result=subprocess.run(['node',str(cli),cmd,str(f)],capture_output=True,encoding='utf-8',errors='strict',timeout=60,env=env)
                require(result.returncode==0,f'{key}/{cp} {cmd}: '+result.stdout+result.stderr)
                require(json.loads(result.stdout).get('ok') is True,f'{key}/{cp} {cmd} refused')
            checkpoints[cp]={'scenario':rel,'mutates_orgo':True,'status':'synthetic_review_only'}
            counts['checkpoints']+=1;counts['planned_create_tasks']+=len(s['review_tasks'])
        write(root/'world-pack.json',{'format':'orgo.world.pack.v1','world':{'key':key,'title':e['fr']['title'],'description':e['fr']['story'],'synthetic':True,'release':VERSION},
             'target':{'product':'Orgo','injector_schema':'orgo.scenario.v1','default_api_url':'http://127.0.0.1:4000/api/v3','organization_key':None,'write_boundary':'Orgo/tools/scenario-injector only'},
             'checkpoint_order':order,'checkpoints':checkpoints,'kristal_source':source,
             'invariants':['Synthetic review tasks only; no assignment to real people or minors','Each checkpoint is an independent case; sequencing is manual and not enforced by the injector','No authority, credential, clinical action or external notification implied by completion','Dedicated sandbox organization required before runtime injection']})
        counts['worlds']+=1;print(f'PASS Orgo validate + plan: {key}, {len(order)} checkpoints',flush=True)
    write(output/'projection-receipt.json',{'format':'koali.ksm.projection-receipt/1','target':'Orgo','revision':VERSION,
         'source_commitment':doc['collection_commitment'],'counts':counts,'native_validation':'orgo.scenario.v1 validate + plan','database_writes':False,'activation':False})
    return counts

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--integration',type=Path,required=True);p.add_argument('--framework',type=Path,required=True);p.add_argument('--host-root',type=Path,help='Explicit host checkout for pre-install qualification');p.add_argument('--knowledge-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    cli=(a.host_root.resolve()/'tools/scenario-injector/cli.mjs') if a.host_root else Path(__file__).resolve().parent/'cli.mjs'
    sys.path.insert(0,str(a.integration.resolve()))
    from reader import load_collection,require
    output=a.output.resolve();require(not output.exists(),'output exists');output.parent.mkdir(parents=True,exist_ok=True)
    doc=load_collection(a.framework,a.knowledge_root)
    with tempfile.TemporaryDirectory(prefix='.ksm-orgo-',dir=output.parent) as tmp:
        stage=Path(tmp)/'projection';stage.mkdir();counts=project(doc,stage,cli)
        require(not output.exists(),'output collision');os.rename(stage,output)
    print(json.dumps(counts,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
