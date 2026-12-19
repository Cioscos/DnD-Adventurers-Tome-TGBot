import{B as c}from"./downscaleImage-B2rEvJxj.js";import{G as p,S as i}from"./shield-BKRnX-dM.js";import{c as s}from"./index-ERS7R_zV.js";import{U as d}from"./duration-qIylWPib.js";/**
 * @license lucide-react v1.11.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const l=[["path",{d:"M10 5V3",key:"1y54qe"}],["path",{d:"M14 5V3",key:"m6isi"}],["path",{d:"M15 21v-3a3 3 0 0 0-6 0v3",key:"lbp5hj"}],["path",{d:"M18 3v8",key:"2ollhf"}],["path",{d:"M18 5H6",key:"98imr9"}],["path",{d:"M22 11H2",key:"1lmjae"}],["path",{d:"M22 9v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V9",key:"1rly83"}],["path",{d:"M6 3v8",key:"csox7g"}]],h=s("castle",l);/**
 * @license lucide-react v1.11.0 - ISC
 *
 * This source code is licensed under the ISC license.
 * See the LICENSE file in the root directory of this source tree.
 */const m=[["path",{d:"M19 17V5a2 2 0 0 0-2-2H4",key:"zz82l3"}],["path",{d:"M8 21h12a2 2 0 0 0 2-2v-1a1 1 0 0 0-1-1H11a1 1 0 0 0-1 1v1a2 2 0 1 1-4 0V5a2 2 0 1 0-4 0v2a1 1 0 0 0 1 1h3",key:"1ph1d7"}]],y=s("scroll",m),v={npc:d,organization:i,place:h,quest:y,loot:p,lore:c},u=(e,t)=>e.entry.title.localeCompare(t.entry.title);function g(e){const t=new Map;for(const o of e)o.kind==="place"&&t.set(o.id,{entry:o,children:[]});const a=[];for(const o of t.values()){const r=o.entry.parent_id==null?void 0:t.get(o.entry.parent_id);(r?r.children:a).push(o)}const n=o=>{o.sort(u),o.forEach(r=>n(r.children))};return n(a),a}const H=(e,t)=>e.from_id===t.id?e.to_id:e.from_id;function N(e,t,a){var n;return e==null?a("campaign.compendium.party"):((n=t.get(e))==null?void 0:n.title)??"?"}function V(e){return Math.max(0,...e.map(t=>t.quest_number??0))+1}export{h as C,v as K,y as S,N as e,V as n,H as o,g as p};
