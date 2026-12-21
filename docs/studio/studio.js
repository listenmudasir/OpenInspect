"use strict";
const ENGINE="openinspect-web-edge-2";
const $=id=>document.getElementById(id);
const canvas=$("view"), ctx=canvas.getContext("2d");
const fields=["threshold","minimum","radius","scale","x","y","width","height"];
let reference,items=[],selected=0,example=false,settings,defaults,dirty=false;
let mode="capture",tool="pan",drag,line,images,task,epoch=0,computing=false;
let zoom=1,tx=0,ty=0;
const fmt=(n,k=2)=>n.toFixed(k);
const node=(tag,text,cls="")=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
const active=()=>items[selected];
const width=()=>reference.frame.width, height=()=>reference.frame.height;
const scale=()=>settings.scale;
const distance=(px,power=1)=>scale()?fmt(px/scale()**power)+" mm"+(power===2?"²":""):fmt(px,Number.isInteger(px)?0:1)+" px"+(power===2?"²":"");
function notice(text=""){
  $("notice").hidden=!text;
  $("notice").textContent=text;
}
function pair(name,value) {
  const div=node("div","","pair");
  div.append(node("span",name),node("strong",value));
  return div;
}
function surface(w,h) {
  const c=document.createElement("canvas");
  c.width=w;c.height=h;
  return c;
}
async function decode(url) {
  const image=new Image();
  image.src=url;
  await image.decode();
  const w=image.naturalWidth,h=image.naturalHeight;
  if(w<96||h<96||w*h>8000000)throw new Error("Images must be at least 96 px per side and at most 8 MP");
  const c=surface(w,h),g=c.getContext("2d");
  g.drawImage(image,0,0);
  return {canvas:c,frame:g.getImageData(0,0,w,h)};
}

async function digest({url,file}) {
  const bytes=await (file || await fetch(url)).arrayBuffer();
  const hash=await crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("");
}
function readSettings(){
  const number=id=>$(id).valueAsNumber;
  return {allowHalfTurn:$("half").checked,threshold:number("threshold"),minimum:number("minimum"),radius:number("radius"),
    scale:number("scale")||null,roi:{x:number("x"),y:number("y"),width:number("width"),height:number("height")}};
}
function setSettings(s) {
  $("half").checked=s.allowHalfTurn===true;
  $("rotationWarning").hidden=!$("half").checked;
  for(const id of fields)$(id).value=s.roi[id]??s[id]??"";
  $("geometry").textContent="Region · "+s.roi.width+" × "+s.roi.height+" px";
}
function stop(){
  epoch++;
  if(task){task.cancel();task=null;}
  computing=false;
  $("batch").textContent="Inspect all →";
}
function clearResults(){
  stop();
  for(const item of items)item.report=null;
  images=null;
  $("busy").hidden=true;
  $("coords").textContent="";
  setMode("capture");
  render();
}
function invalidate(){
  if(!reference)return;
  $("rotationWarning").hidden=!$("half").checked;
  dirty=true;
  $("geometry").textContent="Region of interest · edited";
  clearResults();
  notice("Settings changed. Run inspection or Inspect all to update decisions.");
}
function applySettings(){
  if(!$("settings").checkValidity()){
    $("bounds").open=true;
    $("settings").reportValidity();
    return false;
  }
  const input=readSettings(),r=input.roi;
  if(r.x+r.width>width()||r.y+r.height>height()||input.minimum>r.width*r.height){
    notice("The region must fit the reference and contain at least the minimum area.");
    return false;
  }
  if(dirty)clearResults();
  settings=input;dirty=false;
  setSettings(settings);notice();
  return true;
}
function analyze(data) {
  return new Promise((resolve,reject)=>{
    const worker=new Worker("studio/engine.js");
    const finish=(error,value)=>{
      worker.terminate();clearTimeout(timer);task=null;
      if(error)reject(new Error(error));else resolve(value);
    };
    const timer=setTimeout(()=>finish("Analysis timed out after 30 seconds"),30000);
    task={cancel:()=>finish("Cancelled")};
    worker.onmessage=e=>finish(null,e.data);
    worker.onerror=()=>finish("Inspection worker failed to start or run");
    worker.postMessage(data);
  });
}
function layers(capture,result) {
  const w=width(),h=height(),aligned=surface(w,h), g=aligned.getContext("2d");
  g.setTransform(new DOMMatrix(result.pose.matrix).inverse());
  g.drawImage(capture.canvas,0,0);
  const diff=surface(w,h),overlay=surface(w,h),truth=surface(w,h);
  const heat=new ImageData(w,h),marks=new ImageData(w,h),label=new ImageData(w,h);
  for(let i=0;i<w*h;i++){
    const score=result.response[i],j=i*4;
    if(score){
      heat.data[j]=Math.min(255,score*3);
      heat.data[j+1]=Math.min(255,score*1.45);
      heat.data[j+2]=Math.min(95,score*.4);
      heat.data[j+3]=Math.min(235,score*3);
    }
    if(result.accepted[i]===2){
      marks.data[j]=255;marks.data[j+1]=147;marks.data[j+3]=160;
    }
    if(result.annotation[i]){
      label.data[j]=251;label.data[j+1]=54;label.data[j+2]=167;label.data[j+3]=180;
    }
  }
  diff.getContext("2d").putImageData(heat,0,0);
  overlay.getContext("2d").putImageData(marks,0,0);
  truth.getContext("2d").putImageData(label,0,0);
  return {aligned,diff,overlay,truth};
}

async function run(all=false){
  if(!reference||!applySettings())return;
  stop();setTool("pan");setMode("capture");
  const token=epoch;
  computing=true;
  if(all)for(const item of items)item.report=null;
  const order=all?[selected,...items.map((_,i)=>i).filter(i=>i!==selected)]:[selected];
  for(const index of order){
    const item=items[index];
    item.report=null;
    if(index===selected){
      images=null;
      $("busy").hidden=false;$("busy").textContent="Registering and inspecting…";
    }
    $("batch").textContent="Stop";
    render();
    try{
      const start=performance.now();
      const [capture,hash]=await Promise.all([decode(item.url),digest(item)]);
      item.hash=hash;
      const mask=item.mask?await decode(item.mask):null;
      if(token!==epoch)return;
      const result=await analyze({capture:capture.frame,reference:reference.frame,settings,mask:mask?.frame});
      if(token!==epoch)return;
      if(result.status==="ERROR")throw new Error(result.error);
      const {status,pose,regions,predicted,overlap}=result;
      item.report={status,pose,regions,predicted,overlap,ms:performance.now()-start};
      if(index===selected)images=layers(capture,result);
    }catch(e){
      if(token!==epoch)return;
      item.report={status:"ERROR",error:e.message||"Unreadable image"};
    }
    if(index===selected){
      $("busy").hidden=!!images;
      $("busy").textContent=item.report.error||"";
    }
    render();
  }
  computing=false;
  $("batch").textContent="Inspect all →";
  render();
}
async function session(ref,queue,demo){
  const [decoded,hash]=await Promise.all([decode(ref.url),digest(ref)]);
  stop();
  if(reference&&!example){
    for(const file of [reference,...items])URL.revokeObjectURL(file.url);
  }
  reference={...decoded,...ref,hash};items=queue;example=demo;
  selected=0;line=null;images=null;dirty=false;
  const x=Math.ceil(width()*.12),y=Math.ceil(height()*.12);
  defaults={allowHalfTurn:false,threshold:demo?65:40,minimum:demo?135:25,radius:demo?6:3,scale:null,
    roi:demo?{x:443,y:763,width:440,height:174}:{x,y,width:width()-2*x,height:height()-2*y}};
  settings=defaults;setSettings(settings);
  $("project").textContent=demo?"PCB lead inspection":"Local inspection";
  $("source").textContent=(demo?"VisA PCB1 · Development examples":"Private session")+" · "+width()+" × "+height()+" px · Reference "+ref.name;
  $("example").hidden=demo;
  $("study").hidden=!demo;
  $("known").value="";
  $("strip").replaceChildren();
  items.forEach((item,i)=>{
    const b=node("button","","thumb"),img=document.createElement("img");
    img.alt="";img.loading="lazy";img.src=item.url;
    b.append(img,node("span",item.name));b.title=item.name;b.onclick=()=>select(i);
    $("strip").append(b);
  });
  $("overlay").checked=true;
  fit();
  await run(demo);
}
async function sample(){
  try{
    const base="studio/samples/";
    const list=await (await fetch(base+"manifest.json")).json();
    const [ref,...queue]=list.map(row=>({url:base+row.image,name:row.image,
      label:row.role,mask:row.mask?base+row.mask:null}));
    await session(ref,queue,true);
  }catch(e){notice("Cannot load examples. Use a local HTTP server or import your images. "+e.message);}
}
function select(i){
  if(dirty){notice("Apply the edited settings before switching captures.");return;}
  if(computing){notice("Wait for the batch to finish or press Stop to change captures.");return;}
  selected=i;line=null;images=null;fit();
  $("strip").children[i].scrollIntoView({block:"nearest",inline:"nearest"});
  run();
}
function render(){
  if(!reference)return;
  const item=active(),r=item.report,pose=r?.pose;
  $("frame").textContent=dirty||mode==="reference"?"Reference · "+reference.name:item.name;
  const status=r?.status||(computing?"RUNNING":"PENDING");
  $("verdict").textContent=status;
  $("verdict").className="pill "+status;
  $("findings").replaceChildren();
  $("registration").replaceChildren();
  $("truth").textContent="";
  $("result").textContent=r?.error||"";
  if(pose){
    $("result").textContent=r.regions.length? r.regions.length+" regions · "+distance(r.predicted,2)+" changed": "No qualifying changes inside the ROI.";
    r.regions.forEach((region,i)=>{
      const b=node("button","");
      b.append(node("span","#"+(i+1)+" · "+distance(region.area,2)),node("span",
        (scale()?fmt(region.width/scale())+" × "+fmt(region.height/scale())+" mm":region.width+" × "+region.height+" px")+" ⤢"));
      b.title="Zoom to "+region.x+", "+region.y+" · Peak "+region.peak;
      b.onclick=()=>focusRegion(region);
      $("findings").append(b);
    });
    if(item.label){
      const label=item.label==="defect"?"Defect":"Good";
      $("truth").textContent="Board label · "+label+(r.overlap?" · Full mask IoU "+fmt(r.overlap.iou*100,1)+"%":"")+
        (item.label==="defect"&&status==="CLEAR"?" · Defect not flagged":"");
    }
    $("registration").append(pair("Correlation",fmt(pose.quality,3)),
      pair("Shift X / Y",pose.dx+" / "+pose.dy+" px"),pair("Rotation",fmt(pose.angle)+"°"));
  }else $("registration").textContent="No valid alignment";
  for(const b of $("modes").children)b.disabled=b.dataset.mode==="truth"?!item.mask||!images:b.dataset.mode!=="reference"&&!images;
  $("rows").replaceChildren();
  const n={REVIEW:0,CLEAR:0,ERROR:0,PENDING:0};
  items.forEach((entry,i)=>{
    const data=entry.report,verdict=data?.status||"PENDING";
    n[verdict]++;
    const thumb=$("strip").children[i];
    thumb.setAttribute("aria-current",String(i===selected));
    thumb.lastElementChild.className=verdict;
    const tr=node("tr","",i===selected?"active":"");
    const open=node("button",entry.name,"text");open.onclick=()=>select(i);
    tr.append(node("td",""),node("td",""));
    tr.children[0].append(open);tr.children[1].append(node("span",verdict,"pill "+verdict));
    for(const v of [data?.regions?.length,data?.predicted,data?.pose?.quality.toFixed(3),entry.label,
       data?.overlap?fmt(data.overlap.iou*100,1)+"%":null,data?.ms?Math.round(data.ms)+" ms":null]){
      tr.append(node("td",v??"—"));
    }
    if(data?.error)tr.title=data.error;
    $("rows").append(tr);
  });
  $("progress").textContent=(items.length-n.PENDING)+" / "+items.length;
  $("totals").textContent=n.REVIEW+" review · "+n.CLEAR+" clear · "+n.ERROR+" error · "+n.PENDING+" pending";
  $("quality").replaceChildren();
  if(example&&!n.PENDING){
    const misses=items.filter(i=>i.label==="defect"&&i.report.status!=="REVIEW").length;
    const falseCalls=items.filter(i=>i.label==="good"&&i.report.status!=="CLEAR").length;
    $("quality").append(node("p",misses+" of 5 labeled defects without REVIEW · "+falseCalls+" of 3 good boards without CLEAR. Board labels cover the entire frame, including defects outside the ROI. These selected examples cannot establish performance."));
  }
  draw();
}

function fit(){
  if(!reference)return;
  zoom=Math.min(canvas.clientWidth/width(),canvas.clientHeight/height());
  tx=(canvas.clientWidth-zoom*width())/2;ty=(canvas.clientHeight-zoom*height())/2;
  draw();
}
function focusRegion(r){
  setMode("capture");$("overlay").checked=true;
  zoom=Math.min(16,canvas.clientWidth/(r.width+100),canvas.clientHeight/(r.height+100));
  tx=canvas.clientWidth/2-(r.x+r.width/2)*zoom;ty=canvas.clientHeight/2-(r.y+r.height/2)*zoom;
  draw();
}
function magnify(factor,x=canvas.clientWidth/2,y=canvas.clientHeight/2){
  if(!reference)return;
  const next=Math.min(24,Math.max(.03,zoom*factor));
  tx=x-(x-tx)*next/zoom;ty=y-(y-ty)*next/zoom;zoom=next;
  draw();
}
function box(r,color,dashed=false){
  ctx.strokeStyle=color;ctx.lineWidth=2;ctx.setLineDash(dashed?[7,4]:[]);
  ctx.strokeRect(tx+r.x*zoom,ty+r.y*zoom,r.width*zoom,r.height*zoom);
  ctx.setLineDash([]);
}
function draw(){
  if(!reference)return;
  const ratio=window.devicePixelRatio||1;
  canvas.width=Math.round(canvas.clientWidth*ratio);canvas.height=Math.round(canvas.clientHeight*ratio);
  ctx.setTransform(ratio,0,0,ratio,0,0);
  const layer=img=>ctx.drawImage(img,tx,ty,width()*zoom,height()*zoom);
  ctx.imageSmoothingEnabled=zoom<2;
  if(mode==="reference"||dirty)layer(reference.canvas);
  else if(images){
    if(mode==="difference")ctx.globalAlpha=.34;
    layer(images.aligned);ctx.globalAlpha=1;
    if(mode==="difference")layer(images.diff);
    if(mode==="truth")layer(images.truth);
    if($("overlay").checked&&mode==="capture")layer(images.overlay);
  }
  if($("overlay").checked){
    if(!dirty)box(settings.roi,"#4feaff",true);
    if(images&&["capture","difference"].includes(mode)){
      active().report.regions.forEach((r,i)=>{
        box(r,"#ffb32d");
        if(i>40)return;
        const left=tx+r.x*zoom,top=ty+r.y*zoom-19;
        ctx.fillStyle="#ffb32d";ctx.fillRect(left,top,27,19);
        ctx.fillStyle="#122536";ctx.font="bold 12px system-ui";ctx.fillText("#"+(i+1),left+2,top+14);
      });
    }
  }
  if(drag&&tool==="roi")box(rectangle(drag),"#50fff2");
  const ln=tool==="measure"&&drag?drag:line;
  if(ln){
    ctx.beginPath();ctx.moveTo(tx+zoom*ln.x,ty+zoom*ln.y);
    ctx.lineTo(tx+zoom*ln.u,ty+zoom*ln.v);
    ctx.strokeStyle="#fff";ctx.lineWidth=4;ctx.stroke();ctx.lineWidth=2;ctx.strokeStyle="#0266ec";ctx.stroke();
  }
  $("calibration").hidden=!line||!!drag;
  $("ruler").hidden=!ln;
  if(ln){
    const px=Math.hypot(ln.u-ln.x,ln.v-ln.y);
    $("ruler").textContent="Distance · "+fmt(px)+" px"+(scale()&&!dirty?" / "+distance(px):" · Set px/mm using a known dimension");
    const remove=node("button","  Clear line","text");
    remove.onclick=()=>{line=null;draw();};$("ruler").append("  ",remove);
  }
  $("zoom").textContent=Math.round(zoom*100)+"%";
  $("legend").replaceChildren(node("span","Inspection ROI","cyan"));
  if(mode==="truth")$("legend").append(node("span","VisA annotation","pink"));
  else if(mode!=="reference")$("legend").append(node("span",mode==="difference"?"Difference intensity":"Candidate","amber"));
}
function setMode(value){
  mode=value;
  if(reference)$("frame").textContent=dirty||mode==="reference"?"Reference · "+reference.name:active().name;
  for(const b of $("modes").children)b.setAttribute("aria-pressed",String(b.dataset.mode===mode));
  draw();
}
function setTool(value){
  tool=value;drag=null;
  for(const id of ["roi","measure"])$(id).setAttribute("aria-pressed",String(tool===id));
  canvas.classList.toggle("draw",tool!=="pan");
}
function point(e){
  return [Math.max(0,Math.min(width()-1,Math.floor((e.offsetX-tx)/zoom))),
          Math.max(0,Math.min(height()-1,Math.floor((e.offsetY-ty)/zoom)))];
}
function rectangle(l){
  return {x:Math.min(l.x,l.u),y:Math.min(l.y,l.v),width:Math.abs(l.u-l.x)+1,height:Math.abs(l.v-l.y)+1};
}
canvas.onpointerdown=e=>{
  if(!reference||drag||(!images&&!dirty&&mode!=="reference"))return;
  canvas.setPointerCapture(e.pointerId);
  const [x,y]=point(e);
  drag={x,y,u:x,v:y,left:e.offsetX-tx,top:e.offsetY-ty,id:e.pointerId};
};
canvas.onpointermove=e=>{
  if(!reference)return;
  const [x,y]=point(e);
  $("coords").textContent="X "+x+" · Y "+y;
  if(!drag||drag.id!==e.pointerId)return;
  if(tool==="pan"){tx=e.offsetX-drag.left;ty=e.offsetY-drag.top;}
  drag.u=x;drag.v=y;draw();
};
canvas.onpointerup=e=>{
  if(!drag||drag.id!==e.pointerId)return;
  const selection=drag;drag=null;
  if(tool==="roi"){
    const roi=rectangle(selection);
    if(roi.width>=8&&roi.height>=8){
      setSettings({...readSettings(),roi});invalidate();
    }else notice("Draw a region at least 8 × 8 pixels.");
  }else if(tool==="measure")line=selection;
  setTool("pan");draw();
};
canvas.onpointercancel=()=>{drag=null;draw();};
canvas.addEventListener("wheel",e=>{e.preventDefault();magnify(e.deltaY<0?1.18:1/1.18,e.offsetX,e.offsetY);},{passive:false});
new ResizeObserver(fit).observe(canvas);
$("fit").onclick=fit;$("plus").onclick=()=>magnify(1.4);$("minus").onclick=()=>magnify(1/1.4);
$("overlay").onchange=draw;
for(const id of ["roi","measure"])$(id).onclick=()=>setTool(tool===id?"pan":id);
for(const b of $("modes").children)b.onclick=()=>setMode(b.dataset.mode);
$("settings").oninput=invalidate;
$("settings").addEventListener("invalid",()=>{$("bounds").open=true;},true);
$("settings").onsubmit=e=>{e.preventDefault();run();};
$("reset").onclick=()=>{if(reference){setSettings(defaults);invalidate();run();}};
$("batch").onclick=()=>{
  if(computing){stop();$("busy").hidden=true;notice("Batch stopped. Pending captures have no decision.");render();}
  else run(true);
};
$("example").onclick=()=>location.reload();
$("import").onclick=()=>$("importer").showModal();
$("cancel").onclick=()=>$("importer").close();
$("files").onsubmit=async e=>{
  e.preventDefault();
  const uploads=[];
  $("fileError").textContent="";$("load").disabled=true;
  try{
    const ref=$("reference").files[0],files=Array.from($("captures").files);
    if(!files.length||files.length>50)throw new Error("Select 1 to 50 captures.");
    if(new Set(files.map(f=>f.name)).size!==files.length)throw new Error("Use unique capture filenames.");
    for(const file of [ref,...files]){
      const sig=new Uint8Array(await file.slice(0,4).arrayBuffer());
      if(!((sig[0]===255&&sig[1]===216&&sig[2]===255)||(sig[0]===137&&sig[1]===80&&sig[2]===78&&sig[3]===71)))
        throw new Error("Expected JPEG or PNG · "+file.name);
      uploads.push({file,url:URL.createObjectURL(file),name:file.name});
    }
    const [first,...rest]=uploads;
    await session(first,rest,false);
    $("importer").close();
  }catch(err){
    for(const upload of uploads)URL.revokeObjectURL(upload.url);
    $("fileError").textContent=err.message;
  }finally{$("load").disabled=false;}
};
$("calibration").onsubmit=e=>{
  e.preventDefault();
  if(!line)return;
  const ratio=Math.hypot(line.u-line.x,line.v-line.y)/$("known").valueAsNumber;
  if(!Number.isFinite(ratio)||ratio<.001||ratio>1000000){notice("Check line endpoints and known length.");return;}
  $("scale").value=Number(ratio.toPrecision(9));
  invalidate();
  run();
};
function preset() {
  return {engine:ENGINE,scope:"offline review only",reference:reference.name,
    referenceSha256:reference.hash,width:width(),height:height(),settings};
}
$("save").onclick=()=>{
  if(!reference||dirty){notice("Run the current settings before saving.");return;}
  download(new Blob([JSON.stringify(preset(),null,2)],{type:"application/json"}),"openinspect-settings.json");
};
$("restore").onclick=()=>{if(reference)$("preset").click();};
$("preset").onchange=async e=>{
  const file=e.target.files[0];
  e.target.value="";
  if(!file)return;
  try{
    if(file.size>2000000)throw new Error("Expected a small JSON file.");
    const cfg=JSON.parse(await file.text());
    if(cfg.engine!==ENGINE||cfg.referenceSha256!==reference.hash||cfg.width!==width()||cfg.height!==height())
      throw new Error("Settings belong to a different reference or engine.");
    const s=cfg.settings,r=s.roi;
    if(typeof s.allowHalfTurn!=="boolean"||![s.threshold,s.radius,s.minimum,r.x,r.y,r.width,r.height].every(Number.isInteger)||
      s.threshold<1||s.threshold>254||s.minimum<1||s.minimum>r.width*r.height||
      s.radius<0||s.radius>12||r.x<0||r.y<0||r.width<8||r.height<8||
      r.x+r.width>width()||r.y+r.height>height()||
      !(s.scale===null||Number.isFinite(s.scale)&&s.scale>=.001&&s.scale<=1000000))
      throw new Error("Invalid settings or region.");
    setSettings(s);invalidate();run();
  }catch(err){notice("Load failed. "+err.message);}
};
function download(blob,name){
  const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download=name;a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),30000);
}
$("export").onclick=()=>{
  if(!reference||dirty||computing){notice("Apply settings and finish or stop the batch before exporting.");return;}
  $("coverage").textContent=items.filter(i=>i.report).length+" of "+items.length+" inspected. Pending captures are recorded explicitly.";
  $("png").disabled=!images;
  $("downloads").showModal();
};
$("close").onclick=()=>$("downloads").close();
$("json").onclick=()=>{
  const report={...preset(),exported:new Date().toISOString(),
    records:items.map(i=>({name:i.name,sha256:i.hash??null,label:i.label??null,...(i.report??{status:"PENDING"})}))};
  download(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}),"inspection.json");
};
$("csv").onclick=()=>{
  const rows=[["image","status","error","regions","changed_px","correlation","read_inspect_ms","label","mask_iou"]];
  for(const i of items){
    const r=i.report;
    rows.push([i.name,r?.status||"PENDING",r?.error,r?.regions?.length,r?.predicted,r?.pose?.quality,r?.ms,i.label,r?.overlap?.iou]);
  }
  const quote=value=>{
    let s=String(value??"");
    if(/^\s*[=+@-]/.test(s))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  download(new Blob([rows.map(row=>row.map(quote).join(",")).join("\r\n")],{type:"text/csv"}),"inspection.csv");
};
$("png").onclick=()=>canvas.toBlob(blob=>download(blob,"viewport.png"));
sample();
