import{c as m}from"./index-Dz8mvPdd.js";/**
 * @license lucide-react v1.11.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const w=[["path",{d:"M12 7v14",key:"1akyts"}],["path",{d:"M3 18a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h5a4 4 0 0 1 4 4 4 4 0 0 1 4-4h5a1 1 0 0 1 1 1v13a1 1 0 0 1-1 1h-6a3 3 0 0 0-3 3 3 3 0 0 0-3-3z",key:"ruj8y"}]],u=m("book-open",w),r=10*1024*1024;async function y(t,o=4096){try{return await d(t,o)}catch(e){if(t.size<=r)return t;throw e}}async function d(t,o){const e=await createImageBitmap(t),c=Math.min(1,o/Math.max(e.width,e.height));if(c===1&&t.size<=r)return e.close(),t;const n=document.createElement("canvas");n.width=Math.round(e.width*c),n.height=Math.round(e.height*c),n.getContext("2d").drawImage(e,0,0,n.width,n.height),e.close();const i=s=>new Promise(p=>n.toBlob(p,s,.9));let a=await i("image/webp");if((!a||a.type!=="image/webp")&&(a=await i("image/jpeg")),!a)return t;const h=a.type==="image/webp"?"webp":"jpg";return new File([a],t.name.replace(/\.[^.]+$/,"")+"."+h,{type:a.type})}export{u as B,y as d};
