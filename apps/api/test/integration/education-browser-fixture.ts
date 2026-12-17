import assert from 'node:assert/strict';
import { spawn, type ChildProcess } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

export async function browserClassroomFixture(options:{
  base:string; port:number; org:string; password:string; draftFile:string; world:string; release:string;
  teacher:{id:string}; a:{id:string}; b:{id:string}; c:{id:string}; colleague:{id:string};
}){
  const root=path.resolve(process.cwd(),'../..');
  const p=path.join(root,'tools','docs-screenshots','node_modules','playwright','index.mjs');
  assert.ok(existsSync(p),'Playwright absent: run npm run docs:screenshots:setup from Orgo root.');
  const playwright=await import(pathToFileURL(p).href);
  const webRoot=path.join(root,'apps','web');
  const next=path.join(root,'node_modules','next','dist','bin','next');
  assert.ok(existsSync(next),'Next runtime missing');
  const url='http://127.0.0.1:'+options.port;
  const child:ChildProcess=spawn(process.execPath,[next,'dev','--webpack','-H','127.0.0.1','-p',String(options.port)],{
    cwd:webRoot,env:{...process.env,NODE_ENV:'development',ORGO_API_URL:options.base.replace(/\/api\/v3$/,''),ORGO_EDU_KARACTER_URL:'http://127.0.0.1:8080/',ORGO_EDU_KHORUS_URL:'http://localhost:4173/',ORGO_EDU_KONSTELLATION_URL:'http://127.0.0.1:4321/kristals-publics/',NEXT_TELEMETRY_DISABLED:'1'},stdio:['ignore','pipe','pipe'],windowsHide:true,
  });
  let output='';child.stdout?.on('data',v=>output=(output+String(v)).slice(-9000));child.stderr?.on('data',v=>output=(output+String(v)).slice(-9000));
  child.on('error',error=>output+=String(error));
  let browser:any;
  try{
    const deadline=Date.now()+120000;
    let ready=false;
    while(Date.now()<deadline&&child.exitCode===null){
      try{const response=await fetch(url+'/education-session',{signal:AbortSignal.timeout(10000)});if(response.ok){ready=true;break;}}catch{}
      await new Promise(resolve=>setTimeout(resolve,1000));
    }
    assert.ok(ready,'Next education UI not ready: '+output);
    browser=await playwright.chromium.launch({headless:true});
    const teacherCtx=await browser.newContext(),aCtx=await browser.newContext(),colleagueCtx=await browser.newContext();
    const teacher=await teacherCtx.newPage(),a=await aCtx.newPage(),colleague=await colleagueCtx.newPage();
    const login=async(page:any,name:string,session='')=>{
      await page.goto(url+'/education-session'+(session?'#session='+session:''));
      await page.getByLabel('Organisation',{exact:true}).fill(options.org);
      await page.getByLabel('Courriel',{exact:true}).fill(name+'@example.test');
      await page.getByLabel('Mot de passe',{exact:true}).fill(options.password);
      await page.getByRole('button',{name:'Me connecter',exact:true}).click();
      await page.getByRole('heading',{name:'Rejoindre une séance'}).waitFor({timeout:30000});
    };
    await login(teacher,'teacher');
    await teacher.getByText('Préparation de l’enseignant uniquement',{exact:true}).click();
    await teacher.locator('input[type=file]').setInputFiles(options.draftFile);
    await teacher.getByLabel('World UUID').fill(options.world);
    await teacher.getByLabel('Release UUID').fill(options.release);
    await teacher.getByLabel('boulanger',{exact:true}).fill(options.a.id+'\n'+options.colleague.id);
    await teacher.getByLabel('fermier',{exact:true}).fill(options.b.id);
    await teacher.getByLabel('comptable',{exact:true}).fill(options.c.id);
    await teacher.getByLabel('J’ai revu les consignes', {exact:false}).check();
    await teacher.getByRole('button',{name:'Enregistrer la revue'}).click();
    const admit=teacher.getByRole('button',{name:'Admettre et créer les tâches'});
    await admit.waitFor({timeout:30000});const id=new URL(teacher.url()).hash.replace('#session=','');
    assert.match(id,/^[0-9a-f-]{36}$/i);
    await admit.click();
    await teacher.getByRole('button',{name:'Vérifier les étapes déverrouillables'}).waitFor({timeout:30000});
    await login(a,'boulanger',id);
    await a.getByRole('heading',{name:'boulanger · phase-1'}).waitFor({timeout:30000});
    assert.equal(await a.getByRole('heading',{name:'fermier · phase-2'}).count(),0);
    assert.equal(await a.getByRole('button',{name:'Clore la mission'}).count(),0);
    assert.equal(await a.getByText('Préparation de l’enseignant uniquement',{exact:true}).count(),0);
    await login(colleague,'unassigned',id);
    await colleague.getByRole('heading',{name:'boulanger · phase-1'}).waitFor({timeout:30000});
    await colleague.getByText('équipe de 2 élèves',{exact:false}).waitFor({timeout:10000});
    await colleague.getByLabel('Ma réponse ou ma description du livrable').fill('Production collective fictive');
    await colleague.getByRole('button',{name:'Remettre à l’enseignant'}).click();
    await colleague.getByText('Travail : Production collective fictive',{exact:true}).waitFor({timeout:30000});
    await teacher.getByRole('button',{name:'Actualiser',exact:true}).click();
    const article=teacher.locator('article').filter({has:teacher.getByRole('heading',{name:'boulanger · phase-1'})});
    await article.getByLabel('Rétroaction').fill('Remise commune validée');
    await article.getByRole('button',{name:'Valider',exact:true}).click();
    await article.getByText('Validée',{exact:true}).waitFor({timeout:30000});
    await a.getByRole('button',{name:'Actualiser',exact:true}).click();
    await a.getByText('Remise commune validée',{exact:false}).waitFor({timeout:30000});
    // Teacher workflow uses native cancellation, not an abandoned fixture.
    teacher.on('dialog',(dialog:any)=>dialog.accept());
    await teacher.getByRole('button',{name:'Annuler la séance'}).click();
    await teacher.getByText('Séance : Annulée',{exact:false}).waitFor({timeout:30000});
    await colleague.getByRole('button',{name:'Se déconnecter'}).click();
    await colleague.getByRole('heading',{name:'Connexion à mon compte'}).waitFor({timeout:30000});
    assert.equal(await colleague.getByText('Production collective fictive',{exact:false}).count(),0);
    console.log('EDU_BROWSER_CHECK real-cookie-team-role-projection-review-signout PASS');
  }finally{
    await browser?.close();
    if(child.exitCode===null&&child.signalCode===null){
      // On Windows, Next dev spawns a server process. Terminate only this fixture tree.
      if(process.platform==='win32'){
        await new Promise<void>(resolve=>{const kill=spawn('taskkill',['/PID',String(child.pid),'/T','/F'],{stdio:'ignore',windowsHide:true});kill.once('exit',()=>resolve());kill.once('error',()=>{child.kill();resolve();});});
      }else child.kill();
    }
  }
}
