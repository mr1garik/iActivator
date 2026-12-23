---
name: ui-preview
description: Render iActivator's web UI (iactivator/page.html) to screenshots in a headless container, with stubbed /api responses. Use when the user asks to see a screen, preview a UI change, or compare before/after — since the native pywebview/pystray app cannot run here.
---

# Preview the iActivator UI

The desktop app is a `pywebview` window loading `iactivator/page.html`, driven by a
local HTTP API (`iactivator/webui.py`). This container has **no GUI and no real device**,
so render `page.html` directly: serve it over local HTTP, stub the `/api/*` endpoints
with realistic data, and screenshot with the pre-installed Playwright + Chromium.

## Harness pattern

Write a Node script to the scratchpad (not the repo). Serve `page.html` at `/`, answer
`/api/*` with JSON stubs, open a page, drive it, screenshot.

```js
const { chromium } = require('playwright');
const http = require('http'); const fs = require('fs');
const HTML = fs.readFileSync('/home/user/iactivator/iactivator/page.html','utf8');
// Realistic stubs — see the shapes the renderers expect in page.html.
const meta = { languages:[["Русский","ru"],["Українська","uk"]], regions:[["Украина","UA","Europe/Kyiv"]],
  security:[["Любая","Any"]], about:{version:"3.1.4", windows:true} };
const settings = { ui:{theme:"light",anim:true,lite:false,notify:true,labels:{enabled:false},shop:{}}, networks:[], presets:{}, last:{} };
const devices = [{ label:"iPhone 13 · ABCD…3456", serial:"ABCDEF123456" }];
const info = { model_name:"iPhone 13", serial:"ABCDEF123456", imei:"350000000000001", ios:"17.5",
  build:"21F79", capacity:"128 ГБ", activation:"Activated", region_code:"LL/A", region_name:"США",
  sim:"dual", art:"", battery:{health:91,level:80,charging:true,cycles:214} };
const locks = [{name:"Локатор (блокировка активации)",status:"ok",detail:"Блокировки нет"},
               {name:"MDM (управление организацией)",status:"ok",detail:"Устройством никто не управляет"}];
function body(u){const x=u.split('?')[0];
  if(x==='/api/meta')return meta; if(x==='/api/settings')return settings; if(x==='/api/devices')return devices;
  if(x==='/api/info')return info; if(x==='/api/locks')return locks; if(x==='/api/update')return {available:false,current:"3.1.4"};
  return {};}
const s=http.createServer((rq,rs)=>{ if(rq.url==='/'){rs.writeHead(200,{'Content-Type':'text/html'});return rs.end(HTML);}
  rs.writeHead(200,{'Content-Type':'application/json'}); rs.end(JSON.stringify(body(rq.url))); });
(async()=>{ await new Promise(r=>s.listen(0,r)); const port=s.address().port;
  const b=await chromium.launch({args:['--no-sandbox','--headless']});
  const pg=await b.newPage({viewport:{width:1180,height:900}, deviceScaleFactor:2});
  const errs=[]; pg.on('pageerror',e=>errs.push(String(e)));
  await pg.goto(`http://localhost:${port}/`,{waitUntil:'networkidle'}); await pg.waitForTimeout(400);
  try{ await pg.evaluate(async()=>{await _pollDevices(true);}); }catch(e){}
  try{ await pg.evaluate(async()=>{try{await loadInfo(false);}catch(e){} try{await loadLocks(false);}catch(e){}}); }catch(e){}
  await pg.evaluate(p=>show(p), 'activate');   // switch tabs: activate|wifi|check|history|stats|about|settings|log
  await pg.waitForTimeout(500);
  await pg.screenshot({path:'/tmp/.../out.png'});
  console.log('pageerrors:', errs.length ? errs.join(' | ') : 'none');
  await b.close(); s.close();
})();
```

## Rules
- **deviceScaleFactor: 2** for screenshots a person will look at; **1** when only you
  inspect it or a pixel size is requested. For an emulated phone-by-name, don't set it.
- Pass `--trace off` is N/A here (not a test run). Launch needs no `executablePath`.
- Always print `pageerrors` and fix any before trusting the shot.
- Data shapes to mirror from `page.html`: `/api/info` (specs + `battery`), `/api/locks`
  (`[{name,status,detail}]`), `/api/check` (same shape, incl. the "USB-подключение" row),
  `/api/history` (`{devices:[...], stats:{total,today,activated,faulty,locked}}`),
  `/api/stats` (`{totals:{act:{today,week,month,all},check:{...}}, days:[{d,act,check}]}`).
- For a before/after, render `git show <rev>:iactivator/page.html` to a temp file and
  shoot both, then `montage`/`convert` them side by side.
- Save screenshots in the scratchpad and send with absolute paths.
