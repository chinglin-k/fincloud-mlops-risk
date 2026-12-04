// Capture film.html frame by frame (one clock, 30 fps) and encode with ffmpeg.
// node render.js <dir-with-film.html> <out.mp4> [audio.wav] [--fps 30] [--only-meta]
const {chromium}=require('playwright');const {spawn}=require('child_process');const fs=require('fs');const path=require('path');
(async()=>{const [dir,out,audio]=process.argv.slice(2);const fps=30;const onlyMeta=process.argv.includes('--only-meta');
 const b=await chromium.launch();const p=await b.newPage({viewport:{width:1920,height:1080}});
 p.on('pageerror',e=>{console.error('page error',e.message);process.exit(1)});
 await p.goto('file://'+path.resolve(dir,'film.html'));await p.evaluate(()=>document.fonts.ready);
 const miss=await p.evaluate(()=>window.MISSING);if(miss.length){console.error('anchor words not found:',miss);process.exit(1)}
 const tl=await p.evaluate(()=>window.TL);fs.writeFileSync(path.join(dir,'timeline.json'),JSON.stringify(tl));
 fs.writeFileSync(path.join(dir,'sfx.json'),JSON.stringify(await p.evaluate(()=>sfxEvents())));
 if(onlyMeta){await b.close();return}
 const n=Math.round(tl.total*fps);
 const args=['-y','-f','image2pipe','-framerate',String(fps),'-c:v','mjpeg','-i','-'];
 if(audio)args.push('-i',audio);
 args.push('-c:v','libx264','-preset','medium','-crf','20','-pix_fmt','yuv420p','-r',String(fps));
 if(audio)args.push('-c:a','aac','-b:a','192k','-shortest');args.push('-movflags','+faststart',out);
 const ff=spawn('ffmpeg',args,{stdio:['pipe','ignore','inherit']});
 for(let i=0;i<n;i++){await p.evaluate(t=>render(t),i/fps);const buf=await p.screenshot({type:'jpeg',quality:92});
  if(!ff.stdin.write(buf))await new Promise(r=>ff.stdin.once('drain',r));if(i%300===0)console.log('frame',i,'/',n)}
 ff.stdin.end();await new Promise(r=>ff.on('close',r));await b.close();console.log('done',out)})();
