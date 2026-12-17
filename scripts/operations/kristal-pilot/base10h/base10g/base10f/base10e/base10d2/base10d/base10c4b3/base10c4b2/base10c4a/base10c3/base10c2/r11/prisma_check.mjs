// R4: retain conservative R3 comparison; accept only the exact reviewed 5.14.0 pair.
// Proof: preuves/PRISMA_DIFF_REVIEW.json and reconstructed normalized schemas.
const reviewedOwner = "851b1c3aac00fdb14809bd38fdd240c62675da92a2287b786cf385681c8e0ddd";
const reviewedGenerated = "bf4f2bdf73e9f8bd49e4ec64fadf5c5ab569971ef056b84625f4482b75595617";
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const sha = s => createHash('sha256').update(s,'utf8').digest('hex');
const normalized = s => s.replace(/\r\n/g,'\n').trim();
// Preserve nonblank line boundaries, quoted literals, comment contents, words,
// numbers, compound sigils and all punctuation. Ignore only horizontal spacing
// between tokens. Unknown syntax cannot be silently dropped.
export function lexicalLines(s){
  const lines=[];
  for(const line of normalized(s).split('\n')){
    const tokens=[];
    const re=/[ \t]+|"(?:[^"\\\r\n]|\\.)*"|\/\/.*$|@@|[A-Za-z_][A-Za-z_0-9]*|[0-9]+(?:\.[0-9]+)?|[^ \t]/gy;
    let i=0;
    while(i<line.length){
      re.lastIndex=i; const m=re.exec(line);
      if(!m)throw Error('unsupported schema text');
      if(!/^[ \t]+$/.test(m[0]))tokens.push(m[0]);
      i=re.lastIndex;
    }
    if(tokens.length)lines.push(tokens);
  }
  return lines;
}
export function compareSchemas(owner,generated){
  const a=normalized(owner),b=normalized(generated);
  const hashes={owner:sha(a),generated:sha(b)};
  if(a===b)return {mode:'exact_normalized',...hashes};
  if(hashes.owner===reviewedOwner && hashes.generated===reviewedGenerated)
    return {mode:'reviewed_prisma_514_pair',...hashes};
  const x=JSON.stringify(lexicalLines(a)),y=JSON.stringify(lexicalLines(b));
  return {mode:x===y?'horizontal_spacing_only':'content_or_layout_mismatch',...hashes,owner_lexical:sha(x),generated_lexical:sha(y)};
}
export function checkPrisma(root,boot=()=>{}){
  boot('resolve_prisma_client');
  const req=createRequire(path.join(root,'apps/api/package.json'));
  const clientEntry=req.resolve('@prisma/client');
  boot('resolve_generated_prisma');
  const generated=createRequire(clientEntry).resolve('.prisma/client/index.js');
  boot('verify_generated_schema');
  const result=compareSchemas(readFileSync(path.join(root,'apps/api/prisma/schema.prisma'),'utf8'),readFileSync(path.join(path.dirname(generated),'schema.prisma'),'utf8'));
  console.log('OPS09_PRISMA_CHECK '+JSON.stringify(result));
  if(result.mode==='content_or_layout_mismatch'){
    console.log('OPS09_SCHEMA_HASHES '+JSON.stringify({generated:result.generated,owner:result.owner}));
    throw Object.assign(new Error('generated Prisma schema differs'),{code:'OPS09_SCHEMA_MISMATCH'});
  }
  boot('verify_prisma_version');
  if(req('@prisma/client').Prisma.prismaVersion.client!=='5.14.0')throw Object.assign(new Error('generated Prisma version differs'),{code:'OPS09_PRISMA_VERSION_MISMATCH'});
  return {req,result};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href){
  try { checkPrisma(path.resolve(process.argv[2]),name=>console.log('OPS09_BOOT '+name)); }
  catch(e){
    const code=typeof e?.code==='string'&&/^(?:OPS09_[A-Z_]+|ERR_[A-Z_]+|MODULE_NOT_FOUND|ENOENT|EACCES|EPERM)$/.test(e.code)?e.code:'UNKNOWN';
    console.log('OPS09_PREFLIGHT_ERROR '+code);
    process.exitCode=code==='OPS09_SCHEMA_MISMATCH'?42:1;
  }
}
