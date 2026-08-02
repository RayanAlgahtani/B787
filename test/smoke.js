const puppeteer = require('puppeteer');
(async () => {
  const browser = await puppeteer.launch({args:['--no-sandbox','--allow-file-access-from-files']});
  const page = await browser.newPage();
  await page.setViewport({width:1440, height:900});
  const errs=[];
  page.on('pageerror', e=>errs.push('pageerror: '+e.message));
  page.on('console', m=>{ if(m.type()==='error') errs.push('console: '+m.text()); });

  await page.goto('file://' + require('path').resolve('dist/787-cockpit-trainer.html') + '', {waitUntil:'load'});
  await new Promise(r=>setTimeout(r,900));

  const r1 = await page.evaluate(() => {
    const img=document.getElementById('img'), cv=document.getElementById('cv');
    return {
      imgLoaded: img.complete && img.naturalWidth>0,
      natural: [img.naturalWidth, img.naturalHeight],
      markers: document.querySelectorAll('.hs').length,
      transform: cv.style.transform,
      inv: cv.style.getPropertyValue('--inv'),
      tally: document.getElementById('tally').textContent,
      indexRows: document.querySelectorAll('#list button').length
    };
  });
  console.log('after load:', JSON.stringify(r1,null,1));

  // the structure layer must load and line up exactly with the diagram, or the
  // panels sit on a shell that is offset from them
  const rShell = await page.evaluate(()=>{
    const s=document.getElementById('shell'), i=document.getElementById('img');
    if(!s) return null;
    return { loaded:s.complete && s.naturalWidth>0,
             aligned:s.naturalWidth===i.naturalWidth && s.naturalHeight===i.naturalHeight,
             behind:+getComputedStyle(s).zIndex < +getComputedStyle(i).zIndex };
  });
  // Markers and panel regions must paint ABOVE both image layers. A positive
  // z-index beats z-index:auto whatever the DOM order, so giving the artwork
  // one once buried every marker outline behind it. They stayed clickable,
  // because the images are pointer-events:none - so "can I click it" does not
  // prove "can I see it", and only this comparison catches it.
  const rPaint = await page.evaluate(()=>{
    const z = el => { const v=getComputedStyle(el).zIndex; return v==='auto'?0:+v; };
    const img=document.getElementById('img'), shell=document.getElementById('shell');
    const top=Math.max(z(img), shell?z(shell):0);
    return { artwork:top,
             marker:z(document.querySelector('.hs')),
             panel:z(document.querySelector('.pan')) };
  });
  console.log('paint order:', JSON.stringify(rPaint));
  if(rPaint.marker<=rPaint.artwork)
    errs.push('markers paint behind the artwork: invisible though still clickable');
  if(rPaint.panel<=rPaint.artwork)
    errs.push('panel regions paint behind the artwork: hover outline never shows');

  console.log('structure layer:', JSON.stringify(rShell));
  if(!rShell) errs.push('structure layer missing');
  else {
    if(!rShell.loaded) errs.push('structure layer did not load');
    if(!rShell.aligned) errs.push('structure layer does not match the diagram size');
    if(!rShell.behind) errs.push('structure layer is drawn over the artwork');
  }

  // zoom in via button, confirm scale grows and markers counter-scale
  await page.click('#zin'); await page.click('#zin');
  const r2 = await page.evaluate(()=>{
    const cv=document.getElementById('cv');
    const m=cv.querySelector('.hs');
    return { transform:cv.style.transform, inv:cv.style.getPropertyValue('--inv'),
             markerScreenW: m ? Math.round(m.getBoundingClientRect().width) : null };
  });
  console.log('after 2x zoom-in:', JSON.stringify(r2));

  // marker on-screen size should stay ~34px regardless of zoom
  await page.click('#fit');
  const r3 = await page.evaluate(()=>{
    const m=document.querySelector('.hs:not(.box)');
    return { markerScreenW: m?Math.round(m.getBoundingClientRect().width):null };
  });
  console.log('unsized marker width at fit:', JSON.stringify(r3));

  // a sized marker outlines its control, so it must scale WITH the image -
  // doubling the zoom should roughly double its on-screen size
  const rBox = await page.evaluate(()=>{
    const pick=()=>document.querySelector('.hs.box');
    const before=pick().getBoundingClientRect().width;
    document.getElementById('zin').click();
    document.getElementById('zin').click();
    const after=pick().getBoundingClientRect().width;
    const cs=getComputedStyle(pick());
    return { before:Math.round(before), after:Math.round(after),
             ratio:+(after/before).toFixed(2),
             boxed:document.querySelectorAll('.hs.box').length,
             translucent: cs.backgroundColor.startsWith('rgba') };
  });
  console.log('sized marker across zoom:', JSON.stringify(rBox));
  if(!rBox.boxed) errs.push('marker boxes: no sized markers rendered');
  if(Math.abs(rBox.ratio-1.35*1.35) > 0.25)
    errs.push('marker boxes: sized marker did not scale with the image, ratio '+rBox.ratio);
  if(!rBox.translucent) errs.push('marker boxes: highlight is not translucent');
  await page.click('#fit');

  // Pressing a panel flies to it; pressing again steps closer; Back returns.
  // Every press here is a REAL click. The Back control lives inside the
  // viewport, which captures the pointer, so a synthetic .click() passes even
  // when a real one cannot reach the button - exactly how this shipped broken.
  const settle = () => new Promise(r=>setTimeout(r,550));   // let the glide finish
  const scaleNow = () => page.evaluate(()=>
    +(document.getElementById('cv').style.transform.match(/scale\(([\d.]+)\)/)||[0,0])[1]);
  const pressPanel = async pid => {
    const box = await page.evaluate(id=>{
      const el=document.querySelector('.pan[data-pid="'+id+'"]');
      if(!el) return null;
      const r=el.getBoundingClientRect();
      return {x:Math.round(r.left+r.width/2), y:Math.round(r.top+r.height/2)};
    }, pid);
    if(box) await page.mouse.click(box.x, box.y);
    await settle();
  };

  const fitScale = await scaleNow();
  const nPanels = await page.evaluate(()=>document.querySelectorAll('.pan').length);
  const tooltips = await page.evaluate(()=>
    [...document.querySelectorAll('.pan')].filter(e=>e.hasAttribute('title')).length);
  if(nPanels!==6) errs.push('panels: expected 6 regions, got '+nPanels);
  if(tooltips) errs.push('panels: a region carries a title tooltip, which covers the hardware');

  await pressPanel('overhead');
  const zoomed = await scaleNow();
  const rPan = await page.evaluate(()=>{
    const vp=document.getElementById('vp').getBoundingClientRect();
    const el=document.querySelector('.pan[data-pid="overhead"]').getBoundingClientRect();
    return { backShown:!document.getElementById('back').hidden,
             clipped: el.top<vp.top-1||el.bottom>vp.bottom+1||el.left<vp.left-1||el.right>vp.right+1,
             fills: el.width>vp.width*0.5 || el.height>vp.height*0.5 };
  });
  console.log('panel zoom:', JSON.stringify({fitScale, zoomed, ...rPan}));
  if(!(zoomed>fitScale)) errs.push('panel zoom: pressing a panel did not zoom in');
  if(!rPan.fills) errs.push('panel zoom: the panel does not fill the viewport');
  if(rPan.clipped) errs.push('panel zoom: part of the panel is cut off by the viewport');
  if(!rPan.backShown) errs.push('panel zoom: no Back control appeared');

  // pressing the same panel again steps closer
  await pressPanel('overhead');
  const stepped = await scaleNow();
  if(!(stepped>zoomed)) errs.push('panel zoom: pressing again did not step closer');

  // a real click on Back returns to the flight deck
  await page.click('.back');
  await settle();
  const backOut = await scaleNow();
  const backHidden = await page.evaluate(()=>document.getElementById('back').hidden);
  console.log('back control:', JSON.stringify({stepped, backOut, backHidden}));
  if(Math.abs(backOut-fitScale)>1e-6) errs.push('Back did not return to the flight deck');
  if(!backHidden) errs.push('Back control stayed visible after returning');

  // Open a marker (view mode) and read the sheet.
  // This must be a REAL click, not dispatched PointerEvents: the viewport
  // captures the pointer, so a genuine pointerup is retargeted away from the
  // marker. Synthetic events dispatched onto the marker bypass capture and
  // pass even when clicking is completely broken.
  await page.click('.hs');
  await new Promise(r=>setTimeout(r,200));
  const r4 = await page.evaluate(()=>{
    const sh=document.querySelector('.sheet');
    if(!sh) return null;
    const p=sh.querySelector('.sheet-body > p');
    return { title:sh.querySelector('h2').textContent,
             summary:p?p.textContent.slice(0,60):null,
             sections:[...sh.querySelectorAll('.sect h3')].map(h=>h.textContent),
             rows:[...sh.querySelectorAll('.row')].map(r=>r.querySelector('.k').textContent),
             // every line of a row's text is its own bullet
             bullets:[...sh.querySelectorAll('.row .v li')].map(li=>li.textContent),
             tinted:[...sh.querySelectorAll('.row .k')].filter(k=>k.style.color).length };
  });
  console.log('view sheet:', JSON.stringify(r4));
  if(!r4) errs.push('clicking a marker did not open its sheet');

  // the sheet must not sit on top of the control you just clicked
  const rPlace = await page.evaluate(()=>{
    const m=document.querySelector('.hs').getBoundingClientRect();
    const s=document.querySelector('.sheet').getBoundingClientRect();
    const vp=document.getElementById('vp').getBoundingClientRect();
    return { covers: !(s.right<m.left||s.left>m.right||s.bottom<m.top||s.top>m.bottom),
             insideViewport: m.left>=vp.left-1 && m.right<=vp.right+1,
             rule: getComputedStyle(document.querySelector('.row .v')).borderLeftWidth };
  });
  console.log('sheet placement:', JSON.stringify(rPlace));
  if(rPlace.covers) errs.push('sheet placement: the sheet covers the control that was clicked');
  if(!rPlace.insideViewport) errs.push('sheet placement: the control was pushed out of the viewport');
  const rRule = await page.evaluate(()=>{
    const box=document.querySelector('.rows');
    const rows=[...document.querySelectorAll('.row')];
    return { hasContinuousRule: !!box,
             ruleHeight: box?Math.round(box.getBoundingClientRect().height):0,
             rowsHeight: Math.round(rows.reduce((a,r)=>a+r.getBoundingClientRect().height,0)),
             dots: document.querySelectorAll('.dot').length };
  });
  console.log('column rule:', JSON.stringify(rRule));
  if(!rRule.hasContinuousRule) errs.push('column rule is drawn per row, not as one line');
  if(rRule.ruleHeight !== rRule.rowsHeight) errs.push('column rule does not span every row');
  if(rRule.dots) errs.push('a coloured row still draws a marker dot beside its label');
  if(!r4 || r4.sections.indexOf('Positions')<0)
    errs.push('view sheet: expected a Positions section, got '+JSON.stringify(r4&&r4.sections));
  if(!r4 || !r4.rows.length) errs.push('view sheet: no position/indication rows rendered');
  if(!r4 || !r4.bullets.length) errs.push('view sheet: row text did not render as bullets');
  if(!r4 || !r4.tinted) errs.push('view sheet: no row carried its panel colour');

  // The column divider exists, and dragging it widens the label column.
  // Synthetic events are sound here, unlike for markers: the divider binds its
  // own move/up handlers and captures the pointer to itself, so a real drag
  // targets the same element these events do.
  const rSplit = await page.evaluate(()=>{
    const body=document.querySelector('.sheet-body'), bar=document.querySelector('.split');
    if(!bar) return null;
    const before=getComputedStyle(body).getPropertyValue('--kw').trim();
    const r=bar.getBoundingClientRect();
    const x=r.left+r.width/2, y=r.top+40;
    const opt=n=>({bubbles:true,button:0,pointerId:7,clientX:x+n,clientY:y});
    bar.dispatchEvent(new PointerEvent('pointerdown',opt(0)));
    bar.dispatchEvent(new PointerEvent('pointermove',opt(40)));
    bar.dispatchEvent(new PointerEvent('pointerup',opt(40)));
    return { before, after:getComputedStyle(body).getPropertyValue('--kw').trim() };
  });
  console.log('column divider:', JSON.stringify(rSplit));
  if(!rSplit) errs.push('view sheet: no draggable column divider');
  else if(parseInt(rSplit.after,10) <= parseInt(rSplit.before,10))
    errs.push('column divider: dragging right did not widen the label column');
  await page.keyboard.press('Escape');

  // the row editor: add a position, and prove it survives a save
  await page.click('.hs');
  await new Promise(r=>setTimeout(r,150));
  await page.evaluate(()=>{
    [...document.querySelectorAll('.sheet-top button')].find(b=>b.textContent==='Edit').click();
    const g=document.querySelectorAll('.sheet .grp')[0];
    [...g.querySelectorAll('button.mini')].find(b=>b.textContent[0]==='+').click();
    const eds=g.querySelectorAll('.ed'), last=eds[eds.length-1];
    last.querySelector('input').value='TEST POS';
    last.querySelector('textarea').value='Added by the smoke test.';
    [...document.querySelectorAll('.sheet-foot button')].find(b=>b.textContent==='Save').click();
  });
  await new Promise(r=>setTimeout(r,200));
  const rEd = await page.evaluate(()=>{
    const s=JSON.parse(localStorage.getItem('b787-cockpit-hotspots-v1'))[0];
    return { labels:s.positions.map(p=>p.label), keys:Object.keys(s) };
  });
  console.log('after editing positions:', JSON.stringify(rEd));
  if(!rEd.labels.includes('TEST POS')) errs.push('row editor: added position did not persist');
  if(rEd.keys.includes('description')) errs.push('schema: legacy description field written back');

  // Save must store exactly what was typed: no trimming, no dropping rows.
  const rVerbatim = await page.evaluate(()=>{
    const sc=document.querySelector('.scrim'); if(sc) sc.remove();
    document.querySelector('.hs').dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));
    [...document.querySelectorAll('.sheet-top button')].find(b=>b.textContent==='Edit').click();
    const g=document.querySelectorAll('.grp')[0];
    const ed=g.querySelectorAll('.ed')[0];
    ed.querySelector('input').value='  SPACED  ';
    ed.querySelector('textarea').value='line one\n   indented ';
    const before=g.querySelectorAll('.ed').length;
    [...g.querySelectorAll('button.mini')].find(b=>b.textContent[0]==='+').click();
    const id=JSON.parse(localStorage.getItem('b787-cockpit-hotspots-v1'))[0].id;
    [...document.querySelectorAll('.sheet-foot button')].find(b=>b.textContent==='Save').click();
    const s=JSON.parse(localStorage.getItem('b787-cockpit-hotspots-v1')).find(x=>x.id===id);
    return { label:s.positions[0].label, text:s.positions[0].text,
             kept:s.positions.length===before+1 };
  });
  console.log('save verbatim:', JSON.stringify(rVerbatim));
  if(rVerbatim.label!=='  SPACED  ') errs.push('save altered the label: '+JSON.stringify(rVerbatim.label));
  if(rVerbatim.text!=='line one\n   indented ') errs.push('save altered the row text');
  if(!rVerbatim.kept) errs.push('save dropped a row the user added');

  // a legacy free-text save must still open, migrated into the summary
  await page.evaluate(()=>{
    localStorage.setItem('b787-cockpit-hotspots-v1', JSON.stringify(
      [{id:'old1',name:'Legacy',x:50,y:30,description:'Old free-text notes.'}]));
  });
  await page.reload({waitUntil:'load'});
  await new Promise(r=>setTimeout(r,700));
  await page.click('.hs');
  await new Promise(r=>setTimeout(r,150));
  const rMig2 = await page.evaluate(()=>{
    const p=document.querySelector('.sheet .sheet-body p');
    const t=p?p.textContent:null;
    const sc=document.querySelector('.scrim'); if(sc) sc.remove();
    return t;
  });
  console.log('legacy save migrated to summary:', JSON.stringify(rMig2));
  if(rMig2!=='Old free-text notes.') errs.push('migration: legacy description did not become the summary');
  await page.evaluate(()=>localStorage.removeItem('b787-cockpit-hotspots-v1'));
  await page.reload({waitUntil:'load'});
  await new Promise(r=>setTimeout(r,700));

  // enter add mode, place a marker by clicking the panel, save it, verify persistence
  await page.click('#mode');
  const box = await page.evaluate(()=>{ const r=document.getElementById('vp').getBoundingClientRect();
    return {x:r.left+r.width*0.5, y:r.top+r.height*0.55}; });
  await page.mouse.click(box.x, box.y);
  await new Promise(r=>setTimeout(r,200));
  await page.type('#nm','Test switch');
  await page.type('#ds','Runtime test description.');
  await page.evaluate(()=>[...document.querySelectorAll('.sheet-foot button')].find(b=>b.textContent==='Save').click());
  await new Promise(r=>setTimeout(r,200));

  const r5 = await page.evaluate(()=>({
    markers: document.querySelectorAll('.hs').length,
    stored: JSON.parse(localStorage.getItem('b787-cockpit-hotspots-v1')||'[]').length,
    names: JSON.parse(localStorage.getItem('b787-cockpit-hotspots-v1')||'[]').map(o=>o.name),
    tally: document.getElementById('tally').textContent
  }));
  console.log('after adding:', JSON.stringify(r5));

  // reload to prove persistence survives closing the file
  await page.reload({waitUntil:'load'});
  await new Promise(r=>setTimeout(r,800));
  const r6 = await page.evaluate(()=>({
    markers: document.querySelectorAll('.hs').length,
    names: [...document.querySelectorAll('#list button')].map(b=>b.firstChild.textContent)
  }));
  console.log('after reload:', JSON.stringify(r6));

  // search filter
  await page.type('#q','Test');
  const r7 = await page.evaluate(()=>document.querySelectorAll('#list button').length);
  console.log('index rows matching "Test":', r7);

  await page.screenshot({path:'build/screenshot.png'});
  if(errs.length){ console.error('ERRORS:\n'+errs.join('\n')); await browser.close(); process.exit(1); }
  console.log('no console/page errors');
  await browser.close();
})();
