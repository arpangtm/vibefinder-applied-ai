const $ = id => document.getElementById(id);
let mode = 'vibe', view = 'home', coordinates = null, environment = null, surroundings = null;
let library = [], savedSongs = {}, visible = [], lastResult = null, contextPending = false, requestVersion = 0;
let contextUpdatedAt=0;
let liked;
try { savedSongs=JSON.parse(localStorage.getItem('vibefinder-saved-songs') || '{}'); } catch { savedSongs={}; }
try { liked = new Set(JSON.parse(localStorage.getItem('vibefinder-likes') || '[]')); } catch { liked = new Set(); }
const text = (tag, cls, value) => { const el = document.createElement(tag); if (cls) el.className = cls; if (value !== undefined) el.textContent = value; return el; };
const timeFor = hour => hour >= 5 && hour < 12 ? 'morning' : hour >= 12 && hour < 17 ? 'afternoon' : hour >= 17 && hour < 22 ? 'evening' : 'night';
function localContext() { return {time_of_day:timeFor(new Date().getHours())}; }
function setStatus(message) { $('status').textContent = message; }
function setView(next) { view = next; ['home','library','liked'].forEach(name => $(name+'-nav').classList.toggle('active',name===next)); }
function songKey(song) { return song.title + '|' + song.artist; }
function updateLikes() { $('liked-count').textContent = liked.size; try { localStorage.setItem('vibefinder-likes',JSON.stringify([...liked])); localStorage.setItem('vibefinder-saved-songs',JSON.stringify(savedSongs)); } catch {} }
function artStyle(song) { let hash = 0; for (const char of songKey(song)) hash = (hash*31+char.charCodeAt(0))>>>0; const hue = hash%360; return `linear-gradient(135deg,hsl(${hue} 24% 43%),hsl(${(hue+50)%360} 30% 17%))`; }
function makeCover(song, className='cover') {
  const art=text('div',className);art.style.background=artStyle(song);
  const initials=text('span','cover-initials',song.title.split(' ').map(word=>word[0]).slice(0,2).join(''));
  art.append(initials);
  const urls=[...new Set([song.artwork_url,...(song.artwork_candidates || [])].filter(Boolean))];
  let index=0;
  function loadNext() {
    if(index>=urls.length){art.title='Album artwork is not available for this recording';return;}
    const img=document.createElement('img');img.alt='';img.loading='lazy';img.decoding='async';img.referrerPolicy='no-referrer';
    img.addEventListener('load',()=>{initials.hidden=true;img.style.opacity='1';art.title='Album artwork from Cover Art Archive';},{once:true});
    img.addEventListener('error',()=>{img.remove();loadNext();},{once:true});
    img.style.opacity='0';img.src=urls[index++];art.append(img);
  }
  loadNext();return art;
}
function selectTrack(song) {
  document.querySelector('.now-bar .mini-art').replaceWith(makeCover(song,'mini-art'));
  $('selected-title').textContent = song.title; $('selected-artist').textContent = song.artist;
  $('detail-title').textContent = song.title + ' · ' + song.artist;
  $('detail-reason').textContent = song.reasons || `${song.genre} · ${song.album || ''}. Search by vibe for an explanation of the match.`;
  const oldAudio=$('detail-preview').querySelector('audio'); if(oldAudio)oldAudio.pause();
  $('detail-preview').replaceChildren();
  if(song.source_url) {
    const link=document.createElement('a');link.href=song.source_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent=song.source==='reccobeats'?'Open track on Spotify ↗':'View recording on MusicBrainz ↗';
    $('detail-preview').append(link,text('p','preview-credit',song.source==='reccobeats'?'ReccoBeats catalog track. Audio features are provider estimates; playback opens on Spotify.':'MusicBrainz provides recording metadata and community tags; audio previews are not supplied.'));
  }
  if(song.audio_features && Object.keys(song.audio_features).length){const f=song.audio_features;$('detail-preview').append(text('p','preview-credit',`ReccoBeats audio estimates · ${Number.isFinite(f.energy)?'Energy '+Math.round(f.energy*100)+'% · ':''}${Number.isFinite(f.acousticness)?'Acoustic '+Math.round(f.acousticness*100)+'% · ':''}${Number.isFinite(f.tempo)?Math.round(f.tempo)+' BPM':''}`));}
  $('track-detail').hidden = false;
  $('track-detail').scrollIntoView({behavior:'smooth',block:'nearest'});
}
function renderTracks(songs) {
  visible = songs;
  $('tracks').replaceChildren(); $('empty-state').hidden = songs.length > 0;
  $('track-count').textContent = `${songs.length} ${songs.length===1?'track':'tracks'}`;
  songs.forEach((song,index) => {
    const row = text('article','track-row'); row.append(text('span','track-number',String(index+1).padStart(2,'0')));
    const title = text('div','title-cell');
    const art = makeCover(song);
    const info = text('div','song-info');
    const name=text('button','song-title',song.title);name.setAttribute('aria-label',`Details for ${song.title}`);name.addEventListener('click',()=>selectTrack(song));
    info.append(name,text('span','song-artist',song.artist));
    title.append(art,info);const features=song.audio_features || {};row.append(title,text('span','genre-col',Number.isFinite(features.energy)?Math.round(features.energy*100)+'%':'—'),text('span','mood-col',Number.isFinite(features.acousticness)?Math.round(features.acousticness*100)+'%':'—'));
    const millis=Number(song.duration_ms),seconds=Math.floor(millis/1000);
    row.append(text('span','energy-col',millis>0?`${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`:'—'),text('span','fit',song.fit === undefined ? '—' : `${Math.round(song.fit*100)}%`));
    const heart = text('button',liked.has(songKey(song))?'like saved':'like',liked.has(songKey(song))?'♥':'♡'); heart.setAttribute('aria-label',`${liked.has(songKey(song))?'Unlike':'Like'} ${song.title}`);
    heart.addEventListener('click',()=>{ const key=songKey(song); if(liked.has(key)){liked.delete(key);delete savedSongs[key];}else{liked.add(key);savedSongs[key]=song;} updateLikes(); renderTracks(view==='liked'?Object.values(savedSongs).filter(song=>liked.has(songKey(song))):visible); });
    row.append(heart); $('tracks').append(row);
  });
}
function showLibrary(next) {
  setView(next); $('explanation').hidden = true; $('warnings').replaceChildren();
  $('collection-title').textContent = next==='liked'?'Liked tracks':next==='library'?'Your library':'Your daily mix';
  $('collection-description').textContent = next==='liked'?'The tracks you saved along the way.':'Real tracks from ReccoBeats.';
  $('planner-label').textContent = 'RECCOBEATS';
  renderTracks(next==='liked'?Object.values(savedSongs).filter(song=>liked.has(songKey(song))):library);
  setStatus(next==='liked'?'Save tracks using the heart beside each song.':'Choose a vibe, search a title or artist, or match your moment.');
}
['home','library','liked'].forEach(name=>$(name+'-nav').addEventListener('click',()=>{requestVersion++;showLibrary(name);}));
$('close-detail').addEventListener('click',()=>{const audio=$('detail-preview').querySelector('audio');if(audio)audio.pause();$('track-detail').hidden=true;});
function chooseMode(next) {
  requestVersion++; mode=next;
  $('vibe-mode').classList.toggle('selected',mode==='vibe'); $('title-mode').classList.toggle('selected',mode==='title');
  $('vibe-mode').setAttribute('aria-pressed',String(mode==='vibe')); $('title-mode').setAttribute('aria-pressed',String(mode==='title'));
  $('request').placeholder = mode==='vibe'?'Describe a feeling, an activity, a moment…':'Search song titles or artists…';
  $('search-hint').textContent = mode==='vibe'?'Discover by feeling, beyond song titles':'Find a song or artist in your catalog';
}
$('vibe-mode').addEventListener('click',()=>chooseMode('vibe'));
$('title-mode').addEventListener('click',()=>chooseMode('title'));
document.querySelectorAll('[data-query]').forEach(button=>button.addEventListener('click',()=>{ chooseMode('vibe');$('request').value=button.dataset.query;search(); }));
$('moment-mix').addEventListener('click',()=>{chooseMode('vibe');$('request').value='';search();});
async function api(path,payload,timeout=180000) {
  const response = await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(timeout)});
  const result = await response.json(); if(!response.ok) throw new Error(result.error || 'Request failed.'); return result;
}
function updateContextLabel() {
  if(surroundings) {
    const ctx=surroundings.context;
    const local=surroundings.local_time.slice(11,16);
    $('surroundings').textContent=`${ctx.weather} · ${Math.round(ctx.temperature_c)}°C · ${local} ${ctx.time_of_day} · ${ctx.season} · ${surroundings.timezone}${surroundings.region?.country_code?' · '+surroundings.region.country_code:' · Country unavailable'}`;
  } else {
    $('surroundings').textContent=`${new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})} ${localContext().time_of_day} · Enable location for weather & season`;
  }
}
async function refreshContext() {
  if(!coordinates || contextPending)return;
  contextPending=true; $('location').disabled=true;
  try { surroundings=await api('/api/context',coordinates,25000);environment=surroundings.context;contextUpdatedAt=Date.now();updateContextLabel();$('location').textContent='Refresh location'; }
  catch(error){surroundings=null;environment=null;updateContextLabel();setStatus('Weather unavailable. Using local time for now. '+error.message);}
  finally{contextPending=false;$('location').disabled=false;}
}
function acquireLocation() {
  if(!navigator.geolocation){setStatus('Location is unavailable in this browser. Music discovery still works.');return;}
  $('location').disabled=true; $('surroundings').textContent='Finding your surroundings…';
  navigator.geolocation.getCurrentPosition(async position=>{
    coordinates={latitude:Number(position.coords.latitude.toFixed(2)),longitude:Number(position.coords.longitude.toFixed(2))};
    $('location').disabled=false;await refreshContext();
    if(view==='home'&&!$('request').value.trim()&&environment&&!$('submit').disabled) search('rules');
  },()=>{coordinates=null;$('location').disabled=false;updateContextLabel();setStatus('Location permission is unavailable. Recommendations will use your request and device time.');},
  {enableHighAccuracy:false,timeout:10000,maximumAge:300000});
}
$('location').title='Allow approximate location; the local server sends rounded coordinates to Open-Meteo. Rounded coordinates also go to OpenStreetMap Nominatim for country lookup. Only coarse country and weather reach the music model.';
$('location').addEventListener('click',acquireLocation);
async function search(providerOverride) {
  if(mode==='title'&&!$('request').value.trim()){setStatus('Enter a song title or artist to search.');$('request').focus();return;}
  const version=++requestVersion;
  const query=$('request').value.trim() || 'music for right now';
  $('submit').disabled=true;$('submit').textContent='…';$('search-form').setAttribute('aria-busy','true');
  renderTracks([]);$('empty-state').hidden=true;$('track-count').textContent='Searching…';$('warnings').replaceChildren();$('explanation').hidden=true;
  setStatus(mode==='title'?'Searching your library…':'Finding tracks for your moment…');
  try {
    let context=environment || localContext();
    // Refresh resolved context before ranking; coordinates are never sent to the model.
    if(mode==='vibe' && coordinates && !contextPending && Date.now()-contextUpdatedAt>600000) await refreshContext();
    context=environment || localContext();
    const result=await api('/api/recommend',{request:query,search_mode:mode,context,region:surroundings?.region || {},regional_mode:$('regional-mode').value,provider:providerOverride || $('provider').value});
    if(version!==requestVersion)return;
    lastResult=result;setView('home');$('collection-title').textContent=mode==='title'?'Search results':$('request').value.trim()?'Your vibe mix':'Your daily mix';
    $('collection-description').textContent=mode==='title'?`Matches for “${query}”`:$('request').value.trim()?query:'A soundtrack shaped by your surroundings.';
    renderTracks(result.recommendations);
    if(result.regional?.country_code)$('collection-description').textContent+=` · ${result.regional.country_code} regional blend (${result.regional.regional_tracks} regional tracks; AI suggested association)`;
    $('planner-label').textContent=result.planner==='catalog'?'CATALOG SEARCH':result.provider==='codex'?'CODEX + RECCOBEATS':result.provider==='gemini'?'GEMINI':'OFFLINE RULES';
    setStatus(result.ok?`${result.recommendations.length} real tracks found · ${result.catalog_source || 'reccobeats'} ${result.catalog_status || 'live'} · Ranking: ${result.provider}${result.planner==='catalog'?'.':result.provider==='codex'?' · Fit is a model judgment, not measured audio or an enjoyment probability.':' · Catalog ranking; available audio features come from ReccoBeats.'}`:result.message);
    $('warnings').replaceChildren(...result.warnings.map(w=>text('p','warning',w)));
    $('grounding').replaceChildren(...result.grounding.map(g=>text('p','',g)));
    $('trace').textContent=JSON.stringify({profile:result.profile,context_used:result.context_used,planner:result.planner,provider:result.provider,trace:result.trace},null,2);
    $('explanation').hidden=false;
  } catch(error){if(version===requestVersion){setStatus(error.name==='TimeoutError'?'The request took too long. Please retry.':error.message);$('track-count').textContent='Unavailable';$('empty-state').textContent='No new results were returned.';$('empty-state').hidden=false;}}
  finally{$('submit').disabled=false;$('submit').textContent='↗';$('search-form').setAttribute('aria-busy','false');}
}
$('search-form').addEventListener('submit',event=>{event.preventDefault();search();});
async function init(){
  updateLikes();updateContextLabel();setStatus('Loading ReccoBeats tracks…');
  try {const response=await fetch('/api/library');if(!response.ok)throw new Error('Could not load ReccoBeats catalog.');const data=await response.json();library=data.songs;if(requestVersion===0){showLibrary('home');search('rules');}else if(!$('request').value.trim()&&!$('submit').disabled){showLibrary('home');}}
  catch(error){setStatus('ReccoBeats is unavailable or busy. Try a search again shortly.');$('track-count').textContent='Unavailable';}
  // Existing grants run in the background. New grants require the location button.
  try {if(navigator.permissions && (await navigator.permissions.query({name:'geolocation'})).state==='granted')acquireLocation();}catch{}
}
init();
setInterval(()=>{if(!document.hidden){if(coordinates)refreshContext();else updateContextLabel();}},600000);

$('check-model').addEventListener('click',async()=>{
  $('check-model').disabled=true;$('model-health').textContent='Checking Codex with a live model request…';
  try{const d=await api('/api/model/check',{});$('model-health').textContent=d.ok?`Codex verified · ${d.authentication==='chatgpt'?'ChatGPT subscription':d.authentication} · ${(d.elapsed_ms/1000).toFixed(1)}s live response`:'Codex check failed: '+d.error;}
  catch(e){$('model-health').textContent=e.message;}finally{$('check-model').disabled=false;}
});
fetch('/api/status').then(r=>r.json()).then(d=>{$('model-health').textContent=d.codex.authentication==='chatgpt'?'ChatGPT subscription signed in · Click Check Codex to verify a live request.':'Codex authentication: '+d.codex.authentication;}).catch(()=>{$('model-health').textContent='Model status unavailable.';});
