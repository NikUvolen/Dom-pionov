// Read-only visual evidence for an explicitly marked local demonstration database.
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
const require=createRequire(process.env.HALLMARK_PUPPETEER+'/package.json');
const browser=await require('puppeteer-core').launch({headless:true,executablePath:process.env.CHROME_PATH});
const base=process.env.SMOKE_URL||'http://localhost:5178';
assert.match(base,/^http:\/\/(localhost|127\.0\.0\.1):\d+$/);
try {
 const page=await browser.newPage();await page.setViewport({width:1280,height:800});
 await page.goto(base+'/catalog',{waitUntil:'networkidle0'});
 assert.ok(await page.evaluate(async()=>fetch('/api/v1/catalog/varieties').then(r=>r.json()).then(rows=>rows.length&&rows.every(v=>v.name.startsWith('Демонстрационный')))));
 await page.goto(base+'/login',{waitUntil:'networkidle0'});
 await page.type('input[type=tel]','+79990000001');await page.type('input[type=password]',process.env.DEMO_SELLER_PASSWORD);await page.click('form button');await page.waitForFunction(()=>location.pathname==='/account');
 for(const [route,name] of [['/admin/reports','seller-reports'],['/admin/inventory','seller-inventory'],['/admin/settings','seller-settings'],['/constructor','constructor']]) {
  await page.goto(base+route,{waitUntil:'networkidle0'});
  if(route==='/admin/reports')assert.ok((await page.$eval('main',e=>e.textContent)).includes('Динамика стеблей'));
  if(route==='/constructor'){
   await page.evaluate(()=>[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='Добавить сорт').click());
   await page.waitForSelector('.builder-row input[type=number]');
   await page.$eval('.builder-row input[type=number]',el=>{el.value='15';el.dispatchEvent(new Event('input',{bubbles:true}));});
   await page.waitForFunction(()=>document.querySelectorAll('.builder-row').length===1);
  }
  for(const width of [1280,375]){await page.setViewport({width,height:800});await page.screenshot({path:`docs/evidence/${name}-${width}.png`,fullPage:true});}
  await page.setViewport({width:1280,height:800});
 }
 console.log('PASS current authenticated reports/stem chart/legacy, inventory, settings and nonempty constructor captured on desktop/mobile');
}finally{await browser.close();}
