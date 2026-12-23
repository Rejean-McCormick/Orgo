import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import type { GetServerSideProps } from 'next';
import Head from 'next/head';
import { InstructionAudio, ResourceList, ResourceEditor, type MissionResource } from '../src/orgo/education-facet';
import { OrgoClient, type Actor, can } from '../src/orgo/api';
import { evidenceFiles, type ReviewedEvidence } from '../src/orgo/education-evidence';
type Artifact={format:'koa.education-artifact/1';tool:string;summary:string;status:'candidate'};
type Activity={tool:string;instruction:string;fallback:string};
type Step={id:string;role:string;instruction:string;status:string;submission?:{status:string;text:string;feedback?:string;artifact?:Artifact};activities:Activity[];resources?:MissionResource[];curriculum_ids?:string[];waiting_for?:string[]};
type Offer={id:string;role:string;instruction:string;tool:string|null;state?:{status:string;text?:string;feedback?:string;artifact?:Artifact};can_request:boolean};
type Help={id:string;requester?:string;helper?:string;status:string;text?:string;note?:string;can_offer?:boolean;can_finish?:boolean};
type Projection={roles:Record<string,string>|string[];teams?:Record<string,string[]>;team_size?:number;roster_history?:{role:string;before:string[];after:string[];revision:number}[];id:string;title:string;fiction:string;pattern:string;status:string;revision:number;teacher:boolean;plan_hash?:string;steps:Step[];fragments:{id:string;content:string;shared:boolean;can_share:boolean}[];offers:Offer[];help:Help[];help_enabled:boolean;can_close:boolean};
const client=new OrgoClient();
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
type WorkshopLinks=Partial<Record<'karacter'|'khorus'|'konstellation',string>>;
type SsoConfig={available:boolean;display_name:string;local_login_available:boolean;tandem_sso_mode?:string;tandem_organization?:string|null};
type CourseCandidate={step_id:string;course_id:string;titre:string;reason:string};
const labels:Record<string,string>={kolor:'Kolor',karacter:'Karacter',khorus:'Khorus',konstellation:'Konstellation'};
function allowedWorkshop(value:string|undefined,tool:string){
  if(!value)return undefined;
  try{
    const url=new URL(value);
    const loopback=['127.0.0.1','localhost','[::1]'].includes(url.hostname);
    if((url.protocol!=='https:'&&!(url.protocol==='http:'&&loopback))||url.username||url.password||url.search||url.hash)return undefined;
    if(tool==='konstellation'&&!/^\/kristals-publics(?:\/index\.html|\/)?$/.test(url.pathname))return undefined;
    return url.href;
  }catch{return undefined;}
}
// Runtime operator configuration. No credentials, learner IDs, session IDs or fragments are passed.
export const getServerSideProps:GetServerSideProps<{workshopLinks:WorkshopLinks}>=async({res})=>{
  const workshopLinks:WorkshopLinks={};
  for(const tool of ['karacter','khorus','konstellation'] as const){
    const url=allowedWorkshop(process.env['ORGO_EDU_'+tool.toUpperCase()+'_URL'],tool);
    if(url)workshopLinks[tool]=url;
  }
  res.setHeader('Cache-Control','no-store');
  res.setHeader('Referrer-Policy','no-referrer');
  return {props:{workshopLinks}};
};
const splitMembers=(value:string)=>value.split(/[\s,;]+/).map(x=>x.trim()).filter(Boolean);
const statusLabel=(status:string)=>({reviewed:'Préparée',active:'En cours',closed:'Clôturée',cancelled:'Annulée',PENDING:'En attente',IN_PROGRESS:'À faire',COMPLETED:'Validée',NOT_ADMITTED:'Non admise',CANCELLED:'Annulée',pending:'À revoir',accepted:'Acceptée',revise:'À compléter',requested:'Demandée',declined:'Déclinée',submitted:'Remise',completed:'Terminée',open:'Ouverte',proposed:'Proposée'} as Record<string,string>)[status]??status;
export default function EducationSession({workshopLinks}: {workshopLinks:WorkshopLinks}){
  const [dark,setDark]=useState(false);
  const [id,setId]=useState(''),[view,setView]=useState<Projection|null>(null),[error,setError]=useState(''),[working,setWorking]=useState(false);
  const [draft,setDraft]=useState<any>(null),[world,setWorld]=useState(''),[release,setRelease]=useState(''),[assignments,setAssignments]=useState<Record<string,string>>({}),[checked,setChecked]=useState(false);
  const [actor,setActor]=useState<Actor|null>(null),[authReady,setAuthReady]=useState(false),[sso,setSso]=useState<SsoConfig|null>(null);
  const [initialId,setInitialId]=useState(''),[openedInitial,setOpenedInitial]=useState(false);
  const [organization,setOrganization]=useState(''),[email,setEmail]=useState(''),[password,setPassword]=useState('');
  const [teamRole,setTeamRole]=useState(''),[teamEdit,setTeamEdit]=useState('');
  const [courseChoices,setCourseChoices]=useState<Record<string,boolean>>({});
  const lock=useRef(false);
  const [artifacts,setArtifacts]=useState<Record<string,Artifact>>({});
  const [texts,setTexts]=useState<Record<string,string>>({}),[tools,setTools]=useState<Record<string,string>>({});
  const value=(key:string)=>texts[key]??'';
  const edit=(key:string,v:string)=>setTexts(old=>({...old,[key]:v}));
  // Keep only batch coordinates between clicks. Check the current account and
  // fetch the same revision again before every teacher-requested download.
  const [batches,setBatches]=useState<{id:string;revision:number;count:number}|null>(null);
  const clearPrivate=()=>{setBatches(null);setView(null);setDraft(null);setTexts({});setArtifacts({});setTools({});setAssignments({});setChecked(false);setCourseChoices({});setTeamRole('');setTeamEdit('');};
  const verifyActor=async()=>{
    let me:Actor;
    try{me=await client.request<Actor>('auth/me');}catch(e){clearPrivate();setActor(null);throw e;}
    if(!actor||me.actorUserId!==actor.actorUserId||me.organizationId!==actor.organizationId){
      clearPrivate();setActor(me);throw Error('Le compte connecté a changé. Rouvre la séance.');
    }
  };
  const load=async(next=id)=>{
    if(!uuid.test(next))throw Error('Identifiant de séance invalide');
    try{
      await verifyActor();
      const result=await client.request<Projection>('education/sessions/'+next);
      if(view&&view.id!==next){setTexts({});setTools({});setArtifacts({});setTeamRole('');setTeamEdit('');}
      setView(result);setId(next);history.replaceState(null,'',location.pathname+'#session='+next);
    }catch(e){clearPrivate();throw e;}
  };
  const run=async(fn:()=>Promise<void>)=>{if(lock.current)return;lock.current=true;setWorking(true);setError('');try{await fn();}catch(e){setError(e instanceof Error?e.message:'Opération indisponible');}finally{lock.current=false;setWorking(false);}};
  useEffect(()=>{
    try{setDark(localStorage.getItem('koa.education.theme')==='dark');}catch{}
    let stopped=false;
    const session=new URLSearchParams(location.hash.slice(1)).get('session')??'';
    if(uuid.test(session)){setId(session);setInitialId(session);}
    void client.request<SsoConfig>('auth/sso/config').then(config=>{if(!stopped){setSso(config);setOrganization(config.tandem_organization??'');}}).catch(()=>{});
    void client.request<Actor>('auth/me').then(me=>{if(!stopped)setActor(me);}).catch(()=>{}).finally(()=>{if(!stopped)setAuthReady(true);});
    return()=>{stopped=true;};
  },[]);
  useEffect(()=>{
    if(actor&&initialId&&!openedInitial){setOpenedInitial(true);void run(()=>load(initialId));}
  },[actor,initialId,openedInitial]);
  useEffect(()=>{
    if(!view||view.status!=='active'||working)return;
    const timer=window.setInterval(()=>{
      if(document.visibilityState==='visible'&&!lock.current)void run(()=>load(view.id));
    },12000);
    return()=>window.clearInterval(timer);
  },[view?.id,view?.revision,view?.status,working,actor?.actorUserId]);
  const login=(e:FormEvent<HTMLFormElement>)=>{
    e.preventDefault();
    void run(async()=>{
      const response=await client.request<{context:Actor}>('auth/login','POST',{organization,email,password});
      // Orgo installs its HttpOnly session cookie; never retain the token here.
      setActor(response.context);setPassword('');setOpenedInitial(false);
    });
  };
  const signOut=()=>void run(async()=>{
    await client.request('auth/logout','POST');clearPrivate();setActor(null);setId('');setInitialId('');setPassword('');setOpenedInitial(false);history.replaceState(null,'',location.pathname);
  });
  const ssoStart=()=>void run(async()=>{
    if(!organization.trim())throw Error('Renseigne ton organisation.');
    const response=await client.request<{authorization_url:string}>('auth/sso/start','POST',{organization});
    sessionStorage.setItem('orgo.education.return',uuid.test(id)?id:'prepare');
    window.location.assign(response.authorization_url);
  });
  const act=(action:string,input:Record<string,unknown>={})=>run(async()=>{if(!view)return;await verifyActor();try{await client.request('education/sessions/'+view.id+'/actions','POST',{action,revision:view.revision,...input});}catch(e){try{await load(view.id);}catch{}throw e;}await load(view.id);});
  const field=(key:string,label:string)=><label style={{display:'block'}}>{label}<textarea maxLength={4000} rows={3} style={{display:'block',width:'100%'}} value={value(key)} onChange={e=>edit(key,e.target.value)}/></label>;
  const btn=(label:string,fn:()=>void,disabled=false,primary=false)=><button type="button" className="facet-action" data-primary={primary?true:undefined} disabled={working||disabled} onClick={fn}>{label}</button>;
  const importArtifact=(key:string,tool:string)=><label style={{display:'block'}}>Importer une production candidate {tool} (JSON facultatif, sans donnée personnelle)<input type="file" accept=".json,application/json" onChange={e=>{const f=e.target.files?.[0];if(!f)return;void run(async()=>{if(f.size>16000)throw Error('Production trop volumineuse');const a=JSON.parse(await f.text());if(a.format!=='koa.education-artifact/1'||a.status!=='candidate'||a.tool!==tool||typeof a.summary!=='string'||!a.summary.trim()||a.summary.length>2000||Object.keys(a).sort().join(',')!=='format,status,summary,tool')throw Error('Production candidate incompatible');setArtifacts(old=>({...old,[key]:a}));});}}/>{artifacts[key]&&<span> {artifacts[key].summary} {btn('Retirer',()=>setArtifacts(old=>{const next={...old};delete next[key];return next;}))}</span>}</label>;
  const exportEvidence=(part=0)=>void run(async()=>{
    if(!view?.teacher)return;
    await verifyActor();
    const data=await client.request<ReviewedEvidence>('education/sessions/'+view.id+'/evidence');
    const files=evidenceFiles(data,view.id,view.revision);
    if(files.length>1&&part===0){
      setBatches({id:view.id,revision:view.revision,count:files.length});
      return;
    }
    const file=files[(part||1)-1];
    if(!file)throw Error('Ce lot est indisponible. Recommencez l’export.');
    const suffix=files.length>1?'-r'+view.revision+'-'+part+'-sur-'+files.length:'';
    const url=URL.createObjectURL(file);
    try{
      const a=document.createElement('a');
      a.href=url;a.download='observations-education'+suffix+'.json';a.click();
    }finally{setTimeout(()=>URL.revokeObjectURL(url),1000);}
  });
  const card='facet-surface edu-card';
  const atelier=(tool:string)=>{
    const link=tool==='kolor'?undefined:workshopLinks[tool as keyof WorkshopLinks];
    return <p>{link?<a href={link} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Ouvrir {labels[tool]??tool} dans un autre onglet</a>:tool==='kolor'?'Ouvre Kolor Studio sur ce poste, puis Production pour Ékole.':`Ouvre ${labels[tool]??tool} avec ton enseignant (atelier non configuré sur ce portail).`} Puis reviens ici; aucune information de la séance n’est transmise.</p>;
  };
  const candidates:CourseCandidate[]=Array.isArray(draft?.review?.curriculum_candidates)?draft.review.curriculum_candidates:[];
  const teams=Object.fromEntries((draft?.plan?.roles??[]).map((role:string)=>[role,splitMembers(assignments[role]??'')])) as Record<string,string[]>;
  const allMembers=Object.values(teams).flat();
  const validTeams=allMembers.length<=40&&Object.values(teams).every(m=>m.length>0)&&allMembers.every(m=>uuid.test(m))&&new Set(allMembers).size===allMembers.length;
  const createReviewed=()=>void run(async()=>{
    await verifyActor();
    const planned={...draft.plan,steps:draft.plan.steps.map((s:Step&{curriculum_ids:string[]})=>({...s,curriculum_ids:[...new Set([...s.curriculum_ids,...candidates.filter(c=>c.step_id===s.id&&courseChoices[c.step_id+':'+c.course_id]).map(c=>c.course_id)])]}))};
    const result=await client.request<{id:string}>('education/sessions','POST',{world_id:world,release_id:release,plan:planned,assignments:Object.fromEntries(Object.entries(teams).map(([role,m])=>[role,m[0]])),teams,reviewed:true});
    setDraft(null);setCourseChoices({});await load(result.id);
  });
  return <main className="edu-session koa-facet" data-koa-system="ekole" data-koa-theme={dark?'dark':'light'} data-koa-opaque="true">
    <Head><title>Ékole · Séance de classe</title><meta name="referrer" content="no-referrer"/><link rel="stylesheet" href="/facet/tokens.css"/><link rel="stylesheet" href="/facet/shared.css"/><link rel="stylesheet" href="/facet/education.css"/></Head>
    <header className="edu-header"><div className="edu-brand"><a href="http://127.0.0.1:47653/" target="_blank" rel="noopener noreferrer" aria-label="Ouvrir Wormhole" title="Ouvrir Wormhole" className="edu-brand"><img src="/facet/logo.svg" alt="kOA" width={48} height={27}/></a><a className="edu-brand" href="/" aria-label="Orgo · Ékole Québec"><span>Ékole <small>Québec</small></span></a></div><div className="edu-header-actions"><button type="button" className="facet-action" aria-pressed={dark} onClick={()=>{setDark(!dark);try{localStorage.setItem('koa.education.theme',dark?'light':'dark');}catch{}}}>{dark?'Mode clair':'Mode sombre'}</button>{actor&&btn('Se déconnecter',signOut)}</div></header>
    <div className="edu-shell"><h1>{view?view.teacher?'Pilotage de la séance':'Ta mission':'Séance de classe'}</h1>
    {error&&<p role="alert" className="edu-error">{error} — Recharge la séance avant de réessayer si la révision a changé.</p>}
    {!authReady?<p role="status">Vérification de la connexion…</p>:!actor?<section className={card}>
      <h2>Connexion à mon compte</h2>
      <form onSubmit={login}>
        <label>Organisation <input required autoComplete="organization" value={organization} onChange={e=>setOrganization(e.target.value)}/></label>
        <label>Courriel <input required type="email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)}/></label>
        <label>Mot de passe <input required type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)}/></label>
        <button className="facet-action" data-primary disabled={working} type="submit">Me connecter</button>
      </form>
      {sso?.available&&<>{btn('Connexion '+sso.display_name,ssoStart,!organization.trim())}{sso.tandem_sso_mode==='enforce'&&<p>Utilise la connexion commune kOA si elle est requise par ton organisation.</p>}</>}
      <p>Un compte par élève. Si tu as oublié tes accès, demande à ton enseignant.</p>
      <p><a href="/account">Premier accès ou mot de passe oublié</a></p>
    </section>:<>
    <section className={card}><h2>Rejoindre une séance</h2><label>Identifiant transmis par l’enseignant <input disabled={working} value={id} onChange={e=>{setId(e.target.value);clearPrivate();history.replaceState(null,'',location.pathname);}}/></label>{btn('Ouvrir',()=>void run(()=>load()),!uuid.test(id))}{btn('Actualiser',()=>void run(()=>load()),!view)}</section>
    {!view&&can(actor,'education:write')&&<details className={card}><summary>Préparation de l’enseignant uniquement</summary><p>Importer le dossier privé créé par Ekole. Examiner le contenu, les contraintes, les indices et les propositions avant de confirmer.</p>
      <input type="file" accept=".json,application/json" onChange={e=>{const f=e.target.files?.[0];if(!f)return;void run(async()=>{if(f.size>500000)throw Error('Fichier trop volumineux');const d=JSON.parse(await f.text());if(d.format!=='ekole.education-teacher-draft/1'||d.plan?.format!=='koa.education-plan/1'||!Array.isArray(d.plan.roles))throw Error('Dossier incompatible');setDraft(d);setChecked(false);setAssignments({});setCourseChoices({});});}}/>
      {draft&&<><h3>{draft.plan.title}</h3><details><summary>Plan et indices confidentiels</summary><pre style={{whiteSpace:'pre-wrap',maxHeight:400,overflow:'auto'}}>{JSON.stringify(draft,null,2)}</pre></details>
        <label>World UUID <input value={world} onChange={e=>{setChecked(false);setWorld(e.target.value);}}/></label><label>Release UUID <input value={release} onChange={e=>{setChecked(false);setRelease(e.target.value);}}/></label>
        <ResourceEditor steps={draft.plan.steps} roles={draft.plan.roles} resources={draft.plan.resources??[]} candidates={Array.isArray(draft.review?.resource_candidates)?draft.review.resource_candidates:[]} onChange={resources=>{setChecked(false);setDraft((old:any)=>({...old,plan:{...old.plan,resources}}));}}/>
        <h4>Équipes et rôles</h4><p>Un ou plusieurs UUID par rôle (séparés par espaces, virgules ou lignes). Le premier est responsable de la tâche native. Les membres d’un même rôle partagent ses consignes, indices et remises. Une seule équipe par élève, 40 élèves au maximum.</p>
        {draft.plan.roles.map((r:string)=><label key={r}>{r}<textarea rows={2} value={assignments[r]??''} onChange={e=>{setChecked(false);setAssignments(old=>({...old,[r]:e.target.value}));}}/></label>)}
        {candidates.length>0&&<section><h4>Liens curriculaires proposés</h4><p>Choisis chaque lien que tu juges pertinent; aucun n’est accepté automatiquement.</p>{candidates.map(c=><label key={c.step_id+':'+c.course_id}><input type="checkbox" checked={!!courseChoices[c.step_id+':'+c.course_id]} onChange={e=>{setChecked(false);setCourseChoices(old=>({...old,[c.step_id+':'+c.course_id]:e.target.checked}));}}/> {c.step_id} · {c.titre} — {c.reason}</label>)}</section>}
        <label><input type="checkbox" checked={checked} onChange={e=>setChecked(e.target.checked)}/> J’ai revu les consignes, les indices, les rattachements pédagogiques et les affectations.</label>
        {btn('Enregistrer la revue',createReviewed,!checked||!uuid.test(world)||!uuid.test(release)||!validTeams,true)}</>}
    </details>}
    {view&&<>
      <section className={card}><h2>{view.title}</h2><p>{view.fiction}</p><p>Séance : <strong>{statusLabel(view.status)}</strong> · révision {view.revision}</p>
      {!view.teacher&&<p>Ton rôle : {Array.isArray(view.roles)?view.roles.join(', '):''}{(view.team_size??1)>1&&` · équipe de ${view.team_size} élèves : une remise commune`}</p>}
      <p aria-live="polite">{view.steps.filter(s=>s.status==='COMPLETED').length} / {view.steps.length} activités validées</p>
      <progress value={view.steps.filter(s=>s.status==='COMPLETED').length} max={Math.max(1,view.steps.length)} aria-label="Activités validées"/>{view.teacher&&btn('Exporter les observations validées',()=>exportEvidence())}
      {view.teacher&&batches&&batches.id===view.id&&batches.revision===view.revision&&<section>
        <p>Export en {batches.count} lots pour Inkuisite. Téléchargez chaque lot de la révision {batches.revision}.</p>
        {Array.from({length:batches.count},(_,index)=><span key={index}>{btn('Lot '+(index+1)+' sur '+batches.count,()=>exportEvidence(index+1))}</span>)}
      </section>}
      {view.teacher&&<p>Identifiant à transmettre uniquement aux membres autorisés : <code>{view.id}</code> {btn('Copier le lien de séance',()=>void run(async()=>{await navigator.clipboard.writeText(location.origin+location.pathname+'#session='+view.id);}))}</p>}
      {view.teacher&&view.teams&&['reviewed','active'].includes(view.status)&&<details><summary>Modifier une équipe / remplacer un élève</summary><p>Les travaux validés restent acquis au rôle. La remise en attente devra être vérifiée par la nouvelle équipe; un élève retiré perd l’accès aux indices. Vérifie la confidentialité avant tout transfert.</p>
      <label>Rôle <select value={teamRole} onChange={e=>{setTeamRole(e.target.value);setTeamEdit(view.teams?.[e.target.value]?.join('\n')??'');}}><option value="">Choisir un rôle</option>{Object.keys(view.teams).map(role=><option key={role}>{role}</option>)}</select></label>
      {teamRole&&<><label>UUID des membres (responsable en premier)<textarea rows={4} value={teamEdit} onChange={e=>setTeamEdit(e.target.value)}/></label>{btn('Confirmer la nouvelle équipe',()=>{if(window.confirm('Confirmer la nouvelle équipe et le transfert des productions communes ?'))void act('reteam',{role:teamRole,members:splitMembers(teamEdit),reviewed_transfer:true});},!splitMembers(teamEdit).length||splitMembers(teamEdit).some(m=>!uuid.test(m)))}</>}
      </details>}
      {view.teacher&&view.status==='reviewed'&&<>{btn('Admettre et créer les tâches',()=>void act('admit',{plan_hash:view.plan_hash}),false,true)}{btn('Annuler la préparation',()=>{if(window.confirm('Annuler la préparation ?'))void act('cancel');})}</>}
      {view.teacher&&view.status==='active'&&<>{btn('Vérifier les étapes déverrouillables',()=>void act('advance'))}{btn('Clore la mission',()=>void act('close'),!view.can_close)}{btn('Annuler la séance',()=>{if(window.confirm('Annuler la séance et les activités restantes ?'))void act('cancel');})}</>}</section>
      <h2 id="mission-activities">Activités de la mission</h2>
      <div className={view.teacher?'edu-teacher-grid':'edu-learner-grid'}><div className="edu-activities">
      {view.steps.map(s=><article key={s.id} className={card+' edu-step'}><h3>{s.role} · {s.id}</h3><p className="edu-state"><strong>{statusLabel(s.status)}</strong></p><div className="edu-instruction"><h4>Consigne</h4><p>{s.instruction}</p></div>
        {!view.teacher&&view.status==='active'&&s.status==='IN_PROGRESS'&&<InstructionAudio key={view.id+':'+s.id} instruction={s.instruction}/>}
        {!!s.resources?.length&&<ResourceList resources={s.resources} helpEnabled={!view.teacher&&view.status==='active'&&s.status==='IN_PROGRESS'&&view.help_enabled&&s.submission?.status!=='pending'} onHelp={text=>edit('help-'+s.id,value('help-'+s.id)||text)}/>}
        {view.teacher&&!!s.waiting_for?.length&&<p className="edu-muted">Dépendances restantes : {s.waiting_for.join(', ')}</p>}
        {s.status==='IN_PROGRESS'&&s.activities.map(a=><aside key={a.tool}><strong>{a.tool}</strong><p>{a.instruction}</p>{!view.teacher&&view.status==='active'&&atelier(a.tool)}<p>Autre façon : {a.fallback}</p></aside>)}
        {s.submission&&<><p>Travail : {s.submission.text}</p>{s.submission.artifact&&<p>Production candidate : {s.submission.artifact.summary}</p>}<p>Revue : {statusLabel(s.submission.status)} {s.submission.feedback??''}</p></>}
        {view.status==='active'&&s.status==='IN_PROGRESS'&&!view.teacher&&s.submission?.status!=='pending'&&<>
          {s.activities.length>0&&<label>Outil utilisé (facultatif) <select value={tools[s.id]??''} onChange={e=>{setTools(old=>({...old,[s.id]:e.target.value}));setArtifacts(old=>{const next={...old};delete next[s.id];return next;});}}><option value="">Papier / oral / autre</option>{s.activities.map(a=><option key={a.tool}>{a.tool}</option>)}</select></label>}
          {tools[s.id]&&importArtifact(s.id,tools[s.id])}{field('submit-'+s.id,'Ma réponse ou ma description du livrable')}{btn('Remettre à l’enseignant',()=>void act('submit',{step_id:s.id,text:value('submit-'+s.id),...(tools[s.id]?{tool:tools[s.id]}:{}),...(artifacts[s.id]?.tool===tools[s.id]&&artifacts[s.id]?{artifact:artifacts[s.id]}:{})}),!value('submit-'+s.id).trim(),true)}
          {view.help_enabled&&<>{field('help-'+s.id,'De quelle aide as-tu besoin ? (ne recopie pas tes indices privés)')}{btn('Demander de l’aide',()=>void act('help_request',{step_id:s.id,text:value('help-'+s.id)}),!value('help-'+s.id).trim())}</>}
        </>}
        {view.teacher&&view.status==='active'&&s.submission?.status==='pending'&&<>{field('review-'+s.id,'Rétroaction')}{btn('Valider',()=>void act('review',{step_id:s.id,accepted:true,feedback:value('review-'+s.id)}),!value('review-'+s.id).trim(),true)}{btn('Demander une révision',()=>void act('review',{step_id:s.id,accepted:false,feedback:value('review-'+s.id)}),!value('review-'+s.id).trim())}</>}
      </article>)}</div><div className="edu-context" id="mission-resources">
      {!view.teacher&&<section className={card}><h2>Ressources de ta mission</h2><p>{view.fragments.length?'Tes indices autorisés sont ci-dessous.':'Les ressources liées à chaque activité apparaissent dans sa consigne.'}</p><p>Si un renseignement te manque, utilise la demande d’aide de l’activité quand elle est disponible.</p></section>}
      {view.fragments.length>0&&<section className={card}><h2>Mes indices autorisés</h2>{view.fragments.map(f=><div key={f.id}><p>{f.content}</p><p>{f.shared?'Contribué à la jointure':'Privé à son rôle'}</p>{f.can_share&&btn('Contribuer cet indice',()=>void act('share_fragment',{fragment_id:f.id}))}</div>)}</section>}
      {view.offers.length>0&&<section className={card}><h2>Défis complémentaires (facultatifs)</h2>{view.offers.map(o=><article key={o.id}><p>{view.teacher&&o.role+" — "}{o.instruction} {o.tool&&'— '+o.tool}</p><p>{o.state?statusLabel(o.state.status):'Disponible selon tes activités'}</p>{o.state?.feedback&&<p>{o.state.feedback}</p>}{o.state?.text&&<p>{o.state.text}</p>}{o.state?.artifact&&<p>{o.state.artifact.summary}</p>}
        {o.can_request&&btn('Choisir ce défi',()=>void act('offer_request',{offer_id:o.id}))}
        {view.teacher&&o.state?.status==='requested'&&view.status==='active'&&<>{btn('Accepter',()=>void act('offer_review',{offer_id:o.id,accepted:true}))}{btn('Refuser',()=>void act('offer_review',{offer_id:o.id,accepted:false}))}</>}
        {!view.teacher&&o.state?.status==='accepted'&&view.status==='active'&&<>{o.tool&&<>{atelier(o.tool)}{importArtifact('offer:'+o.id,o.tool)}</>}{field('offer-'+o.id,'Mon complément')}{btn('Remettre le défi',()=>void act('offer_submit',{offer_id:o.id,text:value('offer-'+o.id),...(artifacts['offer:'+o.id]?.tool===o.tool?{artifact:artifacts['offer:'+o.id]}:{})}),!value('offer-'+o.id).trim())}</>}
        {view.teacher&&o.state?.status==='submitted'&&view.status==='active'&&<>{field('offer-review-'+o.id,'Rétroaction')}{btn('Valider',()=>void act('offer_finish',{offer_id:o.id,accepted:true,feedback:value('offer-review-'+o.id)}),!value('offer-review-'+o.id).trim())}{btn('Réviser',()=>void act('offer_finish',{offer_id:o.id,accepted:false,feedback:value('offer-review-'+o.id)}),!value('offer-review-'+o.id).trim())}</>}
      </article>)}</section>}
      {view.help.length>0&&<section className={card}><h2>Entraide</h2>{view.help.map(h=><article key={h.id}><p>{h.text??'Un camarade demande un coup de pouce.'} — {statusLabel(h.status)}</p>{view.teacher&&<p>Demandeur : {h.requester} · volontaire : {h.helper??'aucun'}</p>}{h.note&&<p>{h.note}</p>}
        {h.can_offer&&view.status==='active'&&btn('Proposer mon aide',()=>void act('help_offer',{help_id:h.id}))}
        {view.teacher&&h.status==='proposed'&&view.status==='active'&&<>{btn('Autoriser',()=>void act('help_review',{help_id:h.id,accepted:true}))}{btn('Décliner',()=>void act('help_review',{help_id:h.id,accepted:false}))}</>}
        {!view.teacher&&h.can_finish&&view.status==='active'&&<>{field('help-note-'+h.id,'Explication donnée (pas la réponse)')}{btn('Terminer mon aide',()=>void act('help_finish',{help_id:h.id,text:value('help-note-'+h.id)}),!value('help-note-'+h.id).trim())}</>}
      </article>)}</section>}
      </div></div>
      {!view.teacher&&<nav className="edu-mobile-nav" aria-label="Accès rapide"><a className="facet-action" href="#mission-activities">Activités</a><a className="facet-action" href="#mission-resources">Ressources et entraide</a></nav>}
    </>}
    </>}
    </div>
  </main>;
}
