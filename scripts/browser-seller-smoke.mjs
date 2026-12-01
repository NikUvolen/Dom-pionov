// Browser acceptance on explicitly marked demo fixtures only.
import {createRequire} from 'node:module';
import {writeFile,mkdir} from 'node:fs/promises';
import assert from 'node:assert/strict';
const require=createRequire(process.env.HALLMARK_PUPPETEER+'/package.json');
const puppeteer=require('puppeteer-core');
const base=process.env.SMOKE_URL||'http://localhost:5178';
assert.match(base,/^http:\/\/(localhost|127\.0\.0\.1):\d+$/);
const browser=await puppeteer.launch({headless:true,executablePath:process.env.CHROME_PATH});
try {
 const page=await browser.newPage();await page.setViewport({width:1280,height:800});
 await page.goto(base+'/catalog',{waitUntil:'networkidle0'});
 assert.ok(await page.evaluate(async()=>fetch('/api/v1/catalog/varieties').then(r=>r.json()).then(rows=>rows.length&&rows.every(v=>v.name.startsWith('Демонстрационный')))));
 await page.goto(base+'/login',{waitUntil:'networkidle0'});
 await page.type('input[type=tel]','+79990000001');await page.type('input[type=password]',process.env.DEMO_SELLER_PASSWORD);await page.click('form button');await page.waitForFunction(()=>location.pathname==='/account');
 await page.goto(base+'/admin/orders',{waitUntil:'networkidle0'});
 await page.evaluate(()=>[...document.querySelectorAll('summary')].find(e=>e.textContent==='Оформить заказ для клиента').click());
 await page.waitForSelector('details.editor[open] form');
 await page.$eval('details.editor[open] form select',el=>{el.value=[...el.options].find(o=>/^\d+$/.test(o.value)).value;el.dispatchEvent(new Event('change',{bubbles:true}));});
 await page.$eval('details.editor[open] form input[type=date]',el=>{el.value=new Date().toLocaleDateString('en-CA',{timeZone:'Asia/Irkutsk'});el.dispatchEvent(new Event('input',{bubbles:true}));});
 await page.evaluate(()=>[...document.querySelectorAll('details.editor[open] button')].find(e=>e.textContent==='Добавить позицию').click());
 await page.waitForFunction(()=>document.querySelectorAll('details.editor[open] article.cart-row').length===2);
 await page.evaluate(()=>{const label=[...document.querySelector('details.editor[open] article').querySelectorAll('label')].find(e=>e.firstChild.textContent.trim()==='Тип');const el=label.querySelector('select');el.value='CUSTOM';el.dispatchEvent(new Event('change',{bubbles:true}));});
 await page.evaluate(()=>[...document.querySelectorAll('details.editor[open] button')].find(e=>e.textContent==='Проверить стоимость').click());
 await page.waitForFunction(()=>[...document.querySelectorAll('details.editor[open] button')].some(e=>e.textContent==='Подтвердить заказ'));
 const response=page.waitForResponse(r=>r.url().endsWith('/api/v1/admin/orders')&&r.request().method()==='POST');
 await page.evaluate(()=>[...document.querySelectorAll('details.editor[open] button')].find(e=>e.textContent==='Подтвердить заказ').click());
 const created=await response;assert.equal(created.status(),201,await created.text());const order=await created.json();assert.equal(order.items.length,2);assert.deepEqual(order.items.map(i=>i.kind),['CUSTOM','STEMS']);
 await mkdir('docs/evidence',{recursive:true});await page.screenshot({path:'docs/evidence/seller-manual-order.png',fullPage:true});
 await page.goto(base+'/admin/settings',{waitUntil:'networkidle0'});
 await page.evaluate(()=>[...document.querySelectorAll('section.editor')].find(e=>e.querySelector('h2')?.textContent==='Импорт записей тетради').setAttribute('data-e2e-import','true'));
 await mkdir('.runtime/evidence',{recursive:true});
 const rowId='browser-'+Date.now();await writeFile('.runtime/evidence/import.csv',`source_id,variety,quantity,sold_on,amount\n${rowId},"Демонстрационный, белый",2,,\n`);
 const input=await page.$('section[data-e2e-import] input[type=file]');await input.uploadFile('.runtime/evidence/import.csv');
 await page.waitForFunction(()=>document.querySelector('section[data-e2e-import] input:not([type=file])')?.value==='');
 await page.type('section[data-e2e-import] fieldset > label input','Browser CSV fixture');
 await page.waitForFunction(()=>[...document.querySelectorAll('section[data-e2e-import] input')].some(e=>e.value.startsWith('browser-')));
 const inventory=await page.evaluate(async()=>fetch('/api/v1/admin/inventory').then(r=>r.json()));
 for(const iteration of [0,1]) {
  await page.evaluate(()=>[...document.querySelectorAll('section[data-e2e-import] button')].find(e=>e.textContent==='Проверить').click());
  await page.waitForSelector('section[data-e2e-import] h3');
  if(!iteration)await page.screenshot({path:'docs/evidence/import-preview.png',fullPage:true});
  const committed=page.waitForResponse(r=>r.url().endsWith('/imports/commit'));
  await page.evaluate(()=>[...document.querySelectorAll('section[data-e2e-import] button')].find(e=>e.textContent==='Импортировать').click());
  const r=await committed;assert.equal(r.status(),200,await r.text());assert.equal((await r.json()).created,iteration?0:1);
  await page.waitForFunction(()=>!document.querySelector('section[data-e2e-import] h3'));
 }
 assert.deepEqual(await page.evaluate(async()=>fetch('/api/v1/admin/inventory').then(r=>r.json())),inventory);
 await page.goto(base+'/account',{waitUntil:'networkidle0'});
 const prefs=await page.evaluate(async()=>fetch('/api/v1/auth/notifications').then(r=>r.json()));
 if(!prefs.linked){await page.waitForSelector('input[type=checkbox]:disabled');}
 await page.screenshot({path:'docs/evidence/notification-preferences.png',fullPage:true});
 console.log('PASS browser seller: mixed manual order → CSV upload/preview/import → duplicate ignored → inventory unchanged; unlinked notifications disabled');
} finally {await browser.close();}
