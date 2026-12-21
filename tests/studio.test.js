"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const {inspect,components} = require("../docs/studio/engine.js");

const settings = {threshold:40, minimum:40, radius:2,
  roi:{x:40,y:40,width:220,height:160}};

function frame(width=320,height=240,value=55) {
  const data=new Uint8ClampedArray(width*height*4);
  for(let i=0;i<data.length;i+=4){
    data[i]=data[i+1]=data[i+2]=value;
    data[i+3]=255;
  }
  return {width,height,data};
}

function patch(im,x,y,w,h,value){
  for(let v=y;v<y+h;v++)for(let u=x;u<x+w;u++){
    const offset=4*(v*im.width+u);
    im.data.fill(value,offset,offset+3);
  }
}

function board(dx=0,dy=0){
  const im=frame();
  for(const [x,y,w,h,value] of [
    [49,55,65,24,219],[146,45,42,147,153],[201,132,30,52,199],
    [83,103,34,66,250],[47,180,30,21,105],[203,54,68,22,180],
  ]) patch(im,x+dx,y+dy,w,h,value);
  return im;
}

test("rigid alignment, region isolation and annotation independence",()=>{
  const ref=board(),capture=board(7,-4);
  const good=inspect(ref,capture,settings);
  assert.equal(good.status,"CLEAR");
  assert.equal(good.pose.dx,7);
  assert.equal(good.pose.dy,-4);
  patch(capture,125,83,20,14,240);
  const defect=inspect(ref,capture,settings);
  assert.equal(defect.status,"REVIEW");
  const mask=frame(320,240,0);
  patch(mask,125,83,20,14,1);
  const annotated=inspect(ref,capture,settings,mask);
  assert.deepEqual(annotated.regions,defect.regions);
  assert.ok(annotated.overlap.iou>.45);
  assert.equal(inspect(ref,capture,{...settings,roi:{x:45,y:45,width:50,height:50}}).status,"CLEAR");
});

test("half-turns require explicit permission",()=>{
  const im=board(), flipped=frame();
  const src=new Uint32Array(im.data.buffer);
  new Uint32Array(flipped.data.buffer).set(src.reverse());
  assert.throws(()=>inspect(board(),flipped,settings));
  const result=inspect(board(),flipped,{...settings,allowHalfTurn:true});
  assert.equal(result.status,"CLEAR");
  assert.equal(result.pose.orientation,180);
});

test("unusable inputs and unseen ROI pixels fail closed",()=>{
  for(const invalid of [frame(),frame(320,240,0),frame(320,240,255),frame(260,230)]){
    assert.throws(()=>inspect(board(),invalid,settings));
  }
  assert.throws(()=>inspect(board(),board(7,0),{...settings,roi:{x:0,y:0,width:320,height:240}}),/clips/);
  assert.throws(()=>inspect(board(),board(),{...settings,threshold:NaN}),/Invalid/);
});

test("threshold is strict and area inclusive with diagonal connectivity",()=>{
  const pixels=Uint8Array.of(40,0,99,0,0,0,0,0,41,0,0,0,0,51,0,0);
  const out=components(pixels,4,4,40,2);
  assert.equal(out.regions.length,1);
  assert.equal(out.regions[0].area,2);
  assert.equal(out.accepted[0],0);
  assert.equal(out.accepted[2],1);
  assert.equal(out.accepted[13],2);
});
