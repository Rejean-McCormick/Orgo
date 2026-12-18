import { useEffect, useRef, useState } from 'react';

export type MissionResource = { id:string; step_id:string; title:string } & (
  {kind:'reference'|'hint'|'support';text:string} |
  {kind:'team';role:string;text:string} |
  {kind:'youtube';video_id:string} |
  {kind:'kristal';url:string}
);
type Kind=MissionResource['kind'];
const labels:Record<Kind,string>={reference:'Texte de référence',hint:'Indice',team:'Autre équipe',support:'Personnel de soutien',youtube:'Vidéo YouTube',kristal:'Kristal public'};

function resourceURL(r:MissionResource):string|undefined{
  if(r.kind==='youtube')return /^[A-Za-z0-9_-]{11}$/.test(r.video_id)?'https://www.youtube.com/watch?v='+r.video_id:undefined;
  if(r.kind==='kristal')try{
    const u=new URL(r.url),keys=[...u.searchParams.keys()];
    if(u.protocol!=='https:'||u.username||u.password||u.hash||!/^\/kristals-publics(?:\/index\.html|\/)?$/.test(u.pathname)||
      keys.length!==2||!keys.includes('k')||!keys.includes('r')||
      !['k','r'].every(key=>/^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$/.test(u.searchParams.get(key)??'')))return;
    u.pathname="/kristals-publics/index.html";
    return u.href;
  }catch{return;}
}
export function ResourceList({resources,helpEnabled,onHelp}:{resources:MissionResource[];helpEnabled:boolean;onHelp:(text:string)=>void}){
  return <section className="edu-resources" aria-label="Ressources de cette activité">
    <h4>Ressources de cette activité</h4>
    {resources.map(r=>{
      const href=resourceURL(r);
      return <details key={r.id} className="edu-resource"><summary><small>{labels[r.kind]}</small><strong>{r.title}</strong></summary>
        {'text' in r&&<p>{r.text}</p>}
        {r.kind==='team'&&<p>Rôle à consulter : <strong>{r.role}</strong></p>}
        {(r.kind==='team'||r.kind==='support')&&helpEnabled&&<><button className="facet-action" type="button" onClick={()=>onHelp(r.kind==='team'?'J’aimerais demander un renseignement au rôle '+r.role+' : ':'J’aurais besoin d’aide pour : ')}>Préparer une demande d’aide</button><p className="edu-muted">Complète puis envoie la demande dans cette activité. L’enseignant coordonne les échanges.</p></>}
        {(r.kind==='youtube'||r.kind==='kristal')&&(href?<p><a className="facet-action" href={href} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">Ouvrir {r.kind==='youtube'?'la vidéo':'le Kristal'} dans un autre onglet</a></p>:<p>Référence indisponible.</p>)}
      </details>;
    })}
  </section>;
}

type ResourceCandidate={resource:MissionResource;status:string;curriculum_reference_titles?:string[]};
export function ResourceEditor({steps,roles,resources,candidates,onChange}:{steps:{id:string;role:string}[];roles:string[];resources:MissionResource[];candidates:ResourceCandidate[];onChange:(r:MissionResource[])=>void}){
  const [step,setStep]=useState(''),[kind,setKind]=useState<Kind>('reference'),[title,setTitle]=useState(''),[content,setContent]=useState(''),[role,setRole]=useState(''),[error,setError]=useState('');
  const add=()=>{
    setError('');
    const target=steps.find(s=>s.id===step);
    if(!target||!title.trim()||!content.trim()||resources.length>=160){setError('Choisis une activité, un titre et un contenu (160 ressources maximum).');return;}
    let i=1;while(resources.some(r=>r.id==='resource-'+i))i++;
    const common={id:'resource-'+i,step_id:step,title:title.trim()};
    let resource:MissionResource;
    if(kind==='youtube'){
      resource={...common,kind,video_id:content.trim()};
      if(!resourceURL(resource)){setError('Indique uniquement l’identifiant YouTube de 11 caractères.');return;}
    }else if(kind==='kristal'){
      resource={...common,kind,url:content.trim()};
      if(!resourceURL(resource)||resource.url.length>700){setError('Utilise une URL HTTPS du lecteur public avec k et r (Kristal et révision), sans autre paramètre.');return;}
    }else if(kind==='team'){
      if(!roles.includes(role)||role===target.role){setError('Choisis un autre rôle de la mission.');return;}
      resource={...common,kind,role,text:content.trim()};
    }else resource={...common,kind,text:content.trim()};
    onChange([...resources,resource]);setTitle('');setContent('');setRole('');
  };
  return <details className="edu-resource-editor"><summary>Ressources contextualisées · {resources.length}</summary>
    <p>Ajoute seulement les ressources que les élèves de cette activité sont autorisés à consulter. Les vidéos et Kristals doivent être vérifiés par toi; aucun média n’est chargé automatiquement. Les demandes d’aide restent supervisées.</p>
    {resources.map(r=><div key={r.id} className="edu-editor-row"><strong>{r.title}</strong> · {r.step_id} · {labels[r.kind]} <button type="button" className="facet-action" onClick={()=>onChange(resources.filter(x=>x.id!==r.id))}>Retirer</button></div>)}
    {candidates.length>0&&<details><summary>Propositions à examiner ({candidates.length})</summary>
      {candidates.filter(c=>c?.status==='teacher_review_required'&&c.resource&&['support','team'].includes(c.resource.kind)).map(c=><div key={c.resource.id} className="edu-editor-row"><strong>{c.resource.step_id} · {c.resource.title}</strong>
        {'text' in c.resource&&<p>{c.resource.text}</p>}
        {c.resource.kind==='team'&&<p>Rôle : {c.resource.role}</p>}
        {Array.isArray(c.curriculum_reference_titles)&&c.curriculum_reference_titles.length>0&&<p className="edu-muted">Notions sources (à vérifier) : {c.curriculum_reference_titles.join(', ')}</p>}
        <button type="button" className="facet-action" disabled={resources.length>=160||resources.some(r=>r.id===c.resource.id)} onClick={()=>onChange([...resources,c.resource])}>Ajouter cette proposition</button></div>)}
      <p className="edu-muted">Les textes pédagogiques et liens médias ne sont jamais inventés ni approuvés automatiquement.</p>
    </details>}
    <div className="edu-editor-grid">
      <div><label htmlFor="edu-resource-step">Activité</label><select id="edu-resource-step" value={step} onChange={e=>{setStep(e.target.value);setRole('');}}><option value="">Choisir</option>{steps.map(s=><option key={s.id} value={s.id}>{s.role} · {s.id}</option>)}</select></div>
      <div><label htmlFor="edu-resource-kind">Type de ressource</label><select id="edu-resource-kind" value={kind} onChange={e=>{setKind(e.target.value as Kind);setContent('');setRole('');}}>{(Object.keys(labels) as Kind[]).map(k=><option key={k} value={k}>{labels[k]}</option>)}</select></div>
    </div>
    <label htmlFor="edu-resource-title">Titre de la ressource</label><input id="edu-resource-title" maxLength={160} value={title} onChange={e=>setTitle(e.target.value)}/>
    {kind==='team'&&<div><label htmlFor="edu-resource-role">Rôle à consulter</label><select id="edu-resource-role" value={role} onChange={e=>setRole(e.target.value)}><option value="">Choisir</option>{roles.filter(r=>r!==steps.find(s=>s.id===step)?.role).map(r=><option key={r}>{r}</option>)}</select></div>}
    <label htmlFor="edu-resource-content">{kind==='youtube'?'Identifiant vidéo YouTube':kind==='kristal'?'URL publique de la révision du Kristal':'Contenu de référence ou consigne d’aide'}</label><textarea id="edu-resource-content" rows={3} maxLength={kind==='youtube'?11:kind==='kristal'?700:4000} value={content} onChange={e=>setContent(e.target.value)}/>
    <button className="facet-action" type="button" onClick={add}>Ajouter la ressource</button>
    {error&&<p role="alert" className="edu-error">{error}</p>}
  </details>;
}

// A single live utterance per page. No remote voices, no automatic speech,
// no microphone, no persistent instruction text. Reread only after a click.
let active:{stop:()=>void}|null=null;
export function InstructionAudio({instruction}:{instruction:string}){
  const [available,setAvailable]=useState(false),[state,setState]=useState<'idle'|'playing'|'paused'|'failed'>('idle'),[rate,setRate]=useState(1);
  const owner=useRef<{stop:()=>void}|null>(null),utterance=useRef<SpeechSynthesisUtterance|null>(null);
  const localVoice=()=>{
    if(typeof window==='undefined'||!('speechSynthesis' in window)||!('SpeechSynthesisUtterance' in window))return;
    const voices=window.speechSynthesis.getVoices().filter(v=>v.localService&&/^fr(?:[-_]|$)/i.test(v.lang));
    return voices.find(v=>/^fr[-_]CA$/i.test(v.lang))??voices[0];
  };
  const stop=()=>{
    if(active===owner.current){active=null;utterance.current=null;window.speechSynthesis.cancel();}
    setState('idle');
  };
  useEffect(()=>{
    if(typeof window==='undefined'||!('speechSynthesis' in window)||!('SpeechSynthesisUtterance' in window))return;
    const synth=window.speechSynthesis;
    const update=()=>setAvailable(!!localVoice());
    const hide=()=>{if(document.hidden)stop();};
    owner.current={stop};update();synth.addEventListener('voiceschanged',update);document.addEventListener('visibilitychange',hide);
    return()=>{if(active===owner.current){active=null;utterance.current=null;synth.cancel();}synth.removeEventListener('voiceschanged',update);document.removeEventListener('visibilitychange',hide);owner.current=null;};
  },[instruction]);
  const play=()=>{
    const voice=localVoice();if(!voice||!owner.current){setAvailable(false);return;}
    active?.stop();
    const u=new SpeechSynthesisUtterance(instruction);u.voice=voice;u.lang=voice.lang;u.rate=rate;
    const me=owner.current;active=me;utterance.current=u;
    const current=()=>active===me&&utterance.current===u;
    u.onstart=()=>{if(current())setState('playing');};
    u.onend=()=>{if(current()){active=null;utterance.current=null;setState('idle');}};
    u.onerror=()=>{if(current()){active=null;utterance.current=null;setState('failed');}};
    setState('playing');
    try{window.speechSynthesis.speak(u);}catch{active=null;utterance.current=null;setState('failed');}
  };
  return <div className="edu-audio"><strong>Écouter la consigne</strong>
    {!available||state==='failed'?<p role="status">Texte seulement — lecture audio locale indisponible.</p>:<>
      <div className="edu-audio-controls"><button className="facet-action" type="button" disabled={state!=='idle'} onClick={play}>Lire la consigne</button>
        <button className="facet-action" type="button" disabled={state==='idle'} onClick={()=>{if(active!==owner.current)return;if(state==='paused'){window.speechSynthesis.resume();setState('playing');}else{window.speechSynthesis.pause();setState('paused');}}}>{state==='paused'?'Reprendre':'Pause'}</button>
        <button className="facet-action" type="button" disabled={state==='idle'} onClick={stop}>Arrêter</button>
        <label>Vitesse <select value={rate} disabled={state!=='idle'} onChange={e=>setRate(Number(e.target.value))}><option value={0.8}>0,8×</option><option value={1}>1×</option><option value={1.2}>1,2×</option><option value={1.4}>1,4×</option></select></label>
      </div><p role="status" className="edu-muted">{state==='playing'?'Lecture en cours':state==='paused'?'Lecture en pause':'Lecture facultative. La consigne reste affichée.'}</p></>}
  </div>;
}
