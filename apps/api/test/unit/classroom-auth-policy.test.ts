import {test} from 'node:test';
import assert from 'node:assert/strict';
import {classroomAccountBucket,classroomAuthLimit} from '../../src/orgo/modules/identity/classroom-auth-policy';
test('class limit is bounded and available only in explicit local qualification',()=>{
 assert.equal(classroomAuthLimit({}),10);
 assert.equal(classroomAuthLimit({ORGO_EDU_CLASSROOM_AUTH_LIMIT:'60'}),10);
 const local={ORGO_EDUCATION_RUNTIME:'local-qualification'};
 for(const invalid of ['99','100','0','NaN','60.0',' 60'])assert.equal(classroomAuthLimit({...local,ORGO_EDU_CLASSROOM_AUTH_LIMIT:invalid}),10);
 assert.equal(classroomAuthLimit({...local,ORGO_EDU_CLASSROOM_AUTH_LIMIT:'60'}),60);
 const key=classroomAccountBucket('127.0.0.1','demo','PUPIL@example.test');
 assert.equal(key,classroomAccountBucket('127.0.0.1','demo','pupil@example.test'));
 assert.ok(!key.includes('pupil'));assert.notEqual(key,classroomAccountBucket('127.0.0.2','demo','pupil@example.test'));
});
