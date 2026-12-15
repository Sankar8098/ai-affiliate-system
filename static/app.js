const $=id=>document.getElementById(id);
async function saveToken(){
  const t=$('token').value.trim().replace(/^["']|["']$/g,'');
  if(!t){$('token-msg').textContent='⚠️ Token empty. Railway Variables-la irundhu ADMIN_TOKEN copy panni paste pannunga.';return}
  localStorage.setItem('admin_token',t);
  $('token-msg').textContent='⏳ Token check panren…';
  try{await api('/api/status');$('token-msg').textContent='✅ Token save aayiduchu, login success!';refresh()}
  catch(e){$('token-msg').textContent='❌ Token wrong. Railway → ai-affiliate-system service → Variables → ADMIN_TOKEN full value copy pannunga (space illama).'}
}
function authHeaders(){const t=localStorage.getItem('admin_token')||'';return t?{'X-Admin-Token':t}:{}}
async function api(path,opts={}){const r=await fetch(path,{headers:{'Content-Type':'application/json',...authHeaders()},...opts});if(!r.ok)throw new Error(await r.text());return r.json()}
async function refresh(){
  let s;
  try{s=await api('/api/status')}
  catch(e){$('status').innerHTML='🔒 Admin token save pannunga (mela). Token wrong-na inga error varum.';return}
  $('status').innerHTML=`State: <b>${s.automation_state}</b> • Mode: <b>${s.mode}</b><br>Instagram: ${s.instagram_enabled?'ON':'OFF 🔒'} • DM: ${s.dm_enabled?'ON':'OFF 🔒'}<br>TTS: ${s.tts_provider}<br>Products: ${s.products} • Clicks: ${s.clicks}`;
  const ps=await api('/api/products');
  $('products').innerHTML=ps.map(p=>`<div class="product"><b>${p.name}</b> ${p.is_sample?'(SAMPLE)':''}<br>
    <span class="score">Score ${p.score}/100</span> • ₹${p.price} • ${p.platform} • ${p.status}<br>
    <input type="file" accept="image/*" onchange="upload(${p.id},'image',this)">
    <div class="row"><button onclick="script(${p.id})">Tamil Script</button>
    <button onclick="video(${p.id})">🎬 Reel Generate</button>
    <button onclick="approve(${p.id})">Approve</button></div><div id="msg-${p.id}"></div></div>`).join('')||'Product illa';
  const qs=await api('/api/publish-queue');
  $('queue').innerHTML=qs.map(q=>`<div class="product">Queue #${q.id} • Product ${q.product_id} • <b>${q.status}</b><br>
    <div class="row"><button onclick="preview(${q.job_id})">▶ Preview</button>
    <button onclick="qapprove(${q.id})">Approve</button>
    <button onclick="qprocess(${q.id})">Publish (disabled gate)</button></div></div>`).join('')||'Queue empty';
  $('metrics').textContent=JSON.stringify(await api('/api/metrics'),null,2);
  $('analytics').textContent=JSON.stringify(await api('/api/analytics'),null,2);
  const logs=await api('/api/logs');
  $('logs').textContent=logs.map(l=>`${l.created_at} [${l.level}] ${l.event}: ${l.message}`).join('\n');
}
async function control(a){await api('/api/automation/'+a,{method:'POST'});refresh()}
async function addProduct(){
  await api('/api/products',{method:'POST',body:JSON.stringify({name:$('name').value,price:+$('price').value,mrp:+$('mrp').value,commission_pct:+$('commission').value,rating:+$('rating').value,reviews:+$('reviews').value,platform:$('platform').value,affiliate_url:$('affiliate').value})});
  refresh();
}
async function upload(id,kind,input){const f=new FormData();f.append('file',input.files[0]);await fetch(`/api/products/${id}/${kind}`,{method:'POST',body:f,headers:authHeaders()});$('msg-'+id).textContent='Image uploaded ✅'}
async function script(id){const r=await api(`/api/products/${id}/script`,{method:'POST'});$('msg-'+id).innerHTML='<pre>'+r.script.lines.join('\n')+'\n\n'+r.caption+'</pre>'}
async function approve(id){await api(`/api/products/${id}/approve`,{method:'POST'});refresh()}
async function video(id){
  $('msg-'+id).textContent='Video queue…';
  const r=await api(`/api/products/${id}/generate-video?duration=20`,{method:'POST'});
  const timer=setInterval(async()=>{const jobs=await api('/api/jobs');const j=jobs.find(x=>x.id===r.job_id);
    $('msg-'+id).textContent='Job: '+j.status+(j.error?' '+j.error:'');
    if(j.status==='done'){clearInterval(timer);$('msg-'+id).innerHTML=`<a href="/api/jobs/${j.id}/download">⬇ MP4 Download</a>`}
    if(j.status==='failed')clearInterval(timer);
  },2000);
}
refresh();

async function pipeline(){try{const r=await api('/api/pipeline/run-daily?duration=20',{method:'POST'});alert(JSON.stringify(r,null,2))}catch(e){alert(e.message)}refresh()}

async function preview(jobId){const r=await fetch(`/api/jobs/${jobId}/download`,{headers:authHeaders()});
  if(!r.ok){alert('Video ready illa');return}
  const blob=await r.blob();const v=$('preview');v.src=URL.createObjectURL(blob);v.style.display='block';v.play()}
async function qapprove(id){await api(`/api/publish-queue/${id}/approve`,{method:'POST'});refresh()}
async function qprocess(id){const r=await api(`/api/publish-queue/${id}/process`,{method:'POST'});alert(r.status+(r.error?': '+r.error:''));refresh()}
