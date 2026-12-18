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
    const teacherCtx=await browser.newContext({viewport:{width:1280,height:900}}),aCtx=await browser.newContext({viewport:{width:1024,height:768}}),colleagueCtx=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
    // A literal JS init script is intentional. Transpiled TS callbacks can contain
    // helper references (e.g. __name) which are not defined in the browser.
    // Publish the fixture marker only after both mocks are installed successfully.
    await aCtx.addInitScript({content:`
      (() => {
        const counters = {speak:0,pause:0,resume:0,cancel:0};
        class SyntheticUtterance {
          constructor(text) { this.text = text; }
        }
        const mock = {
          getVoices:() => [{lang:'fr-CA',localService:true,name:'Synthetic local fixture'}],
          addEventListener:() => {}, removeEventListener:() => {},
          speak:(utterance) => { counters.speak++; if(utterance.onstart) utterance.onstart(); },
          pause:() => { counters.pause++; },
          resume:() => { counters.resume++; },
          cancel:() => { counters.cancel++; }
        };
        Object.defineProperty(window,'SpeechSynthesisUtterance',{configurable:true,value:SyntheticUtterance});
        Object.defineProperty(window,'speechSynthesis',{configurable:true,value:mock});
        Object.defineProperty(window,'__facetSpeechTest',{value:counters});
        Object.defineProperty(window,'__facetSpeechMock',{value:mock});
        Object.defineProperty(window,'__facetUtteranceMock',{value:SyntheticUtterance});
      })();
    `});
    await colleagueCtx.addInitScript({content:`
      (() => {
        const mock = {getVoices:()=>[],addEventListener:()=>{},removeEventListener:()=>{},cancel:()=>{}};
        Object.defineProperty(window,'speechSynthesis',{configurable:true,value:mock});
        Object.defineProperty(window,'__facetTextOnlyMock',{value:mock});
      })();
    `});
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
    const resourceEditor=teacher.locator('details.edu-resource-editor');
    await resourceEditor.waitFor({state:'visible',timeout:30000});
    if(await resourceEditor.getAttribute('open')===null)
      await resourceEditor.locator(':scope > summary').click();
    assert.notEqual(await resourceEditor.getAttribute('open'),null,'Resource editor did not open');
    const activity=resourceEditor.getByRole('combobox',{name:'Activité',exact:true});
    await activity.waitFor({state:'visible',timeout:10000});
    assert.equal(await activity.getAttribute('id'),'edu-resource-step');
    await activity.selectOption('phase-1');
    assert.equal(await activity.inputValue(),'phase-1');
    await resourceEditor.getByLabel('Titre de la ressource',{exact:true}).fill('Référence synthétique Facet');
    await resourceEditor.getByLabel('Contenu de référence ou consigne d’aide',{exact:true}).fill('Texte source fictif, sans donnée personnelle.');
    await resourceEditor.getByRole('button',{name:'Ajouter la ressource',exact:true}).click();
    await resourceEditor.getByText('Référence synthétique Facet',{exact:true}).waitFor({state:'visible',timeout:10000});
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
    await a.getByText('Référence synthétique Facet',{exact:true}).click();
    await a.getByText('Texte source fictif, sans donnée personnelle.',{exact:true}).waitFor({timeout:10000});
    const mockReady=await a.evaluate(()=>{
      const w=window as any;
      return !!w.__facetSpeechTest&&w.speechSynthesis===w.__facetSpeechMock&&
        w.SpeechSynthesisUtterance===w.__facetUtteranceMock&&
        w.speechSynthesis.getVoices()[0]?.localService===true&&w.speechSynthesis.getVoices()[0]?.lang==='fr-CA';
    });
    assert.equal(mockReady,true,'The isolated local speech mock was not installed');
    const speech=async()=>a.evaluate(()=>(window as any).__facetSpeechTest);
    assert.deepEqual(await speech(),{speak:0,pause:0,resume:0,cancel:0},'No automatic audio before user action');
    await a.getByRole('button',{name:'Lire la consigne'}).click();
    await a.getByText('Lecture en cours',{exact:true}).waitFor({timeout:10000});
    assert.deepEqual(await speech(),{speak:1,pause:0,resume:0,cancel:0},'Read invokes only the local speech fixture');
    await a.getByRole('button',{name:'Pause',exact:true}).click();
    await a.getByText('Lecture en pause',{exact:true}).waitFor({timeout:10000});
    assert.deepEqual(await speech(),{speak:1,pause:1,resume:0,cancel:0},'Pause invokes the speech fixture');
    await a.getByRole('button',{name:'Reprendre',exact:true}).click();
    await a.getByText('Lecture en cours',{exact:true}).waitFor({timeout:10000});
    assert.deepEqual(await speech(),{speak:1,pause:1,resume:1,cancel:0},'Resume invokes the speech fixture');
    await a.getByRole('button',{name:'Arrêter',exact:true}).click();
    await a.getByText('Lecture facultative. La consigne reste affichée.',{exact:true}).waitFor({timeout:10000});
    assert.deepEqual(await speech(),{speak:1,pause:1,resume:1,cancel:1},'Stop cancels the speech fixture');
    assert.equal(await a.locator('.edu-learner-grid').evaluate((el:any)=>getComputedStyle(el).gridTemplateColumns.split(' ').length),2);
    await a.getByRole('button',{name:'Mode sombre'}).click();
    assert.equal(await a.locator('.edu-session').getAttribute('data-koa-theme'),'dark');
    await a.getByRole('button',{name:'Mode clair'}).click();
    assert.equal(await a.getByRole('button',{name:'Clore la mission'}).count(),0);
    assert.equal(await a.getByText('Préparation de l’enseignant uniquement',{exact:true}).count(),0);
    await login(colleague,'unassigned',id);
    await colleague.getByRole('heading',{name:'boulanger · phase-1'}).waitFor({timeout:30000});
    await colleague.getByText('équipe de 2 élèves',{exact:false}).waitFor({timeout:10000});
    assert.equal(await colleague.evaluate(()=>window.speechSynthesis===(window as any).__facetTextOnlyMock),true,'Text-only fixture not installed');
    await colleague.getByText('Texte seulement — lecture audio locale indisponible.',{exact:true}).waitFor({timeout:10000});
    assert.equal(await colleague.locator('.edu-learner-grid').evaluate((el:any)=>getComputedStyle(el).gridTemplateColumns.split(' ').length),1);
    assert.equal(await colleague.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true);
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
