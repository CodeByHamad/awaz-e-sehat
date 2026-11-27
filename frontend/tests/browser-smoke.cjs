const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || 'C:/Program Files/Google/Chrome/Application/chrome.exe',
    args: ['--disable-background-networking','--no-first-run','--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream']
  });
  try {
    const ctx = await browser.newContext({viewport:{width:1280,height:900},permissions:['microphone','geolocation'],
      geolocation:{latitude:31.52,longitude:74.35}});
    const page = await ctx.newPage();
    const errors=[];
    page.on('pageerror',error=>errors.push(error.message));
    await page.goto(process.env.APP_URL || 'http://127.0.0.1:8000/');
    await page.getByRole('button',{name:'Explore patient demo'}).click();
    await page.getByRole('heading',{name:'Welcome back, Ali'}).waitFor();
    await page.getByRole('button',{name:'Start consultation'}).click();
    const symptoms='Mujhe teen haftay se khansi aur raat ko paseenay aatay hain.';
    await page.getByLabel('Symptoms',{exact:true}).fill(symptoms);
    assert.equal(await page.getByRole('heading',{name:'Body map'}).count(),0);
    assert.equal(await page.getByText('Emergency signs present now',{exact:true}).count(),0);
    await page.getByRole('button',{name:'Voice input'}).click();
    await page.getByRole('button',{name:'Review symptoms'}).click();
    await page.getByText(/prior cough encounter/).waitFor();
    await page.getByRole('heading',{name:'Prompt checkup advised'}).waitFor();
    await page.getByRole('heading',{name:'Tests to discuss with a clinician'}).waitFor();
    await page.getByRole('button',{name:'View Medications',exact:true}).click();
    await page.getByRole('heading',{name:'Medication guidance'}).waitFor();
    await page.getByRole('button',{name:'Save to Medical History'}).click();
    await page.getByText('Consultation saved to health history.').waitFor();
    await page.route('**/api/v1/consultations/*/nearby-doctors?*',route=>{
      const params=new URL(route.request().url()).searchParams;
      assert.equal(params.get('radius'),'10');
      assert.equal(params.get('city'),'Lahore');
      return route.fulfill({json:{status:'live',source:'Marham',places:[
        {displayName:{text:'Synthetic respiratory listing'},profileUrl:'https://www.marham.pk/doctors/lahore/pulmonologist',
          location:{latitude:31.53,longitude:74.36}}
      ]}});
    });
    await page.getByRole('button',{name:'Find Nearby Doctors'}).click();
    await page.getByText('Recommended service · Respiratory').waitFor();
    await page.getByRole('link',{name:'Search these terms in Google Maps'}).waitFor();
    const marhamLink=page.getByRole('link',{name:'Find matching doctors on Marham'});
    assert.match(await marhamLink.getAttribute('href'),/\/lahore\/pulmonologist$/);
    await page.getByText(/listing\(s\) from Marham/).waitFor();
    assert.equal(await page.getByRole('button',{name:'Back',exact:true}).count(),0);
    assert.equal(await page.getByPlaceholder('When did symptoms start? How have they changed?').inputValue(),symptoms);
    await page.route('https://tile.openstreetmap.org/**',route=>route.abort());
    await page.getByRole('button',{name:'Map view'}).click();
    await page.locator('.leaflet-container').waitFor();
    await page.getByRole('button',{name:'List view'}).click();
    await page.getByRole('navigation',{name:'Main navigation'}).getByRole('button',{name:'Medications'}).click();
    assert.equal(await page.getByRole('heading',{name:'Online pharmacy lookup'}).count(),0);
    await page.getByLabel('Generic or brand name').fill('amoxicillin');
    await page.getByRole('button',{name:'Check recorded risks'}).click();
    await page.getByText(/Possible match to a recorded allergy/).waitFor();
    await page.getByRole('navigation',{name:'Main navigation'}).getByRole('button',{name:'Nutrition'}).click();
    await page.getByRole('radio',{name:'Vegetarian',exact:true}).check();
    await page.getByRole('button',{name:'Generate meal plan'}).click();
    await page.getByRole('heading',{name:'Day 7',exact:true}).waitFor();
    await page.getByRole('button',{name:'Save meal action'}).click();
    await page.getByText('Meal swapped.').waitFor();
    await page.setViewportSize({width:390,height:844});
    await page.getByRole('navigation',{name:'Mobile navigation'}).getByRole('button',{name:'Consultation'}).click();
    await page.getByRole('button',{name:'Change color theme'}).click();
    assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
    await page.getByRole('button',{name:'Change language'}).click();
    assert.equal(await page.locator('html').getAttribute('dir'),'rtl');
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    await page.getByPlaceholder('آپ کیا محسوس کر رہے ہیں؟').fill("I can't breathe");
    await page.getByRole('button',{name:'علامات کا جائزہ'}).click();
    await page.getByRole('link',{name:'Call Punjab Rescue 1122'}).waitFor();
    assert.equal(await page.getByRole('button',{name:'View Medications'}).count(),0);
    await page.reload();
    assert.equal(await page.locator('html').getAttribute('dir'),'rtl');
    assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
    await page.evaluate(()=>navigator.serviceWorker.ready);
    await ctx.setOffline(true);
    await page.reload();
    await page.getByPlaceholder('آپ کیا محسوس کر رہے ہیں؟').waitFor();
    await ctx.setOffline(false);
    assert.deepEqual(errors,[]);
    const guest=await browser.newPage();
    await guest.goto(process.env.APP_URL || 'http://127.0.0.1:8000/');
    await guest.getByRole('button',{name:'Start consultation'}).click();
    await guest.getByLabel('Symptoms',{exact:true}).fill('I have a runny nose and sore throat for three days.');
    await guest.getByRole('button',{name:'Review symptoms'}).click();
    await guest.getByRole('heading',{name:'A few more details'}).waitFor();
    await guest.getByRole('button',{name:'mild',exact:true}).click();
    await guest.getByRole('button',{name:'Continue assessment'}).click();
    await guest.getByRole('heading',{name:'Common cold'}).waitFor();
    await guest.getByRole('button',{name:'Save to Medical History'}).click();
    const signIn=guest.getByRole('dialog');
    await signIn.getByLabel('Email',{exact:true}).fill('patient@demo.sehatpulse.test');
    await signIn.getByLabel('Password',{exact:true}).fill('SehatDemo2026!');
    await signIn.getByRole('button',{name:'Sign in',exact:true}).click();
    await guest.getByText(/^Ali · /).waitFor();
    await guest.getByRole('button',{name:'Save to Medical History'}).click();
    await guest.getByRole('button',{name:'Saved to History'}).waitFor();
    await guest.close();
    console.log('Chrome smoke passed: demo login, consultation, history save, allergy, mobile, RTL, dark theme, emergency, offline shell.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

