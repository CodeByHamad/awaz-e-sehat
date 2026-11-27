import {useEffect,useRef,useState,type FormEvent,type ReactNode} from 'react';
import {createRoot} from 'react-dom/client';
import {Activity,Eye,EyeOff,CheckCircle2,X,AlertTriangle,Dumbbell,CalendarCheck,ChevronDown,ClipboardList,FileText,Heart,House,Languages,Leaf,LoaderCircle,LogOut,MapPin,Menu,Mic,Moon,Pill,Plus,Settings,ShieldCheck,Stethoscope,Sun,UserRound} from 'lucide-react';
import {api,date,download,type Entry,type Outcome,type PossibleCondition,type Profile,type User} from './api';
import {DocumentCenter,PrescriptionReminders,SavedPrescriptionTable} from './documents';
import {CycleCare, CycleReminder, SehatFit} from './wellness';
import {VoiceInput} from './voice-input';
import {DoctorMap} from './doctor-map';
import './style.css';

const links=[
  ['home','Overview','جائزہ',House],['consult','Consultation','مشاورت',Stethoscope],['fitness','Weekly Exercise Planner','ہفتہ وار ورزش',Dumbbell],['cycle','Cycle Care','ماہواری کی دیکھ بھال',CalendarCheck],
  ['meds','Medications','ادویات',Pill],['diet','Nutrition','غذا',Leaf],['doctors','Find doctors','ڈاکٹر تلاش کریں',MapPin],
  ['history','Health history','طبی تاریخ',ClipboardList],['recovery','Recovery','صحت یابی',CalendarCheck],
  ['documents','Documents','دستاویزات',FileText],
  ['settings','Edit Profile and Information','پروفائل اور معلومات میں ترمیم',Settings],
] as const;
type Page=typeof links[number][0];
function pageFromUrl():Page {
  const value=new URLSearchParams(location.search).get('view');
  if(value==='profile')return 'settings';
  if(value==='audio')return 'fitness';
  return links.find(([key])=>key===value)?.[0]??'home';
}
const initials=(name:string)=>name.trim().split(/\s+/).slice(0,2).map(x=>x[0]).join('').toUpperCase();
const text=(value:unknown)=>typeof value==='string'?value:'';
const form=(event:FormEvent<HTMLFormElement>)=>{event.preventDefault();return new FormData(event.currentTarget);};
const query=(id?:number)=>'?profile_id='+id;
type Action=(task:()=>Promise<void>)=>Promise<void>;
type ConsultDraft={symptoms:string;answers:string;consent:boolean;outcome:ConsultationOutcome};
type ConsultationOutcome=Outcome&{primary_possible_condition?:PossibleCondition|null;ai_notice?:string};

function profileFormValues(fields:FormData){
  const values:Record<string,unknown>=Object.fromEntries(fields);
  for(const key of ['has_allergies','breastfeeding','has_periods']){
    if(fields.has(key))values[key]=fields.get(key)===''?null:fields.get(key)==='yes';
  }
  if(fields.has('age'))values.age=Number(fields.get('age'));
  return values;
}

const yesNo=(value?:boolean|null)=>value===true?'yes':value===false?'no':'';
function YesNoField({label,name,value,onChange,required=false,ur=false}:{label:string;name:string;value:string;onChange:(value:string)=>void;required?:boolean;ur?:boolean}){
  return <label>{label}<select name={name} value={value} required={required} onChange={event=>onChange(event.target.value)}>
    <option value="">{ur?'ایک اختیار منتخب کریں':'Select an option'}</option><option value="yes">{ur?'ہاں':'Yes'}</option><option value="no">{ur?'نہیں':'No'}</option>
  </select></label>;
}

function ProfileScreening({profile,ur=false,registration=false,maritalStatus}:{profile?:Profile;ur?:boolean;registration?:boolean;maritalStatus?:string}){
  const [gender,setGender]=useState(profile?.gender??'');
  const [allergyAnswer,setAllergyAnswer]=useState(profile?.has_allergies===true?'yes':profile?.has_allergies===false?'no':'');
  const [breastfeeding,setBreastfeeding]=useState(yesNo(profile?.breastfeeding));
  const [periods,setPeriods]=useState(yesNo(profile?.has_periods));
  const [expectedDate,setExpectedDate]=useState(profile?.expected_period_date??'');
  const [details,setDetails]=useState(profile?.allergies??'');
  const [food,setFood]=useState(profile?.food_allergies??'');
  const t=(en:string,urdu:string)=>ur?urdu:en;
  return <>
    <label>{t('Gender','جنس')}<select name="gender" required value={gender} onChange={event=>setGender(event.target.value)}>
      <option value="" disabled>{t('Select an option','ایک اختیار منتخب کریں')}</option>
      <option value="male">{t('Male','مرد')}</option><option value="female">{t('Female','عورت')}</option>
      <option value="other">{t('Another gender','دیگر')}</option><option value="undisclosed">{t('Prefer not to say','بتانا نہیں چاہتا')}</option>
    </select></label>
    <YesNoField label={t('Do you have any known allergies?','کیا آپ کو کوئی معلوم الرجی ہے؟')} name="has_allergies" value={allergyAnswer} onChange={setAllergyAnswer} required={registration} ur={ur}/>
    {allergyAnswer==='yes'&&<>
      <label>{t('Allergy details','الرجی کی تفصیل')}<textarea name="allergies" value={details} onChange={event=>setDetails(event.target.value)} required={!food.trim()} maxLength={1000}
        placeholder={t('List the medicine, food, or other allergen and any reaction.','دوا، غذا یا دوسری الرجی اور اس کا ردعمل لکھیں۔')}/></label>
      {!registration&&<label>Food allergies for meal planning<input name="food_allergies" value={food} onChange={event=>setFood(event.target.value)} maxLength={1000}/></label>}
    </>}
    {!registration&&gender==='female'&&<>
      {maritalStatus==='married'&&<YesNoField label="Breastfeeding" name="breastfeeding" value={breastfeeding} onChange={setBreastfeeding}/>}
      <YesNoField label="Do you have periods?" name="has_periods" value={periods} onChange={setPeriods}/>
      {periods==='yes'&&<label>Expected date of next period<input type="date" name="expected_period_date" value={expectedDate} onChange={event=>setExpectedDate(event.target.value)}/></label>}
    </>}
  </>;
}

function Panel({title,description,children}:{title:string;description?:string;children:ReactNode}){
  return <section className="panel"><h2>{title}</h2>{description&&<p>{description}</p>}{children}</section>;
}


type AuthMode='login'|'register'|'forgot'|'reset';
type AuthOptions={password_reset:boolean;google:boolean;apple:boolean};
const emptyAuthOptions:AuthOptions={password_reset:false,google:false,apple:false};
function PasswordField({newPassword}:{newPassword:boolean}){
  const [visible,setVisible]=useState(false);
  return <div className="password-field">
    <label>Password<input id="account-password" type={visible?'text':'password'} name="password" minLength={10} maxLength={128} required autoComplete={newPassword?'new-password':'current-password'}/></label>
    <button type="button" aria-label={visible?'Hide password':'Show password'} aria-controls="account-password" onClick={()=>setVisible(!visible)}>
      {visible?<EyeOff size={18} aria-hidden="true"/>:<Eye size={18} aria-hidden="true"/>}
    </button>
  </div>;
}

function SocialButtons({options,link=false}:{options:AuthOptions;link?:boolean}){
  return <div className="actions social-actions">{(['google','apple'] as const).map(provider=>{
    const name=provider==='google'?'Google':'Apple';
    const label=link?'Link '+name:'Continue with '+name;
    const content=<><span>{link?'Link':'Continue with'}</span><img src={provider==='google'?'/google-signin.svg':'/apple-signin.png'} alt="" width={24} height={24}/></>;
    return options[provider]?<a key={provider} className="button social-icon" aria-label={label} title={label}
      href={'/api/v1/auth/social/'+provider+'/start'+(link?'?link=true':'')}>{content}</a>:
      <button type="button" key={provider} className="social-icon" aria-label={label} title={label} disabled>{content}</button>;
  })}</div>;
}

function App(){
  const [requestedPage,setPage]=useState<Page>(pageFromUrl);
  const [visitedConsult,setVisitedConsult]=useState(requestedPage==='consult');
  const [user,setUser]=useState<User|null>(null);
  const [profiles,setProfiles]=useState<Profile[]>([]);
  const [id,setId]=useState<number>();
  const [records,setRecords]=useState<Entry[]>([]);
  const [savedPrescriptionReceipts,setSavedPrescriptionReceipts]=useState<Record<number,Entry[]>>({});
  const receipts=id?savedPrescriptionReceipts[id]??[]:[];
  const healthRecords=receipts.length?[...receipts,...records.filter(row=>!receipts.some(saved=>saved.id===row.id))].sort((a,b)=>b.created-a.created||b.id-a.id):records;
  const [queue,setQueue]=useState<Entry[]>([]);
  const [demo,setDemo]=useState(false);
  const [voiceMode,setVoiceMode]=useState<'local'|'gemini'|'unconfigured'>('unconfigured');
  const [resetToken]=useState(()=>location.hash.startsWith('#reset=')?location.hash.slice(7):'');
  const [auth,setAuth]=useState<AuthMode|null>(()=>location.hash.startsWith('#reset=')?'reset':new URLSearchParams(location.search).has('auth_error')?'login':null);
  const [authOptions,setAuthOptions]=useState<AuthOptions>(emptyAuthOptions);
  const [authMessage,setAuthMessage]=useState('');
  useEffect(()=>{
    const url=new URL(location.href);
    const errorCode=url.searchParams.get('auth_error');
    if(errorCode)setAuthMessage(errorCode==='link'?'Sign in with your password, then link the provider in your profile settings.':'Social sign-in did not finish. Try again.');
    if(url.searchParams.get('auth_result')==='linked')setNotice('Sign-in provider linked.');
    url.searchParams.delete('auth_error');url.searchParams.delete('auth_result');
    if(resetToken)url.hash='';
    history.replaceState(null,'',url);
    api<AuthOptions>('/auth/options').then(setAuthOptions).catch(()=>{});
  },[resetToken]);
  const [guestDraft,setGuestDraft]=useState<ConsultDraft>();
  const [notice,setNotice]=useState('');
  useEffect(()=>{
    if(!notice)return;
    const timer=window.setTimeout(()=>setNotice(''),6000);
    return ()=>window.clearTimeout(timer);
  },[notice]);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);
  const [open,setOpen]=useState(false);
  const [ur,setUr]=useState(()=>localStorage.getItem('language')==='ur');
  const [dark,setDark]=useState(()=>localStorage.getItem('theme')==='dark');
  const [share,setShare]=useState<Record<string,unknown>|null>(null);
  const [shareToken]=useState(()=>location.hash.startsWith('#share=')?location.hash.slice(7):'');
  const profile=profiles.find(p=>p.id===id);
  const showCycleCare=profile?.gender==='female';
  const page=requestedPage==='cycle'&&!showCycleCare?'home':requestedPage;
  const t=(en:string,urdu:string)=>ur?urdu:en;
  useEffect(()=>{document.documentElement.lang=ur?'ur':'en';document.documentElement.dir=ur?'rtl':'ltr';localStorage.setItem('language',ur?'ur':'en');},[ur]);
  useEffect(()=>{document.documentElement.dataset.theme=dark?'dark':'light';localStorage.setItem('theme',dark?'dark':'light');},[dark]);
  useEffect(()=>{
    if(shareToken){api<Record<string,unknown>>('/sharing/public/'+encodeURIComponent(shareToken)).then(setShare).catch(e=>setError(e.message));return;}
    api<User|null>('/auth/me').then(setUser).catch(e=>setError(e.message));
    api<{demo:boolean;voice?:'local'|'gemini'|'unconfigured'}>('/config').then(data=>{setDemo(data.demo);setVoiceMode(data.voice??'unconfigured');}).catch(()=>{});
  },[shareToken]);
  useEffect(()=>{
    let active=true;
    setProfiles([]);setId(undefined);setRecords([]);setQueue([]);setSavedPrescriptionReceipts({});
    if(user?.role==='patient') api<Profile[]>('/profiles').then(data=>{if(active){setProfiles(data);setId(data[0]?.id);}}).catch(e=>{if(active)setError(e.message);});
    if(user?.role==='doctor') api<Entry[]>('/doctor/review-queue').then(data=>{if(active)setQueue(data);}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[user]);
  useEffect(()=>{
    let active=true;
    setRecords([]);
    if(id) api<Entry[]>('/history'+query(id)).then(data=>{if(active)setRecords(data);}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[id]);
  const refresh=async()=>{if(id)setRecords(await api<Entry[]>('/history'+query(id)));};
  const run:Action=async task=>{
    setBusy(true);setError('');setNotice('');
    try{await task();}catch(e){setError(e instanceof Error?e.message:'Request failed.');}finally{setBusy(false);}
  };
  function showPage(next:Page){
    setPage(next);if(next==='consult')setVisitedConsult(true);
    setOpen(false);setError('');setNotice('');window.scrollTo(0,0);
  }
  useEffect(()=>{
    const restore=()=>showPage(pageFromUrl());
    addEventListener('popstate',restore);
    return ()=>removeEventListener('popstate',restore);
  },[]);
  function navigate(next:Page){
    if(next!==pageFromUrl()){
      const url=new URL(location.href);
      if(next==='home')url.searchParams.delete('view');else url.searchParams.set('view',next);
      history.pushState(null,'',url);
    }
    showPage(next);
  }
  async function login(role:string){
    await run(async()=>{setUser(await api<User>('/auth/login','POST',{email:role+'@demo.sehatpulse.test',password:'SehatDemo2026!'}));setAuth(null);if(role==='doctor')setGuestDraft(undefined);navigate(role==='patient'&&guestDraft?'consult':'home');});
  }
  if(shareToken)return <main className="shared"><Panel title="Emergency medical passport">{error?<p role="alert">{error}</p>:share?<><h3>{text(share.name)}</h3>{Boolean(share.synthetic)&&<p>Synthetic demonstration</p>}<p>Reported conditions · {text(share.conditions)||'None listed'}</p><p>Reported allergies · {text(share.allergies)||'None listed'}</p></>:<p>Opening shared passport…</p>}</Panel></main>;
  const due=records.filter(item=>item.kind==='followup'&&item.data.status==='pending'&&Number(item.data.due)<=Date.now()/1000);
  const item=links.find(link=>link[0]===page)!;
  return <div className="shell">
    <aside className={open?'sidebar open':'sidebar'}>
      <button className="brand" onClick={()=>navigate('home')}><span><Heart size={23}/></span><strong>SehatPulse<small>AWAZ-E-SEHAT</small></strong></button>
      <nav aria-label="Main navigation">{(user?.role==='doctor'?links.slice(0,1):links.filter(([key])=>key!=='cycle'||showCycleCare)).map(([key,en,urdu,Icon])=><button key={key} aria-current={page===key?'page':undefined} onClick={()=>navigate(key)}><Icon size={19}/>{t(en,urdu)}</button>)}</nav>
      <div className="side-footer"><ShieldCheck size={18}/><span>{t('Private by design','رازداری کا خیال')}</span></div>
    </aside>
    <main className="workspace">
      <header className={page==='settings'?'top profile-top':'top'}>
        <button className="icon mobile-menu" aria-label="Toggle menu" aria-expanded={open} onClick={()=>setOpen(!open)}><Menu size={21}/></button>
        <div className="crumb">{t(item[1],item[2])}</div>
        <div className="actions top-actions">
          <button className="icon" aria-label="Change language" onClick={()=>setUr(!ur)}><Languages size={19}/></button>
          <button className="icon" aria-label="Change color theme" onClick={()=>setDark(!dark)}>{dark?<Sun size={19}/>:<Moon size={19}/>}</button>
          {user?<><span className="avatar">{initials(user.name)}</span><button className="icon" aria-label="Sign out" disabled={busy} onClick={()=>void run(async()=>{await api('/auth/logout','POST');setGuestDraft(undefined);setUser(null);navigate('home');})}><LogOut size={18}/></button></>:<button onClick={()=>setAuth('login')}>{t('Sign in','داخل ہوں')}</button>}
        </div>
      </header>
      <div className="content" aria-busy={busy}>
        {user?.synthetic&&<div className="banner"><ShieldCheck size={17}/> Synthetic demonstration account. Enter fictional information only.</div>}
        {error&&<div className="banner error" role="alert">{error}</div>}
        {user?.role==='patient'&&id&&<PrescriptionReminders key={id} id={id}/>}
        {user?.role==='doctor'?<Panel title="Clinician review queue" description="Synthetic referrals explicitly shared by the demonstration patient.">
          {queue.length===0&&<p>No pending referrals.</p>}
          {queue.map(entry=><form className="record" key={entry.id} onSubmit={event=>{const fields=form(event);void run(async()=>{await api('/doctor/reviews/'+entry.id,'POST',Object.fromEntries(fields));setQueue(await api<Entry[]>('/doctor/review-queue'));setNotice('Synthetic review recorded.');});}}>
            <h3>Referral #{entry.id}</h3><p>{text(entry.data.note)}</p><label>Clinical note<textarea required name="note" maxLength={1500}/></label>
            <label>Synthetic prescription text<input name="synthetic_prescription" maxLength={500}/></label><button className="primary" disabled={busy}>Save demo review</button>
          </form>)}
        </Panel>:<>
          {page!=='home'&&<div className="page-heading"><h1>{t(item[1],item[2])}</h1>{profiles.length>0&&<label className="profile-select"><UserRound size={17}/><select aria-label="Active profile" value={id??''} onChange={e=>setId(Number(e.target.value))}>{profiles.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select><ChevronDown size={14}/></label>}</div>}
          {page==='home'&&<>
            <div className="hero"><div><div className="hero-brand"><Heart size={17}/> {t('Awaz-e-Sehat','آوازِ صحت')}</div>
              <h1>{user?t('Welcome back, '+user.name,'خوش آمدید، '+user.name):t('Your health.\nYour voice.\nYour story.','آپ کی صحت۔\nآپ کی آواز۔\nآپ کی کہانی۔')}</h1>
              <p>{t('Describe symptoms, organize your health history and prepare for your next conversation with a clinician.','اپنی علامات بیان کریں، طبی ریکارڈ سنبھالیں اور ڈاکٹر سے اگلی ملاقات کی تیاری کریں۔')}</p>
              <div className="actions"><button className="primary" onClick={()=>navigate('consult')}><Plus size={18}/>{t('Start consultation','مشاورت شروع کریں')}</button>{demo&&<button className="hero-secondary" disabled={busy} onClick={()=>void login(user?'doctor':'patient')}>{user?'Open doctor demo':'Explore patient demo'}</button>}</div>
            </div><div className="hero-graphic" aria-hidden="true"><div className="orbit"><div><Activity size={92} strokeWidth={1.2}/></div></div></div></div>
            <div className="section-heading"><h2>{t('Your care tools','آپ کی دیکھ بھال کے اوزار')}</h2></div>
            {showCycleCare&&id&&<CycleReminder key={id} id={id} navigate={navigate}/>}
            <div className="cards">{([['fitness','Weekly Exercise Planner','Plan workouts around your health and schedule.',Dumbbell],['cycle','Cycle Care','Track periods and symptoms privately.',CalendarCheck],['meds','Medication center','Record medicines and check known allergy matches.',Pill],['diet','Weekly nutrition','Build a seven-day meal template.',Leaf],['recovery','Recovery check-ins','Follow symptom changes over time.',CalendarCheck]] as const).filter(([key])=>key!=='cycle'||showCycleCare).map(([key,label,detail,Icon])=><button className="tool-card" key={key} onClick={()=>navigate(key)}><span><Icon size={24}/></span><strong>{t(label,links.find(link=>link[0]===key)![2])}</strong><small>{detail}</small></button>)}</div>
            {user&&<Panel title="Follow-ups"><p>{due.length?due.length+' check-in(s) due.':'No check-ins due.'}</p><button onClick={()=>navigate('recovery')}>View recovery</button></Panel>}
          </>}
          {visitedConsult&&<div hidden={page!=='consult'}><Consult key={(user?.id??'guest')+'-'+id} id={id} profile={profile} name={user?.name} ur={ur} voiceMode={voiceMode} visible={page==='consult'} run={run} busy={busy} draft={guestDraft} onSignIn={draft=>{setGuestDraft(draft);setAuth('login');}} onProfile={()=>navigate('settings')} onHistory={()=>navigate('history')} onSave={async()=>{setGuestDraft(undefined);await refresh();setNotice('Consultation saved to health history.');}}/></div>}
          {page==='fitness'&&(id?<SehatFit key={id} id={id} name={profile?.name} notify={setNotice}/>:<button onClick={()=>setAuth('login')}>Sign in to plan workouts</button>)}
          {page==='cycle'&&id&&<CycleCare key={id} id={id} notify={setNotice}/>}
          {page==='doctors'&&<Directory profile={profile} specialtyHint="Primary care" run={run} busy={busy}/>}
          {(['meds','diet','history','recovery','documents','settings'] as Page[]).includes(page)&&(
            !user?<Panel title="Save your health records"><p>Sign in to use your private health workspace.</p><button className="primary" onClick={()=>setAuth('login')}>Sign in</button></Panel>:
            <Records key={page+'-'+id} page={page} id={id} profile={profile} records={healthRecords} user={user} authOptions={authOptions} run={run} busy={busy} refresh={refresh} notify={setNotice}
              updateProfiles={async(newId)=>{const all=await api<Profile[]>('/profiles');setProfiles(all);setId(newId??all[0]?.id);}}
              onDocumentSaved={entry=>{if(id&&entry.data.kind==='prescription')setSavedPrescriptionReceipts(current=>({
                ...current,[id]:[entry,...(current[id]??[]).filter(row=>row.id!==entry.id)],
              }));}}
              onDelete={()=>{setUser(null);navigate('home');}}/> )}
        </>}
      </div>
      <footer>{t('SehatPulse AI · Health information and recordkeeping','صحت کی معلومات اور ریکارڈ')} <a href="https://www.who.int/news-room/fact-sheets/detail/tuberculosis" rel="noreferrer">WHO TB information</a></footer>
    </main>
    {user?.role!=='doctor'&&<nav className="bottom-nav" aria-label="Mobile navigation">
      {links.filter(([key])=>['home','consult','history','settings'].includes(key)).map(([key,en,urdu,Icon])=><button key={key} aria-current={page===key?'page':undefined} onClick={()=>navigate(key)}><Icon size={17}/><span>{t(en,urdu)}</span></button>)}
    </nav>}
    {notice&&<div className="save-toast">
      <CheckCircle2 size={20} aria-hidden="true"/><span role="status">{notice}</span>
      <button type="button" aria-label="Dismiss notification" onClick={()=>setNotice('')}><X size={16}/></button>
    </div>}
    {auth&&<div className="modal"><section className="panel" role="dialog" aria-modal="true" aria-labelledby="login-title">
      <div className="section-heading"><h2 id="login-title">{{login:'Sign in',register:'Create account',forgot:'Forgot password',reset:'Reset password'}[auth]}</h2>
        <button type="button" aria-label="Close sign-in" onClick={()=>{setAuth(null);setGuestDraft(undefined);setError('');setAuthMessage('');}}><X size={17}/></button>
      </div>
      {error&&<p className="error" role="alert">{error}</p>}
      {authMessage&&<p role="status">{authMessage}</p>}
      {auth==='forgot'&&!authOptions.password_reset&&<p>Password reset email is unavailable on this installation.</p>}
      <form key={auth} onSubmit={event=>{
        const values=form(event);
        setAuthMessage('');
        void run(async()=>{
          if(auth==='forgot'){
            const result=await api<{message:string}>('/auth/password/request','POST',{email:values.get('email')});
            setAuthMessage(result.message);
          }else if(auth==='reset'){
            await api('/auth/password/finish','POST',{token:resetToken,password:values.get('password')});
            setAuth('login');setAuthMessage('Password updated. Sign in with your new password.');
          }else{
            setUser(await api<User>('/auth/'+auth,'POST',profileFormValues(values)));setAuth(null);
          }
        });
      }}>
        {auth==='register'&&<>
          <label>{t('Name','نام')}<input name="name" required maxLength={100} autoComplete="name"/></label>
          <label>{t('Age (years)','عمر (سال)')}<select name="age" defaultValue="" required>
            <option value="" disabled>{t('Select your age','اپنی عمر منتخب کریں')}</option>
            {Array.from({length:121},(_,age)=><option key={age} value={age}>{age}</option>)}
          </select></label>
          <ProfileScreening registration ur={ur}/>
        </>}
        {auth!=='reset'&&<label>Email<input type="email" name="email" required maxLength={254} autoComplete="email"/></label>}
        {auth!=='forgot'&&<PasswordField newPassword={auth!=='login'}/>}
        {auth==='login'&&<button className="auth-text-button auth-forgot" type="button" onClick={()=>{setAuth('forgot');setAuthMessage('');setError('');}}>Forgot password?</button>}
        <button className={auth==='login'||auth==='register'?'primary auth-submit':'primary'} disabled={busy||(auth==='forgot'&&!authOptions.password_reset)}>{{login:'Sign in',register:'Register',forgot:'Send reset link',reset:'Update password'}[auth]}</button>
      </form>
      {(auth==='login'||auth==='register')&&<>
        <SocialButtons options={authOptions}/>
        {!authOptions.google&&!authOptions.apple&&<small>Google and Apple sign-in require server setup.</small>}
      </>}
      <p className="auth-footer">
        {auth==='login'&&"Don't have an account? "}
        {auth==='register'&&'Already have an account? '}
        <button className="auth-text-button" type="button" onClick={()=>{setAuth(auth==='login'?'register':'login');setAuthMessage('');setError('');}}>
          {auth==='login'?'Register now':auth==='register'?'Sign in':'Back to sign in'}
        </button>
      </p>
    </section></div>}
  </div>;
}

type MedicationResult={past_relief?:{id:number;name:string;matched_symptoms:string[];relief:'some'|'full'}[];age:number|null;status:string;message:string;supportive_care:string;ai_notice?:string;checks:{name:string;status:string;reason:string}[];options:{id:string;name:string;strength:string;formulation:string;dose_guidance:string;dose_reference:string;precautions:string[];reference:string;side_effects:string;interaction_warning:string;price_search_supported:boolean}[]};
type PharmacyListing={name:string;ingredient:string;seller:string;price:string;brand?:string;pack:string;url:string;verified_at:string;availability?:string;image?:string};

function Consult({id,profile,name,ur,voiceMode,visible,run,busy,draft,onSignIn,onSave,onHistory,onProfile}:{id?:number;profile?:Profile;name?:string;ur:boolean;voiceMode:'local'|'gemini'|'unconfigured';visible:boolean;run:Action;busy:boolean;draft?:ConsultDraft;onSignIn:(draft:ConsultDraft)=>void;onSave:()=>Promise<void>;onHistory:()=>void;onProfile:()=>void}){
  const [symptoms,setSymptoms]=useState(draft?.symptoms??'');
  const [answers,setAnswers]=useState(draft?.answers??'');
  const [consent,setConsent]=useState(draft?.consent??false);
  const [outcome,setOutcome]=useState<ConsultationOutcome|undefined>(draft?.outcome);
  const [duration,setDuration]=useState('');
  const [severity,setSeverity]=useState('');
  const [recordVoice,setRecordVoice]=useState(false);
  const [active,setActive]=useState<'medicine'|'doctors'>();
  const [medicine,setMedicine]=useState<MedicationResult>();
  const [showMoreMedicines,setShowMoreMedicines]=useState(false);
  const [prices,setPrices]=useState<PharmacyListing[]>();
  const [priceNotice,setPriceNotice]=useState('');
  const [medicineError,setMedicineError]=useState(false);
  const [priceLoading,setPriceLoading]=useState(false);
  const [analyzing,setAnalyzing]=useState(false);
  const pending=useRef<AbortController|null>(null);
  const revision=useRef(0);
  useEffect(()=>()=>{pending.current?.abort();revision.current++;},[]);
  useEffect(()=>{if(!visible){setRecordVoice(false);}},[visible]);
  const t=(en:string,urdu:string)=>ur?urdu:en;
  function reset(){
    pending.current?.abort();
    revision.current++;
    setOutcome(undefined);setActive(undefined);setMedicine(undefined);setPrices(undefined);setPriceLoading(false);
    setDuration('');setSeverity('');setAnswers('');
  }
  const endpoint=outcome?'/consultations/'+outcome.consultation_id:'';
  function analyze(followup=false){
    pending.current?.abort();
    const controller=new AbortController();
    pending.current=controller;
    revision.current++;
    setAnalyzing(true);
    void run(async()=>{
      try{
        const result=await api<ConsultationOutcome>(followup?endpoint+'/message':'/consultations/start','POST',
          {profile_id:id,symptoms,answers,consent,duration,severity,language:ur?'ur':'en'},controller.signal);
        if(controller.signal.aborted)return;
        setOutcome(result);setActive(undefined);setMedicine(undefined);setPrices(undefined);setPriceLoading(false);
      }catch(error){if(!controller.signal.aborted)throw error;}
      finally{if(pending.current===controller){pending.current=null;setAnalyzing(false);}}
    });
  }
  async function loadPrices(refresh=false){
    const currentRevision=revision.current;
    setPriceLoading(true);setPriceNotice('');
    const params=new URLSearchParams({refresh:String(refresh)});
    if(id)params.set('profile_id',String(id));
    try{const result=await api<{listings:PharmacyListing[];message?:string}>(endpoint+'/medication-prices?'+params);
      if(revision.current===currentRevision){setPrices(result.listings);setPriceNotice(result.message??'');}}
    catch{if(revision.current===currentRevision){setPrices([]);setPriceNotice('The pharmacy request did not complete. Try refreshing prices.');}}
    finally{if(revision.current===currentRevision)setPriceLoading(false);}
  }
  function checkMedicine(){
    setMedicine(undefined);setMedicineError(false);setShowMoreMedicines(false);
    void run(async()=>{
      const currentRevision=revision.current;
      try{
        const guidance=await api<MedicationResult>(endpoint+'/medications'+(id?'?profile_id='+id:''),'POST');
        if(revision.current!==currentRevision)return;
        setMedicine(guidance);
        if(guidance.options.some(option=>option.price_search_supported))await loadPrices();
      }catch{if(revision.current===currentRevision)setMedicineError(true);}
    });
  }
  function showMedicine(){
    if(active==='medicine'){setActive(undefined);return;}
    setActive('medicine');checkMedicine();
  }
  const displayedMedicines=showMoreMedicines?medicine?.options:medicine?.options.slice(0,2);
  return <div className="consultation">
      <Panel title={name?t('Hello, '+name,'سلام، '+name):t('Hello, how are you feeling?','سلام، آپ کی طبیعت کیسی ہے؟')}>
        <div className="chat-intro"><Stethoscope size={22}/><p>{t("I'm your healthcare assistant. Tell me what you feel, when it started, and how much it affects you.","اپنی علامات، ان کے شروع ہونے کا وقت اور ان کی شدت بتائیں۔")}</p></div>
        {profile&&<p>{profile.name}{profile.age!=null?' · '+profile.age+' years':' · Date of birth can be added in Edit profile and information'}</p>}
        <form onSubmit={event=>{event.preventDefault();analyze();}}>
          <label>{t('Symptoms','علامات')}<textarea required minLength={3} maxLength={2400} rows={4} value={symptoms} disabled={analyzing} onChange={event=>{setSymptoms(event.target.value);reset();}} placeholder={t('When did symptoms start? How have they changed?','آپ کیا محسوس کر رہے ہیں؟')}/></label>
          <div className="actions"><button type="button" aria-expanded={recordVoice} onClick={()=>setRecordVoice(!recordVoice)}><Mic size={16}/> {t('Voice input','آواز سے لکھیں')}</button></div>
          {visible&&recordVoice&&<VoiceInput ur={ur} mode={voiceMode} onClose={()=>setRecordVoice(false)} onTranscript={transcript=>{setSymptoms(previous=>(previous+' '+transcript).trim().slice(0,2400));reset();}}/>}
          <label className="check"><input type="checkbox" checked={consent} onChange={event=>{setConsent(event.target.checked);reset();}}/> {t('Allow external AI to interpret symptom text. Omit identifying details.','علامات سمجھنے کے لیے بیرونی AI کی اجازت دیں۔ شناختی معلومات شامل نہ کریں۔')}</label>
          <button className="primary" disabled={busy}>{analyzing?<><LoaderCircle className="spin" size={17}/> Reviewing symptoms…</>:t('Review symptoms','علامات کا جائزہ')}</button>
        </form>
      </Panel>
    {outcome?.status==='followup_required'&&<Panel title={t('A few more details','کچھ مزید تفصیلات')}>
      <form onSubmit={event=>{event.preventDefault();analyze(true);}}>
        {outcome.followup.map(item=><div key={item.field} className="followup"><p>{item.question}</p>
          {item.field==='duration'?<><label>Duration<input value={duration} maxLength={60} onChange={e=>setDuration(e.target.value)} required/></label><div className="actions">{['Today','Three days','Two weeks','Not sure'].map(value=><button type="button" key={value} onClick={()=>setDuration(value)}>{value}</button>)}</div></>:
            <div className="actions">{['mild','moderate','severe','unknown'].map(value=><button type="button" key={value} aria-pressed={severity===value} onClick={()=>setSeverity(value)}>{value}</button>)}</div>}
        </div>)}
        {outcome.intake?.questions?.map(question=><p key={question}>{question}</p>)}
        <label>Other details<textarea value={answers} maxLength={1000} onChange={e=>setAnswers(e.target.value)}/></label>
        <button className="primary" disabled={busy||outcome.followup.some(item=>item.field==='severity'?!severity:!duration.trim())}>Continue assessment</button>
      </form>
    </Panel>}
    {outcome?.status==='assessment_complete'&&<Panel title={t('Consultation assessment','مشاورت کا نتیجہ')}>
      <div className={'banner urgency '+outcome.urgency} role={['emergency','same_day','prompt'].includes(outcome.urgency)?'alert':'status'}>
        {['emergency','same_day','prompt'].includes(outcome.urgency)&&<AlertTriangle/>}
        <div><h3>{{emergency:t('Emergency help now','فوری مدد'),same_day:t('Urgent evaluation today','آج فوری معائنہ'),prompt:t('Prompt checkup advised','جلد معائنہ کروائیں'),review:t('Non-emergency clinical review','طبی جائزہ'),routine:t('Self-care and monitoring','اپنی دیکھ بھال اور نگرانی')}[outcome.urgency]}</h3>
        <p>{outcome.next_step}</p></div>
      </div>
      {outcome.urgency==='emergency'?<><p>Seek help now. Avoid delaying care while using the app.</p><div className="actions">
        <button className="danger" onClick={()=>setActive('doctors')}><MapPin size={17}/> Find emergency departments</button>
        <a className="button danger" href="tel:1122">Call Punjab Rescue 1122</a></div></>:<>
        <h3>{outcome.primary_possible_condition?.name??'Possible condition'}</h3><p>{outcome.conditions[0]??'A specific possible condition could not be identified from the information provided.'}</p>
        {outcome.primary_possible_condition&&<div className="record">
          <p>Common symptoms · {outcome.primary_possible_condition.common_symptoms.join(', ')}</p>
          {!!outcome.primary_possible_condition.supporting_symptoms.length&&<p>Reported symptoms that match · {outcome.primary_possible_condition.supporting_symptoms.join(', ')}</p>}
          <p>Possible causes · {outcome.primary_possible_condition.causes}</p>
        </div>}
        {outcome.alternative_conditions.length>0&&<p>Other possibilities · {outcome.alternative_conditions.join(' · ')}</p>}
        <p>{outcome.limitations}</p>
      </>}
      <p>Reported findings · {(outcome.emergency_flags.length?outcome.emergency_flags:outcome.findings).join(', ')||'Insufficient detail'}</p>
      {(outcome.symptom_duration||outcome.symptom_severity)&&<p>Duration · {outcome.symptom_duration||'Unspecified'} | Reported severity · {outcome.symptom_severity||'Unspecified'}</p>}
      {outcome.prior_cough_visits>0&&<p>{outcome.prior_cough_visits} prior cough encounter(s) in the last six weeks.</p>}
      {outcome.medical_history_used.length>0&&<p>History considered · {outcome.medical_history_used.join(' · ')}</p>}
      {outcome.precautions.map(note=><p key={note}>{note}</p>)}
      {outcome.urgency!=='emergency'&&<p>Seek immediate help for {outcome.red_flags.join(', ').toLowerCase()}.</p>}
      {!!outcome.tests?.length&&<section className="record"><h3>Tests to discuss with a clinician</h3>{outcome.tests.map(test=><div key={test.name}><a href={test.url} target="_blank" rel="noreferrer">{test.name}</a><p>{test.reason}</p></div>)}</section>}
      <p>{outcome.source}</p>{outcome.ai_notice&&<p role="status">{outcome.ai_notice}</p>}
      <div className="consult-actions">
        {outcome.urgency!=='emergency'&&<><button disabled={!outcome.available_actions.medications||busy} aria-expanded={active==='medicine'} onClick={showMedicine}><Pill size={19}/> View Medications</button>
        <button className="primary" aria-expanded={active==='doctors'} onClick={()=>setActive(active==='doctors'?undefined:'doctors')}><MapPin size={19}/> Find Nearby Doctors</button></>}
        <button disabled={busy||outcome.saved} onClick={()=>{
          if(!id){onSignIn({symptoms,answers,consent,outcome});return;}
          void run(async()=>{const currentRevision=revision.current;const saved=await api<ConsultationOutcome>(endpoint+'/save','POST',{profile_id:id});if(currentRevision===revision.current)setOutcome(saved);await onSave();});
        }}><ClipboardList size={19}/> {outcome.saved?'Saved to History':'Save to Medical History'}</button>
      </div>
      {!id&&<p>Sign in or register to store this assessment permanently.</p>}
      {outcome.saved&&<div className="actions"><button onClick={onHistory}>Open Health History</button><a className="button" href={endpoint.replace('/consultations','/api/v1/consultations')+'/summary.pdf'}>Download consultation summary</a></div>}
      {active==='medicine'&&<Panel title="Medication guidance">
        {!medicine?(medicineError?<div className="actions"><p role="alert">Medication guidance could not be loaded.</p><button onClick={checkMedicine}>Retry medication check</button></div>:<p role="status">Checking your profile and assessment…</p>):<>
          <p>{medicine.message}</p>
          {medicine.ai_notice&&<p>{medicine.ai_notice} The local safety-checked options are shown below.</p>}
          {medicine.supportive_care&&<p>{medicine.supportive_care}</p>}
          {medicine.checks.map(check=><p key={check.name}><strong>{check.name}</strong> · {check.reason}</p>)}
          {medicine.checks.some(check=>check.status==='needs_information')&&<button onClick={()=>{
            setActive(undefined);
            if(id)onProfile();
            else if(outcome)onSignIn({symptoms,answers,consent,outcome});
          }}>{id?'Update Edit profile and information':'Sign in to use your profile'}</button>}
          {!!medicine.past_relief?.length&&<section className="record">
            <h3>What helped you before</h3>
            <p>These are medicines you recorded for similar symptoms. Check the current guidance or ask a pharmacist before taking one again.</p>
            <ul>{medicine.past_relief.map(item=><li key={item.id}><strong>{item.name}</strong> / {item.relief==='full'?'Full':'Some'} relief reported / Matched {item.matched_symptoms.join(', ')}</li>)}</ul>
          </section>}
          {medicine.options.length>0&&<>
            {medicine.options.length>1&&<p>These are options to discuss with a pharmacist. Choose one antihistamine or one laxative when comparing medicines in the same group.</p>}
            <div className="med-table-wrap">
              <table className="med-table">
                <caption className="visually-hidden">OTC options for this assessment</caption>
                <thead><tr><th scope="col">Medication</th><th scope="col">Dose and timing guidance</th></tr></thead>
                <tbody>{displayedMedicines?.map(option=><tr key={option.id}>
                  <th scope="row">{option.name}<p>{option.strength} · {option.formulation}</p></th>
                  <td><p>{option.dose_guidance}</p>
                    <details><summary>Safety and references</summary><p>{option.side_effects}</p>{option.interaction_warning&&<p>{option.interaction_warning}</p>}<ul>{option.precautions.map(note=><li key={note}>{note}</li>)}</ul><a href={option.dose_reference} target="_blank" rel="noreferrer">Dose guidance reference</a></details>
                  </td>
                </tr>)}</tbody>
              </table>
            </div>
            {medicine.options.length>2&&<button aria-expanded={showMoreMedicines} onClick={()=>setShowMoreMedicines(value=>!value)}>{showMoreMedicines?'Show fewer options':`See more options (${medicine.options.length-2})`}</button>}
            <section className="pharmacy-section" aria-labelledby="pharmacy-title">
              <div className="section-heading"><h3 id="pharmacy-title">Pharmacy prices and availability</h3>
                {medicine.options.some(option=>option.price_search_supported)&&<button disabled={priceLoading} onClick={()=>void loadPrices(true)}>Refresh prices</button>}
              </div>
              {priceNotice&&<p>{priceNotice}</p>}
              {displayedMedicines?.map(option=>{
                const offers=prices?.filter(listing=>listing.ingredient===option.id)??[];
                return <div key={option.id} className="record"><h4>{option.name}</h4>
                  {priceLoading&&option.price_search_supported?<small role="status">Checking pharmacy prices…</small>:
                    offers.length?<ul className="med-offer-list">{offers.map(listing=><li key={listing.url} className="med-offer">
                      <a href={listing.url} target="_blank" rel="noreferrer">{listing.seller} · PKR {listing.price}</a>
                      <small>{listing.name} · {listing.pack}</small>
                      <small>{listing.availability??'Stock unverified'} · Checked {new Date(listing.verified_at).toLocaleDateString()}</small>
                    </li>)}</ul>:<p>No verified pharmacy listing.</p>}
                </div>;
              })}
            </section>
          </>}
        </>}
      </Panel>}
      {active==='doctors'&&<Directory profile={profile} specialtyHint={outcome.recommended_specialties[0]} run={run} busy={busy} consultation={outcome.consultation_id} autoLocate/>}
    </Panel>}
  </div>;
}

type Place={displayName?:{text:string};formattedAddress?:string;googleMapsUri?:string;profileUrl?:string;nationalPhoneNumber?:string;websiteUri?:string;distanceKm?:number;rating?:number;facilityType?:string;specialtyMatch?:boolean;regularOpeningHours?:{weekdayDescriptions?:string[]};location?:{latitude:number;longitude:number}};
type DirectorySpecialty={id:string;label:string;term:string;marham:string|null;selectable:boolean};
function Directory({profile,specialtyHint,run,busy,consultation,autoLocate=false}:{profile?:Profile;specialtyHint:string;run:Action;busy:boolean;consultation?:string;autoLocate?:boolean}){
  const [results,setResults]=useState<{status:string;source?:string;places:Place[];searchedRadiusKm?:number;directoryCity?:string;message?:string}>();
  const [searchError,setSearchError]=useState(false);
  const [searching,setSearching]=useState(false);
  const [city,setCity]=useState(profile?.city??'');
  const [specialty,setSpecialty]=useState(specialtyHint);
  const [specialties,setSpecialties]=useState<DirectorySpecialty[]>([]);
  useEffect(()=>{
    let active=true;
    api<DirectorySpecialty[]>('/doctors/specialties').then(options=>{if(active)setSpecialties(options);}).catch(()=>{});
    return ()=>{active=false;};
  },[]);
  const selectedSpecialty=specialties.find(option=>option.id===specialty);
  const [area,setArea]=useState('');
  const [radius,setRadius]=useState(10);
  const [rating,setRating]=useState(0);
  const [map,setMap]=useState(false);
  const [visibleCount,setVisibleCount]=useState(5);
  const [coords,setCoords]=useState<GeolocationCoordinates>();
  const [locationStatus,setLocationStatus]=useState('');
  const requested=useRef(false);
  const service=selectedSpecialty?.term??({"Primary care":"primary care doctor","Respiratory":"pulmonologist","Nutrition":"dietitian","Pharmacy":"pharmacy","ENT":"ENT specialist","Emergency":"hospital emergency department","Urgent care":"urgent medical clinic"} as Record<string,string>)[specialty]??specialty;
  const cityName=city.trim();
  const citySlug=cityName.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
  const marhamSpecialty=selectedSpecialty?.marham??({"Primary care":"general-physician","Respiratory":"pulmonologist","Nutrition":"nutritionist","ENT":"ent-specialist"} as Record<string,string>)[specialty];
  const maps='https://www.google.com/maps/search/?api=1&query='+encodeURIComponent(service+(coords?' near '+coords.latitude.toFixed(3)+','+coords.longitude.toFixed(3):cityName?' in '+[area,cityName,'Pakistan'].filter(Boolean).join(', '):' near me'));
  const marham=marhamSpecialty?'https://www.marham.pk/doctors/'+(citySlug?citySlug+'/'+marhamSpecialty:'all'):'';
  function search(coordinates?:GeolocationCoordinates){
    const params=new URLSearchParams(consultation?{radius:String(radius),area}:{specialty});
    if(cityName.length>=2)params.set('city',cityName);
    if(coordinates){
      params.set('lat',coordinates.latitude.toFixed(3));params.set('lon',coordinates.longitude.toFixed(3));
    }
    setResults(undefined);setSearchError(false);setVisibleCount(5);setSearching(true);
    void run(async()=>{
      try{setResults(await api((consultation?'/consultations/'+consultation+'/nearby-doctors':'/doctors/search')+'?'+params));}
      catch{setSearchError(true);}
      finally{setSearching(false);}
    });
  }
  function locate(){
    if(!navigator.geolocation){setLocationStatus('Browser location unavailable. Enter a city.');return;}
    setLocationStatus('Requesting location…');
    navigator.geolocation.getCurrentPosition(({coords})=>{setCoords(coords);setLocationStatus(cityName?'Using approximate location. Your profile city is a directory fallback.':'Using approximate location.');search(coords);},()=>{
      setLocationStatus('Location unavailable. Enter a city or open Google Maps.');
      if(cityName.length>=2)search();
    },{timeout:8000});
  }
  useEffect(()=>{if(autoLocate&&!requested.current){requested.current=true;locate();}},[autoLocate]);
  const visible=(results?.places??[]).filter(place=>!rating||(place.rating??0)>=rating);
  return <Panel title="Search healthcare services" description="Search by Pakistani city and specialty. Confirm credentials and availability directly with the facility.">
    {consultation&&<p>Recommended service · {specialty}</p>}
    <form className="inline" onSubmit={event=>{event.preventDefault();setLocationStatus('');if(cityName.length>=2)search();}}>
      <label>City<input name="city" value={city} onChange={event=>{setCity(event.target.value);setCoords(undefined);setResults(undefined);}} minLength={2} maxLength={100}/></label>
      {consultation?<><label>Area or address<input value={area} maxLength={100} onChange={e=>setArea(e.target.value)}/></label><label>Radius<select value={radius} onChange={e=>setRadius(Number(e.target.value))}>{[2,5,10,20].map(km=><option key={km} value={km}>{km} km</option>)}</select></label></>:
      <label>Specialty<select name="specialty" value={specialty} disabled={busy||searching} onChange={event=>{setSpecialty(event.target.value);setResults(undefined);setSearchError(false);setMap(false);setRating(0);}}>
        {specialties.length?specialties.filter(option=>option.selectable).map(option=><option key={option.id} value={option.id}>{option.label}</option>):
          ['Primary care','Respiratory','Nutrition','Pharmacy'].map(option=><option key={option}>{option}</option>)}
      </select></label>}
      <button className="primary" disabled={busy||(!coords&&cityName.length<2)} onClick={event=>{if(coords){event.preventDefault();search(coords);}}}>Search directory</button>
    </form>
    <button disabled={busy||locationStatus==='Requesting location…'} onClick={locate}><MapPin size={17}/> Use my location</button>
    {locationStatus&&<p role="status">{locationStatus}</p>}
    {searching&&<p role="status">Searching healthcare listings…</p>}
    {searchError&&<p role="alert">The directory request could not be completed.</p>}
    {results&&<p role="status">{results.status==='live'&&results.places.length?results.places.length+' listing(s) from '+results.source+(results.searchedRadiusKm?' within '+results.searchedRadiusKm+' km.':'.'):
      results.status==='provider unavailable'?'The directory provider is temporarily unavailable. Try again or open Google Maps.':
      results.status==='unconfigured'?'Enter a city or allow location to use the available public directories.':'No verified listings were found. Try a wider radius, a different area, or Google Maps.'}</p>}
    {results?.message&&<p>{results.directoryCity&&<strong>{results.directoryCity} · </strong>}{results.message}</p>}
    {(searchError||(results&&!results.places.length))&&<button disabled={busy||(!coords&&cityName.length<2)} onClick={()=>search(coords)}>Retry directory search</button>}
    {!!results?.places.some(p=>p.rating)&&<label>Minimum rating<select value={rating} onChange={e=>{setRating(Number(e.target.value));setVisibleCount(5);}}><option value={0}>Any</option><option value={3}>3 stars</option><option value={4}>4 stars</option></select></label>}
    {(coords||visible.some(p=>p.location))&&<button onClick={()=>setMap(!map)}>{map?'List view':'Map view'}</button>}
    {map?<DoctorMap position={coords} points={visible.flatMap(place=>place.location?[{...place.location,label:place.displayName?.text??specialty}]:[])}/>:visible.slice(0,visibleCount).map((place,i)=>{const url=place.profileUrl??place.googleMapsUri;return <article className="record" key={i}><h3>{place.displayName?.text}</h3><p>{place.facilityType??(results?.source==='Marham'?specialty:'Healthcare listing')} · {results?.source}{place.distanceKm!=null?' · '+place.distanceKm+' km':''}{place.rating!=null?' · '+place.rating+' stars':''}</p>{place.facilityType&&!place.specialtyMatch&&specialty!=='Primary care'&&<p>Ask the facility whether it offers {specialty.toLowerCase()} care.</p>}{place.formattedAddress&&<p>{place.formattedAddress}</p>}{place.nationalPhoneNumber&&<p>{place.nationalPhoneNumber}</p>}{place.regularOpeningHours?.weekdayDescriptions&&<details><summary>Published hours</summary>{place.regularOpeningHours.weekdayDescriptions.map(day=><p key={day}>{day}</p>)}</details>}<div className="actions">{url?.startsWith('https://')&&<a href={url} target="_blank" rel="noreferrer">Open listing</a>}{place.websiteUri?.startsWith('https://')&&<a href={place.websiteUri} target="_blank" rel="noreferrer">Website</a>}{place.location&&<a href={'https://www.google.com/maps/dir/?api=1&destination='+place.location.latitude+','+place.location.longitude} target="_blank" rel="noreferrer">Directions</a>}</div></article>;})}
    {!map&&visible.length>visibleCount&&<button type="button" onClick={()=>setVisibleCount(count=>count+5)}>See more</button>}
    <div className="actions"><a className="button" href={maps} target="_blank" rel="noreferrer">Search these terms in Google Maps</a>
    {marham&&<a className="button" href={marham} target="_blank" rel="noreferrer">Find matching doctors on Marham</a>}</div>
  </Panel>;
}

type RecordProps={page:Page;id?:number;profile?:Profile;records:Entry[];user:User;run:Action;busy:boolean;refresh:()=>Promise<void>;notify:(message:string)=>void;updateProfiles:(newId?:number)=>Promise<void>;onDelete:()=>void;authOptions:AuthOptions;onDocumentSaved:(entry:Entry)=>void};
type Diet={days:{day:number;breakfast:string;lunch:string;dinner:string}[];shopping:string[];note:string;notes?:string[];source?:string;vegetarian?:boolean;previous_plan_id?:number|null;reference?:string};
function Records({page,id,profile,records,user,run,busy,refresh,notify,updateProfiles,onDelete,authOptions,onDocumentSaved}:RecordProps){
  const [formVersion,setFormVersion]=useState(0);
  const [maritalStatus,setMaritalStatus]=useState(profile?.marital_status??'');
  function resetProfile(status=profile?.marital_status??''){
    setMaritalStatus(status);
    setFormVersion(version=>version+1);
  }
  const [medResult,setMedResult]=useState<{alerts:string[];note:string}>();
  const [medMode,setMedMode]=useState('check-safety');
  const [editingMedicine,setEditingMedicine]=useState<number>();
  const [passport,setPassport]=useState<{id:string;token:string}>();
  const [shares,setShares]=useState<{id:string;expires:number}[]>([]);
  const group=(kind:string)=>records.filter(entry=>entry.kind===kind);
  const post=async(path:string,body?:unknown,extra='')=>{await api(path+query(id)+extra,'POST',body);await refresh();};
  const submit=(fn:(fields:FormData)=>Promise<void>)=>(event:FormEvent<HTMLFormElement>)=>{const fields=form(event);void run(()=>fn(fields));};
  useEffect(()=>{
    if(!id)return;
    let active=true;
    if(page==='settings')api<{id:string;expires:number}[]>('/sharing'+query(id)).then(data=>{if(active)setShares(data);}).catch(()=>{});
    return ()=>{active=false;};
  },[page,id]);
  const profileEditor=<Panel title='Profile details' description="Information here is patient reported unless confirmed separately by a clinician.">
    <form className="profile-form" key={formVersion} onSubmit={submit(async fields=>{
      const values=profileFormValues(fields);
      values.date_of_birth=fields.get('date_of_birth')||null;
      if(!fields.get('marital_status'))delete values.marital_status;
      values.expected_period_date=fields.get('expected_period_date')||null;
      for(const key of ['height_cm','weight_kg'])values[key]=fields.get(key)?Number(fields.get(key)):null;
      const outcome=await api<Profile>('/profiles'+(id?'/'+id:''),id?'PATCH':'POST',values);
      await updateProfiles(outcome.id);resetProfile(outcome.marital_status??'');notify('Profile saved.');
    })}>
      <div className="inline">{([['name','Name'],['relationship','Relationship'],['city','City']] as const).map(([key,label])=><label key={key}>{label}<input name={key} defaultValue={profile?.[key]??''} required={key==='name'} maxLength={key==='relationship'?80:100}/></label>)}</div>
      <label>Marital status<select name="marital_status" value={['married','single','separated'].includes(maritalStatus)?maritalStatus:''} onChange={event=>setMaritalStatus(event.target.value)}>
        <option value="" disabled>Select an option</option>
        <option value="married">Married</option><option value="single">Unmarried</option><option value="separated">Separated</option>
      </select></label>
      <div className="inline"><label>Date of birth<input type="date" name="date_of_birth" defaultValue={profile?.date_of_birth}/></label>
      <label>Height (cm)<input type="number" name="height_cm" min={1} max={300} step="0.1" defaultValue={profile?.height_cm}/></label>
      <label>Weight (kg)<input type="number" name="weight_kg" min={0.1} max={600} step="0.1" defaultValue={profile?.weight_kg}/></label></div>
      {profile&&<p>{profile?.age!=null?'Current age · '+profile.age:profile?.reported_age!=null?'Age at registration: '+profile.reported_age:'Add date of birth to calculate age.'}</p>}
      <ProfileScreening profile={profile} maritalStatus={maritalStatus}/>
      <label>Conditions previously diagnosed by a clinician<textarea name="confirmed_conditions" maxLength={1000} defaultValue={profile?.confirmed_conditions}/></label>
      <label>Family medical history<textarea name="family_history" maxLength={1000} defaultValue={profile?.family_history}/></label>
      <label>Dietary budget<input name="dietary_budget" maxLength={100} defaultValue={profile?.dietary_budget}/></label>
      <label>Clinician instructions<textarea name="clinician_instructions" maxLength={1500} defaultValue={profile?.clinician_instructions}/></label>
      <div className="actions"><button className="primary" disabled={busy}>Save information</button><button type="button" disabled={busy} onClick={()=>resetProfile()}>Cancel</button></div>
    </form>
  </Panel>;
  if(!id&&page!=='settings')return <Panel title="Profile needed"><p>Add a profile on the Edit Profile and Information page to use this feature.</p></Panel>;
  if(page==='meds')return <div className="wellness-page">
    <Panel title="Record what helped" description="Save the symptoms you had, what you took, and how much relief you felt. Matching entries can help you recall what you tried during a future consultation.">
      <form onSubmit={event=>{
        const element=event.currentTarget;
        const values=form(event);
        void run(async()=>{await post('/medications/experience',Object.fromEntries(values));element.reset();notify('Medicine experience saved.');});
      }}>
        <label>Symptoms you had<textarea name="symptoms" required minLength={2} maxLength={1000}/></label>
        <label>Medicine you took<input name="name" required maxLength={150}/></label>
        <label>How much relief did you get?<select name="relief" defaultValue="" required>
          <option value="" disabled>Select relief</option><option value="some">Some relief</option><option value="full">Full relief</option>
        </select></label>
        <button className="primary" disabled={busy}>Save what helped</button>
      </form>
      {group('medication experience').map(entry=><article className="record" key={entry.id}>
        <h3>{text(entry.data.name)}</h3><p>{text(entry.data.symptoms)}</p><p>{entry.data.relief==='full'?'Full relief':'Some relief'}</p>
      </article>)}
    </Panel>
    <div className="split"><Panel title="Medication safety check" description="Check recorded allergies and supported duplicate ingredients, or record an existing medicine.">
    <form onSubmit={submit(async fields=>{
      const values=Object.fromEntries(fields);
      if(medMode==='check-safety')setMedResult(await api('/medications/check-safety'+query(id),'POST',values));
      else {await post('/medications',values);setMedResult(undefined);notify('Medication recorded.');}
    })}>
      <label>Action<select value={medMode} onChange={e=>setMedMode(e.target.value)}><option value="check-safety">Check a name</option><option value="save">Record an existing medicine</option></select></label>
      <label>Generic or brand name<input name="name" required maxLength={150}/></label>
      {medMode==='save'&&<label>Existing schedule<input name="schedule" maxLength={300}/></label>}
      <button className="primary" disabled={busy}>{medMode==='save'?'Record medicine':'Check recorded risks'}</button>
    </form>
    {medResult&&<div className="result" role="status">{medResult.alerts.length?medResult.alerts.map(alert=><p key={alert}>{alert}</p>):<p>No match in the supported checks.</p>}<p>{medResult.note}</p></div>}
  </Panel><Panel title="Recorded medications">
    {group('medication').length===0&&<p>No medications recorded.</p>}
    {group('medication').map(entry=><article className="record" key={entry.id}><h3>{text(entry.data.name)}</h3><p>{text(entry.data.schedule)}</p><div className="actions">{(['taken','skipped'] as const).map(status=><button disabled={busy} key={status} onClick={()=>void run(async()=>{await post('/medications/'+entry.id+'/log',undefined,'&status='+status);notify('Medication log saved.');})}>{status==='taken'?'Log taken':'Log skipped'}</button>)}<button onClick={()=>setEditingMedicine(editingMedicine===entry.id?undefined:entry.id)}>{editingMedicine===entry.id?'Cancel edit':'Edit'}</button></div>
      {editingMedicine===entry.id&&<form onSubmit={submit(async fields=>{await api('/medications/'+entry.id+query(id),'PATCH',Object.fromEntries(fields));await refresh();setEditingMedicine(undefined);notify('Medication updated.');})}>
        <label>Medicine name<input name="name" defaultValue={text(entry.data.name)} required maxLength={150}/></label><label>Schedule<input name="schedule" defaultValue={text(entry.data.schedule)} maxLength={300}/></label>
        <button className="primary" disabled={busy}>Update medicine</button>
      </form>}
    </article>)}
  </Panel></div></div>;
  if(page==='diet'){
    const plan=group('diet')[0];
    const latest=plan?.data as Diet|undefined;
    return <Panel title="Seven-day meal ideas" description="Choose a diet type. Each new plan considers the active profile and recent saved meals.">
      <form onSubmit={submit(async fields=>{
        const preference=fields.get('diet_type');
        if(preference!=='vegetarian'&&preference!=='non_vegetarian')return;
        await post('/diet/generate',undefined,'&vegetarian='+(preference==='vegetarian')+'&ai='+Boolean(fields.get('ai')));
        notify('Meal plan saved.');
      })}>
        <fieldset><legend>Which diet would you prefer?</legend>
          <label className="check"><input name="diet_type" value="vegetarian" type="radio" required/> Vegetarian</label>
          <label className="check"><input name="diet_type" value="non_vegetarian" type="radio" required/> Non-vegetarian</label>
        </fieldset>
        <label className="check"><input name="ai" type="checkbox"/> Share eligible meal choices, recent meals and selected health flags with the configured AI</label>
        <div className="actions"><button className="primary" disabled={busy}>{busy?'Preparing meal plan…':'Generate meal plan'}</button>
          {!!latest?.days.length&&<button type="button" disabled={busy} onClick={event=>{
            const form=event.currentTarget.form;
            const useAI=!!form&&new FormData(form).has('ai');
            void run(async()=>{const result=await api<Entry>('/diet/generate'+query(id)+'&adapt=true&ai='+useAI,'POST');await refresh();notify(result.id===plan.id?'Your saved meals remain suitable for the current wellness information.':'Upcoming meals updated.');});
          }}>Review upcoming meals</button>}
        </div>
      </form>
      {latest&&<>{latest.source&&<p><strong>{latest.vegetarian?'Vegetarian':'Non-vegetarian'}</strong> · {latest.source}{latest.previous_plan_id?' · Previous plan considered':''}</p>}
        {latest.notes?.map(note=><p key={note}>{note}</p>)}{latest.reference&&<p><a href={latest.reference} target="_blank" rel="noreferrer">Diabetes meal planning reference</a></p>}
        <p>{latest.note}</p><div className="cards">{latest.days.map(day=><article className="record" key={day.day}><h3>Day {day.day}</h3><p>Breakfast · {day.breakfast}</p><p>Lunch · {day.lunch}</p><p>Dinner · {day.dinner}</p></article>)}</div>
        {latest.days.length>0&&<form className="inline" onSubmit={submit(async fields=>{
          const action=fields.get('action')==='swap'?'swap-meal':'log-meal';
          await post('/diet/'+plan.id+'/'+action,undefined,'&day='+Number(fields.get('day'))+'&meal='+String(fields.get('meal')));
          notify(action==='swap-meal'?'Meal swapped.':'Meal recorded in health history.');
        })}><label>Day<select name="day">{latest.days.map(day=><option key={day.day}>{day.day}</option>)}</select></label><label>Meal<select name="meal"><option value="breakfast">Breakfast</option><option value="lunch">Lunch</option><option value="dinner">Dinner</option></select></label><label>Action<select name="action"><option value="swap">Swap meal</option><option value="log">Log meal</option></select></label><button disabled={busy}>Save meal action</button></form>}
        {latest.shopping.length>0&&<><h3>Shopping list</h3><p>{latest.shopping.join(', ')}</p></>}</>}
    </Panel>;
  }
  if(page==='history')return <Panel title="Health timeline" description={profile?.name}>
    <div className="actions"><a className="button" href={'/api/v1/reports/'+id+'/pdf'}>Download summary PDF</a>{user.synthetic&&<button disabled={busy} onClick={()=>void run(async()=>{await post('/referrals');notify('Latest non-emergency consultation sent to the demo clinician.');})}>Share latest consultation with demo clinician</button>}</div>
    {!records.length&&<p>Saved consultations, prescriptions and check-ins will appear here.</p>}
    {records.map(entry=>entry.kind==='document'&&entry.data.kind==='prescription'?
      <article className="record" key={entry.id}>
        <h3>Prescription <small>{date(entry.created)}</small></h3>
        <SavedPrescriptionTable entry={entry}/>
      </article>:<article className="record" key={entry.id}><h3>{entry.kind} <small>{date(entry.created)}</small></h3><p>{text(entry.data.symptoms)||text(entry.data.note)||text(entry.data.name)}</p>
      {Boolean(entry.data.next_step)&&<p>{text(entry.data.next_step)}</p>}{Boolean(entry.data.status)&&<p>{text(entry.data.status)}</p>}{Boolean(entry.data.synthetic_prescription)&&<p>Synthetic prescription · {text(entry.data.synthetic_prescription)}</p>}{typeof entry.data.severity==='number'&&<p>Severity · {entry.data.severity}/10</p>}
      {typeof entry.data.age_at_consultation==='number'&&<p>Age at consultation · {entry.data.age_at_consultation}</p>}
      {typeof entry.data.consultation_id==='string'&&<a href={'/api/v1/consultations/'+encodeURIComponent(entry.data.consultation_id)+'/summary.pdf'}>Download this consultation</a>}
    </article>)}
  </Panel>;
  if(page==='recovery')return <div className="split"><Panel title="Record a recovery check-in">
    <form onSubmit={submit(async fields=>{const result=await api<Entry>('/recovery/check-in'+query(id),'POST',{severity:Number(fields.get('severity')),note:fields.get('note')});await refresh();notify(text(result.data.next_step)||'Recovery check-in saved.');})}>
      <label>Symptom severity (0–10)<input type="number" name="severity" min={0} max={10} required/></label><label>What changed?<textarea name="note" maxLength={1000}/></label>
      <button className="primary" disabled={busy}>Save check-in</button>
    </form>
    {group('recovery').map(entry=><article className="record" key={entry.id}><h3>{date(entry.created)} · {Number(entry.data.severity)}/10</h3><meter min={0} max={10} value={Number(entry.data.severity)}/><p>{text(entry.data.note)}</p></article>)}
  </Panel><Panel title="Follow-up reminders" description="Due reminders appear on your overview when the app is open.">
    <form onSubmit={submit(async fields=>{await post('/followups',undefined,'&days='+Number(fields.get('days')));notify('Follow-up scheduled.');})}><label>Days until follow-up<input name="days" type="number" defaultValue={3} min={1} max={30} required/></label><button disabled={busy}>Schedule</button></form>
    {group('followup').map(entry=><article className="record" key={entry.id}><p>{date(Number(entry.data.due))} · {text(entry.data.status)}</p>{entry.data.status==='pending'&&<button disabled={busy} onClick={()=>void run(async()=>{await api('/followups/'+entry.id+query(id),'PATCH');await refresh();})}>Mark complete</button>}</article>)}
  </Panel></div>;
  if(page==='documents'&&id)return <DocumentCenter id={id} onSaved={onDocumentSaved} notify={notify}/>;
  return <div className="profile-page">
    {profileEditor}
    {!user.synthetic&&(authOptions.google||authOptions.apple)&&<Panel title="Linked sign-in options">
      <SocialButtons options={authOptions} link/>
    </Panel>}
    <div className="split"><Panel title="Emergency medical passport" description="Anyone with the link can see the active profile’s name, reported conditions and allergies for one hour.">
    <button className="primary" disabled={busy||!id||!!passport} onClick={()=>void run(async()=>setPassport(await api('/sharing/create'+query(id),'POST')))}>Create temporary share</button>
    {passport&&<div className="record"><img alt="Temporary passport QR code" width={180} height={180} src={'/api/v1/sharing/qr/'+passport.token}/><label>Share link<input readOnly value={location.origin+'/#share='+passport.token} onFocus={event=>event.target.select()}/></label><button disabled={busy} onClick={()=>void run(async()=>{await api('/sharing/'+passport.id,'DELETE');setPassport(undefined);notify('Share revoked.');})}>Revoke link</button></div>}
    {shares.filter(share=>share.id!==passport?.id).map(share=><div className="record" key={share.id}><p>Active share · Expires {new Date(share.expires*1000).toLocaleTimeString()}</p><button disabled={busy} onClick={()=>void run(async()=>{await api('/sharing/'+share.id,'DELETE');setShares(old=>old.filter(item=>item.id!==share.id));notify('Share revoked.');})}>Revoke previous link</button></div>)}
  </Panel><Panel title="Your data">
    <div className="actions"><button disabled={busy} onClick={()=>void run(async()=>download(await api('/privacy/export'),'sehatpulse-export.json'))}>Export account data</button>{!user.synthetic&&<button className="danger" disabled={busy} onClick={()=>{if(confirm('Permanently delete your account and all profiles?'))void run(async()=>{await api('/privacy/account','DELETE');onDelete();});}}>Delete account</button>}</div>
  </Panel></div></div>;
}

createRoot(document.getElementById('root')!).render(<App/>);
if(import.meta.env.PROD&&'serviceWorker' in navigator)void navigator.serviceWorker.register('/sw.js').catch(()=>{});


