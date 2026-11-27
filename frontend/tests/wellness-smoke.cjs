const {chromium}=require('playwright-core');
const assert=require('node:assert/strict');
const {randomUUID}=require('node:crypto');

const root=process.env.APP_URL||'http://127.0.0.1:8000';
const shift=(date,days)=>new Date(Date.parse(date+'T00:00:00Z')+days*86400000).toISOString().slice(0,10);

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  const page=await browser.newPage({viewport:{width:390,height:844}});
  try{
    const created=await page.request.post(root+'/api/v1/auth/register',{data:{
      name:'Synthetic Wellness',email:randomUUID()+'@example.test',password:'SyntheticOnly123!',age:26,gender:'female',has_allergies:false,
    }});
    assert.equal(created.status(),200);
    const [profile]=await (await page.request.get(root+'/api/v1/profiles')).json();
    const account='?profile_id='+profile.id;
    await page.goto(root+'/?view=cycle');
    await page.getByLabel('I opt in to private cycle tracking').check();
    await page.getByLabel('Usual bleeding duration (days)').fill('5');
    await page.getByRole('button',{name:'Save preferences'}).click();
    const calendar=page.getByRole('heading',{name:'Cycle calendar'});
    await calendar.waitFor();
    const cycle=await (await page.request.get(root+'/api/v1/cycle'+account)).json();
    await page.getByLabel('First day of bleeding').fill(shift(cycle.today,-26));
    await page.getByLabel('Last day of bleeding').fill(shift(cycle.today,-22));
    const period=page.getByRole('heading',{name:'Period log'}).locator('..');
    await period.getByRole('spinbutton',{name:/^Pain/}).fill('3');
    await period.getByLabel('Fatigue').fill('4');
    await period.getByLabel('Bleeding intensity').selectOption('moderate');
    await page.getByRole('button',{name:'Save cycle',exact:true}).click();
    await page.getByRole('button',{name:'Log a completed period'}).waitFor();
    assert.equal(await page.getByLabel('First day of bleeding').count(),0);
    const estimated=shift(cycle.today,2);
    if(estimated.slice(0,7)!==cycle.today.slice(0,7)) await page.getByRole('button',{name:'Next month'}).click();
    await page.getByText('Estimated start '+estimated,{exact:false}).waitFor();
    await page.getByRole('button',{name:estimated+' estimated',exact:true}).waitFor();
    const filter=page.getByRole('button',{name:'Confirmed',exact:true});
    await filter.click();
    assert.equal(await page.getByRole('button',{name:estimated+' estimated',exact:true}).count(),0);
    await page.getByRole('button',{name:'Estimated',exact:true}).click();
    await page.getByRole('button',{name:estimated+' estimated',exact:true}).waitFor();
    await page.getByRole('button',{name:'Advance reminder',exact:true}).click();
    assert.equal(await page.getByRole('button',{name:estimated+' estimated',exact:true}).count(),0);
    await page.getByRole('button',{name:'Next month'}).click();
    await page.getByRole('heading',{name:'Prepare for your next period'}).waitFor();
    await page.locator('.cycle-grid button.predicted').first().waitFor();
    await page.goto(root);
    await page.getByRole('heading',{name:'Cycle Care reminder'}).waitFor();
    await page.getByText('Your period may begin in 2 days.',{exact:false}).waitFor();
    await page.getByText('(provisional estimate)',{exact:false}).waitFor();
    await page.getByRole('button',{name:'Dismiss',exact:true}).click();
    await page.getByRole('heading',{name:'Cycle Care reminder'}).waitFor({state:'hidden'});
    const reminder=await (await page.request.get(root+'/api/v1/dashboard/reminders'+account)).json();
    assert.equal(reminder,null);
    await page.goto(root+'/?view=fitness');
    await page.getByLabel('Strength',{exact:true}).check();
    await page.getByLabel('Injuries, restrictions or physical limitations').fill("No, I don't have any injuries.");
    await page.getByRole('button',{name:'Continue',exact:true}).click();
    for(const restDay of await page.getByRole('checkbox',{name:'Rest day',exact:true}).all()) await restDay.uncheck();
    await page.getByRole('button',{name:'Save fitness profile'}).click();
    await page.getByRole('button',{name:'Generate seven-day plan'}).waitFor();
    const active=await (await page.request.get(root+'/api/v1/exercise/current'+account)).json();
    assert.deepEqual(active.fitness.goals,['Strength']);
    await page.getByRole('button',{name:'Generate seven-day plan'}).click();
    await page.getByRole('heading',{name:'Weekly calendar'}).waitFor();
    assert.equal(await page.locator('.workout-calendar button').count(),7);
    const generated=await (await page.request.get(root+'/api/v1/exercise/current'+account)).json();
    assert.equal(generated.plan.days[0].date,generated.today);
    assert.ok(generated.plan.days.some(day=>day.minutes>0));
    if(!active.provider_available) assert.match(generated.plan.source,/^Local plan/);
    await page.getByRole('button',{name:'Start workout',exact:true}).click();
    await page.getByRole('button',{name:'Check readiness and start'}).click();
    await page.getByRole('heading',{name:'Workout timer'}).waitFor();
    await page.getByRole('button',{name:'Pause workout'}).click();
    await page.getByRole('button',{name:'Resume workout'}).click();
    await page.getByRole('button',{name:'Finish workout'}).click();
    await page.getByRole('button',{name:'Save workout'}).click();
    await page.getByRole('button',{name:'Repeat workout'}).click();
    await page.getByRole('button',{name:'Check readiness and start'}).click();
    await page.getByRole('heading',{name:'Workout timer'}).waitFor();
    await page.getByRole('button',{name:'End workout now'}).click();
    for(const view of ['fitness','cycle']){
      await page.goto(root+'/?view='+view);
      await page.locator('.wellness-page').waitFor();
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'Horizontal overflow in '+view);
    }
    const monthAnchor=cycle.today.slice(0,7)+'-01';
    const crossEnd=shift(monthAnchor,Number(cycle.today.slice(-2))>4?2:-27).slice(0,7)+'-03';
    const crossStart=shift(crossEnd.slice(0,7)+'-01',-4);
    await page.request.delete(root+'/api/v1/cycle/history'+account);
    await page.request.patch(root+'/api/v1/cycle/profile'+account,{data:{enabled:true,usual_length:31}});
    const crossed=await page.request.put(root+'/api/v1/cycle/period'+account,{data:{
      start:crossStart,end:crossEnd,summary:{pain:2,fatigue:2,bleeding:'light'},
    }});
    assert.equal(crossed.status(),200);
    await page.goto(root+'/?view=cycle');
    if(crossEnd.slice(0,7)!==cycle.today.slice(0,7)) await page.getByRole('button',{name:'Previous month'}).click();
    for(const day of [shift(crossEnd,-2),shift(crossEnd,-1),crossEnd]){
      await page.getByRole('button',{name:day+' confirmed',exact:true}).waitFor();
    }
    const projection=(await crossed.json()).projections[0];
    const projectionMonth=projection.end.slice(0,7);
    for(let viewed=crossEnd.slice(0,7);viewed<projectionMonth;viewed=shift(viewed+'-01',32).slice(0,7)){
      await page.getByRole('button',{name:'Next month'}).click();
    }
    await page.getByRole('button',{name:projection.end+' estimated',exact:true}).waitFor();
    const dayButtons=page.locator('.cycle-grid button');
    const labels=await dayButtons.evaluateAll(nodes=>nodes.map(node=>node.getAttribute('aria-label').slice(0,10)));
    const lastDay=new Date(Date.UTC(Number(projectionMonth.slice(0,4)),Number(projectionMonth.slice(-2)),0)).getUTCDate();
    assert.deepEqual(labels,Array.from({length:lastDay},(_,i)=>projectionMonth+'-'+String(i+1).padStart(2,'0')));
    const guidance=page.getByRole('heading',{name:'Prepare for your next period'}).locator('..');
    await guidance.getByText(/Your last confirmed period started on/).waitFor();
    await guidance.getByText(/your period is estimated from/).first().waitFor();
    await guidance.getByRole('heading',{name:'Suggestions for this cycle'}).waitFor();
    const cutoff=shift(projectionMonth+'-01',-1);
    if(projection.start<=cutoff){
      await page.getByText('Adjust next expected dates',{exact:true}).click();
      await page.getByLabel('Expected last day').fill(cutoff);
      await page.getByRole('button',{name:'Save expected dates'}).click();
      await page.getByRole('button',{name:'Use calculated dates'}).waitFor();
      assert.equal(await page.getByRole('button',{name:projection.end+' estimated',exact:true}).count(),0);
    }
    const periodStarted=await page.request.put(root+'/api/v1/cycle/period'+account,{data:{start:cycle.today}});
    assert.equal(periodStarted.status(),200);
    await page.goto(root);
    const note=page.locator('.cycle-overview-note');
    await note.waitFor();
    await page.waitForFunction(key=>localStorage.getItem(key)!==null,'sehat-cycle-note-'+profile.id);
    const prior=await note.textContent();
    await page.reload();
    await page.waitForFunction(text=>{const note=document.querySelector('.cycle-overview-note');return note&&note.textContent!==text;},prior);
    await page.goto(root+'/?view=meds');
    await page.getByLabel('Symptoms you had').fill('Sneezing and runny nose');
    await page.getByLabel('Medicine you took').fill('Synthetic prior medicine');
    await page.getByLabel('How much relief did you get?').selectOption('some');
    await page.getByRole('button',{name:'Save what helped'}).click();
    await page.getByRole('heading',{name:'Synthetic prior medicine'}).waitFor();
    const assessed=await page.request.post(root+'/api/v1/consultations/start',{data:{
      profile_id:profile.id,symptoms:'Mild sneezing and runny nose for three days.',severity:'mild',
    }});
    assert.equal(assessed.status(),200);
    const consultation=await assessed.json();
    const medication=await (await page.request.post(root+'/api/v1/consultations/'+consultation.consultation_id+'/medications')).json();
    assert.equal(medication.past_relief[0].name,'Synthetic prior medicine');
    await page.goto(root+'/?view=consult');
    await page.getByRole('button',{name:'Voice input'}).click();
    assert.equal(await page.getByRole('button',{name:'Open cough audio tools'}).count(),0);
    const changed=await page.request.patch(root+'/api/v1/profiles/'+profile.id,{data:{name:profile.name,gender:'male'}});
    assert.equal(changed.status(),200);
    await page.goto(root+'/?view=cycle');
    await page.getByRole('heading',{name:'Welcome back, Synthetic Wellness'}).waitFor();
    assert.equal(await page.getByRole('button',{name:'Cycle Care',exact:true}).count(),0);
    assert.equal(await page.locator('.cycle-overview-note').count(),0);
    console.log('Wellness browser smoke passed');
  }finally{
    await page.request.delete(root+'/api/v1/privacy/account');
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});


