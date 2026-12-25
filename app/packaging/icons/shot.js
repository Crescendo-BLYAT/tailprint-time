const {chromium}=require('playwright'),fs=require('fs');
(async()=>{const b=await chromium.launch(),p=await b.newPage(),d=process.argv[2];
for(const n of [16,20,24,32,36,40,48,64,72,96,128,256]){await p.setViewportSize({width:n,height:n});
const s=fs.readFileSync(`${d}/${n<28?'small':'big'}.svg`,'utf8');
await p.setContent(`<style>body{margin:0}svg{display:block;width:${n}px;height:${n}px}</style>${s}`);
await p.screenshot({path:`${d}/${n}.png`,omitBackground:true});}
await b.close();})();
