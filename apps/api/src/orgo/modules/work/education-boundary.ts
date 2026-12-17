import { DomainError, ExecutionContext } from '../../platform/contracts';
export const educationMarker='education_session_ref';
const contexts=new WeakMap<ExecutionContext,string>();
/** Internal capability, established only after session/World/RBAC checks; not serializable. */
export function educationWorkContext(ctx:ExecutionContext,sessionId:string):ExecutionContext{
  const child={...ctx};contexts.set(child,sessionId);return child;
}
export function educationContextId(ctx:ExecutionContext){return contexts.get(ctx);}
export function educationMetadata(ctx:ExecutionContext,metadata:unknown){
  if(metadata&&typeof metadata==='object'&&educationMarker in metadata){
    if((metadata as Record<string,unknown>)[educationMarker]!==contexts.get(ctx)||!contexts.has(ctx))
      throw new DomainError('EDUCATION_WORK_PROTECTED','Use the education session boundary',403);
  }
}
export function guardEducationWork(ctx:ExecutionContext,row:{metadata:unknown}){educationMetadata(ctx,row.metadata);}
