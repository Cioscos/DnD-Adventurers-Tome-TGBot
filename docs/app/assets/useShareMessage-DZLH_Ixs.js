import{c as o,u as t,a as i,h as s,s as u,b as y}from"./index-B6tMHzl2.js";/**
 * @license lucide-react v1.11.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const x=[["circle",{cx:"18",cy:"5",r:"3",key:"gq8acd"}],["circle",{cx:"6",cy:"12",r:"3",key:"w7nqdw"}],["circle",{cx:"18",cy:"19",r:"3",key:"1xt0gg"}],["line",{x1:"8.59",x2:"15.42",y1:"13.51",y2:"17.49",key:"47mynk"}],["line",{x1:"15.41",x2:"8.59",y1:"6.51",y2:"10.49",key:"1n3mei"}]],h=o("share-2",x);function l(r){const a=y(),{t:c}=t();return i({mutationFn:async e=>{const{prepared_message_id:n}=await r(e);return u(n)},onSuccess:e=>{e&&s.success()},onError:()=>{s.error(),a.error(c("share.error"))}})}export{h as S,l as u};
