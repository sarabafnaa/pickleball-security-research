#!/usr/bin/env python3
"""Experiment 2: one file for each person who decides link rule 4, and the combination of the answers.

Follows section 4 of the preregistration and changes no rule. Needs Python 3.9 or later.
Only people decide. The scripts write no answer, and exp2.py refuses a file with AI ratings.

  make       labeller-1.html, labeller-2.html and, only if needed, labeller-3.html, from
             data/exp2/rule4_candidates.csv and the cards. Every statement goes to two people.
             Labeller 2 gets all of them. Labeller 1, the author, gets those about pairs that AI
             did not rate in Experiment 1. Labeller 3 gets the others (Amendment 4, D.2).
             Each is one offline page with instructions, statements, cards and declaration.
             It holds no suggested answer. "Save my answers" locks the answers and shows their
             SHA-256 as a code. A second button downloads the file to hand in, always the same one.
  receive    Keep one saved file unchanged, with its SHA-256 and the time. Shows no answer. With --code
             it refuses a file that differs from the code sent when the answers were locked. A file of a
             labeller 3 who is not eligible is kept as a record, but not accepted. The
             author's file (labeller 1) must come first: the author can open the project folder,
             so the others hand in theirs only afterwards. A received file is never replaced.
  follow-up  Only if somebody added a statement that the list had missed: two short pages with
             the added statements, for two people each, without saying who added what. No answer is read.
  combine    Refuses to start until every file is in. Then checks the declarations and compares
             the first answers. If some differ, write one page for each two people, which both fill in together:
             discussion-12.html for labellers 1 and 2, discussion-23.html for 2 and 3. When every statement is
             settled, write rule4_decisions.csv.

The saved files are encoded as text, so that nobody reads an answer by accident. This is not
encryption. combine stops if a declaration shows that a labeller was not independent, or if a
file belongs to another list of statements.
"""

import argparse
import base64
import csv
import datetime
import html
import json
import re
import sys
from pathlib import Path

import exp1
from repro import Stop, csv_bytes, json_bytes, sha256, write_file

ANSWERS = ("yes", "no")
KNOWS = ("I do not know who it is", "I have guessed who it is", "I know who it is")
PEOPLE = (1, 2, 3)
TALKS = {12: (1, 2), 23: (3, 2)}  # discussion pages, each for the two people who decided the statements
MARK = "SAVED ANSWERS, LINK RULE 4, EXPERIMENT 2. Please do not open or change this file, only send it.\n"

RULE = [  # section 4, word for word
    "**Stated relationship.** One repository’s name or card text says that it mirrors, converts or fine-tunes the other. An exact match in the card’s `base_model` field is a signal for review only and never links two repositories by itself. After such a match, a link still needs name or card evidence that one mirrors, converts or fine-tunes the other. Two repositories that only share a base model outside the test case are not linked. This rule does not apply to the Transformers settings case, where shared base models are nearly universal.",
    "**Deciding rule 4.** The script lists every name or card statement that mentions another repository of the test case, and every exact `base_model` match, in `pilot/data/rule4_candidates.csv`. A yes on a `base_model` row is accepted only with a yes on a card or name statement for the same two repositories. The two labellers may add statements the list missed. Each then decides yes or no for every statement, the second independently and without seeing the first’s decisions. A link needs the agreement of both. If their independent decisions differ, they discuss the evidence and record the outcome. The final decision is the one both then agree on. If they still disagree, they record it as `unresolved` and no link is made. Both original decisions are kept, and the final decision is used. Every unresolved pair is listed in the results summary, with whether the two share a group for another reason. Leaving a pair unlinked could leak information if it is really a copy, so section 5 adds a sensitivity check. The script stops while a statement has no final decision or a disagreement has no recorded resolution. The evidence must be the exact words of the card, name or `base_model` field. Neither labeller looks at imports. The decisions are kept in `pilot/data/rule4_decisions.csv`.",
]

# (key, question, answers offered or None for free text, the answer that stops the comparison)
DECLARATION = [
    ("name", "Your name", None, None),
    ("relationship", "Your relationship to Sara Bafna, the author, and, if you know who it is, to the other labeller", None, None),
    ("author", "Are you an author of this study?", ANSWERS, None),
    ("read_project", "Had you read any GitHub page or project file of this study before finishing, apart from this page and its instructions?", ANSWERS, None),
    ("read_before", "Name every GitHub page, project file or project message that you had read. If none, write none", None, None),
    ("experiment_1", "Had you seen results or groupings (publisher groups) of Experiment 1, the earlier part of this study?", ANSWERS, None),
    ("saw_ai", "Had you ever seen an AI answer about any of these pairs of models, also in an earlier part of the study?", ANSWERS, "yes"),
    ("used_ai", "Did you use AI for your answers?", ANSWERS, "yes"),
    ("saw_other", "Had you seen the other person's answers, or discussed a statement with anyone?", ANSWERS, "yes"),
    ("knows_other", "Do you know who the other labeller is, or have you guessed?", KNOWS, None),
    ("saw_data", "Had you seen groupings (publisher groups), data (imports) or results (coverage) of the models of Experiment 2, the current part of this study?", ANSWERS, "yes"),
    ("publish", "May your name and role be published with the study?", ANSWERS, None),
    ("details", "Details on any yes above, or anything else we should know. If nothing, write none", None, None),
]

# Set by the author for labeller 3 only, beyond Amendment 4, D.3 (Script Correction 3). For labellers 1 and 2 the answer is
# recorded without a stop.
ONLY_LABELLER_3 = {"read_project": "yes"}


def stop_answer(who, question):
    """The answer to this question that ends the comparison for this labeller, or None."""
    return question[3] or (ONLY_LABELLER_3.get(question[0]) if who == 3 else None)


def is_ineligible(answers):
    """Labeller 3 said that they had read this study's GitHub pages or project files."""
    return answers["labeller"] == 3 and (bool(answers.get("ineligible")) or any(
        answers["declaration"].get(key) == value for key, value in ONLY_LABELLER_3.items()))


INSTRUCTIONS = """<h1>Do these model pages say that one model comes from another?</h1>
<p>For a study by Sara Bafna on how safely AI model files can be opened. You are labeller @@WHO@@. Each question is also answered by another person, separately.</p>
<p class="q">The question is always the same: does the name or card text of model A say that A mirrors, converts or fine-tunes model B?</p>
<ul><li><b>Mirrors</b>: A is a copy of B.</li><li><b>Converts</b>: A holds B in another file format.</li><li><b>Fine-tunes</b>: A was made by training B further.</li></ul>
<ol>
<li>Read the quoted words. Open the card of A if you need the context.</li>
<li>Choose yes or no, copy the deciding words, and write one short reason. If the words do not settle it, choose the better supported answer and tick “wording unclear”. If a quotation could be about several models, tick yes for each one that fits, and then confirm no for the others.</li>
@@MISSED@@<li>Answer the short questions about yourself at the end.</li>
<li>Press <b>Save my answers</b>. The page asks once more and then locks your answers: you cannot change them any more. Saving sends nothing. The page then shows a code that belongs to exactly these answers.</li>
<li>@@SEND@@</li>
</ol>
<p><b>Please work alone and without AI.</b> Do not look the models up on the web, because pages change. Judge what the words say, not what you know. Naming a model family, such as “YOLOv8”, is not by itself the same as naming one particular model page.</p>
<p>Your answers stay in this browser. Nothing is sent anywhere. You can stop and go on later on the same computer. If the page ever comes up empty, reload it before you type anything. Do not open other websites in the same tab. To go on elsewhere, press “Download unfinished copy”, and open that file there with the button at the top.</p>"""
SEND = {  # the author can open the project folder, so the others wait
    1: "Press <b>Download the file to hand in</b>, and hand it in in the project chat together with the code. It is kept unchanged from then on.",
    2: "Send the code to Sara Bafna straight away. It shows nothing about your answers. Then press <b>Download the file to hand in</b> and keep that file to yourself. Send it only when Sara Bafna tells you that the first file has been handed in. Until then, please show it to nobody and do not say what you answered.",
}
MISSED_STEP = """<li>Then look through “All cards” below. If a name or card says something about another model in the list, and it is missing above, add it there. Do not answer it yet. You may get a short second page with added statements.</li>
"""

STYLE = """:root{color-scheme:light dark}body{font:16px/1.5 system-ui,sans-serif;max-width:52rem;margin:0 auto;padding:1rem}
header{position:sticky;top:0;z-index:1;background:Canvas;border-bottom:1px solid GrayText;padding:.5rem 0;display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
h1{font-size:1.5rem;line-height:1.25}h2{font-size:1.2rem;margin-top:2rem}h3{font-size:1rem;margin:0}article{border:1px solid GrayText;border-radius:.5rem;padding:1rem;margin:1rem 0}article.open{border-left:.4rem solid #b45309}
blockquote,pre{white-space:pre-wrap;overflow-wrap:anywhere;background:color-mix(in srgb,CanvasText 7%,Canvas);padding:.7rem;border-radius:.3rem;margin:.5rem 0}
pre{max-height:26rem;overflow:auto;font-size:.85rem}label{margin-right:1rem}label.w{display:block;margin:.6rem 0 0}p{overflow-wrap:anywhere}
input[type=text],textarea,select{width:100%;font:inherit;box-sizing:border-box;margin:.2rem 0 .3rem}button{font:inherit;padding:.4rem .9rem}.q{font-weight:600}.row{margin:.2rem 0}#locked,#ineligible{margin:0}code{overflow-wrap:anywhere}[hidden]{display:none!important}
#test{background:#b45309;color:#fff;padding:.4rem;font-weight:700}[role=alert]{color:#b45309;font-weight:600}"""

SHELL = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width"><title>@@TITLE@@</title><style>@@STYLE@@</style></head><body>
<header><strong>@@TITLE@@</strong><span id="count" aria-live="polite"></span><button id="save">Save my answers</button><button id="export"></button>
<label>Go on from a saved file <input type="file" id="load"></label><span id="ask" role="alert" hidden>After this you cannot change your answers. <button id="lock">Save and lock</button> <button id="back">Go back</button></span>
<p id="ineligible" role="alert" hidden>NOT ELIGIBLE. You answered that you had read a GitHub page or project file of this study. Your answers will not be used in the comparison. Please leave that answer as it is if it is true, and tell Sara Bafna. You do not need to go on.</p>
<p id="locked" hidden>Your answers are saved and locked. Nothing has been sent. The code of your answers: <code></code> <span></span></p></header>@@TEST@@
@@INTRO@@
<main id="list"></main><section id="extra"></section><section id="about"></section>
<details><summary>The registered rule, word for word</summary>@@RULE@@</details>
<script>
const D=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob("@@DATA@@"),c=>c.charCodeAt(0))));
const MARK=@@MARK@@,KEY="rule4-"+D.listing+"-"+D.labeller+"-"+D.kind;let S={answers:{},missed:[],declaration:{}};
// Chrome sometimes gives a local page an empty localStorage after a reload. window.name keeps a copy for this tab.
const disk=()=>{try{return localStorage.getItem(KEY)||""}catch(e){return""}};
const stored=()=>{try{return JSON.parse(disk()||(window.name.startsWith(KEY)?window.name.slice(KEY.length):"{}"))}catch(e){return{}}};S={...S,...stored()};
const $=i=>document.getElementById(i),el=(t,p={},...k)=>{const n=document.createElement(t);for(const[a,v]of Object.entries(p))a==="on"?n.addEventListener(v[0],v[1]):a in n?n[a]=v:n.setAttribute(a,v);n.append(...k);return n};
const filled=v=>!!(v&&v.trim()),keep=()=>{if(lockedElsewhere())return;window.name=KEY+JSON.stringify(S);try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}count()};
// Locked answers stay as they are, also after a reload and in a second tab. What counts in the end is the file kept by "receive".
const lockedElsewhere=()=>{const o=stored();if(!o.locked||S.locked)return false;S=o;draw();return true};
const TALK=D.kind==="discussion",OPTIONS=TALK?["yes","no","unresolved"]:["yes","no"];
const done=a=>a&&OPTIONS.includes(a.decision)&&filled(a.reason)&&(TALK||filled(a.deciding_words));
const answered=q=>q[0]==="read_before"&&S.declaration.read_project==="yes"&&/^\\s*none\\W*$/i.test(S.declaration.read_before||"")?false:q[2]?q[2].includes(S.declaration[q[0]]):filled(S.declaration[q[0]]);
// A quotation is shown once for each model A, with every model B that it could be about. Each statement keeps its own answer.
const put=(a,v,shared)=>{delete a.shared_no;if(v)a.decision=v;else delete a.decision;if(shared)a.shared_no={box:shared[0].id,size:shared.length}}; // shared_no: this no came from the one confirmation for a whole box
const GROUPS=[];{const at={};for(const s of D.statements){const k=TALK?s.id:JSON.stringify([s.test_case,s.repository_a,s.source,s.evidence]);if(at[k])at[k].push(s);else GROUPS.push(at[k]=[s])}}
function open(){return[...GROUPS.filter(g=>g.some(s=>!done(S.answers[s.id]))).map(g=>g[0].id),...D.declaration.filter(q=>!answered(q)).map(q=>"about-"+q[0])]}
const ineligible=()=>Object.entries(D.ineligible_if).some(([k,v])=>S.declaration[k]===v);
function count(){$("ineligible").hidden=!ineligible();const o=open(),n=GROUPS.length+D.declaration.length;for(const[s]of GROUPS)$(s.id).className=o.includes(s.id)?"open":"";for(const q of D.declaration)$("about-"+q[0]).className=o.includes("about-"+q[0])?"open":"";
 $("count").textContent=S.locked?"Locked":(n-o.length)+" of "+n+" done"+(S.missed.length?", "+S.missed.length+" added":"")}
const card=r=>{const t=D.cards[r];return el("details",{},el("summary",{},"Card of "+r),el("pre",{},t==null?"This model has no card.":t))};
const text=(name,label,get,set)=>el("label",{class:"w"},label,el("input",{type:"text",value:get()||"",on:["input",e=>{set(e.target.value);keep()}]}));
const choice=(group,values,get,set)=>values.map(v=>el("label",{},el("input",{type:"radio",name:group,value:v,checked:get()===v,on:["change",()=>{set(v);keep()}]})," "+v));
function missed(){const x=$("extra");x.replaceChildren(el("h2",{},"Statements that are missing above"),...S.missed.map((m,i)=>el("article",{},el("p",{},m.repository_a+" about "+m.repository_b),el("blockquote",{},m.evidence),el("button",{on:["click",()=>{S.missed.splice(i,1);keep();missed()}]},"Remove"))));
 const o=k=>el("select",{"aria-label":k},...D.repositories.map((r,i)=>el("option",{value:i},r[0]+": "+r[1])));const a=o("Model A"),b=o("Model B"),s=el("select",{"aria-label":"Where it stands"},...[["card","in the card text"],["name","in the name"],["base_model","in the base_model field"]].map(v=>el("option",{value:v[0]},v[1]))),t=el("textarea",{rows:3,"aria-label":"Exact words"}),m=el("p",{role:"alert"});
 x.append(el("details",{},el("summary",{},"Add a statement"),el("article",{},"Model A, which says it",a,"Model B, which it is about",b,"Where it stands",s,"The exact words, copied",t,m,el("button",{on:["click",()=>{const A=D.repositories[a.value],B=D.repositories[b.value],e=t.value.trim().split(/\\s+/).join(" ");
 const place=s.value==="name"?A[1]:s.value==="card"?(D.cards[A[1]]||"").split(/\\s+/).join(" "):(D.base_models[A[1]]||[]).join(" ");
 m.textContent=A[1]===B[1]||A[0]!==B[0]?"A and B must be different models of the same library.":!e||!place.includes(e)?"These words are not in that place. Please copy them exactly.":"";if(m.textContent)return;
 S.missed.push({test_case:A[0],repository_a:A[1],repository_b:B[1],source:s.value,evidence:e});keep();missed()}]},"Add statement"))),el("h2",{},"All cards"),...D.repositories.map(r=>card(r[1])))}
function draw(){$("list").replaceChildren(el("h2",{},GROUPS.length+(GROUPS.length<D.statements.length?" quotations with "+D.statements.length:"")+" statements"),...GROUPS.map(g=>{const s=g[0],all=g.map(x=>S.answers[x.id]||(S.answers[x.id]={})),a=all[0];const box=el("article",{id:s.id},el("h3",{},g.map(x=>x.id).filter((x,i)=>!i||i===g.length-1).join(" to ")+(g.length>2?", "+g.length+" statements":"")+" · "+s.test_case+" · from the "+(s.source==="base_model"?"base_model field":s.source)),
 el("p",{},"A: ",el("strong",{},s.repository_a),el("br"),...(g.length>1?["B: one of the "+g.length+" models below"]:["B: ",el("strong",{},s.repository_b)])),el("blockquote",{},s.evidence),card(s.repository_a));
 for(const f of s.first||[])box.append(el("p",{},"Labeller "+f.labeller+": ",el("strong",{},f.decision),". “"+f.deciding_words+"”. "+f.reason));
 const unclear=a=>el("label",{},el("input",{type:"checkbox",checked:!!a.wording_unclear,on:["change",e=>{a.wording_unclear=e.target.checked;keep()}]})," wording unclear");
 if(g.length>1){const rest=el("input",{type:"checkbox",class:"rest",checked:all.every(a=>a.decision)&&all.some(a=>a.decision==="no"),on:["change",e=>{for(const a of all)if(a.decision!=="yes")e.target.checked?put(a,"no",g):put(a);keep()}]});
  box.append(el("p",{class:"q"},"Tick every model B for which the answer is yes."),...g.map((x,i)=>el("p",{class:"row"},el("label",{},el("input",{type:"checkbox",class:"yes",checked:all[i].decision==="yes",on:["change",e=>{if(e.target.checked)put(all[i],"yes");else if(rest.checked)put(all[i],"no",g);else put(all[i]);keep()}]})," yes: "+x.repository_b),unclear(all[i]))),el("label",{class:"w"},rest," I have looked at all "+g.length+" models in this list. The answer is no for each one that is not ticked."))}
 else{box.append(...choice(s.id,OPTIONS,()=>a.decision,v=>a.decision=v));if(!TALK)box.append(unclear(a))}
 if(!TALK)box.append(text(s.id,"Deciding words (for a no, “none” is enough)",()=>a.deciding_words,v=>all.forEach(a=>a.deciding_words=v)));
 box.append(text(s.id,TALK?"How you reached this, in one sentence":"Reason, one short sentence",()=>a.reason,v=>all.forEach(a=>a.reason=v)));return box}));
 if(D.kind==="main")missed();
 if(D.declaration.length)$("about").replaceChildren(el("h2",{},"About you"),...D.declaration.map(q=>el("article",{id:"about-"+q[0]},...(q[2]?[el("p",{},q[1]),...choice("d-"+q[0],q[2],()=>S.declaration[q[0]],v=>S.declaration[q[0]]=v)]:[text(q[0],q[1],()=>S.declaration[q[0]],v=>S.declaration[q[0]]=v)]))));
 $("ask").hidden=true;$("export").textContent=S.locked?"Download the file to hand in":"Download unfinished copy";$("locked").hidden=!S.locked;
 if(S.locked){$("locked").querySelector("code").textContent=sha(content());$("locked").querySelector("span").textContent=disk().includes('"locked"')?"":"This browser cannot remember the lock. Download the file now, before you close the page."}
 if(S.locked)for(const x of document.querySelectorAll("#save,main input,#extra input,#extra select,#extra textarea,#extra button,#about input,#load"))x.disabled=true;
 count()}
const code=o=>{let b="";for(const c of new TextEncoder().encode(JSON.stringify(o)))b+=String.fromCharCode(c);return btoa(b)};
const content=()=>MARK+code({listing:D.listing,labeller:D.labeller,kind:D.kind,finished:!!S.locked,...(ineligible()?{ineligible:true}:{}),...S});
function sha(t){ // SHA-256, FIPS 180-4, written out because not every browser offers it to a local file
 const p=[],H=[],K=[];for(let n=2;K.length<64;n++)if(p.every(q=>n%q)){p.push(n);const f=x=>(x-Math.floor(x))*2**32|0;if(H.length<8)H.push(f(n**.5));K.push(f(Math.cbrt(n)))}
 const m=[...new TextEncoder().encode(t)],l=m.length*8,r=(x,n)=>x>>>n|x<<32-n;m.push(128);while(m.length%64!==56)m.push(0);for(let i=7;i>=0;i--)m.push(Math.floor(l/2**(8*i))%256);
 for(let o=0;o<m.length;o+=64){const w=[];let[a,b,c,d,e,f,g,h]=H;for(let i=0;i<64;i++){const x=w[i-15],y=w[i-2];
  w[i]=i<16?m[o+4*i]<<24|m[o+4*i+1]<<16|m[o+4*i+2]<<8|m[o+4*i+3]:w[i-16]+(r(x,7)^r(x,18)^x>>>3)+w[i-7]+(r(y,17)^r(y,19)^y>>>10)|0;
  const u=h+(r(e,6)^r(e,11)^r(e,25))+(e&f^~e&g)+K[i]+w[i]|0,v=(r(a,2)^r(a,13)^r(a,22))+(a&b^a&c^b&c)|0;h=g;g=f;f=e;e=d+u|0;d=c;c=b;b=a;a=u+v|0}
  [a,b,c,d,e,f,g,h].forEach((v,i)=>H[i]=H[i]+v|0)}
 return H.map(x=>(x>>>0).toString(16).padStart(8,"0")).join("")}
$("save").addEventListener("click",()=>{if(lockedElsewhere())return;const o=open();if(!o.length){$("ask").hidden=false;return}
 $(o[0]).scrollIntoView();$("count").textContent=o.length+" still open. Not saved as final yet."});
$("back").addEventListener("click",()=>{$("ask").hidden=true});
$("lock").addEventListener("click",()=>{if(lockedElsewhere())return;if(open().length){$("ask").hidden=true;count();return}S.locked=new Date().toISOString();keep();draw()});
$("export").addEventListener("click",()=>{lockedElsewhere();const u=URL.createObjectURL(new Blob([content()],{type:"text/plain"}));
 const l=el("a",{href:u,download:(ineligible()?"NOT-ELIGIBLE-":"")+(S.locked?"FINISHED-":"UNFINISHED-")+D.file+".txt"});document.body.append(l);l.click();l.remove()});
addEventListener("storage",lockedElsewhere);
$("load").addEventListener("change",async e=>{try{const t=await e.target.files[0].text();const o=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(t.slice(MARK.length)),c=>c.charCodeAt(0))));
 if(o.listing!==D.listing||o.labeller!==D.labeller||o.kind!==D.kind)throw 0;if(lockedElsewhere()||S.locked)return;S={answers:o.answers,missed:o.missed,declaration:o.declaration,...(o.locked?{locked:o.locked}:{})};draw();keep()}catch(x){$("count").textContent="This is not a saved file of this page."}});
draw();
</script></body></html>"""


def read_candidates(path):
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != tuple(exp1.CANDIDATE_HEADER):
            raise Stop(f"{path} does not have the registered columns")
        return [tuple(row[c] for c in exp1.CANDIDATE_HEADER) for row in reader]


def listing_hash(rows):
    return sha256(json_bytes([list(r) for r in rows]))


def numbered(rows, start=1):
    return [{"id": f"E2-{n:03d}", **dict(zip(exp1.CANDIDATE_HEADER, row))} for n, row in enumerate(rows, start)]


def readable_cards(folder, snapshot):
    """Card texts with their line breaks. load_snapshot has checked the hashes."""
    return {name: (folder / "cards" / record["card"]["file"]).read_bytes().decode("utf-8", "replace")
            for name, record in snapshot.items() if record.get("card")}


def is_for(who, row, rated):
    """Labeller 2 decides everything, labeller 3 only pairs that AI rated before, labeller 1 the rest."""
    who = TALKS[who][0] if who in TALKS else who
    return who == 2 or (tuple(sorted((row["repository_a"], row["repository_b"]))) in rated) == (who == 3)


def deciders(row, rated):
    return (3 if is_for(3, row, rated) else 1), 2


def page(rows, repositories, snapshot, who, kind="main", cards=None, start=1, first=None, test=False, rated=frozenset(),
         new=False):
    """One HTML page. kind: main, follow-up or discussion (who is a key of TALKS). The numbers of the statements are the
    same on every page. A page does not say why it holds only some of them. new: this person had no first page."""
    cards = cards if cards is not None else {n: r.get("card_text") or None for n, r in snapshot.items()}
    statements = [s for s in numbered(rows, start) if is_for(who, s, rated)]
    if who == 3:  # only the models in question
        repositories = [r for r in repositories if any(r[1] in pair for pair in rated)]
    if first:
        statements = [{**s, "first": first[s["id"]]} for s in statements if s["id"] in first]
    wanted = [name for _, name in repositories] if kind == "main" else sorted({s["repository_a"] for s in statements})
    data = {
        "listing": listing_hash(rows), "labeller": who, "kind": kind, "statements": statements,
        "file": f"discussion-{who}" if kind == "discussion" else f"labeller-{who}" + ("-second-page" if kind == "follow-up" else ""),
        "repositories": repositories if kind == "main" else [], "cards": {n: cards.get(n) for n in wanted},
        "base_models": {n: exp1.base_models(snapshot.get(n, {})) for n in wanted},
        "declaration": [] if kind == "discussion" else [q[:3] for q in DECLARATION if kind == "main" or new or stop_answer(who, q)],
        "ineligible_if": ONLY_LABELLER_3 if who == 3 else {},
    }
    intro = INSTRUCTIONS.replace("@@WHO@@", str(who)).replace("@@MISSED@@", MISSED_STEP if kind == "main" else "").replace("@@SEND@@", SEND[min(who, 2)])
    if kind == "discussion":
        intro = ("<h1>Statements on which two of you differ</h1><p>This page is only for labellers " + " and ".join(map(str, sorted(TALKS[who]))) + ". Please go through them together, without AI. Choose the answer that"
                 " you both agree on, and say in one sentence how you reached it. If you still disagree, choose “unresolved”; no"
                 " link is made then. Your first answers stay on record. Then press Save my answers, which locks this page, download the file and send it with the code.</p>")
    title = f"Discussion {who}" if kind == "discussion" else f"Labeller {who}" + (", second page" if kind == "follow-up" else "")
    paragraphs = "".join("<p>" + re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(p, quote=False)) + "</p>" for p in RULE)
    fields = {
        "TITLE": title, "STYLE": STYLE, "INTRO": intro, "RULE": paragraphs, "MARK": json.dumps(MARK),
        "TEST": '<p id="test">TEST with made-up statements. Not for real answers.</p>' if test else "",
        "DATA": base64.b64encode(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")).decode("ascii"),
    }
    return re.sub("@@([A-Z]+)@@", lambda m: fields[m.group(1)], SHELL).encode("utf-8")


def encode(answers):
    return (MARK + base64.b64encode(json.dumps(answers).encode("utf-8")).decode("ascii")).encode("ascii")


def read_answer_file(path, listing, who, kind):
    text = path.read_text(encoding="utf-8")
    if not text.startswith(MARK):
        raise Stop(f"{path.name} is not a file saved by the labelling page")
    answers = json.loads(base64.b64decode(text[len(MARK):]))
    if (answers["listing"], answers["labeller"], answers["kind"]) != (listing, who, kind):
        raise Stop(f"{path.name} belongs to another list of statements, labeller or page")
    if not answers["finished"]:
        raise Stop(f"{path.name} was saved before every question was answered")
    return answers


FROM_THEN_ON = ("NOT ELIGIBLE: labeller 3 stated only on the second page that they had read GitHub pages or project files of this "
                "study. Their first page is already in and is never replaced, so nobody can take over here. Nothing is compared. "
                "Linking waits until two independent people are available (Amendment 4, D)")


def lost_on_second_page(log):
    """Labeller 3's first page was accepted, and then the second page was refused."""
    names = {e["file"] for e in log}
    return "main-3.txt" in names and any(n.startswith("NOT-ELIGIBLE-follow-up-3-") for n in names)


def boxes(statements):
    """{id: (first id of its box, number of statements in it)}, grouped as on the page (GROUPS)."""
    found = {}
    for s in statements:
        found.setdefault((s["test_case"], s["repository_a"], s["source"], s["evidence"]), []).append(s["id"])
    return {i: (ids[0], len(ids)) for ids in found.values() for i in ids}


def check_marks(answers, statements, name):
    """Every no in a box of several statements came from its one confirmation and says so, and nothing else does."""
    shown = {} if answers["kind"] == "discussion" else boxes(statements)
    for i, a in answers["answers"].items():
        box, size = shown.get(i, ("", 1))
        if a.get("shared_no") != ({"box": box, "size": size} if a.get("decision") == "no" and size > 1 else None):
            raise Stop(f"{name}: {i} does not show correctly whether its no came from a confirmation for several models. Nothing was kept")


def receive(path, folder, listing, who, kind, author_due=True, code=None, statements=None):
    """Keep a saved file as it came. Later files of the same labeller and page are refused.
    author_due: labeller 1 has a page of this kind too, and it must come first.
    code: what the page showed when the answers were locked, if the labeller sent it before the file.
    statements: those on this page, to check the marks of shared no answers."""
    log_file = folder / "received.json"
    log = json.loads(log_file.read_text(encoding="utf-8")) if log_file.exists() else []
    answers = read_answer_file(path, listing, who, kind)
    if code is not None and "".join(code.split()).lower() != sha256(path.read_bytes()):
        raise Stop(f"{path.name} does not match the code that was sent after locking. It was changed, or saved again. Nothing was kept")
    name = f"{kind}-{who}.txt"
    if name in {e["file"] for e in log}:
        raise Stop(f"{name} was already received. It is never replaced")
    if who in (2, 3) and author_due and f"{kind}-1.txt" not in {e["file"] for e in log}:
        raise Stop("The file of labeller 1 must be in first, so that its author cannot see another person's answers")
    refused = is_ineligible(answers)
    if lost_on_second_page(log) and not refused:
        raise Stop(FROM_THEN_ON)
    if statements is not None and not refused:
        check_marks(answers, statements, path.name)
    folder.mkdir(parents=True, exist_ok=True)
    data = path.read_bytes()
    if refused:  # kept as a record under a name that combine never reads, so that another person can still hand in
        name = f"NOT-ELIGIBLE-{kind}-{who}-{sha256(data)}.txt"
    if (folder / name).exists():  # stored, but the computer stopped before it was noted
        if (folder / name).read_bytes() != data:
            raise Stop(f"{name} is already there and differs. It is never replaced")
    else:
        write_file(folder / name, data)
        (folder / name).chmod(0o444)
    if name not in {e["file"] for e in log}:
        log.append({"file": name, "accepted": not refused, "sha256": sha256(data), "matches_code_sent_before": code is not None,
                    "received_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
        write_file(log_file, json_bytes(log))
    if refused and lost_on_second_page(log):
        raise Stop(f"{FROM_THEN_ON}. The file is kept as a record ({sha256(data)})")
    if refused:
        raise Stop(f"NOT ELIGIBLE: labeller {who} had read GitHub pages or project files of this study. The file is kept as a record "
                   f"({sha256(data)}) and is never compared. Another person can still hand in as labeller {who}")
    return log[-1]


def received(folder, listing, people, kind):
    """The kept files, unchanged since they came. Stops while one is missing."""
    entries = json.loads((folder / "received.json").read_text(encoding="utf-8")) if (folder / "received.json").exists() else []
    if lost_on_second_page(entries):
        raise Stop(FROM_THEN_ON)
    log = {e["file"]: e["sha256"] for e in entries}
    missing = [w for w in people if f"{kind}-{w}.txt" not in log]
    if missing:
        what = {"main": "file", "follow-up": "second page", "discussion": "discussion page"}[kind]
        raise Stop(f"Not every {what} is in yet. Missing: labeller {', '.join(map(str, missing))}. Nothing was compared")
    for w in people:
        if sha256((folder / f"{kind}-{w}.txt").read_bytes()) != log[f"{kind}-{w}.txt"]:
            raise Stop(f"{kind}-{w}.txt changed after it was received")
    return [read_answer_file(folder / f"{kind}-{w}.txt", listing, w, kind) for w in people]


def check_independence(files):
    """Section 4 and Amendment 4, D. The answers of a labeller who was not independent are not used.
    The comparison then stops, and linking waits for two independent people. No AI takes over, and the
    author never decides a pair that AI rated before."""
    had_first_page = {a["labeller"] for a in files if a["kind"] == "main"}
    for answers in files:
        for entry in DECLARATION:
            (key, question, offered, _), stops = entry, stop_answer(answers["labeller"], entry)
            if answers["kind"] != "main" and not stops and answers["labeller"] in had_first_page:
                continue  # a second page asks again only what can end the comparison
            given = answers["declaration"].get(key, "")
            if not given.strip() or (offered and given not in offered):
                raise Stop(f"Labeller {answers['labeller']} did not answer: {question}")
            if stops and given == stops:
                raise Stop(f"Labeller {answers['labeller']} answered {given} to: {question} The comparison stops here. "
                           "No answers were compared. Linking waits until two independent people are available (Amendment 4, D)")
    people = {a["labeller"]: a["declaration"] for a in files if a["kind"] == "main" or a["labeller"] not in had_first_page}
    if len({d["name"].strip().lower() for d in people.values()}) != len(people):
        raise Stop("The declarations must name a different person for each labeller")
    if any(d["author"] == "yes" for who, d in people.items() if who != 1):
        raise Stop("Only labeller 1 may be an author")


def merge_missed(rows, files, repositories, snapshot):
    """The added statements, sorted, without saying who added what."""
    allowed, added = {tuple(r) for r in repositories}, set()
    for answers in files:
        for m in answers["missed"]:
            row = tuple(" ".join(m[c].split()) if c == "evidence" else m[c] for c in exp1.CANDIDATE_HEADER)
            case, a, b, source, evidence = row
            if a == b or (case, a) not in allowed or (case, b) not in allowed:
                raise Stop(f"An added statement names a repository outside {case}")
            place = {"card": snapshot.get(a, {}).get("card_text") or "", "name": a,
                     "base_model": " ".join(exp1.base_models(snapshot.get(a, {})))}.get(source, "")
            if not evidence or evidence not in " ".join(place.split()):
                raise Stop(f"The words of an added statement are not in the {source} of {a}")
            added.add(row)
    return sorted(added - set(rows))


def combine(rows, given, settled, rated=frozenset()):
    """(rows for rule4_decisions.csv or None, {id: both first answers} still to discuss).
    given: {labeller: {id: answer}}. settled: {id: (final, resolution)}."""
    result, open_ones = [], {}
    for s in numbered(rows):
        two_people = deciders(s, rated)
        answers = [given.get(who, {}).get(s["id"], {}) for who in two_people]
        if any(a.get("decision") not in ANSWERS for a in answers):
            raise Stop(f"{s['id']} has no yes or no from both labellers")
        one, two = (a["decision"] for a in answers)
        final, how = (one, "") if one == two else settled.get(s["id"], ("", ""))
        if one == two and s["id"] in settled:
            raise Stop(f"{s['id']}: both first answers are the same, so it is final")
        if final not in (*ANSWERS, exp1.UNRESOLVED) or (one != two and not how.strip()):
            open_ones[s["id"]] = [{"labeller": n, **{k: a.get(k, "") for k in ("decision", "deciding_words", "reason")}}
                                  for n, a in zip(two_people, answers)]
            continue
        result.append((*(s[c] for c in exp1.CANDIDATE_HEADER), one, two, final, how))
    return (None if open_ones else result), open_ones


def counts(rows, given, rated=frozenset()):
    """What the report states about the first answers. No agreement coefficient."""
    both = [[given[who][s["id"]] for who in deciders(s, rated)] for s in numbered(rows)]
    no_answers, listed = {}, {}
    for who in PEOPLE:
        no = {i: a.get("shared_no") for i, a in sorted(given.get(who, {}).items()) if a["decision"] == "no"}
        marks = {i: m for i, m in no.items() if m}
        if no:
            no_answers[f"labeller_{who}"] = {
                "single": len(no) - len(marks), "by_one_confirmation_for_a_box": len(marks),
                "boxes_with_such_a_no": len({m["box"] for m in marks.values()}), "largest_of_them": max((m["size"] for m in marks.values()), default=0)}
            listed[f"labeller_{who}"] = [{"statement": i, **m} for i, m in marks.items()]
    pairs = [(a["decision"], b["decision"]) for a, b in both]
    return {"statements": len(pairs), "both_yes": pairs.count(("yes", "yes")), "both_no": pairs.count(("no", "no")),
            "first_answers_differ": sum(a != b for a, b in pairs),
            "wording_unclear": sum(any(a.get("wording_unclear") for a in x) for x in both),
            "no_answers": no_answers, "no_by_one_confirmation": listed,
            "no_by_one_confirmation_on_both_sides": sum(all(a.get("shared_no") for a in x) for x in both),
            "no_by_one_confirmation_against_a_yes": sum(any(a.get("shared_no") for a in x) and any(a["decision"] == "yes" for a in x) for x in both),
            "decided_by_labeller_3_instead_of_1": [s["id"] for s in numbered(rows) if is_for(3, s, rated)]}


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("make", "receive", "follow-up", "combine"))
    parser.add_argument("--pilot", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--out", type=Path, help="make, follow-up, combine: new folder for the results")
    parser.add_argument("--received", type=Path, help="receive, follow-up, combine: the folder of received files, outside the repository")
    parser.add_argument("--file", type=Path, help="receive: the saved file")
    parser.add_argument("--code", help="receive: the code that the labeller sent after locking, before the file")
    parser.add_argument("--labeller", type=int, choices=(*PEOPLE, *TALKS), help="receive: 12 or 23 for a discussion page")
    parser.add_argument("--kind", choices=("main", "follow-up", "discussion"), default="main", help="receive")
    args = parser.parse_args(arguments)
    needs = {"make": ("out",), "receive": ("received", "file", "labeller")}.get(args.command, ("out", "received"))
    missing = [n for n in needs if getattr(args, n) is None]
    if missing:
        parser.error(f"{args.command} needs --" + ", --".join(missing))
    data = args.pilot / "data/exp2"
    if args.received and args.pilot.resolve() in (args.received.resolve(), *args.received.resolve().parents):
        raise Stop("Answers are private. Keep the received files outside the repository")
    rows = read_candidates(data / "rule4_candidates.csv")
    _, snapshot = exp1.load_snapshot(data / "hf_snapshot")
    repositories = [tuple(r) for r in json.loads((data / "rule4_repositories.json").read_text(encoding="utf-8"))]
    rated = {tuple(p) for p in json.loads((data / "rule4_rated_before.json").read_text(encoding="utf-8"))}
    test = json.loads((data / "repositories.json").read_text(encoding="utf-8"))["status"] != "final"
    cards = readable_cards(data / "hf_snapshot", snapshot)
    if args.out and args.out.exists():
        raise Stop(f"{args.out} already exists")

    def people(own):
        """Those who have something to do. Labellers 1 and 2 always look for missing statements."""
        return [w for w in PEOPLE if any(is_for(w, dict(zip(exp1.CANDIDATE_HEADER, r)), rated) for r in own)]

    def pages(own, who, kind, start):
        return {f"labeller-{w}{'-second-page' if kind == 'follow-up' else ''}.html":
                page(own, repositories, snapshot, w, kind, cards, start, test=test, rated=rated,
                     new=kind == "follow-up" and w not in first_round) for w in who}

    first_round = sorted({1, 2, *people(rows)})
    files = {}
    if args.command == "make":
        files = pages(rows, first_round, "main", 1)
    else:
        given = received(args.received, listing_hash(rows), first_round, "main") if args.command != "receive" or args.kind != "main" else []
        added = merge_missed(rows, given, repositories, snapshot)
        everything = rows + added
        if args.command == "receive":
            own = {"main": rows, "follow-up": added, "discussion": everything}[args.kind]
            shown = [s for s in numbered(own, len(rows) + 1 if args.kind == "follow-up" else 1) if is_for(args.labeller, s, rated)]
            entry = receive(args.file, args.received, listing_hash(own), args.labeller, args.kind,
                            args.kind == "main" or 1 in people(own), args.code, shown)
            print(f"{entry['sha256']}  {entry['file']}, received {entry['received_at']}")
            return
        if args.command == "follow-up":
            if not added:
                print("Nobody added a statement. No second page is needed")
                return
            files = pages(added, people(added), "follow-up", len(rows) + 1)
        else:
            later = received(args.received, listing_hash(added), people(added), "follow-up") if added else []
            check_independence([*given, *later])
            for a in (*given, *later):
                for key in ("read_project", "knows_other"):
                    if a["declaration"].get(key) in ("yes", *KNOWS[1:]):
                        print(f"NOTE: labeller {a['labeller']}, {key}: {a['declaration'][key]}. This is recorded and does not stop the comparison")
            answers, settled = {}, {}
            for a in (*given, *later):
                answers.setdefault(a["labeller"], {}).update(a["answers"])
            for who in TALKS:
                if (args.received / f"discussion-{who}.txt").exists():
                    own = {s["id"] for s in numbered(everything) if is_for(who, s, rated)}
                    talk = received(args.received, listing_hash(everything), [who], "discussion")[0]["answers"]
                    if not set(talk) <= own:
                        raise Stop(f"Discussion {who} holds a statement that other people decide")
                    settled.update({i: (a["decision"], a["reason"]) for i, a in talk.items()})
            result, open_ones = combine(everything, answers, settled, rated)
            log = json.loads((args.received / "received.json").read_text(encoding="utf-8"))
            files["first-answers.json"] = json_bytes({**counts(everything, answers, rated), "added": len(added), "received": log})
            # Names, relationships and reasons stay private unless the person agreed.
            files["PRIVATE-answers.json"] = json_bytes({"main": given, "second_page": later})
            if result is None:
                for who in TALKS:  # the author never sees the discussion of a pair that AI rated (Amendment 4, D.2)
                    if any(s["id"] in open_ones and is_for(who, s, rated) for s in numbered(everything)):
                        files[f"discussion-{who}.html"] = page(everything, repositories, snapshot, who, "discussion", cards, 1, open_ones, test, rated)
            else:
                files["rule4_decisions.csv"] = csv_bytes(exp1.DECISION_HEADER, result)
    args.out.mkdir(parents=True)
    for name, body in files.items():
        (args.out / name).write_bytes(body)
        print(f"{sha256(body)}  {name}")


if __name__ == "__main__":
    try:
        main()
    except Stop as problem:
        sys.exit(f"STOPPED: {problem}")
