export type User={id:number;name:string;role:'patient'|'doctor';synthetic:boolean};
export type Profile={id:number;name:string;relationship?:string;city?:string;conditions?:string;allergies?:string;diet?:string;language?:string;date_of_birth?:string;age?:number|null;reported_age?:number|null;marital_status?:string|null;breastfeeding?:boolean|null;has_periods?:boolean|null;expected_period_date?:string|null;height_cm?:number;weight_kg?:number;confirmed_conditions?:string;family_history?:string;pregnancy?:string;food_allergies?:string;dietary_budget?:string;clinician_instructions?:string;gender?:string|null;has_allergies?:boolean|null};
export type Entry={id:number;kind:string;created:number;data:Record<string,unknown>};
export type PossibleCondition={name:string;common_symptoms:string[];causes:string;description:string;supporting_symptoms:string[];uncertainties:string[]};
export type Outcome={consultation_id:string;saved:boolean;saved_entry:number|null;status:'followup_required'|'assessment_complete';followup:{field:'duration'|'severity';question:string}[];findings:string[];emergency_flags:string[];prior_cough_visits:number;source:string;conditions:string[];urgency:'emergency'|'same_day'|'prompt'|'review'|'routine';specialty:string;recommended_specialties:string[];next_step:string;tests?:{name:string;reason:string;url:string}[];medical_history_used:string[];alternative_conditions:string[];precautions:string[];red_flags:string[];limitations:string;patient_age:number|null;symptom_duration:string;symptom_severity:string;available_actions:{medications:boolean;find_doctors:boolean;save_history:boolean};intake?:{questions:string[];symptoms:string[]}};
export async function api<T>(path:string, method='GET', body?:unknown,signal?:AbortSignal):Promise<T>{
  const multipart=body instanceof FormData;
  const response=await fetch('/api/v1'+path,{method,signal,headers:body&&!multipart?{'Content-Type':'application/json'}:undefined,body:body?(multipart?body:JSON.stringify(body)):undefined});
  const data=await response.json().catch(()=>null);
  if(!response.ok) throw new Error(typeof data?.detail==='string'?data.detail:`Request failed (${response.status}). Check the fields and try again.`);
  return data as T;
}
export function download(data:unknown,name:string){
  const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
  const anchor=document.createElement('a');anchor.href=url;anchor.download=name;anchor.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}
export const date=(timestamp:number)=>new Date(timestamp*1000).toLocaleDateString();

