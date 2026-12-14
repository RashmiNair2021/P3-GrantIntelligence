import streamlit as st
import streamlit.components.v1 as components
import json,os,io,hashlib,datetime as dt
from collect import calls,db,now,sources
from engine import document_facts,rank,extract,ollama,domains
from reports import export

st.set_page_config(page_title='P3 | Grant discovery',layout='wide')
st.markdown('<style>.stMainBlockContainer{max-width:1120px;padding-top:3rem}h1{letter-spacing:-.045em} .stMetric{padding:1em;background:#e4f5f0;color:#122c43;border-radius:16px}</style>',unsafe_allow_html=True)
@st.cache_resource
def whisper():
    from faster_whisper import WhisperModel
    return WhisperModel(os.getenv('WHISPER','tiny'),device='cpu',compute_type='int8')
def listen(audio,key):
    if not audio:return
    raw=audio.getvalue()
    tag=hashlib.sha256(raw).hexdigest()
    if st.session_state.get(key+'hash')==tag:return
    try:
        with st.spinner('Transcribing locally…'):
            segments,info=whisper().transcribe(io.BytesIO(raw),vad_filter=True)
            text=' '.join(s.text for s in segments)
            if not text.strip():st.warning('No speech detected. Try again.');return
            st.session_state[key]=text
            st.session_state[key+'hash']=tag
            st.session_state[key+'lang']=info.language
            if info.language!='en':
                translated,_=whisper().transcribe(io.BytesIO(raw),language=info.language,task='translate')
                st.session_state[key+'en']=' '.join(s.text for s in translated)
            else:st.session_state[key+'en']=''
    except Exception as e:st.warning('Speech unavailable. Type instead. '+str(e)[:100])
def speak(text,language='en'):
    components.html('<button style="font:16px system-ui;color:#006b60;padding:8px;background:white;border:1px solid #aac;border-radius:10px" onclick="readOut()">Listen</button><script>function readOut(){speechSynthesis.cancel();const u=new SpeechSynthesisUtterance('+json.dumps(text).replace('<','\\u003c')+');u.lang='+json.dumps(language)+';speechSynthesis.speak(u)}</script>',height=51)
def cite(g):
    st.markdown(f"[Official guidelines]({g['url']}) · [Deadline source]({g['listing']}) · [Agency portal]({sources[g['agency']]})")
    st.caption('Checked '+g['checked']+' • Deadline '+g['end']+' IST')
def answer(prompt):
    try:
        reply=ollama(prompt);st.write(reply);speak(reply,st.session_state.get('questionlang','en'))
    except Exception:st.info('Local Ollama is unavailable. Use the official excerpts below.')
grants=calls()
with st.sidebar:
    st.title('P3')
    st.caption('GRANT INTELLIGENCE  /  INDIA')
    st.metric('Current calls on file',len(grants))
    st.caption('Indian Standard Time • records expire after 24 hours. Coverage is partial.')
    for name,url in sources.items():st.link_button(name+' portal',url,use_container_width=True)
    st.divider()
    st.caption('Optional profile details')
    role=st.selectbox('Applicant',['Unknown','Startup','Startup partner','Researcher','Institution'])
    host=st.radio('Eligible institutional lead?',['Unknown','Yes','No'],horizontal=True)
    stage=st.selectbox('Stage',['','Concept','Prototype','Pilot','Commercial'])
    amount=st.number_input('Requested ₹ lakh • 0 if unknown',min_value=0.0)
    purpose=st.text_input('Funding purpose')
    place=st.text_input('Location')
    semantic=st.toggle('Multilingual vector search',value=os.getenv('SEMANTIC')=='1',help='Requires optional model dependencies and initial downloads.')
st.caption('P3   /   DISCOVERY')
st.title('Speak your idea. Discover your funding.')
st.write('Tell us about your idea. We will find the right funding opportunities for you.')
a,b=st.columns(2)
mic=a.audio_input('Record your pitch')
upload=b.file_uploader('Or upload a recording',type=['wav','mp3','m4a','ogg'])
listen(mic or upload,'idea')
idea=st.text_area('Your idea • edit the transcript before searching',key='idea',placeholder='Describe your technology, who it helps and the funding you need.',max_chars=4000)
english=st.text_area('English translation for matching',key='ideaen') if st.session_state.get('ideaen') else ''
p=dict(idea=english or idea,role=role,host=host,stage=stage,amount=amount,purpose=purpose,place=place)
if st.button('Find funding',type='primary'):
    st.session_state.search=bool(idea.strip())
    if not idea.strip():st.warning('Record or enter an idea first.')
rows=[]
if st.session_state.get('search') and idea.strip():
    try:rows=rank(p,grants,semantic)
    except Exception as e:
        st.warning('Semantic model unavailable. Using keywords and domain rules. '+str(e)[:100])
        rows=rank(p,grants)
results,profile,compare,ready,analysis,admin=st.tabs(['Matches','Profile','Compare','Readiness','Analytics','Source health'])
with results:
    if not grants:st.warning('No fresh dated calls. Check source health and official portals.')
    elif not rows and st.session_state.get('search'):st.info('No matching current calls found in the available sources.')
    if rows:st.caption('Relevance out of 100 • unknown factors earn zero. Scores do not predict awards. Ineligible calls are shown for reference only.')
    for g in rows:
        with st.container(border=True):
            st.caption(g['agency']+'   /   CLOSES '+g['end'][:10])
            st.subheader(g['title'])
            st.write(g['status'],g['reason'])
            st.write(f"**{g['score']}/100** · Matched {g['matched']}")
            st.caption(' · '.join(f'{k} {v}' for k,v in g['parts'].items()))
            cite(g)
            with st.expander('Read official evidence'):
                for s in g['evidence']:st.text(s)
                if st.button('Group verified quotations with Ollama',key='llm'+g['id']):
                    try:st.json(document_facts(g))
                    except Exception:st.warning('Local model unavailable or returned invalid JSON.')
    if rows:
        st.subheader('Ask about your matches')
        listen(st.audio_input('Record a question'),'question')
        question=st.text_input('Question',key='question')
        if question:
            import re
            tokens=set(re.findall(r'\w{4,}',question.lower()))
            for g in rows[:3]:
                st.write(g['title'])
                evidence=sorted(g['evidence'],key=lambda s:-len(tokens&set(re.findall(r'\w{4,}',s.lower()))))
                response=g['reason']+' Deadline '+g['end']+'. '+' '.join(evidence[:2])
                st.text(response);speak(response);cite(g)
            if st.button('Explain with local AI'):
                answer('Use only these excerpts. Cite FAQ or page numbers. State unknowns. Answer in the language of the question. '+json.dumps([question,rows],ensure_ascii=False))
    with st.expander('Browse all current listings'):
        for g in grants:st.write(g['title']);cite(g)
with profile:
    st.write('Detected topics',sorted(domains(p['idea'])))
    st.json(p)
    if role=='Unknown':
        st.info('Are you applying as a startup or an individual investigator?')
        speak('Are you applying as a startup or an individual investigator?')
    if host=='Unknown':st.info('Do you have an eligible institutional lead?')
    if idea and st.button('Extract details with local AI'):
        try:st.json(extract(idea))
        except Exception:st.warning('Could not extract a valid profile. Check Ollama and model settings.')
with compare:
    selected=st.multiselect('Compare calls',[g['title'] for g in rows],default=[g['title'] for g in rows[:3]])
    if selected:st.dataframe([{k:g[k] for k in ('title','agency','end','status','score','limit','reason','url')} for g in rows if g['title'] in selected],hide_index=True)
    st.caption('Limit is in ₹ lakh. Blank means unverified.')
with ready:
    for g in rows:
        st.subheader(g['title'])
        cite(g)
        if not g['docs']:st.info('No document checklist extracted. Consult the official guidelines.')
        g['pending']=[s for s in g['docs'] if not st.checkbox(s,key=g['id']+s)]
    if selected:
        fmt=st.radio('Report format',['pdf','xlsx','csv','json','ics'],horizontal=True)
        st.download_button('Download selected calls',export([g for g in rows if g['title'] in selected],fmt),'P3.'+fmt)
    else:st.info('Find matches and select calls in Compare to export.')
with analysis:
    import pandas as pd
    if grants:
        st.bar_chart(pd.Series([g['agency'] for g in grants]).value_counts())
        for g in grants:
            days=(dt.datetime.fromisoformat(g['end']).date()-now().date()).days
            st.write(f"{days} days remaining · {g['title']}")
with admin:
    with db() as c:
        st.dataframe(pd.read_sql('select * from runs order by rowid desc limit 16',c),hide_index=True)
        st.dataframe(pd.read_sql('select created,title,message from (select events.*,json_extract(payload,"$.title") title from events join calls using(id)) order by created desc limit 30',c),hide_index=True)
    st.caption('Read-only status. A failed or empty parse does not mean the agency has no open calls.')
