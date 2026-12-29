const assert=require("node:assert/strict");
const { chromium }=require("playwright-core");
const base=process.argv[2];
const path=require("node:path");
const fs=require("node:fs");
const out='.work/qa';
fs.mkdirSync(out,{recursive:true});
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try {
 for(const width of [1440,390]){
  const p=await browser.newPage({viewport:{width,height:900},permissions:['clipboard-read','clipboard-write']});
  p.setDefaultTimeout(4500);
  const errors=[];
  p.on('pageerror',err=>errors.push(String(err)));
  async function check(name,selector){
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'Overflow '+name);
    await (selector?p.locator(selector):p).screenshot({path:out+'/'+name+width+'.png',fullPage:true});
    assert.deepEqual(errors,[]);
  }
  async function visit(url){assert.equal((await p.goto(base+url)).status(),200);}
  async function upload(file){
    await visit('/import');
    await p.setInputFiles('[type=file]','examples/'+file);
    await p.locator('button:has-text("Previzualizează")').click();
  }
  async function operation(title,data){
    const block=p.locator('.transactions details').filter({hasText:title});
    await block.locator('summary').click();
    for(const [key,val] of Object.entries(data))await block.locator('[name='+key+']').fill(val);
    await block.locator('button').click();
    await p.locator('.success').waitFor();
  }
  const has=async text=>assert((await p.locator('body').innerText()).includes(text),text);
  await visit('/azi');
  await p.fill('[name=username]','test'+width);
  await p.fill('[name=password]',process.env.TEST_PASS);
  await p.keyboard.press('Enter');
  await p.waitForURL(base+'/azi');await has('Registrul este gol');await check('empty');
  await p.keyboard.press('Tab');
  assert.equal(await p.evaluate(()=>document.activeElement.className),'skip');
  await p.keyboard.press('Enter');
  if(width===390){await p.locator('.navtoggle').click();await p.keyboard.press('Escape');assert.equal(await p.locator('nav').isVisible(),false);}
  await upload('invalid.csv');await has('Rândul 4');await check('invalid');
  await upload(width===390?'facturi.xlsx':'facturi.csv');await has('Noi (3)');await check('preview');
  await check('new','.stack:has(> .scroll)');
  await p.locator('button[value=save]').click();await has('Facturi adăugate – 3');
  await visit('/azi');await has('2.350 lei');
  await p.getByText('F-101',{exact:true}).click();
  await operation('Adaugă plată',{value:'200',date:'2027-03-08'});
  await operation('Înregistrează promisiune',{value:'600',date:'2027-03-15'});
  await p.reload();await has('600 lei');
  await visit('/azi');await p.getByText('F-103',{exact:true}).click();
  await operation('Deschide dispută',{note:'Cantitate contestată'});
  await visit('/azi');await has('2.150 lei');await has('600 lei');
  assert.equal(await p.locator('.soft').count(),1);
  await p.locator('.soft').click();await check('message');
  await p.locator('[value=copy]').click();await p.getByText(/Mesaj copiat/).waitFor();
  assert.equal(await p.evaluate(()=>navigator.clipboard.readText()),'Bună ziua, pentru factura F-102, scadentă pe 05.03.2027, figurează un sold de 750 lei. Ne puteți confirma data estimată a plății? Mulțumim.');
  await p.locator('[value=contact]').click();await p.waitForURL(base+'/azi');await has('Contactat azi');
  await p.getByText('F-101',{exact:true}).click();
  await operation('Adaugă plată',{value:'250'});
  await visit('/estimare');await has('350 lei');await check('changed','.breakdown');
  await visit('/azi');await has('1.900 lei');
  await upload('conflict.csv');await has('Conflicte (1)');await check('conflict');
  await visit('/facturi');await p.locator('[name=stare]').selectOption('dispute');await p.waitForURL('**/facturi?*');
  assert.equal(await p.locator('tbody tr').count(),1);
  await check('filtered');
  const csv=await p.request.get(base+'/export');
  assert((await csv.text()).includes('F-101'));
  await p.close();console.log('OK',width);
 }
 }finally{await browser.close()}
})().catch(err=>{console.error(err);process.exitCode=1;});
