import {createRequire} from 'node:module';
import path from 'node:path';
const req=createRequire(import.meta.url);
const prisma=req.resolve('prisma/package.json');
if(req(prisma).version!=='5.14.0')throw Error('Prisma version');
console.log(JSON.stringify({cli:path.resolve(path.dirname(prisma),'build/index.js'),tsx:import.meta.resolve('tsx')}));
