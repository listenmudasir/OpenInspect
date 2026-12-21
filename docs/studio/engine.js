// Pixel coordinates are always in the reference frame. The fitted transform
// maps them into the capture, including for independent mask evaluation.
"use strict";

function requireValid(condition, message) {
  if (!condition) throw new Error(message);
}

function gray(frame) {
  const pixels = frame.data;
  const out = new Uint8Array(pixels.length / 4);
  let sum = 0, square = 0;
  for (let i = 0; i < out.length; i++) {
    const j = 4 * i;
    requireValid(pixels[j + 3] === 255, "Use an opaque image");
    const v = (77 * pixels[j] + 150 * pixels[j+1] + 29 * pixels[j+2]) >> 8;
    out[i] = v;
    sum += v;
    square += v * v;
  }
  const mean = sum / out.length;
  requireValid(mean > 8 && mean < 247 && square / out.length - mean ** 2 > 36,
    "Exposure or contrast too low for inspection");
  return out;
}

// 5 x 5 box average with clamped borders, in two linear passes.
function smooth(src, w, h) {
  const tmp = new Uint16Array(src.length), dst = new Uint8Array(src.length);
  for (let y=0; y<h; y++) {
    const a=y*w;
    let sum=3*src[a]+src[a+1]+src[a+2];
    for (let x=0; x<w; x++) {
      tmp[a+x]=sum;
      sum+=src[a+Math.min(w-1,x+3)]-src[a+Math.max(0,x-2)];
    }
  }
  for (let x=0; x<w; x++) {
    let sum=3*tmp[x]+tmp[x+w]+tmp[x+2*w];
    for (let y=0; y<h; y++) {
      dst[y*w+x]=Math.round(sum/25);
      sum+=tmp[x+w*Math.min(h-1,y+3)]-tmp[x+w*Math.max(0,y-2)];
    }
  }
  return dst;
}

function matrix(w,h,dx,dy,degrees) {
  const a=degrees*Math.PI/180, c=Math.cos(a), s=Math.sin(a);
  return [c,s,-s,c,dx+((1-c)*(w-1)+s*(h-1))/2,dy+((1-c)*(h-1)-s*(w-1))/2];
}

function register(ref,cap,w,h,allowHalfTurn=false) {
  // Search on a fixed interior grid. A second, denser grid refines pose.
  function grid(n) {
    const samples=[];
    const step=Math.max(2,Math.round(Math.sqrt(w*h/n)));
    for(let y=Math.ceil(.16*h); y<h*.84; y+=step)
      for(let x=Math.ceil(.16*w); x<w*.84; x+=step)
        samples.push(x,y,ref[y*w+x]);
    return samples;
  }
  function score(points,dx,dy,angle) {
    const [a,b,c,d,e,f]=matrix(w,h,dx,dy,angle);
    let n=0,u=0,v=0,uv=0,uu=0,vv=0;
    for(let i=0;i<points.length;i+=3) {
      const x=points[i],y=points[i+1],left=points[i+2];
      const xx=Math.round(a*x+c*y+e), yy=Math.round(b*x+d*y+f);
      if(xx<0||yy<0||xx>=w||yy>=h) return -1;
      const right=cap[yy*w+xx];
      n++;u+=left;v+=right;uv+=left*right;uu+=left*left;vv+=right*right;
    }
    const varU=n*uu-u*u, varV=n*vv-v*v;
    if(Math.min(varU,varV)<n*n*25)return -1;
    return (n*uv-u*v)/Math.sqrt(varU*varV);
  }
  const coarse=grid(2400), fine=grid(18000);
  const step=Math.max(2,Math.round(Math.min(w,h)/130));
  const nx=Math.max(2,Math.floor(.09*w/step)), ny=Math.max(2,Math.floor(.09*h/step));
  const poses=[];
  for (const angle of allowHalfTurn?[0,180]:[0]) {
    for (let y=-ny;y<=ny;y++) for (let x=-nx;x<=nx;x++)
      poses.push({dx:x*step,dy:y*step,angle,quality:score(coarse,x*step,y*step,angle)});
  }
  poses.sort((a,b)=>b.quality-a.quality);
  let pose=poses[0];
  const orientation=pose.angle;
  const rival=poses.find(p=>p.angle!==orientation||Math.hypot(p.dx-pose.dx,p.dy-pose.dy)>step*3);
  requireValid(!rival||pose.quality-rival.quality>.015,"Ambiguous alignment · repeated texture");
  function refine(stride,radius,angleStep,angles,points) {
    const start=pose;
    let best=-Infinity;
    for(let t=-angles;t<=angles;t++) for(let i=-radius;i<=radius;i++) for(let j=-radius;j<=radius;j++){
      const dx=start.dx+i*stride,dy=start.dy+j*stride,angle=start.angle+t*angleStep;
      const quality=score(points,dx,dy,angle);
      if(quality>best){ best=quality; pose={dx,dy,angle,quality}; }
    }
  }
  refine(Math.ceil(step/2),2,1,4,coarse);
  refine(Math.max(1,Math.ceil(step/4)),2,.25,3,fine);
  refine(1,Math.ceil(step/8)+1,.1,2,fine);
  requireValid(pose.quality>=.76,"Weak alignment · correlation "+pose.quality.toFixed(3));
  requireValid(Math.abs(pose.angle-orientation)<4 && Math.abs(pose.dx)<nx*step && Math.abs(pose.dy)<ny*step,
    "Alignment outside search limits");
  return {...pose,orientation,matrix:matrix(w,h,pose.dx,pose.dy,pose.angle)};
}

// Separable square local envelope. The tolerance is a spatial radius in pixels.
function envelope(ref,w,h,r) {
  if (!r) return [ref,ref];
  const low=new Uint8Array(ref.length),high=new Uint8Array(ref.length);
  const a=new Uint8Array(ref.length),b=new Uint8Array(ref.length);
  for(let i=0;i<ref.length;i++){
    const x=i%w;
    let l=255,u=0;
    for(let k=i-Math.min(x,r);k<=i+Math.min(r,w-x-1);k++){
      l=Math.min(l,ref[k]);u=Math.max(u,ref[k]);
    }
    a[i]=l;b[i]=u;
  }
  for(let i=0;i<ref.length;i++){
    let l=255,u=0;
    for(let k=i-r*w;k<=i+r*w;k+=w){
      if(k<0||k>=ref.length)continue;
      l=Math.min(l,a[k]);u=Math.max(u,b[k]);
    }
    low[i]=l;high[i]=u;
  }
  return [low,high];
}

function components(response,w,h,threshold,minimum) {
  const accepted=new Uint8Array(response.length);
  const queue=new Int32Array(response.length);
  const regions=[];
  for(let i=0;i<response.length;i++){
    if(accepted[i]||response[i]<=threshold)continue;
    let head=0,tail=1,left=w,top=h,right=0,bottom=0,peak=i;
    queue[0]=i;accepted[i]=1;
    while(head<tail){
      const index=queue[head++],x=index%w,y=Math.floor(index/w);
      left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y);
      if(response[index]>response[peak])peak=index;
      for(let yy=Math.max(0,y-1);yy<=Math.min(h-1,y+1);yy++)
        for(let xx=Math.max(0,x-1);xx<=Math.min(w-1,x+1);xx++){
          const k=yy*w+xx;
          if(!accepted[k]&&response[k]>threshold){queue[tail++]=k;accepted[k]=1;}
        }
    }
    if(tail<minimum) continue;
    for(let j=0;j<tail;j++)accepted[queue[j]]=2;
    regions.push({x:left,y:top,width:right-left+1,height:bottom-top+1,area:tail,
      peak:response[peak],peakX:peak%w,peakY:Math.floor(peak/w)});
    requireValid(regions.length<=2000,"Too many regions · check alignment and sensitivity");
  }
  return {regions:regions.sort((a,b)=>b.area-a.area),accepted};
}

function inspect(reference,capture,settings,mask) {
  const {width:w,height:h}=reference;
  const {roi,threshold,minimum,radius}=settings;
  requireValid(w===capture.width&&h===capture.height,"Capture size differs from reference");
  requireValid(w>=96&&h>=96&&w*h<=8000000,"Use 96 px or more per side and at most 8 MP");
  requireValid([roi.x,roi.y,roi.width,roi.height,threshold,minimum,radius].every(Number.isInteger) &&
    roi.x>=0&&roi.y>=0&&roi.width>=8&&roi.height>=8&&roi.x+roi.width<=w&&roi.y+roi.height<=h&&
    threshold>=1&&threshold<=254&&minimum>=1&&minimum<=roi.width*roi.height&&radius>=0&&radius<=12,
    "Invalid inspection region or limits");
  const ref=smooth(gray(reference),w,h),cap=smooth(gray(capture),w,h);
  const pose=register(ref,cap,w,h,settings.allowHalfTurn===true);
  const [a,b,c,d,e,f]=pose.matrix;
  const [lo,hi]=envelope(ref,w,h,radius);
  const response=new Uint8Array(w*h);
  for(let y=roi.y;y<roi.y+roi.height;y++)for(let x=roi.x;x<roi.x+roi.width;x++){
    const xx=Math.round(a*x+c*y+e),yy=Math.round(b*x+d*y+f);
    if(xx<0||yy<0||xx>=w||yy>=h)throw new Error("Pose clips the ROI · draw a smaller region");
    const val=cap[yy*w+xx], i=y*w+x;
    response[i]=Math.max(0,lo[i]-val,val-hi[i]);
  }
  const {regions,accepted}=components(response,w,h,threshold,minimum);
  const status=regions.length?"REVIEW":"CLEAR";
  // Read independent annotation only after the decision has been made.
  const annotation=new Uint8Array(w*h);
  let intersection=0,truth=0,predicted=0;
  if(mask){
    requireValid(mask.width===w&&mask.height===h,"Annotation size mismatch");
    for(let y=0;y<h;y++)for(let x=0;x<w;x++){
      const xx=Math.round(a*x+c*y+e),yy=Math.round(b*x+d*y+f),i=y*w+x;
      if(xx<0||yy<0||xx>=w||yy>=h)continue;
      if(mask.data[4*(yy*w+xx)]>0){annotation[i]=1;truth++;if(accepted[i]===2)intersection++;}
    }
  }
  for(const r of regions)predicted+=r.area;
  return {status,pose,regions,predicted,response,accepted,annotation,
    overlap:mask?{intersection,truth,iou:intersection/Math.max(1,truth+predicted-intersection)}:null};
}

if(typeof self!=="undefined" && typeof document==="undefined"){
  self.onmessage=({data})=>{
    try {
      const result=inspect(data.reference,data.capture,data.settings,data.mask);
      self.postMessage(result,[result.response.buffer,result.accepted.buffer,result.annotation.buffer]);
    } catch(e){self.postMessage({status:"ERROR",error:e.message});}
  };
}
if(typeof module!=="undefined")module.exports={inspect,components};
