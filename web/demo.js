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
  const urls=[...new Set([song.artwork_url,...(song.artwork_candidates || [])].filter(url=>typeof url==='string'&&url.startsWith('/demo-assets/')))];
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
  presentation.cancel();
  setView(next); $('explanation').hidden = true; $('warnings').replaceChildren();
  $('collection-title').textContent = next==='liked'?'Liked tracks':next==='library'?'Your library':'Your daily mix';
  $('collection-description').textContent = next==='liked'?'The tracks you saved along the way.':'Real tracks from ReccoBeats.';
  $('planner-label').textContent = 'LOCAL CATALOG';
  renderTracks(next==='liked'?Object.values(savedSongs).filter(song=>liked.has(songKey(song))):library);
  setStatus(next==='liked'?'Save tracks using the heart beside each song.':'Choose a vibe, search a title or artist, or match your moment.');
}
['home','library','liked'].forEach(name=>$(name+'-nav').addEventListener('click',()=>{requestVersion++;showLibrary(name);}));
$('close-detail').addEventListener('click',()=>{const audio=$('detail-preview').querySelector('audio');if(audio)audio.pause();$('track-detail').hidden=true;});
function chooseMode(next) {
  presentation.cancel();renderTracks(visible);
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

let demoData=null;
const presentation=DemoLoading.create();
function updateContextLabel(){
 const c=surroundings.context;
 $('surroundings').textContent=`${surroundings.location} · ${surroundings.local_time.slice(11,16)} ${c.time_of_day} · ${c.season} · ${c.weather}, ${c.temperature_c}°C (weather snapshot ${surroundings.observed_at.slice(0,10)})`;
}
function search(){
 if(!demoData)return;
 $('empty-state').hidden=true;$('explanation').hidden=true;$('track-count').textContent='Preparing…';setStatus('Preparing your mix…');
 presentation.start($('tracks'),()=>{
 const started=performance.now();
 try{
  const result=DemoEngine.recommend(demoData,{location_id:$('demo-location').value,language:$('language').value,request:$('request').value,search_mode:mode});
  surroundings=result.surroundings;environment=surroundings.context;updateContextLabel();lastResult=result;setView('home');
  $('collection-title').textContent=mode==='title'?'Search results':$('request').value.trim()?'Your vibe mix':'Your daily mix';
  $('collection-description').textContent=mode==='title'?`Matches in the prepared catalog`:`${surroundings.location} · ${result.regional.regional_tracks} language matches · ranked fresh`;
  renderTracks(result.recommendations);
  $('planner-label').textContent=mode==='title'?'LOCAL CATALOG SEARCH':'LOCAL AUDIO MATCH';
  $('warnings').replaceChildren(...result.warnings.map(w=>text('p','warning',w)));
  $('grounding').replaceChildren(...result.grounding.map(g=>text('p','',g)));
  $('trace').textContent=JSON.stringify({profile:result.profile,context:result.environment,weather_live:false,weather_observed_at:surroundings.observed_at,language_targets:result.regional.language_targets,external_requests:0,trace:result.trace},null,2);
  $('explanation').hidden=false;
  const elapsed=performance.now()-started;
  setStatus(result.ok?`${result.recommendations.length} real tracks · ${elapsed.toFixed(1)} ms local ranking · 0 external requests · Match is a local ranking score.`:result.message);
  $('status').dataset.elapsedMs=elapsed.toFixed(2);
 }catch(error){setStatus(error.message);}
 });
}
$('search-form').addEventListener('submit',event=>{event.preventDefault();search();});
$('demo-location').addEventListener('change',search);
$('language').addEventListener('change',search);
async function init(){
 updateLikes();setStatus('Loading the prepared local catalog…');
 try{
  const response=await fetch('/api/demo/bootstrap');if(!response.ok)throw Error('Prepared catalog is unavailable.');
  demoData=await response.json();library=demoData.catalog.songs;
  for(const p of demoData.locations){const option=document.createElement('option');option.value=p.id;option.textContent=p.name;$('demo-location').append(option);}
  for(const [code,name] of Object.entries(demoData.languages)){const option=document.createElement('option');option.value=code;option.textContent=name;$('language').append(option);}
  const requested=new URLSearchParams(location.search).get('location');if(demoData.locations.some(p=>p.id===requested))$('demo-location').value=requested;
  $('model-health').textContent=`Instant demo · ${library.length} real tracks · ${demoData.locations.length} prepared locations · Local text + audio features`;
  search();
 }catch(error){setStatus(error.message);}
}
init();
