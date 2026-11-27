import {useEffect,useRef,useState,type FormEvent} from 'react';
import {api,type Entry} from './api';

type Kind='report'|'prescription';
type Medicine={name:string;dose:string;timing:string};
type Review={source:string;notice?:string;summary?:string;findings?:{test:string;result:string;reference:string;explanation:string}[];medicines?:Medicine[]};
type Schedule=Medicine&{times:string[];start:string|null;end:string|null};
type Listing={name:string;ingredient:string;seller:string;price:string;currency:string;url:string;availability?:string};
type Prices={items:Record<string,string|null>;listings:Listing[];message?:string};
type Due={document:number;medicine:number;due:number;notify:boolean;name:string;dose:string};
const path=(route:string,id:number)=>'/documents'+route+'?profile_id='+id;
const message=(error:unknown)=>error instanceof Error?error.message:'The request failed. Try again.';

const doseKey=(item:Due)=>item.document+'-'+item.medicine+'-'+item.due;
function saveRequestId(){
  if(crypto.randomUUID)return crypto.randomUUID();
  const bytes=crypto.getRandomValues(new Uint8Array(16));
  bytes[6]=(bytes[6]&15)|64;
  bytes[8]=(bytes[8]&63)|128;
  const hex=Array.from(bytes,byte=>byte.toString(16).padStart(2,'0')).join('');
  return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
}

export function PrescriptionReminders({id}:{id:number}){
  const [pending,setPending]=useState<Due[]>([]);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [announcement,setAnnouncement]=useState('');
  const completed=useRef(new Set<string>());
  useEffect(()=>{
    let active=true;
    let requesting=false;
    async function check(){
      if(requesting)return;
      requesting=true;
      try{
        const result=await api<Due[]>(path('/reminders/check',id),'POST',undefined,AbortSignal.timeout(15000));
        if(!active)return;
        const outstanding=result.filter(item=>!completed.current.has(doseKey(item)));
        setPending(outstanding);
        if(outstanding.some(item=>item.notify))setAnnouncement("A scheduled dose is due. Reminder checked at "+new Date().toLocaleTimeString());
        if('Notification' in window&&Notification.permission==='granted'&&outstanding.some(item=>item.notify)){
          try{new Notification('Time for your medicine',{body:'Open Awaz-e-Sehat to review your scheduled dose.'});}catch{}
        }
      }catch{}
      finally{requesting=false;}
    }
    void check();
    const timer=window.setInterval(check,30_000);
    window.addEventListener('focus',check);
    return()=>{active=false;window.clearInterval(timer);window.removeEventListener('focus',check);};
  },[id]);
  if(!pending.length)return null;
  return <section className="panel" aria-label="Medication reminders">
    <h2>Time for your medicine</h2>
    {announcement&&<p role="status">{announcement}</p>}
    {error&&<p role="alert">{error}</p>}
    {pending.map(item=><div className="record" key={doseKey(item)}>
      <p><strong>{item.name}</strong> / {item.dose} / scheduled {new Date(item.due*1000).toLocaleString()}</p>
      <button disabled={busy} onClick={async()=>{
        setBusy(true);setError('');
        try{
          await api(path('/reminders/'+item.document+'/'+item.medicine+'/'+item.due+'/done',id),'POST');
          completed.current.add(doseKey(item));
          setPending(items=>items.filter(row=>doseKey(row)!==doseKey(item)));
        }catch(error){setError(message(error));}
        finally{setBusy(false);}
      }}>Mark done</button>
    </div>)}
  </section>;
}

export function SavedPrescriptionTable({entry}:{entry:Entry}){
  const medicines=(entry.data.medicines??[]) as Medicine[];
  if(!medicines.length)return <p>No medicine rows were saved with this prescription.</p>;
  return <div className="med-table-wrap">
    <table className="med-table">
      <caption className="visually-hidden">Saved prescription medicines</caption>
      <thead><tr><th scope="col">Medicine</th><th scope="col">Dose</th><th scope="col">Timing</th></tr></thead>
      <tbody>{medicines.map((item,index)=><tr key={index}><th scope="row">{item.name}</th>
        <td>{item.dose||'Unconfirmed'}</td><td>{item.timing||'Unconfirmed'}</td></tr>)}</tbody>
    </table>
  </div>;
}

export function DocumentCenter({id,onSaved,notify}:{id:number;onSaved:(entry:Entry)=>void;notify:(message:string)=>void}){
  const [kind,setKind]=useState<Kind>('report');
  const [text,setText]=useState('');
  const [ai,setAI]=useState(false);
  const [review,setReview]=useState<Review>();
  const [medicines,setMedicines]=useState<Schedule[]>([]);
  const [docs,setDocs]=useState<Entry[]>([]);
  const [prices,setPrices]=useState<Prices>();
  const [savedPrescription,setSavedPrescription]=useState(false);
  const [operation,setOperation]=useState<'read'|'analyze'|'save'|'prices'>();
  const inFlight=useRef(false);
  const saveKey=useRef<string|undefined>(undefined);
  const busy=!!operation;
  const [error,setError]=useState('');
  const [permission,setPermission]=useState(()=>('Notification' in window?Notification.permission:'unsupported'));
  async function run(type:NonNullable<typeof operation>,action:(signal:AbortSignal)=>Promise<void>){
    if(inFlight.current)return;
    inFlight.current=true;setOperation(type);setError('');
    const signal=AbortSignal.timeout(type==='read'?90000:30000);
    try{await action(signal);}catch(error){
      setError(signal.aborted?(type==='save'?'Saving timed out. Retry to check the same save.':'The request timed out. Try again.'):message(error));
    }finally{inFlight.current=false;setOperation(undefined);}
  }
  useEffect(()=>{
    const controller=new AbortController();
    api<Entry[]>(path('',id),'GET',undefined,controller.signal).then(rows=>{
      if(!controller.signal.aborted)setDocs(current=>[...current,...rows.filter(row=>!current.some(saved=>saved.id===row.id))]);
    }).catch(error=>{if(!controller.signal.aborted)setError(message(error));});
    return()=>controller.abort();
  },[id]);
  function resetReview(){setReview(undefined);setMedicines([]);setPrices(undefined);setSavedPrescription(false);saveKey.current=undefined;}
  function changeMedicine(index:number,value:Partial<Schedule>){
    saveKey.current=undefined;
    setMedicines(rows=>rows.map((row,i)=>i===index?{...row,...value}:row));
  }
  function showReview(result:Review){
    setReview(result);setMedicines((result.medicines??[]).map(row=>({...row,times:[],start:null,end:null})));setPrices(undefined);
  }
  async function loadPrices(document:number,signal:AbortSignal){setPrices(await api<Prices>(path('/'+document+'/prices',id),'GET',undefined,signal));}
  function analyze(event:FormEvent<HTMLFormElement>){
    event.preventDefault();
    void run('analyze',async signal=>{
      const result=await api<Review>(path('/analyze',id),'POST',{kind,text,use_ai:ai},signal);
      showReview(result);
    });
  }
  async function save(signal:AbortSignal){
    saveKey.current??=saveRequestId();
    const saved=await api<Entry>(path('/confirm',id),'POST',{
      request_id:saveKey.current,kind,text:kind==='report'?text:undefined,medicines:kind==='prescription'?medicines.map(row=>({...row,times:row.times.map(value=>value.trim()).filter(Boolean)})):[],timezone:Intl.DateTimeFormat().resolvedOptions().timeZone,
    },signal);
    setDocs(rows=>[saved,...rows.filter(row=>row.id!==saved.id)]);
    onSaved(saved);
    if(kind==='prescription'){
      setSavedPrescription(true);
      notify('Prescription saved to Health History.');
    }else{
      setText('');resetReview();notify('Test report saved.');
    }
  }
  return <div className="wellness-page">
    <section className="panel">
      <h2>Review a healthcare document</h2>
      {error&&<p className="banner error" role="alert">{error}</p>}
      <label>Document type<select value={kind} disabled={busy} onChange={event=>{setKind(event.target.value as Kind);setText('');resetReview();}}>
        <option value="report">Test Report</option><option value="prescription">Prescription</option>
      </select></label>
      <form onSubmit={event=>{
        event.preventDefault();
        const file=new FormData(event.currentTarget);
        void run('read',async signal=>{
          resetReview();
          if(kind==='prescription'){
            file.set('use_ai',String(ai));
            showReview(await api<Review>(path('/prescription/extract',id),'POST',file,signal));
          }else{
            const result=await api<{text:string}>(path('/extract',id),'POST',file,signal);
            setText(result.text);
          }
        });
      }}>
        <label>Upload PDF, PNG or JPEG<input name="file" type="file" accept=".pdf,.png,.jpg,.jpeg" required/></label>
        <button type="submit" disabled={busy}>{kind==='prescription'?'Read medicines':'Read document'}</button>
      </form>
      {kind==='report'&&<form onSubmit={analyze}>
        <label>Review or paste document text<textarea required maxLength={12000} value={text} onChange={event=>{setText(event.target.value);resetReview();}}/></label>
        <label className="check"><input type="checkbox" checked={ai} onChange={event=>setAI(event.target.checked)}/> Allow the configured AI provider to review this text. Remove names or identifiers before sharing.</label>
        <button className="primary" disabled={busy}>Explain test report</button>
      </form>}
      {kind==='prescription'&&<>
        <label className="check"><input type="checkbox" checked={ai} disabled={busy} onChange={event=>setAI(event.target.checked)}/> Allow the configured AI provider to identify medicine details from the uploaded prescription.</label>
        {!review&&<button type="button" disabled={busy} onClick={()=>showReview({source:'Manual entry',medicines:[]})}>Enter medicines manually</button>}
      </>}
      {operation&&<p role="status">{{read:'Reading document...',analyze:'Reviewing document...',save:'Saving document...',prices:'Checking pharmacy listings...'}[operation]}</p>}
    </section>
    {review&&<section className="panel">
      <h2>{kind==='report'?'Test report explanation':'Prescription table'}</h2>
      <p>{review.source}</p>
      {review.notice&&<p>{review.notice}</p>}
      {kind==='report'?<>
        <p>{review.summary}</p>
        {review.findings?.map((line,index)=><div className="record" key={index}>
          <h3>{line.test}</h3><p>Result {line.result}{line.reference?' / Printed range '+line.reference:''}</p><p>{line.explanation}</p>
        </div>)}
        <p><a href="https://www.medlineplus.gov/lab-tests/how-to-understand-your-lab-results/" target="_blank" rel="noreferrer">How to read lab results</a></p>
      </>:<>
        {!medicines.length&&<p>The reader could not identify medicine names from this file. Upload a clearer printed copy or use Add medicine row to enter the details.</p>}
        {medicines.length>0&&<p>Compare every row to the original prescription. Fill in unclear fields only after confirming them with your pharmacist or prescriber.</p>}
        <div className="med-table-wrap"><table className="med-table prescription-table">
          <thead><tr><th>Medicine</th><th>Dose as written</th><th>Timing as written</th></tr></thead>
          <tbody>{medicines.map((row,index)=><tr key={index}>
            <td><input aria-label={'Medicine '+(index+1)} value={row.name} readOnly={savedPrescription||busy} maxLength={150} onChange={event=>changeMedicine(index,{name:event.target.value})}/></td>
            <td><input aria-label={'Dose '+(index+1)} value={row.dose} readOnly={savedPrescription||busy} maxLength={200} onChange={event=>changeMedicine(index,{dose:event.target.value})}/></td>
            <td><input aria-label={'Timing '+(index+1)} value={row.timing} readOnly={savedPrescription||busy} maxLength={200} onChange={event=>changeMedicine(index,{timing:event.target.value})}/></td>
          </tr>)}</tbody>
        </table></div>
        <button disabled={busy||savedPrescription||medicines.length>=20} onClick={()=>{saveKey.current=undefined;setMedicines(rows=>[...rows,{name:'',dose:'',timing:'',times:[],start:null,end:null}]);}}>Add medicine row</button>
        {medicines.length>0&&<details>
          <summary>Set dose reminders</summary>
          <p>Enter confirmed daily clock times and course dates. The app repeats reminders every 30 minutes while it is open until you mark that dose done.</p>
          {permission==='default'&&<button onClick={async()=>{try{setPermission(await Notification.requestPermission());}catch{setPermission('unsupported');}}}>Enable browser notifications</button>}
          {permission==='denied'&&<p>Browser notifications are blocked. Due doses still appear inside the app.</p>}
          {medicines.map((row,index)=><fieldset key={index} disabled={savedPrescription||busy}>
            <legend>{row.name||'Medicine '+(index+1)}</legend>
            <div className="inline">
              <label>Daily times (24-hour, comma separated)<input placeholder="08:00, 20:00" value={row.times.join(',')} onChange={event=>changeMedicine(index,{times:event.target.value.split(',')})}/></label>
              <label>Start date<input type="date" value={row.start??''} onChange={event=>changeMedicine(index,{start:event.target.value||null})}/></label>
              <label>End date<input type="date" value={row.end??''} onChange={event=>changeMedicine(index,{end:event.target.value||null})}/></label>
            </div>
            <button type="button" disabled={busy} onClick={()=>{saveKey.current=undefined;setMedicines(rows=>rows.filter((_,i)=>i!==index));}}>Remove medicine row</button>
          </fieldset>)}
        </details>}
      </>}
      {kind==='report'?<button className="primary" disabled={busy} onClick={()=>void run('save',save)}>Save reviewed report</button>:
        <div className="actions">
          <button className="primary" disabled={busy||savedPrescription||!medicines.length} onClick={()=>void run('save',save)}>{savedPrescription?'Prescription saved':'Confirm and save'}</button>
          <button disabled={busy||!medicines.some(row=>row.name.trim())} onClick={()=>void run('prices',async signal=>{
            setPrices(await api<Prices>(path('/prescription/prices',id),'POST',{names:medicines.map(row=>row.name.trim()).filter(Boolean)},signal));
          })}>Check availability and prices</button>
        </div>}

    </section>}
    {prices&&<section className="panel">
      <h2>Pharmacy prices and availability</h2>
      <p>Compare the exact brand, strength and pack size with your prescription before ordering.</p>
      {prices.message&&<p>{prices.message}</p>}
      {Object.entries(prices.items).map(([name,ingredient])=>{
        const rows=prices.listings.filter(row=>row.ingredient===ingredient);
        return <div className="record" key={name}>
          <h3>{name}</h3>
          {rows.length?rows.map(row=><p key={row.url}><a href={row.url} target="_blank" rel="noreferrer">{row.name} at {row.seller}</a> / {row.currency??'PKR'} {row.price} / {row.availability??'Stock not listed'}</p>):
            <p>No verified listing found. <a href={'https://www.google.com/search?q='+encodeURIComponent(name+' pharmacy Pakistan price availability')} target="_blank" rel="noreferrer">Search pharmacies</a></p>}
        </div>;
      })}
    </section>}
    <section className="panel"><h2>Saved documents</h2>
      {!docs.length&&<p>No reviewed documents yet.</p>}
      {docs.map(row=><details className="record" key={row.id}><summary>{row.data.kind==='prescription'?'Prescription':row.data.kind==='report'?'Test report':'Reviewed document'} / {new Date(row.created*1000).toLocaleDateString()}</summary>
        {row.data.kind==='prescription'?<SavedPrescriptionTable entry={row}/>:<p>{String(row.data.note??'')}</p>}
        {row.data.kind==='prescription'&&<button disabled={busy} onClick={()=>void run('prices',signal=>loadPrices(row.id,signal))}>Check pharmacy prices again</button>}
      </details>)}
    </section>
  </div>;
}
