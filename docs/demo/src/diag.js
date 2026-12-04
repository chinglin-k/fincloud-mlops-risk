const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1920,height:1080},deviceScaleFactor:1});
await p.goto('file://'+process.cwd()+'/film.html');await p.evaluate(()=>document.fonts.ready);
for(const theme of ['dark','light'])for(const id of ['arch','cicd','cc','fair','rev','kpi','fixes']){
 await p.evaluate(([id,theme])=>{document.body.className='still'+(theme==='light'?' light':'');window.STILL=id;render(TL.scenes[id][1]-0.05)},[id,theme]);
 await p.screenshot({path:`diagrams/${id}_${theme}.png`,clip:{x:0,y:120,width:1920,height:760}});}
await b.close()})();
