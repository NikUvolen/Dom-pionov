// Dedicated demo environment only. Requires HALLMARK_PUPPETEER and CHROME_PATH.
import { createRequire } from 'node:module';
import { mkdir } from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(process.env.HALLMARK_PUPPETEER+'/package.json');
const puppeteer=require('puppeteer-core');
const base=process.env.SMOKE_URL||'http://localhost:5178';
assert.match(base,/^http:\/\/(localhost|127\.0\.0\.1):\d+$/);
const browser=await puppeteer.launch({executablePath:process.env.CHROME_PATH,headless:true});
const errors=[];
try {
 const page=await browser.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 await page.setViewport({width:1280,height:800});
 await page.goto(base+'/catalog',{waitUntil:'networkidle0'});
 const products=await page.evaluate(async()=>fetch('/api/v1/catalog/varieties').then(r=>r.json()));
 assert.ok(products.length&&products.every(p=>p.name.startsWith('Демонстрационный')),'Refusing mutations outside explicitly seeded demo environment');
 await page.goto(base+'/login',{waitUntil:'networkidle0'});
 await page.click('button.link-button');
 await page.type('input[autocomplete="name"]','Демонстрационный покупатель');
 const phone='+7999'+String(Date.now()).slice(-7);
 await page.type('input[type="tel"]',phone);
 await page.type('input[type="password"]','local-browser-test-only');
 await page.click('form button');
 await page.waitForFunction(()=>location.pathname==='/account');
 await page.goto(base+'/catalog',{waitUntil:'networkidle0'});
 await page.waitForSelector('.product-bottom .button');
 await page.click('.product-bottom .button');
 await page.click('.header-actions a[href="/cart"]');
 await page.waitForSelector('input[type="date"]');
 await page.$eval('input[type="date"]',el=>{el.value=new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Irkutsk'});el.dispatchEvent(new Event('input',{bubbles:true}));});
 await page.click('.checkout-form button');
 await page.waitForSelector('.quote');
 await page.click('.checkout-form button');
 await page.waitForSelector('.notice');
 assert.match(await page.$eval('.notice',e=>e.textContent),/создан/);
 await page.goto(base+'/account',{waitUntil:'networkidle0'});
 assert.ok(await page.$('.order-row'),'Created order must remain visible in account');
 await mkdir('docs/evidence',{recursive:true});
 await page.screenshot({path:'docs/evidence/buyer-order.png',fullPage:true});
 // New context ensures the seller authenticates through the actual form.
 const context=await browser.createBrowserContext();const seller=await context.newPage();
 seller.on('pageerror',e=>errors.push(e.message));
 await seller.setViewport({width:1280,height:800});
 await seller.goto(base+'/login',{waitUntil:'networkidle0'});
 await seller.type('input[type="tel"]','+79990000001');
 await seller.type('input[type="password"]',process.env.DEMO_SELLER_PASSWORD);
 await seller.click('form button');
 await seller.waitForFunction(()=>location.pathname==='/account');
 await seller.goto(base+'/admin/orders',{waitUntil:'networkidle0'});
 assert.match(await seller.$eval('main',e=>e.textContent),/Заказы/);
 assert.ok(await seller.$('table tbody tr'),'Seller must see created order');
 const latest=await seller.evaluate(async()=>fetch('/api/v1/orders').then(r=>r.json()).then(rows=>rows[0]));
 await seller.click('table tbody tr:first-child button');
 await seller.evaluate(()=>[...document.querySelectorAll('summary')].find(e=>e.textContent.trim()==='Изменить состав до сборки')?.click());
 await seller.waitForSelector('details.space form input[type="number"]');
 await seller.$eval('details.space form input[type="number"]',el=>{el.value='2';el.dispatchEvent(new Event('input',{bubbles:true}));});
 await seller.click('details.space form button[type="submit"], details.space form > button.button:last-child');
 await seller.waitForFunction(()=>[...document.querySelectorAll('details.space form button')].some(e=>e.textContent==='Подтвердить изменения'));
 const changed=seller.waitForResponse(response=>response.url().endsWith(`/orders/${latest.id}/composition`)&&response.request().method()==='POST');
 await seller.evaluate(()=>[...document.querySelectorAll('details.space form button')].find(e=>e.textContent==='Подтвердить изменения').click());
 const editResponse=await changed;
 assert.equal(editResponse.status(),200,await editResponse.text());
 const edited=await editResponse.json();
 assert.equal(edited.id,latest.id);assert.equal(edited.items[0].flowers[0].quantity,2);
 await seller.waitForFunction(()=>!document.querySelector('details.space form'));
 await seller.screenshot({path:'docs/evidence/seller-orders.png',fullPage:true});
 for(const [route,name] of [['/admin/reports','seller-reports'],['/admin/inventory','seller-inventory'],['/admin/settings','seller-settings'],['/constructor','constructor']]) {
  await seller.goto(base+route,{waitUntil:'networkidle0'});
  if(route==='/constructor') {
   await seller.evaluate(()=>[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='Добавить сорт')?.click());
   await seller.waitForSelector('.builder-row input[type="number"]');
   await seller.$eval('.builder-row input[type="number"]',el=>{el.value='15';el.dispatchEvent(new Event('input',{bubbles:true}));});
  }
  for(const width of [1280,375]) {
   await seller.setViewport({width,height:800});
   await seller.screenshot({path:`docs/evidence/${name}-${width}.png`,fullPage:true});
  }
  await seller.setViewport({width:1280,height:800});
 }
 const fallbackPage=await context.newPage();
 await fallbackPage.evaluateOnNewDocument(()=>{const original=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){return String(type).includes('webgl')?null:original.call(this,type,...args);};});
 await fallbackPage.goto(base+'/constructor',{waitUntil:'networkidle0'});
 await fallbackPage.waitForSelector('.preview-fallback');
 await fallbackPage.evaluate(()=>[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='Добавить сорт')?.click());
 await fallbackPage.waitForFunction(()=>document.querySelector('.preview-fallback')?.textContent.includes('Демонстрационный'));
 await fallbackPage.screenshot({path:'docs/evidence/constructor-fallback.png',fullPage:true});
 assert.deepEqual(errors,[]);
 console.log('PASS browser: register → catalog → cart → server quote → persisted order → buyer account → seller atomic edit; authenticated captures and nonempty WebGL fallback');
} finally {await browser.close();}
