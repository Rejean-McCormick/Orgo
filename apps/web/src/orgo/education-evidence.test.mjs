import { test } from 'node:test';
import assert from 'node:assert/strict';
import { evidenceFiles } from './education-evidence.ts';

const sample = (length, text) => ({
  format:'orgo.education-reviewed-evidence/1', session_id:'00000000-0000-4000-8000-000000000001',
  revision:5, mission_id:'demo', source_version:'1.1', course_id:null, automatic_grade:false,
  items:Array.from({length}, (_,n)=>({step_id:'s-'+n,role:'dessin',curriculum_ids:['art'],
    review:'teacher_accepted',observation:text})),
});
test('single file keeps the compatible original envelope',async()=>{
  for(const n of [0,1,80]){
    const data=sample(n,'OK');
    const files=evidenceFiles(data,data.session_id,5);
    assert.equal(files.length,1);
    assert.deepEqual(JSON.parse(await files[0].text()),data);
  }
});
test('large UTF-8 exports retain order, revision and every observation',async()=>{
  for(const text of ['é'.repeat(4000),'🌱'.repeat(2000),'漢'.repeat(4000)]){
    const data=sample(80,text);
    const files=evidenceFiles(data,data.session_id,5);
    assert.ok(files.length>1);
    const items=[];
    for(const [i,file] of files.entries()){
      assert.ok(file.size<=400000);
      const batch=JSON.parse(await file.text());
      assert.deepEqual(batch.batch,{number:i+1,count:files.length,total_items:80});
      assert.equal(batch.revision,5);
      assert.equal(batch.session_id,data.session_id);
      assert.equal(batch.source_version,data.source_version);
      items.push(...batch.items);
    }
    assert.deepEqual(items,data.items);
  }
});
test('mismatched snapshots, grading and unreviewed items are rejected',()=>{
  const data=sample(1,'OK');
  assert.throws(()=>evidenceFiles(data,data.session_id,3));
  assert.throws(()=>evidenceFiles(data,'other',5));
  assert.throws(()=>evidenceFiles({...data,automatic_grade:true},data.session_id,5));
  data.items[0].review='pending';
  assert.throws(()=>evidenceFiles(data,data.session_id,5));
});
