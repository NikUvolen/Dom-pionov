// Local acceptance run against a migrated, populated visual verification database.
import {createRequire} from 'node:module';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const require=createRequire((process.env.HALLMARK_PUPPETEER||'/private/tmp/dom-pionov-browser')+'/package.json');
const puppeteer=require('puppeteer-core');
const base=process.env.SMOKE_URL||'http://localhost:5178';
assert.match(base,/^http:\/\/(localhost|127\.0\.0\.1):\d+$/);
const browser=await puppeteer.launch({executablePath:process.env.CHROME_PATH,headless:true,args:['--no-sandbox','--disable-dev-shm-usage','--enable-unsafe-swiftshader']});
const dir='docs/evidence';await mkdir(dir,{recursive:true});
const result={};const errors=[];
try{
 const page=await browser.newPage();
 page.on('pageerror',e=>errors.push(e.message));
 await page.setViewport({width:1440,height:1000});
 await page.goto(base+'/constructor',{waitUntil:'networkidle0'});
 const varieties=await page.evaluate(()=>fetch('/api/v1/catalog/varieties').then(r=>r.json()));
 const profiled=varieties.filter(v=>v.visualProfileId).sort((a,b)=>a.visualProfileId.localeCompare(b.visualProfileId));
 assert.equal(profiled.length,25,'all configured cultivars are exposed');
 const setComposition=async(flowers)=>{
  await page.evaluate(flowers=>localStorage.setItem('dom-pionov-constructor-draft-v1',JSON.stringify({version:1,flowers})),flowers);
  await page.goto(base+'/constructor',{waitUntil:'networkidle0'});
  await page.waitForSelector('.preview canvas');
  await new Promise(resolve=>setTimeout(resolve,300));
 };
 const canvasImage=async()=>Buffer.from(await (await page.$('.preview canvas')).screenshot());
 const hash=buffer=>createHash('sha256').update(buffer).digest('hex');
 const all=profiled.map(v=>({variety_id:v.id,stage:'OPEN',quantity:1}));
 await setComposition(all);
 assert.equal(await page.$$eval('.builder-row',rows=>rows.length),25);
 await (await page.$('.preview')).screenshot({path:dir+'/peony-bouquet-all-25.png'});
 const first=await canvasImage();await page.reload({waitUntil:'networkidle0'});await new Promise(r=>setTimeout(r,300));
 const second=await canvasImage();
 result.savedComposition={sameImage:hash(first)===hash(second),stems:25};
 assert.equal(result.savedComposition.sameImage,true,'saved bouquet renders identically after reload');

 // Four structural forms in one actual constructor scene.
 const four=['pv-001','pv-022','pv-024','pv-025'].map(id=>profiled.find(v=>v.visualProfileId===id));
 await setComposition(four.map(v=>({variety_id:v.id,stage:'OPEN',quantity:2})));
 await (await page.$('.preview')).screenshot({path:dir+'/peony-bouquet-four-forms.png'});
 const originalView=await canvasImage();const box=await (await page.$('.preview canvas')).boundingBox();
 await page.mouse.move(box.x+box.width/2,box.y+box.height/2);
 await page.mouse.wheel({deltaY:-180});
 await page.mouse.down();await page.mouse.move(box.x+box.width/2+45,box.y+box.height/2+12,{steps:10});await page.mouse.up();
 assert.notEqual(hash(await canvasImage()),hash(originalView),'zoom and rotation change the view');
 await page.evaluate(()=>[...document.querySelectorAll('button')].find(e=>e.textContent.trim()==='Сбросить вид').click());
 assert.equal(hash(await canvasImage()),hash(originalView),'reset restores the view');
 result.controls='zoom/rotation/reset passed';
 await page.setViewport({width:375,height:812});await page.reload({waitUntil:'networkidle0'});
 await (await page.$('.preview')).screenshot({path:dir+'/peony-bouquet-mobile.png'});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'mobile does not overflow');

 await page.setViewport({width:1440,height:1000});
 const large=profiled.map(v=>({variety_id:v.id,stage:'OPEN',quantity:2}));large[0].quantity=3;
 const start=Date.now();await setComposition(large);
 result.largeBouquet={stems:51,loadMs:Date.now()-start,jsHeapBytes:(await page.metrics()).JSHeapUsedSize};
 await (await page.$('.preview')).screenshot({path:dir+'/peony-bouquet-51.png'});

 await page.goto(base+'/catalog',{waitUntil:'networkidle0'});
 await page.type('input[type="search"]','BOWL');
 await page.waitForFunction(()=>document.querySelectorAll('.product').length===1);
 assert.match(await page.$eval('.product h2',e=>e.textContent),/Боул оф Крим/);
 await page.$eval('input[type="search"]',e=>{e.value='';e.dispatchEvent(new Event('input',{bubbles:true}));});
 await page.$$eval('.product select',rows=>rows.forEach(e=>{e.value='OPEN';e.dispatchEvent(new Event('change',{bubbles:true}));}));
 await page.waitForNetworkIdle();
 assert.equal(await page.$$eval('.product img',imgs=>imgs.filter(i=>i.complete&&i.naturalWidth>0).length),26);
 await page.screenshot({path:dir+'/peony-catalog-desktop.png'});
 const whiteCard=await page.$('.product');
 const openSrc=await whiteCard.$eval('img',e=>e.src);
 await whiteCard.$eval('select',e=>{e.value='BUD';e.dispatchEvent(new Event('change',{bubbles:true}));});
 await page.waitForNetworkIdle();
 assert.notEqual(await whiteCard.$eval('img',e=>e.src),openSrc,'catalog stage changes portrait');
 result.catalog='26 portraits loaded; original-name search and stage switching passed';

 // A gallery of the exact assets used in the real catalog/scene, not a mock API.
 for(const stage of ['OPEN','BUD']){
  await page.setViewport({width:1440,height:1100});
  await page.setContent('<!doctype html><meta charset="utf-8"><style>body{margin:0;background:#e9ecdf;color:#354332;font:16px Arial}.grid{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;padding:20px}figure{margin:0;text-align:center}img{width:100%;height:230px;object-fit:contain}figcaption{height:36px}</style><div class="grid">'+profiled.map(v=>`<figure><img src="${base}${stage==='OPEN'?v.visualProfile.visualAsset:v.visualProfile.visualAssetBud}"><figcaption>${v.nameRu}</figcaption></figure>`).join('')+'</div>',{waitUntil:'networkidle0'});
  await page.screenshot({path:dir+`/peony-gallery-${stage.toLowerCase()}.png`,fullPage:true});
 }

 const fallback=await browser.newPage();
 await fallback.evaluateOnNewDocument(()=>{const original=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){if(String(type).includes('webgl'))return null;return original.call(this,type,...args);};});
 await fallback.goto(base+'/constructor',{waitUntil:'networkidle0'});
 await fallback.waitForSelector('.preview-fallback');
 assert.ok(await fallback.$('.preview-fallback img'),'fallback has cultivar portraits');
 await (await fallback.$('.preview')).screenshot({path:dir+'/peony-webgl-fallback.png'});
 result.webglFallback='cultivar portraits visible';
 result.pageErrors=errors;assert.deepEqual(errors,[]);
 await writeFile('.runtime/peony-browser-result.json',JSON.stringify(result,null,2));
 console.log(JSON.stringify(result,null,2));
}finally{await browser.close();}
