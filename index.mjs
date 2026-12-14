// P3 • Deploy as an ES module Worker. No storage or environment variables required.
const programs = [
 ["BIRAC • Biotechnology Ignition Grant","https://birac.nic.in/","Biotechnology proof of concept","Confirm a biotechnology component, applicant category and access to a suitable lab.",/biotech|diagnos|biolog|vaccine|health|रोग|स्वास्थ्य|மருத்துவ/i],
 ["NIDHI • PRAYAS","https://nidhi.dst.gov.in/","Physical prototype development","Check the participating centre’s call and document the physical product. Software alone is generally excluded.",/device|hardware|robot|sensor|machine|drone|prototype|उपकरण|यंत्र|கருவி/i],
 ["RKVY • Innovation and Agri-entrepreneurship","https://rkvy.da.gov.in/","Agriculture and allied ventures","Identify an eligible agribusiness incubator and show the benefit to farmers.",/farm|agri|crop|poultry|livestock|food|किसान|खेती|कृषि|കൃഷി|കോഴി|விவசாய/i],
 ["MeitY • TIDE 2.0","https://msh.meity.gov.in/","Emerging digital technology","Check current incubator intake and show how your technology solves a societal problem.",/\bai\b|software|digital|computer vision|artificial intelligence|iot|app\b|मशीन लर्निंग|तकनीक|സോഫ്റ്റ്‌വെയർ/i]
]
function match({idea,stage,sector}){
 const results=programs.map(([name,url,focus,check,re],i)=>{
 const term=idea.match(re)?.[0]
 const reasons=[]
 if(term) reasons.push('Your pitch mentions “'+term+'”.')
 if(+sector===i) reasons.push('Matches your selected field.')
 if(stage==='Concept'&&i===1&&reasons.length) reasons.push('Your next step is a prototype.')
 return {name,url,focus,check,reasons}
 }).sort((a,b)=>b.reasons.length-a.reasons.length)
 const tasks=['Prepare incorporation or applicant ID documents','Check the latest call, deadline and prior funding restrictions',
 {Concept:'Draft a feasibility study and prototype milestones',Prototype:'Attach prototype test results and a pilot plan',Revenue:'Summarise sales, customer retention and scaling costs'}[stage]||'Specify development stage',
 /₹|lakh|crore|rupee|लाख/i.test(idea)?'Break your funding request into costs by milestone':'Add an INR funding target and itemised budget']
 return {results,tasks}
}
export default {async fetch(request){
 if(request.method==='POST'){
 try{
 const data=await request.json()
 if(typeof data.idea==='string'&&data.idea.trim().length>=10&&data.idea.length<=3000)
 return Response.json(match(data))
 }catch{}
 return new Response('Invalid pitch',{status:400})
 }
 return new Response(page,{headers:{'content-type':'text/html; charset=utf-8'}})
}}
const page=`<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>P3 · Grant Intelligence</title>
<style>
*{box-sizing:border-box}body{margin:0;font:16px/1.55 system-ui;color:#112d48;background:radial-gradient(ellipse at 80% 25%,#dbf6ef,transparent 50%),#f6fafb;min-height:100vh}
nav,main{max-width:1120px;margin:auto;padding:24px}nav,.row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}nav{border-bottom:1px solid #cfdfdf;font-weight:650}strong{background:#102e47;color:white;padding:6px 11px;border-radius:12px;font-size:22px;letter-spacing:-1px}small,p,label{color:#496179}nav small{margin-left:auto}
section{display:grid;grid-template-columns:1fr 1.1fr;gap:6%;align-items:center;margin:6vh auto}h1{font-size:clamp(40px,5vw,68px);letter-spacing:-.055em;line-height:1.05;margin:22px 0}em,a,b{color:#00796d;font-style:normal}b{font-size:12px;letter-spacing:2px}p{max-width:430px;font-size:18px}
form,article{background:white;border:1px solid #d7e5e7;padding:clamp(18px,3vw,32px);border-radius:24px;box-shadow:0 18px 50px #1638540c;margin:12px 0}button,select,textarea{font:inherit;border:1px solid #ccdcdf;border-radius:12px;padding:10px;color:inherit;background:white}button{cursor:pointer;font-weight:650;color:#00796d}button:hover{filter:brightness(.94)}textarea{width:100%;margin:16px 0 6px;resize:vertical;padding:16px;background:#f9fbfc}label{flex:1;font-size:14px}select{width:100%;margin:4px 0}#mic{border-radius:50%;width:58px;height:58px;display:grid;place-items:center;background:#dbf7ee;border:0}#mic.on{background:#ffd9ce;animation:pulse 1s infinite alternate}@keyframes pulse{to{box-shadow:0 0 0 8px #ffcabb66}}#go{width:100%;background:#00796d;color:white;border:0;padding:15px;margin:18px 0 10px}#example{border:0;margin-left:auto;font-size:14px}article label{display:block;padding:6px}h2,h3{margin:6px 0}#status{color:#944427}footer{padding:24px 0;font-size:14px;color:#496179}
@media(max-width:780px){section{display:block;margin:18px auto}nav small{display:none}main{padding:14px}p{font-size:16px}}@media print{section,button{display:none}article{break-inside:avoid}a:after{content:attr(href)}}
</style>
<nav><strong>P3</strong> Grant Intelligence <small>India &nbsp; / &nbsp; Founder demo</small></nav>
<main><section><div><b>STARTUP FUNDING • INDIA</b><h1>Speak Your Idea.<br><em>Discover Your Funding.</em></h1><p>Tell us what you’re building. Explore government funding programs and see what to prepare before applying.</p></div>
<form id=pitch><div class=row><button type=button id=mic aria-label="Start or stop dictation"><svg width=26 height=26 viewBox="0 0 24 24" fill=none stroke=currentColor stroke-width=2><rect x=9 y=2 width=6 height=12 rx=3 /><path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8"/></svg></button><label>Voice language<select id=lang></select></label><button id=example type=button>Try an example</button></div>
<textarea id=idea aria-label="Startup idea" minlength=10 maxlength=3000 required rows=5 placeholder="Type or dictate your idea. Who will it help? How much funding do you need?"></textarea>
<div class=row><label>Stage<select id=stage><option>Concept<option>Prototype<option>Revenue</select></label><label>Field<select id=sector><option value=-1>Infer from pitch<option value=0>Biotechnology<option value=1>Hardware<option value=2>Agriculture<option value=3>Digital tech</select></label></div>
<button id=go>Find My Funding →</button><div id=status role=status></div><small>Use a non-confidential pitch. Your browser may send audio to its speech service. P3 processes submitted text without saving it.</small></form></section>
<div id=report></div><footer>Demo using four program profiles and keyword rules. Current openings and eligibility are unverified. Always check the official call.</footer></main>
<script>
const $=id=>document.getElementById(id)
'English Hindi Malayalam Tamil Telugu Kannada Bengali Marathi Gujarati Punjabi Odia Urdu'.split(' ').forEach((n,i)=>$('lang').add(new Option(n,'en hi ml ta te kn bn mr gu pa or ur'.split(' ')[i]+'-IN')))
$('example').onclick=()=>{$('idea').value='We use AI and computer vision to detect disease on poultry farms. We need ₹20 lakh for field validation.';$('stage').value='Prototype';$('sector').value=-1;$('report').replaceChildren()}
let speech
$('mic').onclick=()=>{
 if(speech)return speech.stop()
 const Speech=window.SpeechRecognition||window.webkitSpeechRecognition
 if(!Speech)return $('status').textContent='Dictation unavailable. Please type your idea.'
 speech=new Speech();speech.lang=$('lang').value
 speech.onstart=()=>{$('mic').className='on';$('status').textContent='Listening… Tap again to stop.'}
 speech.onresult=e=>{$('idea').value=($('idea').value+' '+e.results[0][0].transcript).trim();$('report').replaceChildren()}
 speech.onerror=()=>$('status').textContent='Could not hear you. Check microphone permissions or type instead.'
 speech.onend=()=>{speech=null;$('mic').className='';if($('status').textContent.startsWith('Listening'))$('status').textContent=''}
 speech.start()
}
function add(parent,tag,text){const el=document.createElement(tag);el.textContent=text;parent.append(el);return el}
$('pitch').oninput=()=>$('report').replaceChildren()
$('pitch').onsubmit=async e=>{
 e.preventDefault()
 const box=$('report'),idea=$('idea').value.trim(),stage=$('stage').value,sector=$('sector').value
 box.replaceChildren()
 if(idea.length<10)return $('status').textContent='Please add more detail.'
 $('status').textContent='Checking profiles…'
 try{
 const {results,tasks}=await (await fetch('/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({idea,stage,sector})})).json()
 $('status').textContent=''
 add(box,'h2','Funding readiness • '+stage)
 add(box,'div',idea)
 const list=add(box,'article',''),count=add(list,'h3','0 of 4 prepared')
 tasks.forEach(t=>{let label=add(list,'label',''),check=add(label,'input','');check.type='checkbox';label.append(' '+t);check.onchange=()=>count.textContent=list.querySelectorAll(':checked').length+' of 4 prepared'})
 add(box,'h2',results[0].reasons.length?'Programs to investigate':'No keyword match • browse all programs')
 add(box,'div','Openings and eligibility unverified. Check official notices before applying.')
 results.forEach(r=>{let card=add(box,'article','');add(card,'b',r.reasons.length?'POTENTIAL FIT':'OTHER PROGRAM');add(card,'h3',r.name);add(card,'div',r.focus+'. '+r.reasons.join(' '));add(card,'p',r.check);let a=add(card,'a','Official portal ↗');a.href=r.url;a.target='_blank';a.rel='noopener'})
 add(box,'button','Print or save PDF').onclick=()=>window.print()
 box.scrollIntoView()
 }catch{$('status').textContent='Could not load results. Please retry.'}
}
</script></html>`
