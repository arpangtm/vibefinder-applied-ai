/* Local text and audio-feature ranking. No network or model calls. */
(function(root){
'use strict';
const lex={
 calm:['calm','chill','relax','relaxing','peaceful','quiet','gentle','soft','mellow','unwind','soothing','rest','sleep','sleepy','bedtime','meditation'],
 energy:['energy','energetic','exciting','excited','upbeat','workout','gym','running','run','party','dance','hype','intense','power','pumped','lively'],
 happy:['happy','fun','joy','joyful','cheerful','bright','uplifting','sunny','celebrate','celebration','positive','exciting'],
 sad:['sad','melancholy','melancholic','heartbreak','heartbroken','cry','crying','blue','sorrow'],
 focus:['study','studying','focus','focused','concentrate','concentration','reading','coding','work','homework','lofi','lo-fi','instrumental'],
 acoustic:['acoustic','unplugged','guitar','organic','folk','intimate'],
 romance:['romantic','romance','love','dinner','date','tender']};
const tokenize=s=>String(s||'').normalize('NFKD').replace(/[\u0300-\u036f]/g,'').toLowerCase().match(/[\p{L}\p{N}-]+/gu)||[];
const uniq=values=>[...new Set(values)];
const clamp=(n,a=0,b=1)=>Math.max(a,Math.min(b,n));
function contextFor(location,now=new Date()){
 const parts=Object.fromEntries(new Intl.DateTimeFormat('en-US',{timeZone:location.timezone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(now).filter(p=>p.type!=='literal').map(p=>[p.type,p.value]));
 const hour=+parts.hour,month=+parts.month;let season=Math.floor((month%12)/3);if(location.southern)season=(season+2)%4;
 return {location_id:location.id,location:location.name,region:{country_code:location.country_code},timezone:location.timezone,languages:location.languages,
 local_time:`${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}:${parts.second}`,
 context:{weather:location.snapshot.weather,temperature_c:location.snapshot.temperature_c,time_of_day:hour>=5&&hour<12?'morning':hour<17&&hour>=12?'afternoon':hour<22&&hour>=17?'evening':'night',season:['winter','spring','summer','autumn'][season]},
 source:'Prepared Open-Meteo snapshot',weather_live:false,observed_at:location.snapshot.observed_at,captured_at:location.snapshot.captured_at,external_requests:0};
}
function interpret(request,context){
 const words=tokenize(request),set=new Set(words),hits={},negated=new Set();
 for(let i=0;i<words.length;i++)if(['no','without','exclude','excluding','avoid'].includes(words[i]))for(const w of words.slice(i+1,i+4))negated.add(w);
 for(const [key,terms] of Object.entries(lex))hits[key]=terms.some(w=>set.has(w)&&!negated.has(w));
 const weather={clear:.65,cloudy:.45,rain:.35,snow:.3,storm:.35};
 let energy=((weather[context.weather]??.5)+({morning:.55,afternoon:.65,evening:.45,night:.25}[context.time_of_day]??.5)+({spring:.6,summer:.7,autumn:.45,winter:.35}[context.season]??.5))/3;
 let valence=context.weather==='clear'?.65:.45,acoustic=context.weather==='rain'||context.weather==='cloudy'?.65:.45;
 if(hits.calm)energy=.25;if(hits.focus)energy=.3;if(hits.energy)energy=.85;
 if(hits.happy)valence=.85;if(hits.sad)valence=.2;if(hits.romance){energy=.35;valence=.55;acoustic=.65;}
 if(hits.acoustic)acoustic=.85;
 const genres=['pop','rock','metal','jazz','folk','classical','electronic','hip-hop','rap','soul','r&b','country','lofi'];
 const requested=genres.filter(g=>set.has(g)&&!negated.has(g));
 const excluded=genres.filter(g=>negated.has(g));
 const kMatch=String(request).match(/\b(?:top|give me)\s+(\d{1,2})\b/i);
 return {energy:clamp(energy),valence,acousticness:acoustic,focus:hits.focus,requested_genres:requested,excluded_genres:excluded,
 tags:uniq(Object.entries(hits).filter(([,v])=>v).flatMap(([key])=>lex[key])),k:kMatch?clamp(+kMatch[1],1,20):5,
 recognized:!String(request).trim()||String(request).trim()==='music for right now'||Object.values(hits).some(Boolean)||requested.length>0,method:'local text + audio features'};
}
function recommend(data,payload,now=new Date()){
 const start=typeof performance!=='undefined'?performance.now():Date.now();
 const location=data.locations.find(p=>p.id===(payload.location_id||'kathmandu'));
 if(!location)throw Error('Choose a prepared demo location.');
 const environment=contextFor(location,now),request=String(payload.request||''),mode=payload.search_mode||'vibe';
 if(!['vibe','title'].includes(mode))throw Error('Invalid search mode.');
 const profile=interpret(request,environment.context),language=payload.language||'auto';
 const allowed=['auto','any',...Object.keys(data.languages)];if(!allowed.includes(language))throw Error('Unknown language preference.');
 const target=language==='auto'?location.languages:language==='any'?[]:[language];
 let candidates=data.catalog.songs,ranked=[],warnings=[];
 if(mode==='title'){
  const split=request.split(/\s+by\s+/i),tokens=tokenize(split[0]),artist=tokenize(split[1]);
  if(!tokens.length)throw Error('Enter a title or artist.');
  ranked=candidates.filter(s=>tokens.every(t=>tokenize(split[1]?s.title:s.title+' '+s.artist).includes(t))&&(!artist.length||(' '+tokenize(s.artist).join(' ')+' ').includes(' '+artist.join(' ')+' '))).map(s=>({...s,reasons:'Local catalog title/artist match.'}));
 }else{
  if(!profile.recognized)warnings.push('This local demo understands common moods, activities and genres. Try calm, energetic, acoustic, study or happy.');
  const score=s=>{
   const f=s.audio_features||{},dist=[];
   for(const [key,weight] of [['energy',3],['valence',1.5],['acousticness',1]])if(Number.isFinite(f[key]))dist.push([Math.abs(f[key]-profile[key]),weight]);
   const feature=dist.length?1-dist.reduce((n,[d,w])=>n+d*w,0)/dist.reduce((n,[,w])=>n+w,0):.35;
   const tags=new Set(tokenize((s.demo_tags||[]).join(' ')));
   const overlap=profile.tags.filter(t=>tags.has(t)).length/Math.max(profile.tags.length,1);
   const genre=profile.requested_genres.some(g=>tags.has(g))?.1:0;
   const instrumental=profile.focus&&Number.isFinite(f.instrumentalness)?f.instrumentalness*.05:0;
   return clamp(.88*feature+.12*overlap+genre+instrumental);
  };
  const eligible=candidates.filter(s=>!profile.excluded_genres.some(g=>(s.demo_tags||[]).includes(g)));
  const pool=eligible.map(s=>({...s,_score:score(s)})).sort((a,b)=>b._score-a._score||a.id.localeCompare(b.id));
  const usedArtists=new Set();const take=(items,n,used)=>{let result=[],remaining=items.filter(s=>!used.has(s.id));while(result.length<n&&remaining.length){const artists=usedArtists;let index=remaining.findIndex(s=>!artists.has(s.primary_artist||s.artist));if(index<0)index=0;const s=remaining.splice(index,1)[0];result.push(s);used.add(s.id);usedArtists.add(s.primary_artist||s.artist);}return result;};
  const used=new Set(),local=pool.filter(s=>target.includes(s.language));
  if(language!=='auto'&&language!=='any')ranked=take(local,profile.k,used);
  else if(target.length){ranked=take(local,Math.ceil(profile.k*.6),used);ranked.push(...take(pool.filter(s=>!target.includes(s.language)),profile.k-ranked.length,used));if(ranked.length<profile.k)ranked.push(...take(pool,profile.k-ranked.length,used));}
  else ranked=take(pool,profile.k,used);
  ranked=ranked.map(s=>{const f=s.audio_features||{},e=Number.isFinite(f.energy)?`energy ${Math.round(f.energy*100)}%`:'energy unavailable';return {...s,fit:Math.round(s._score*100)/100,reasons:`Local audio-feature match: ${e}; target ${Math.round(profile.energy*100)}%. ${data.languages[s.language]||'Language unclassified'} · ${target.includes(s.language)?'matches the prepared language preference.':'adds variety.'} Weather is a labeled demo snapshot; time and season are calculated now.`};});
  if(target.length&&!local.length)warnings.push('No catalog tracks match this language and the current exclusions.');
 }
 const elapsed=(typeof performance!=='undefined'?performance.now():Date.now())-start;
 return {ok:ranked.length>0,request,planner:mode==='title'?'catalog':'local_features',provider:'local',catalog_source:'prepared_reccobeats',catalog_status:'local',mode:'instant_demo',profile,environment:environment.context,surroundings:environment,
 recommendations:ranked.map(({_score,...s},i)=>({...s,rank:i+1})),warnings,grounding:['Ranked now using prepared real recordings and available ReccoBeats audio features.','Language and genre labels are prepared estimates; lyrics are not independently verified.'],
 regional:{country_code:location.country_code,regional_tracks:ranked.filter(s=>target.includes(s.language)).length,language_targets:target},elapsed_ms:Math.round(elapsed*100)/100,external_requests:0,message:ranked.length?'':'No matching songs in the prepared demo catalog.',trace:[{step:'local_ranking',detail:{catalog_size:candidates.length,language_targets:target,algorithm:'weighted audio distance + local text tags + artist variety'}}]};
}
const api={recommend,contextFor,interpret,tokenize,lex};if(typeof module!=='undefined'&&module.exports)module.exports=api;else root.DemoEngine=api;
})(typeof globalThis!=='undefined'?globalThis:this);
