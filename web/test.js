const $=id=>document.getElementById(id);
async function post(path,payload){
  const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload),signal:AbortSignal.timeout(180000)});
  const data=await response.json();if(!response.ok)throw new Error(data.error || 'Request failed');return data;
}
$('check-model').addEventListener('click',async()=>{
  $('check-model').disabled=true;$('model-health').textContent='Making a live Codex request using the saved login…';
  try{const d=await post('/api/model/check',{});$('model-health').textContent=d.ok?`Codex verified · ${d.authentication==='chatgpt'?'ChatGPT subscription':d.authentication} · live response in ${(d.elapsed_ms/1000).toFixed(1)}s`:('Codex check failed: '+d.error);}
  catch(e){$('model-health').textContent=e.message;}finally{$('check-model').disabled=false;}
});
$('test-form').addEventListener('submit',async event=>{
  event.preventDefault();$('test-submit').disabled=true;$('test-status').textContent='Resolving location and fetching live weather…';$('test-catalog').textContent='';$('test-tracks').replaceChildren();$('test-warnings').replaceChildren();
  const input=$('test-location').value.trim(),parts=input.split(',').map(s=>s.trim());
  const coords=parts.length===2&&parts.every(p=>p!==''&&Number.isFinite(Number(p)));
  const payload=coords?{latitude:Number(parts[0]),longitude:Number(parts[1])}:{location:input};
  let environment=null;
  try{
    environment=await post('/api/context',payload);const c=environment.context;
    $('test-status').textContent=`${environment.location} · ${c.weather} · ${c.temperature_c}°C · ${environment.local_time} (${environment.timezone}) · ${c.time_of_day} · ${c.season} · Country: ${environment.region?.country_code || 'unavailable'}`;
    $('test-json').textContent=JSON.stringify({environment},null,2);
    $('test-catalog').textContent='Weather resolved. Finding ReccoBeats tracks and ranking your mix…';
    const r=await post('/api/recommend',{request:'music for right now',context:c,region:environment.region || {},provider:$('test-provider').value});
    $('test-catalog').textContent=`${r.catalog_source || 'reccobeats'}: ${r.catalog_status || 'live'} · Actual ranking: ${r.provider} · ${r.recommendations.length} tracks${r.regional?.country_code?' · '+r.regional.regional_tracks+' regional ('+r.regional.country_code+')':''}`;
    for(const warning of r.warnings || []){const p=document.createElement('p');p.className='warning';p.textContent=warning;$('test-warnings').append(p);}
    for(const song of r.recommendations){const li=document.createElement('li');li.textContent=`${song.title} — ${song.artist}${song.regional_evidence?.length?' · regional artist':''} · ${song.genre} · ${Number.isFinite(song.fit)?Math.round(song.fit*100)+'% model fit':song.regional_evidence?.length?'regional discovery':'catalog/feature match'}`;$('test-tracks').append(li);}
    if(!r.ok)$('test-catalog').textContent+=' · '+r.message;
    $('test-json').textContent=JSON.stringify({environment,recommendation:r},null,2);
  }catch(error){const message=error.name==='TimeoutError'?'Request timed out. Please retry.':error.message;if(environment)$('test-catalog').textContent='Music lookup failed: '+message;else $('test-status').textContent='Location lookup failed: '+message;}
  finally{$('test-submit').disabled=false;}
});
