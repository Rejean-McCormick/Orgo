// Read the actual generated client schema; never generate or write owner files.
import {createRequire} from 'node:module';
import {readFileSync,writeFileSync} from 'node:fs';
import path from 'node:path';
const root=path.resolve(process.argv[2]);
const out=path.resolve(process.argv[3]);
const req=createRequire(path.join(root,'apps/api/package.json'));
const entry=req.resolve('@prisma/client');
const generated=createRequire(entry).resolve('.prisma/client/index.js');
if(req('@prisma/client').Prisma.prismaVersion.client!=='5.14.0')throw Error('Prisma client version mismatch');
if(req(req.resolve('prisma/package.json')).version!=='5.14.0')throw Error('Prisma CLI version mismatch');
writeFileSync(out,readFileSync(path.join(path.dirname(generated),'schema.prisma')),{flag:'wx'});
console.log('LOT12_PRISMA_PAIR_STAGED');
