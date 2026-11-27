import {useEffect,useRef,useState,type FormEvent,type ReactNode} from 'react';
import {api} from './api';

const timezone=()=>Intl.DateTimeFormat().resolvedOptions().timeZone;
const endpoint=(path:string,id:number)=>path+'?profile_id='+id;
const displayDate=(day:string)=>new Intl.DateTimeFormat(undefined,{dateStyle:'long',timeZone:'UTC'}).format(new Date(day+'T00:00:00Z'));
const shift=(day:string,n:number)=>new Date(Date.parse(day+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
const errorText=(error:unknown)=>error instanceof Error?error.message:'Request failed. Try again.';
const value=(fields:FormData,key:string)=>String(fields.get(key)??'');
const number=(fields:FormData,key:string)=>Number(fields.get(key));
function fields(event:FormEvent<HTMLFormElement>){event.preventDefault();return new FormData(event.currentTarget);}
function Card({title,children}:{title:string;children:ReactNode}){return <section className="panel"><h2>{title}</h2>{children}</section>;}
function useRequest(){
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  async function run(task:()=>Promise<void>){
    setBusy(true);setError('');
    try{await task();}
    catch(error){setError(errorText(error));}
    finally{setBusy(false);}
  }
  return {busy,error,run};
}
type Reminder={id:string;stage:string;discreet:boolean;provisional:boolean;can_end?:boolean};
type Period={id:number;start:string;end:string|null;summary?:CycleSymptoms};
type CycleSymptoms={pain:number;fatigue:number;bleeding:string;dizziness:boolean;symptoms:string[];notes:string};
type Journal=CycleSymptoms&{id:number;date:string};
type Projection={start:string;end:string;reminder_start:string};
type Guidance={tips:{text:string;url:string|null}[];source:string};
type CalendarFilter='confirmed'|'predicted'|'reminder';
type Cycle={projections:Projection[];review:{due:string;period_id:number|null}|null;today:string;settings:{enabled:boolean;reminders:boolean;discreet:boolean;share_with_ai:boolean;usual_length:number|null;bleeding_days:number|null;irregular:boolean};periods:Period[];active:Period|null;current_period:Period|null;profile_expected_date:string|null;prediction:{start:string;end:string|null;earliest:string;latest:string;length:number;bleeding_days:number|null;provisional:boolean;assumed_length?:boolean;assumed_duration?:boolean;custom_range?:boolean}|null;reminder:Reminder|null;journal:Journal[]};
const messages:Record<string,string>={
  'two-days':'Your period may begin in 2 days. Your diet and exercise plans can be adapted according to how you feel.',
  tomorrow:'Your period may begin tomorrow. You can update your wellness preferences or report symptoms.',
  today:'Your expected period date is today. Has your period started?',
  confirmed:'Your menstrual wellness plan is available. Report how you feel to guide your recommendations.',
  review:'Your expected period dates have passed. Save the actual dates and symptoms to update your next estimate.',
  late:'Your estimated period date has passed. You can confirm the actual date when your period begins.',
};
const periodNotes=[
  'Take the day at your own pace. Leave a little room to rest when you need it.',
  'Make today a little more comfortable. A quiet break is one way to care for yourself.',
  'Check in with how you feel today. It is okay to change your plans.',
  'Make time for what feels manageable today, even if that means doing less.',
];
const discreetNotes=[
  'Take a moment for yourself today.',
  'Give yourself some breathing room today.',
  'Make a little space for a quiet break.',
  'Check in with what you need today.',
];
export function CycleReminder({id,navigate}:{id:number;navigate:(page:'cycle'|'fitness'|'diet')=>void}){
  const [state,setState]=useState<Reminder|null>(null);
  const [notYet,setNotYet]=useState(false);
  const [noteIndex,setNoteIndex]=useState(0);
  const {busy,error,run}=useRequest();
  useEffect(()=>{let active=true;api<Reminder|null>(endpoint('/dashboard/reminders',id)).then(result=>{if(active)setState(result);}).catch(()=>{});return()=>{active=false;};},[id]);
  const confirmed=state?.stage==='confirmed';
  useEffect(()=>{
    if(!confirmed)return;
    const key='sehat-cycle-note-'+id;
    try{
      const previous=Number(localStorage.getItem(key)??'-1');
      const index=Number.isInteger(previous)?(previous+1)%periodNotes.length:0;
      localStorage.setItem(key,String(index));
      setNoteIndex(index);
    }catch{
      setNoteIndex(Math.floor(Math.random()*periodNotes.length));
    }
  },[confirmed,id]);
  if(!state)return null;
  return <Card title={state.discreet?'Wellness reminder':confirmed?'A little care for today':'Cycle Care reminder'}>
    {confirmed&&<blockquote className="cycle-overview-note">{(state.discreet?discreetNotes:periodNotes)[noteIndex]}</blockquote>}
    {!confirmed&&<p>{state.discreet?'Your personal wellness plan has an update.':notYet?'You can log the actual date when bleeding starts.':messages[state.stage]}</p>}
    {!state.discreet&&state.stage!=='confirmed'&&state.stage!=='review'&&<p>Expected start{' '}<strong>{displayDate(state.id)}</strong>{state.provisional?' (provisional estimate)':''}</p>}
    {error&&<p role="alert">{error}</p>}
    <div className="actions">
      <button onClick={()=>navigate('cycle')}>{state.discreet?'Open wellness':state.stage==='review'?'Log completed cycle':'View Cycle Care'}</button>
      {!state.discreet&&<><button onClick={()=>navigate('diet')}>Review diet</button><button onClick={()=>navigate('fitness')}>Review exercise</button></>}
      {!state.discreet&&state.stage==='today'&&!notYet&&<>
        <button disabled={busy} onClick={()=>void run(async()=>{
          const cycle=await api<Cycle>(endpoint('/cycle',id));
          const updated=await api<Cycle>(endpoint('/cycle/period',id),'PUT',{start:cycle.today});
          setState(updated.reminder);
        })}>Yes, period started</button>
        <button onClick={()=>setNotYet(true)}>Not yet</button>
      </>}
      {!state.discreet&&state.stage==='confirmed'&&state.can_end&&<button disabled={busy} onClick={()=>void run(async()=>{
        const cycle=await api<Cycle>(endpoint('/cycle',id));
        if(!cycle.active)return;
        const updated=await api<Cycle>(endpoint('/cycle/period',id)+'&period_id='+cycle.active.id,'PUT',{start:cycle.active.start,end:cycle.today});
        setState(updated.reminder);
      })}>Period ended</button>}
      {state.stage!=='review'&&<button disabled={busy} onClick={()=>void run(async()=>{await api(endpoint('/reminders/'+state.id+'/dismiss',id),'POST');setState(null);})}>Dismiss</button>}
    </div>
  </Card>;
}

const symptomNames=['cramps','headache','back pain','bloating','nausea','mood changes','sleep disturbance'];
function symptomValues(form:FormData){
  return {pain:number(form,'pain'),fatigue:number(form,'fatigue'),bleeding:value(form,'bleeding'),
    dizziness:form.has('dizziness'),symptoms:form.getAll('symptoms').map(String),notes:value(form,'notes')};
}
function SymptomFields({saved,period=false}:{saved?:CycleSymptoms;period?:boolean}){
  return <>
    <div className="inline">
      <label>Pain (0-10)<input name="pain" type="number" min="0" max="10" required defaultValue={saved?.pain??''}/></label>
      <label>Fatigue (0-10)<input name="fatigue" type="number" min="0" max="10" required defaultValue={saved?.fatigue??''}/></label>
      <label>Bleeding intensity<select name="bleeding" required defaultValue={saved?.bleeding??''}><option value="" disabled>Select intensity</option>
      {(period?['light','moderate','heavy','unusually heavy']:['none','light','moderate','heavy','unusually heavy']).map(level=><option key={level}>{level}</option>)}</select></label>
    </div>
    <label className="check"><input type="checkbox" name="dizziness" defaultChecked={saved?.dizziness}/> Dizziness</label>
    <div className="actions">{symptomNames.map(symptom=><label className="check" key={symptom}><input type="checkbox" name="symptoms" value={symptom} defaultChecked={saved?.symptoms?.includes(symptom)}/> {symptom}</label>)}</div>
    <label>Optional notes<textarea name="notes" maxLength={500} defaultValue={saved?.notes}/></label>
  </>;
}
export function CycleCare({id,notify}:{id:number;notify:(message:string)=>void}){
  const {busy,error,run}=useRequest();
  const [state,setState]=useState<Cycle>();
  const [month,setMonth]=useState('');
  const [selected,setSelected]=useState('');
  const [filter,setFilter]=useState<CalendarFilter>();
  const [guidance,setGuidance]=useState<Guidance>();
  const [guidanceError,setGuidanceError]=useState(false);
  const [editPeriod,setEditPeriod]=useState<Period>();
  const [logPeriod,setLogPeriod]=useState(false);
  const refresh=async()=>setState(await api<Cycle>(endpoint('/cycle',id)));
  useEffect(()=>{void run(refresh);},[id]);
  const viewedMonth=month||state?.today.slice(0,7)||'';
  const showGuidance=!!state?.settings.enabled&&viewedMonth>=state.today.slice(0,7);
  const guidanceKey=showGuidance?JSON.stringify([viewedMonth,state?.settings.share_with_ai,state?.periods[0]?.summary,state?.journal[0]]):'';
  useEffect(()=>{
    setGuidance(undefined);setGuidanceError(false);
    if(!guidanceKey)return;
    let active=true;
    api<Guidance>(endpoint('/cycle/guidance',id)).then(data=>{if(active)setGuidance(data);}).catch(()=>{if(active)setGuidanceError(true);});
    return()=>{active=false;};
  },[guidanceKey,id]);
  if(!state)return <Card title="Cycle Care">{error?<><p role="alert">{error}</p><button onClick={()=>void run(refresh)}>Retry</button></>:<p role="status">Loading…</p>}</Card>;
  const settings=state.settings;
  const journalAvailable=viewedMonth<=state.today.slice(0,7)&&(!selected||selected<=state.today);
  const date=selected&&selected<=state.today?selected:viewedMonth===state.today.slice(0,7)?state.today:viewedMonth+'-01';
  const journal=state.journal.find(row=>row.date===date);
  const estimate=state.prediction;
  const lastPeriod=state.periods[0];
  const currentPeriod=editPeriod??(state.review?.period_id===lastPeriod?.id?lastPeriod:undefined);
  const showPeriodForm=!!(logPeriod||editPeriod||state.review||!lastPeriod);
  const recentSymptoms=lastPeriod?.summary??(lastPeriod?.end?state.journal
    .filter(item=>item.date>=lastPeriod.start&&item.date<=lastPeriod.end!)
    .sort((a,b)=>b.date.localeCompare(a.date))[0]:undefined);
  const start=viewedMonth+'-01';
  const stamp=new Date(start+'T00:00:00Z');
  const next=new Date(Date.UTC(stamp.getUTCFullYear(),stamp.getUTCMonth()+1,1)).toISOString().slice(0,10);
  const leading=stamp.getUTCDay();
  const monthDays=Math.round((Date.parse(next)-Date.parse(start))/86400000);
  const calendar=Array.from({length:monthDays},(_,i)=>shift(start,i));
  const projections=state.projections.filter(item=>item.start<next&&item.end>=start);
  const monthPeriods=state.periods.filter(row=>row.start<next&&(row.end??row.start)>=start);
  const monthJournal=state.journal.filter(row=>row.date.startsWith(viewedMonth));
  function changeMonth(value:string){
    setMonth(value);setSelected('');setFilter(undefined);setEditPeriod(undefined);setLogPeriod(false);
  }
  const submitPeriod=(event:FormEvent<HTMLFormElement>)=>{
    const form=fields(event);
    void run(async()=>{
      setState(await api<Cycle>(endpoint('/cycle/period',id)+(currentPeriod?'&period_id='+currentPeriod.id:''),'PUT',{start:value(form,'start'),end:value(form,'end'),summary:symptomValues(form)}));
      setEditPeriod(undefined);setLogPeriod(false);notify("Cycle saved.");
    });
  };
  return <div className="wellness-page cycle-page">
    <Card title="Cycle tracking and privacy">
      {error&&<p role="alert">{error}</p>}
      <form key={JSON.stringify(settings)} onSubmit={event=>{
        const form=fields(event);
        void run(async()=>setState(await api<Cycle>(endpoint('/cycle/profile',id),'PATCH',{
          enabled:form.has('enabled'),reminders:form.has('reminders'),discreet:form.has('discreet'),share_with_ai:form.has('share'),
          irregular:form.has('irregular'),usual_length:number(form,'length')||null,bleeding_days:number(form,'bleeding_days')||null,timezone:timezone(),
        })));
      }}>
        <label className="check"><input name="enabled" type="checkbox" defaultChecked={settings.enabled}/> I opt in to private cycle tracking</label>
        <div className="inline">
          <label>Usual cycle length (days)<input name="length" type="number" min="15" max="90" defaultValue={settings.usual_length??''}/></label>
          <label>Usual bleeding duration (days)<input name="bleeding_days" type="number" min="1" max="21" defaultValue={settings.bleeding_days??''}/></label>
        </div>
        <label className="check"><input name="irregular" type="checkbox" defaultChecked={settings.irregular}/> My cycle varies</label>
        <label className="check"><input name="reminders" type="checkbox" defaultChecked={settings.reminders}/> Show dashboard reminders</label>
        <label className="check"><input name="discreet" type="checkbox" defaultChecked={settings.discreet}/> Use discreet reminder text</label>
        <label className="check"><input name="share" type="checkbox" defaultChecked={settings.share_with_ai}/> Include limited cycle details in AI-powered wellness and consultations</label>
        <div className="actions"><button className="primary" disabled={busy}>Save preferences</button>
        {!!state.periods.length||!!state.journal.length?<button type="button" className="danger" disabled={busy} onClick={()=>{if(confirm('Delete all saved cycle history and tracking preferences?'))void run(async()=>{await api(endpoint('/cycle/history',id),'DELETE');await refresh();});}}>Delete cycle history</button>:null}</div>
      </form>
    </Card>
    {settings.enabled&&<>
      <Card title="Cycle calendar">
        {!estimate&&projections.map(item=><p key={item.start}>Profile estimate {item.start} / Estimated end {item.end}</p>)}
        {estimate?<>{projections.length?projections.map(item=><p key={item.start}>Estimated start {item.start} / Estimated end {item.end}</p>):<p>No estimated bleeding dates in this month.</p>}
          <p>Estimated cycle length {estimate.length} days / Estimated bleeding {estimate.bleeding_days} days{estimate.assumed_duration?' (provisional 5-day duration)':''}{estimate.assumed_length?' / Provisional 28-day cycle':estimate.provisional?' / Provisional cycle length':''}</p>
          {projections.length>0&&<p>Projected dates are approximate and update when you log the actual cycle.</p>}
        </>:<p>Confirm the first day of bleeding to calculate an estimate. Enter your usual cycle length if you know it.</p>}
        {!state.periods.length&&state.profile_expected_date&&<p>Your profile has an expected date of {state.profile_expected_date}. Confirm the actual first day of bleeding below.</p>}
        <p>Estimates can change and should not be used for contraception or fertility decisions.</p>
        {estimate&&<details>
          <summary>Adjust next expected dates</summary>
          <p>This changes the next estimate. Your confirmed period dates stay saved separately.</p>
          <form key={estimate.start+estimate.end} onSubmit={event=>{
            const data=fields(event);
            void run(async()=>setState(await api<Cycle>(endpoint('/cycle/expected-range',id),'PUT',{start:value(data,'start'),end:value(data,'end')})));
          }}>
            <div className="inline">
              <label>Expected first day<input type="date" name="start" required defaultValue={estimate.start}/></label>
              <label>Expected last day<input type="date" name="end" required defaultValue={estimate.end??estimate.start}/></label>
            </div>
            <div className="actions"><button className="primary" disabled={busy}>Save expected dates</button>
              {estimate.custom_range&&<button type="button" disabled={busy} onClick={()=>void run(async()=>setState(await api<Cycle>(endpoint('/cycle/expected-range',id),'PUT')))}>Use calculated dates</button>}
            </div>
          </form>
        </details>}
        <div className="actions">
          <button onClick={()=>changeMonth(shift(start,-1).slice(0,7))}>Previous month</button>
          <strong>{new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric',timeZone:'UTC'}).format(stamp)}</strong>
          <button onClick={()=>changeMonth(next.slice(0,7))}>Next month</button>
        </div>
        <div className="cycle-grid">
          {['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map(day=><small key={day}>{day}</small>)}
          {Array.from({length:leading},(_,index)=><span key={index} aria-hidden="true"/>)}
          {calendar.map(day=>{
            const confirmed=state.periods.some(row=>row.start<=day&&day<=(row.end||(row.id===state.current_period?.id?state.today:row.start)));
            const predicted=state.projections.some(item=>day>=item.start&&day<=item.end);
            const reminder=!confirmed&&!predicted&&state.projections.some(item=>day>=item.reminder_start&&day<item.start);
            const logged=state.journal.some(row=>row.date===day);
            const marks:Record<CalendarFilter,boolean>={confirmed,predicted,reminder};
            const visible=(['confirmed','predicted','reminder'] as const).filter(mark=>marks[mark]&&(!filter||filter===mark));
            const label=visible.map(mark=>mark==='predicted'?'estimated':mark==='reminder'?'advance reminder':'confirmed').join(', ');
            return <button key={day} aria-label={day+(label?' '+label:'')+(logged?' symptoms logged':'')} aria-current={day===state.today?'date':undefined} aria-pressed={day===selected}
              className={visible.join(' ')} onClick={()=>setSelected(day)}>{Number(day.slice(-2))}{logged?' \u2022':''}{visible.includes('reminder')&&<span className="cycle-reminder-dot" aria-hidden="true"/>}</button>;
          })}
        </div>
        <div className="actions" aria-label="Calendar filters">
          {([['confirmed','Confirmed'],['predicted','Estimated'],['reminder','Advance reminder']] as const).map(([key,label])=>
            <button type="button" key={key} className={'cycle-legend '+key} aria-pressed={filter===key} onClick={()=>setFilter(filter===key?undefined:key)}>{label}</button>)}
        </div>
        {selected&&<p role="status">{selected}{state.periods.some(row=>row.start<=selected&&selected<=(row.end||(row.id===state.current_period?.id?state.today:row.start)))?' / Confirmed bleeding day':''}{state.projections.some(item=>selected>=item.start&&selected<=item.end)?' / Estimated bleeding day':''}{state.projections.some(item=>selected>=item.reminder_start&&selected<item.start)?' / Advance reminder':''}</p>}
      </Card>
      {showGuidance&&<Card title="Prepare for your next period">
        <p>{lastPeriod?<>Your last confirmed period started on <strong>{displayDate(lastPeriod.start)}</strong>.</>:<>Log a period to see how your future dates are estimated.</>}</p>
        {projections.map(item=><p key={item.start}>For the month you are viewing, your period is estimated from <strong>{displayDate(item.start)}</strong> through <strong>{displayDate(item.end)}</strong>.</p>)}
        {!projections.length&&lastPeriod&&<p>There are no projected bleeding days in this month.</p>}
        {recentSymptoms&&<p>In your last recorded period, you reported {recentSymptoms.bleeding} bleeding, pain at {recentSymptoms.pain}/10 and fatigue at {recentSymptoms.fatigue}/10. How you feel may vary this cycle.</p>}
        {guidanceError?<p>Guidance is temporarily unavailable. Reopen Cycle Care to try again.</p>:guidance?<><h3>Suggestions for this cycle</h3>
          <ul className="cycle-suggestions">{guidance.tips.map(tip=><li key={tip.text}>{tip.text}{tip.url&&<> <a href={tip.url} target="_blank" rel="noreferrer">NHS guidance</a></>}</li>)}</ul>
          <small>{guidance.source}</small>
        </>:<p role="status">Loading guidance...</p>}
      </Card>}
      <Card title="Period log">
        {state.active&&<p>Last recorded start {state.active.start}. End date pending.</p>}
        {recentSymptoms&&lastPeriod&&monthPeriods.includes(lastPeriod)&&<div className="record">
          <h3>Symptoms from your most recent cycle</h3>
          <p>Pain {recentSymptoms.pain}/10 / Fatigue {recentSymptoms.fatigue}/10 / {recentSymptoms.bleeding} bleeding</p>
          {!!recentSymptoms.symptoms?.length&&<p>{recentSymptoms.symptoms.join(', ')}</p>}
          <p>Use this as a planning reference. Symptoms can vary from cycle to cycle.</p>
        </div>}
        {state.review&&<p role="status">Your cycle check-in is due. Save the dates and symptoms once bleeding has ended.</p>}
        {showPeriodForm?<form key={currentPeriod?.id??state.review?.due??'new'} onSubmit={submitPeriod}>
          <div className="inline">
            <label>First day of bleeding<input name="start" type="date" required max={state.today} defaultValue={currentPeriod?.start??''}/></label>
            <label>Last day of bleeding<input name="end" type="date" required max={state.today} defaultValue={currentPeriod?.end??''}/></label>
          </div>
          <SymptomFields saved={currentPeriod?.summary} period/>
          <div className="actions"><button className="primary" disabled={busy}>{editPeriod?'Save corrections':'Save cycle'}</button>
            {(logPeriod||editPeriod)&&<button type="button" onClick={()=>{setEditPeriod(undefined);setLogPeriod(false);}}>Cancel</button>}
          </div>
        </form>:<button onClick={()=>setLogPeriod(true)}>Log a completed period</button>}
        {!!monthPeriods.length&&<details>
          <summary>Saved periods</summary>
          {monthPeriods.map(row=><div className="record" key={row.id}>
            <p>{row.start} / {row.end??'End date pending'}</p>
            {row.summary&&<p>Pain {row.summary.pain}/10 / Fatigue {row.summary.fatigue}/10 / {row.summary.bleeding} bleeding</p>}
            <button onClick={()=>setEditPeriod(row)}>Edit saved period</button>
          </div>)}
        </details>}
      </Card>
      {journalAvailable&&<Card title="Optional daily tracking">
        <details><summary>Open daily symptom journal</summary>
        <label>Journal date<input type="date" value={date} max={state.today} onChange={event=>setSelected(event.target.value)}/></label>
        <form key={date+JSON.stringify(journal)} onSubmit={event=>{
          const form=fields(event);
          void run(async()=>{await api(endpoint('/cycle/symptoms',id),'PUT',{date,...symptomValues(form)});await refresh();notify("Symptoms saved.");});
        }}>
          <SymptomFields saved={journal}/>
          <div className="actions"><button className="primary" disabled={busy}>Save symptoms</button>{journal&&<button type="button" disabled={busy} onClick={()=>void run(async()=>{await api(endpoint('/cycle/symptoms/'+journal.id,id),'DELETE');await refresh();})}>Delete symptom entry</button>}</div>
        </form>
        {journal?.dizziness&&['heavy','unusually heavy'].includes(journal.bleeding)&&<p role="alert" className="banner danger">Seek urgent medical evaluation now for heavy bleeding with dizziness.</p>}
        {monthJournal.map(row=><button key={row.id} onClick={()=>setSelected(row.date)}>{row.date} · Pain {row.pain}/10 · Fatigue {row.fatigue}/10</button>)}
        </details>
      </Card>}
    </>}
  </div>;
}

type Slot={busy_start:string|null;busy_end:string|null;start:string;minutes:number;rest:boolean};
type Fitness={goals:string[];level:string;location:string;equipment:string[];limitations:string;occupation:string;commute:number;sleep:string;wake:string;schedule:Slot[]};
type Workout={date:string;time:string;exercise:string;minutes:number;reason:string;alternatives:string[]};
type Exercise={name:string;category:string;equipment:string;muscles:string;instructions:string;demo:string};
type Log={date:string;status:string;minutes:number;difficulty:number;exercise:string|null};
type FitnessState={fitness:Fitness|null;today:string;provider_available:boolean;catalog:Record<string,Exercise>;stale:boolean;logs:Log[];plan:{week_start:string;week_end:string;source:string;version:number;days:Workout[];adjustment_reason:string}|null};
const weekdays=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'];
const goals=['General fitness','Muscle building','Healthy weight gain','Healthy weight management','Cardiovascular endurance','Flexibility','Mobility','Strength','Stress reduction','Posture','Recovery after illness','Active lifestyle'];
const clockValue=(time?:string|null)=>time?.slice(0,5)??'';
function FitnessForm({data,busy,save,cancel}:{data:Fitness|null;busy:boolean;save:(data:Fitness)=>void;cancel:()=>void}){
  const [step,setStep]=useState(1);
  const [draft,setDraft]=useState<Fitness>(data??{goals:[],level:'Beginner',location:'Home',equipment:[],limitations:'',occupation:'',commute:0,sleep:'23:00',wake:'07:00',
    schedule:weekdays.map((_,i)=>({busy_start:null,busy_end:null,start:'18:00',minutes:25,rest:i===2||i===6}))});
  return <Card title={step===1?'Fitness profile':'Weekly availability'}>
    <p>Step {step} of 2</p>
    {step===1?<form onSubmit={event=>{
      const form=fields(event);
      const selected=form.getAll('goals').map(String);
      if(!selected.length)return;
      setDraft({...draft,goals:selected,level:value(form,'level'),location:value(form,'location'),equipment:form.getAll('equipment').map(String),limitations:value(form,'limitations')});
      setStep(2);
    }}>
      <fieldset><legend>Fitness goals</legend>{goals.map(goal=><label className="check" key={goal}><input type="checkbox" name="goals" value={goal} defaultChecked={draft.goals.includes(goal)} onChange={event=>event.target.setCustomValidity('')}/> {goal}</label>)}</fieldset>
      <div className="inline">
        <label>Experience<select name="level" defaultValue={draft.level}>{['Beginner','Intermediate','Advanced'].map(level=><option key={level}>{level}</option>)}</select></label>
        <label>Exercise location<select name="location" defaultValue={draft.location}>{['Home','Gym','Outdoors','Office','Campus','Mixed'].map(location=><option key={location}>{location}</option>)}</select></label>
      </div>
      <fieldset><legend>Equipment you have</legend>{['dumbbells','resistance bands','exercise mat','treadmill','exercise bicycle','pull-up bar','gym equipment'].map(item=><label key={item} className="check"><input type="checkbox" name="equipment" value={item} defaultChecked={draft.equipment.includes(item)}/> {item}</label>)}</fieldset>
      <label>Injuries, restrictions or physical limitations<textarea name="limitations" maxLength={500} defaultValue={draft.limitations}/></label>
      <div className="actions"><button className="primary" onClick={event=>{
        const form=event.currentTarget.form;
        const first=form?.querySelector<HTMLInputElement>('[name=goals]');
        first?.setCustomValidity(form?.querySelector('[name=goals]:checked')?'':'Select at least one fitness goal.');
        first?.reportValidity();
      }}>Continue</button>{data&&<button type="button" onClick={cancel}>Cancel</button>}</div>
    </form>:<form onSubmit={event=>{
      const form=fields(event);
      save({...draft,occupation:value(form,'occupation'),commute:number(form,'commute'),sleep:value(form,'sleep'),wake:value(form,'wake'),
        schedule:weekdays.map((_,i)=>({busy_start:value(form,'busy_start'+i)||null,busy_end:value(form,'busy_end'+i)||null,start:value(form,'start'+i),minutes:number(form,'minutes'+i),rest:form.has('rest'+i)}))});
    }}>
      <div className="inline">
        <label>Occupation or student status<input name="occupation" maxLength={80} defaultValue={draft.occupation}/></label>
        <label>Commute each way (minutes)<input type="number" name="commute" min="0" max="180" required defaultValue={draft.commute}/></label>
        <label>Sleep time<input type="time" name="sleep" required defaultValue={clockValue(draft.sleep)}/></label>
        <label>Wake time<input type="time" name="wake" required defaultValue={clockValue(draft.wake)}/></label>
      </div>
      {weekdays.map((day,i)=><fieldset className="record" key={day}><legend>{day}</legend><div className="inline">
        <label>Work or class starts<input type="time" name={'busy_start'+i} defaultValue={clockValue(draft.schedule[i].busy_start)}/></label>
        <label>Work or class ends<input type="time" name={'busy_end'+i} defaultValue={clockValue(draft.schedule[i].busy_end)}/></label>
        <label>Preferred workout time<input type="time" name={'start'+i} required defaultValue={clockValue(draft.schedule[i].start)}/></label>
        <label>Available minutes<input type="number" name={'minutes'+i} min="0" max="60" required defaultValue={draft.schedule[i].minutes}/></label>
        <label className="check"><input type="checkbox" name={'rest'+i} defaultChecked={draft.schedule[i].rest}/> Rest day</label>
      </div></fieldset>)}
      <div className="actions"><button className="primary" disabled={busy}>Save fitness profile</button><button type="button" onClick={()=>setStep(1)}>Back</button></div>
    </form>}
  </Card>;
}

export function SehatFit({id,name,notify}:{id:number;name?:string;notify:(message:string)=>void}){
  const {busy,error,run}=useRequest();
  const [state,setState]=useState<FitnessState>();
  const [edit,setEdit]=useState(false);
  const [selected,setSelected]=useState('');
  const [replacement,setReplacement]=useState('');
  const [checking,setChecking]=useState(false);
  const [readiness,setReadiness]=useState<{recommendation:string;reason:string;limit:number}>();
  const [session,setSession]=useState<{exercise:string;remaining:number;elapsed:number;paused:boolean;finished:boolean}>();
  const timerHeading=useRef<HTMLHeadingElement>(null);
  const timerVisible=!!session;
  useEffect(()=>{if(timerVisible)timerHeading.current?.focus();},[timerVisible]);
  const [range,setRange]=useState('week');
  const [from,setFrom]=useState('');
  const [to,setTo]=useState('');
  const refresh=async()=>setState(await api<FitnessState>(endpoint('/exercise/current',id)));
  useEffect(()=>{void run(refresh);},[id]);
  const pendingVersion=state?.stale?state.plan?.version:undefined;
  useEffect(()=>{
    if(pendingVersion===undefined||session||edit)return;
    void run(async()=>{await api(endpoint('/exercise/generate',id),'POST');await refresh();});
  },[pendingVersion,id]);
  const ticking=!!session&&!session.paused&&!session.finished&&session.remaining>0;
  useEffect(()=>{
    if(!ticking)return;
    const timer=window.setInterval(()=>setSession(current=>current?{
      ...current,elapsed:current.elapsed+1,remaining:Math.max(0,current.remaining-1),finished:current.remaining<=1,
    }:current),1000);
    return ()=>window.clearInterval(timer);
  },[ticking]);
  if(!state)return <Card title="SehatFit AI">{error?<><p role="alert">{error}</p><button onClick={()=>void run(refresh)}>Retry</button></>:<p role="status">Loading…</p>}</Card>;
  const {fitness,plan,catalog,today}=state;
  const workout=plan?.days.find(day=>day.date===(selected||today))??plan?.days[0];
  const date=workout?.date??today;
  const exercise=catalog[session?.exercise||replacement||workout?.exercise||''];
  const saved=state.logs.find(log=>log.date===date);
  const weekStart=shift(today,-((new Date(today+'T00:00:00Z').getUTCDay()+6)%7));
  const first=range==='week'?weekStart:range==='previous'?shift(weekStart,-7):range==='month'?today.slice(0,7)+'-01':from;
  const last=range==='previous'?shift(weekStart,-1):range==='custom'?(to||today):today;
  const logs=state.logs.filter(log=>(!first||log.date>=first)&&log.date<=last);
  const completed=logs.filter(log=>log.status==='completed');
  const minutes=completed.reduce((sum,log)=>sum+log.minutes,0);
  const next=plan?.days.find(day=>day.date>=today&&day.minutes&&!state.logs.some(log=>log.date===day.date&&log.status==='completed'));
  const completedDates=new Set(state.logs.filter(log=>log.status==='completed').map(log=>log.date));
  let streak=0;
  for(let day=completedDates.has(today)?today:shift(today,-1);completedDates.has(day);day=shift(day,-1))streak++;
  const reset=()=>{setSession(undefined);setChecking(false);setReadiness(undefined);setReplacement('');};
  function log(status:'completed'|'missed',form?:FormData){
    void run(async()=>{
      await api(endpoint('/exercise/complete',id),'POST',{date,status,minutes:status==='completed'?Math.round((session?.elapsed??0)/60):0,
        difficulty:form?number(form,'difficulty'):0,pain:form?.has('pain')??false,sets:form?number(form,'sets'):0,repetitions:form?number(form,'repetitions'):0,exercise:session?.exercise||(replacement||workout?.exercise)});
      reset();await refresh();notify(saved?.status==='completed'?"Repeat session finished. The original workout log was kept.":"Workout log saved.");
    });
  }
  return <div className="wellness-page fitness-page">
    <Card title={name?'SehatFit AI · '+name:'SehatFit AI'}>
      {error&&<p role="alert" className="banner error">{error}</p>}
      {busy&&<p role="status">Updating…</p>}
      {fitness&&<><p>{fitness.level} · {fitness.goals.join(', ')}</p><p>{plan?plan.source+' · Version '+plan.version:'Ready to build your first plan.'}</p>
        {next&&<p>Next workout · {next.date} at {next.time}</p>}
        <div className="actions"><button disabled={busy||!!session} onClick={()=>setEdit(!edit)}>{edit?'Close editor':'Edit fitness profile and schedule'}</button>
        <button className="primary" disabled={busy||!!session} onClick={()=>void run(async()=>{await api(endpoint('/exercise/generate',id)+(plan&&!state.stale?'&refresh=true':''),'POST');await refresh();})}>{plan?'Regenerate plan':'Generate seven-day plan'}</button></div>
      </>}
      {state.stale&&<p>Your schedule or health information changed. Check readiness before starting. Select Regenerate plan to retry if the automatic update is unavailable.</p>}
      <p>{state.provider_available?'Generation shares fitness goals, availability and limited health context with the configured AI provider.':'The AI provider is unavailable. You can still generate a plan from your saved goals, schedule and safety checks.'} Follow any limits set by your clinician.</p>
    </Card>
    {(!fitness||edit)&&<FitnessForm data={fitness} busy={busy} cancel={()=>setEdit(false)} save={data=>void run(async()=>{await api(endpoint('/fitness/profile',id),'PUT',{...data,timezone:timezone()});await refresh();setEdit(false);notify("Fitness profile saved.");})}/>}
    {plan&&workout&&<Card title="Weekly calendar">
      <p>{plan.week_start} to {plan.week_end} · {plan.adjustment_reason}</p>
      <div className="workout-calendar">{plan.days.map(day=><button key={day.date} disabled={!!session||busy||checking} onClick={()=>{setSelected(day.date);reset();}} aria-pressed={day.date===date}>
        <strong>{new Intl.DateTimeFormat(undefined,{weekday:'long',timeZone:'UTC'}).format(new Date(day.date+'T00:00:00Z'))}</strong><small>{day.date}</small><span>{day.minutes?catalog[day.exercise]?.category:'Rest'}</span><small>{state.logs.find(log=>log.date===day.date)?.status??(day.minutes?day.time+' · '+day.minutes+' min':'')}</small>
      </button>)}</div>
      {exercise?<div className="record">
        <h3>{exercise.name}</h3><p>{exercise.category} · {workout.minutes} min · {exercise.muscles} · {exercise.equipment==='none'?'No exercise equipment':exercise.equipment}</p>
        <p>{workout.reason}</p>
        <details open={!!session}><summary>View instructions</summary><p>{exercise.instructions}</p><p>Begin slowly, take breaks as needed, and finish at an easy pace. Stop if you feel unwell.</p><a href={exercise.demo} target="_blank" rel="noreferrer">NHS exercise demonstration</a></details>
        {!session&&!!workout.alternatives.length&&<label>Replace exercise<select value={replacement} disabled={busy||checking} onChange={event=>setReplacement(event.target.value)}><option value="">Planned exercise</option>{workout.alternatives.map(key=><option key={key} value={key}>{catalog[key]?.name}</option>)}</select></label>}
        {!session&&<div className="actions">{date===today&&<button className="primary" disabled={busy||checking} onClick={()=>{setChecking(true);setReadiness(undefined);}}>{saved?.status==='completed'?'Repeat workout':'Start workout'}</button>}
          {date<=today&&!saved&&<button disabled={busy} onClick={()=>log('missed')}>Mark missed</button>}</div>}
        {!session&&saved?.status==='completed'&&<p>Completed and saved. A repeat session keeps the original workout log.</p>}
      </div>:<p>{workout.reason}</p>}
      {checking&&!session&&<form onSubmit={event=>{
        const form=fields(event);
        void run(async()=>{
          const result=await api<NonNullable<typeof readiness>>(endpoint('/exercise/readiness',id),'POST',{
            energy:number(form,'energy'),sleep:number(form,'sleep'),pain:number(form,'pain'),minutes:number(form,'minutes'),
            sick:form.has('sick'),emergency:form.has('emergency'),symptoms:value(form,'symptoms'),
          });
          setReadiness(result);
          if(result.limit<=0)return;
          const start=await api<{exercise:string;minutes:number}>(endpoint('/exercise/start',id),'POST',{date,exercise:replacement||workout.exercise});
          setChecking(false);
          setSession({exercise:start.exercise,remaining:start.minutes*60,elapsed:0,paused:false,finished:false});
        });
      }}>
        <h3>Readiness check</h3>
        <div className="inline">{[['energy','Energy',7],['sleep','Sleep quality',7],['pain','Pain',0],['minutes','Minutes available',workout.minutes]].map(([key,label,initial])=><label key={key}>{label}<input type="number" min="0" max={key==='minutes'?60:10} name={String(key)} required defaultValue={initial}/></label>)}</div>
        <label className="check"><input name="sick" type="checkbox"/> Fever or feeling sick</label>
        <label className="check"><input name="emergency" type="checkbox"/> Severe chest pain, trouble breathing, fainting or another emergency sign</label>
        <label>New symptoms<textarea name="symptoms" maxLength={500}/></label>
        <div className="actions"><button className="primary" disabled={busy}>Check readiness and start</button>
          <button type="button" disabled={busy} onClick={reset}>Cancel</button></div>
        {readiness&&<p role="status">{readiness.limit===0&&readiness.recommendation!=='rest'?'Enter the minutes you have available before starting.':readiness.reason}</p>}
        {error&&<p role="alert">{error}</p>}
      </form>}
      {session&&<div className="record">
        <h3 ref={timerHeading} tabIndex={-1}>{session.finished?'Workout summary':'Workout timer'}</h3>
        <p><strong>{Math.floor(session.remaining/60)}:{String(session.remaining%60).padStart(2,'0')}</strong> remaining · {session.elapsed}s elapsed</p>
        <progress max={Math.max(1,session.elapsed+session.remaining)} value={session.elapsed}/>
        {!session.finished?<div className="actions">
          <button onClick={()=>setSession({...session,paused:!session.paused})}>{session.paused?'Resume workout':'Pause workout'}</button>
          <button onClick={()=>setSession({...session,paused:true,finished:true})}>Finish workout</button>
          <button className="danger" onClick={reset}>End workout now</button>
        </div>:<form onSubmit={event=>log('completed',fields(event))}>
          <div className="inline"><label>Difficulty (0–10)<input type="number" name="difficulty" min="0" max="10" defaultValue="5" required/></label>
          <label>Sets completed<input type="number" name="sets" min="0" max="20" defaultValue="0" required/></label>
          <label>Repetitions completed<input type="number" name="repetitions" min="0" max="300" defaultValue="0" required/></label></div>
          <label className="check"><input type="checkbox" name="pain"/> I experienced pain or discomfort</label>
          <button className="primary" disabled={busy}>Save workout</button>
        </form>}
      </div>}
    </Card>}
    <Card title="Workout progress">
      <label>Date range<select value={range} onChange={event=>setRange(event.target.value)}><option value="week">Current week</option><option value="previous">Previous week</option><option value="month">Current month</option><option value="custom">Custom dates</option></select></label>
      {range==='custom'&&<div className="inline"><label>From<input type="date" value={from} onChange={event=>setFrom(event.target.value)}/></label><label>To<input type="date" value={to} onChange={event=>setTo(event.target.value)}/></label></div>}
      <p>{completed.length} completed · {logs.length-completed.length} marked missed · {minutes} exercise minutes</p>
      <p>Current streak ? {streak} day{streak===1?'':'s'}</p>
      {completed.length>0&&<p>Average difficulty · {(completed.reduce((sum,log)=>sum+log.difficulty,0)/completed.length).toFixed(1)}/10</p>}
      {logs.map(log=><div className="activity-bar" key={log.date}><span>{log.date} · {log.status}</span><meter min={0} max={60} value={log.minutes} aria-label={log.date+' exercise minutes'}/><span>{log.minutes} min</span></div>)}
    </Card>
  </div>;
}

