"use strict";
const $ = id => document.getElementById(id);
let id, p, transcript, active = "segments", busy = false, playingAsset, taskTimer, generation = 0;
let waitingChat = false;
let previewFrame = 0, captionKey = "";
let sampleId;
let wordStart = null, wordEnd = null, wordPage = 0;
const WORD_PAGE_SIZE = 160;
const video = $("source"), brollImage = $("brollImage"), brollVideo = $("brollVideo");
const presenterVideo = $("presenterVideo"), presenterVoice = $("presenterVoice");
const brollAssets = () => p.assets.filter(x=>x.kind!=="presenter");
const speakerAssets = () => p.assets.filter(x=>x.kind==="presenter");
const layers = {segments:"Đoạn cắt", captions:"Phụ đề", titles:"Chữ nhấn", zooms:"Zoom", graphics:"Đồ họa", brolls:"Cảnh trám", words:"Lời nói"};
const basicLayers = ["segments", "captions", "words"];
const media = file => "/api/projects/" + id + "/media/" + encodeURIComponent(file);
function message(text, error=false) { $("status").textContent=text; $("status").hidden=!text; $("status").classList.toggle("error",error); }
async function api(url, data, binary=false) {
  const reply = await fetch(url, data === undefined ? {} : {method:"POST", headers:{"X-PBAI-Editor":"1", "Content-Type":binary?"application/octet-stream":"application/json"}, body:binary?data:JSON.stringify(data)});
  const output = await reply.json();
  if (!reply.ok) throw Error(output.error || "Không xử lý được.");
  return output;
}
const route = action => "/api/projects/" + id + (action ? "/" + action : "");
async function menu() {
  const rows = await api("/api/projects");
  const featured = rows.find(x=>x.featuredSample);
  sampleId = featured?.id;
  // Servers started before the update omit the sample flag from the list.
  if (!sampleId && rows.length && !("featuredSample" in rows[0])) {
    const candidate = rows.find(x=>x.title==="Video mẫu · Người dẫn chào");
    if (candidate && (await api("/api/projects/"+candidate.id)).project.featuredSample) sampleId=candidate.id;
  }
  $("sample").disabled = busy || !sampleId;
  $("sample").hidden = !sampleId;
  $("noSample").hidden = !!sampleId;
  $("projects").replaceChildren(new Option("Chọn dự án", ""), ...rows.map(x => new Option(x.title,x.id)));
  $("projects").value = id || "";
}
function lock(v) {
  const wasBusy=busy;
  busy=v;
  for (const x of document.querySelectorAll("button, input, select, textarea")) x.disabled = v;
  $("sample").disabled = v || !sampleId;
  if(wasBusy&&!v&&p) {table(); speakerControls();}
}
function output(value) {
  $("output").hidden=!value;
  if (value) $("output").href=media("export.mp4");
}
function apply(r) {
  if (r.transcript?.words.length !== transcript?.words.length || r.id !== id) resetWords();
  p=r.project; transcript=r.transcript;
  const frame = video.closest(".frame");
  frame.classList.toggle("generated", p.generated === true);
  frame.classList.toggle("social", p.style === "social-talking-head");
  const theme = p.theme || {};
  for (const [name, key] of [["accent","accent"],["ink","ink"],["paper","paper"],["bg","bg"],["font","titleFont"]]) {
    if (theme[key]) frame.style.setProperty("--social-" + name, theme[key]);
    else frame.style.removeProperty("--social-" + name);
  }
  frame.dataset.caption = theme.caption || "pill";
  $("scriptOutput").hidden = !r.hasScript;
  if (r.hasScript) $("scriptOutput").href = media("Kich-ban-dung.txt");
  $("home").hidden=true;
  $("editor").hidden=false;
  $("title").value=p.title;
  $("projectName").textContent=p.title || "Video quay thô";
  $("seek").max=p.source.duration;
  output(r.export);
  table();
  speakerControls();
  preview();
}
async function open(job, auto=false) {
  if (!job) return;
  lock(true);
  if (taskTimer) clearTimeout(taskTimer);
  const gen = ++generation, r=await api("/api/projects/"+job);
  if (gen !== generation) return;
  resetWords();
  $("chatLog").replaceChildren();
  $("chatLog").hidden=true;
  $("chatForm").reset();
  $("chatGenerationOptions").open=false;
  $("avatarForm").reset();
  for (const key of ["savedProjects", "advanced", "speakerBox", "avatarBox"]) $(key).open=false;
  active="segments";
  waitingChat=false;
  id=job;
  history.replaceState(null,"","/?project="+job);
  video.src=media("source.mp4");
  playingAsset=null;
  apply(r);
  lock(true);
  await menu();
  if (["queued","running"].includes(r.task?.state)) poll(gen);
  else if (auto) await analyze();
  else { message(""); lock(false); }
}
function text(tag,t) { const e=document.createElement(tag); e.textContent=t; return e; }
function button(label,fn) { const b=text("button",label); b.type="button"; b.onclick=fn; return b; }
function field(row,key,type) {
  const el=document.createElement("input");
  el.type=type;
  el.setAttribute("aria-label", {start:"Bắt đầu",end:"Kết thúc",keep:"Giữ đoạn",scale:"Mức zoom",text:"Nội dung"}[key]);
  if(type==="checkbox") el.checked=row[key];
  else { el.value=row[key]; if(type==="number") {el.step=".01"; el.min=key==="scale"?"1":"0"; el.max=key==="scale"?"1.35":p.source.duration;} else el.maxLength=220; }
  el.oninput=()=> {
    row[key]=type==="checkbox"?el.checked:type==="number"?el.valueAsNumber:el.value;
    if(key==="text") delete row.wordStarts;
    if(type==="checkbox") el.closest("tr").classList.toggle("cut",!el.checked);
    output(null); if(active==="segments") timeline(); preview();
  };
  return el;
}
function modeField(row, options) {
  const el=document.createElement("select");
  el.setAttribute("aria-label","Kiểu hiển thị");
  el.replaceChildren(...options.map(([key,label])=>new Option(label,key)));
  el.value=row.mode || "";
  el.onchange=()=>{if(el.value) row.mode=el.value; else delete row.mode; output(null);preview();};
  return el;
}
function resetWords() { wordStart=wordEnd=null; wordPage=0; }
function wordRange(words) {
  if (wordStart===null) return null;
  const first=Math.min(wordStart,wordEnd ?? wordStart), last=Math.max(wordStart,wordEnd ?? wordStart);
  if (!words[first] || !words[last]) return null;
  return {first,last,start:words[first].start,end:words[last].end};
}
function markWords(keep) {
  const range=wordRange(transcript?.words || []);
  if (!range) return;
  let {start,end}=range;
  if (p.source.duration-start<.1) start=Math.max(0,p.source.duration-.1);
  end=Math.min(p.source.duration,Math.max(end,start+.1));
  const segments=[{start,end,keep,reason:keep?"Chọn từ lời nói":"Cắt từ lời nói"}];
  for (const row of p.segments) {
    if (row.end<=start||row.start>=end) segments.push(row);
    else {
      if (start-row.start>=.1-.00001) segments.push({...row,end:start});
      if (row.end-end>=.1-.00001) segments.push({...row,start:end});
    }
  }
  if (!segments.some(s=>s.keep)) return message("Cần giữ ít nhất một đoạn.",true);
  p.segments=segments.sort((a,b)=>a.start-b.start);
  output(null); wordStart=wordEnd=null; table(); preview();
  message(keep?"Đã đánh dấu giữ đoạn đã chọn.":"Đã đánh dấu cắt đoạn đã chọn.");
}
function wordTable(box) {
  const words=transcript?.words || [];
  if (!words.length) {box.append(text("p","Chưa có lời nói được nhận dạng."));return;}
  const range=wordRange(words), pages=Math.ceil(words.length/WORD_PAGE_SIZE), from=wordPage*WORD_PAGE_SIZE;
  const bar=document.createElement("div");bar.className="tools";
  const prev=button("Trang trước",()=>{wordPage--;table();}), next=button("Trang sau",()=>{wordPage++;table();});
  const keep=button("Giữ phần chọn",()=>markWords(true)), cut=button("Cắt phần chọn",()=>markWords(false));
  prev.disabled=wordPage===0;next.disabled=wordPage===pages-1;
  keep.disabled=cut.disabled=!range;
  const clear=button("Bỏ chọn",()=>{wordStart=wordEnd=null;table();});clear.disabled=!range;
  box.append(text("p","Bấm từ đầu và từ cuối của đoạn. Sau đó chọn giữ hoặc cắt."));
  bar.append(prev,text("span",(wordPage+1)+" / "+pages),next,keep,cut,clear);
  box.append(bar);
  if (range) box.append(text("p","Đã chọn: "+range.start.toFixed(2)+" – "+range.end.toFixed(2)+" s"));
  const list=document.createElement("div");list.className="word-list";
  words.slice(from,from+WORD_PAGE_SIZE).forEach((w,i)=>{
    const index=from+i;
    const b=button(w.word,()=>{
      if (wordStart===null||wordEnd!==null) {wordStart=index;wordEnd=null;}
      else wordEnd=index;
      video.pause();jump(w.start);table();
      $("word-"+index)?.focus();
    });
    b.className="word";b.id="word-"+index;b.title=w.start.toFixed(2)+" s";
    b.setAttribute("aria-pressed",String(!!range&&index>=range.first&&index<=range.last));
    if (!p.segments.some(s=>s.keep&&s.start<w.end&&s.end>w.start)) b.classList.add("removed");
    list.append(b);
  });
  box.append(list);
}
function table() {
  timeline();
  const tab = key => {
    const b=button(layers[key],()=>{active=key;table();}); b.setAttribute("aria-pressed",String(active===key)); return b;
  };
  $("tabs").replaceChildren(...basicLayers.map(tab));
  $("advancedTabs").replaceChildren(...Object.keys(layers).filter(key=>!basicLayers.includes(key)).map(tab));
  const box=$("content"); box.replaceChildren();
  if(active==="words") return wordTable(box);
  const grid=document.createElement("table"), header=grid.createTHead().insertRow(), body=grid.createTBody();
  const label={segments:"Giữ / bỏ", zooms:"Tỉ lệ", brolls:"Tệp cảnh trám"}[active] || "Nội dung";
  for(const x of ["Từ (s)","Đến (s)",label,""]) header.append(text("th",x));
  for(const [i,row] of p[active].entries()) {
    const tr=body.insertRow();
    for(const key of ["start","end"]) tr.insertCell().append(field(row,key,"number"));
    const cell=tr.insertCell();
    if(active==="segments") {
      cell.append(field(row,"keep","checkbox"),document.createTextNode(row.reason || "Giữ đoạn"));
      if(!row.keep) tr.className="cut";
    } else if(active==="zooms") {
      cell.append(field(row,"scale","number"), modeField(row,[["","Zoom mượt"],["cut","Cắt cận"]]));
    }
    else if(active==="brolls") {
      const a=document.createElement("select"); a.setAttribute("aria-label","Cảnh trám");
      a.replaceChildren(...brollAssets().map(x=>new Option(x.name,x.id))); a.value=row.asset;
      a.onchange=()=>{row.asset=a.value;output(null);preview();};cell.append(a);
      if(p.style==="social-talking-head") cell.append(modeField(row,[["","Toàn màn hình"],["inset","Ô minh họa"]]));
    } else {
      cell.append(field(row,"text","text"));
      if(active==="graphics" && p.style==="social-talking-head") {
        cell.append(modeField(row,[["","Thẻ chữ"],["point","Ý chính"],["takeaway","Chốt ý"],["card","Thẻ toàn màn hình"]]));
      }
    }
    tr.insertCell().append(button("Xem",()=>jump(row.start)),button("Xóa",()=>{p[active].splice(i,1);output(null);table();preview();}));
  }
  box.append(grid,button("Thêm dòng",()=>add(active)));
}
function timed(start, duration) {
  let end=Math.min(p.source.duration,start+duration);
  return {start:Number(start.toFixed(3)), end:Number(end.toFixed(3))};
}
function add(layer) {
  try {
    const row=timed(video.currentTime, 2);
    if (row.end-row.start<.1) throw Error("Chọn một mốc sớm hơn.");
    if(layer==="segments"){row.keep=true;row.reason="";}
    else if(layer==="zooms") row.scale=1.09;
    else if(layer==="brolls") {if(!brollAssets().length) throw Error("Hãy thêm ảnh hoặc video cảnh trám trước."); row.asset=brollAssets().at(-1).id;}
    else row.text=layer==="captions"?"Phụ đề mới":"Chữ mới";
    p[layer].push(row); p[layer].sort((a,b)=>a.start-b.start);
    active=layer;output(null);table();preview();
  } catch(e){message(e.message,true);}
}
function split() {
  const t=Number(video.currentTime.toFixed(3)), i=p.segments.findIndex(s=>s.start+.1<=t && s.end-.1>=t);
  if(i<0) return message("Chọn một mốc nằm bên trong đoạn cần tách.",true);
  const s=p.segments[i];p.segments.splice(i,1,{...s,end:t},{...s,start:t});
  active="segments";output(null);table();
}
function current(layer,t) { return p[layer].find(r=>r.start<=t && t<r.end); }
function timeline() {
  const bar=$("timeline"), duration=p.source.duration;
  const spans=p.segments.filter(s=>s.keep&&Number.isFinite(s.start)&&s.end>s.start).map(s=>{
    const el=document.createElement("span");
    el.style.left=100*s.start/duration+"%";
    el.style.width=100*(s.end-s.start)/duration+"%";
    return el;
  });
  bar.replaceChildren(...spans);
}
function speakerControls() {
  const assets=speakerAssets(), row=p.presenter, select=$("speakerAsset");
  const chosen=row?.asset || (assets.some(a=>a.id===select.value)?select.value:assets.at(-1)?.id);
  select.replaceChildren(new Option("Chọn video người nói",""),...assets.map(a=>new Option(a.name,a.id)));
  select.value=chosen || "";
  const asset=assets.find(a=>a.id===chosen);
  $("speakerPlace").disabled=busy||!asset;
  $("speakerAsset").disabled=busy||!assets.length;
  for(const field of ["speakerPosition","speakerStart","speakerEnd","speakerRemove","speakerMatte"]) $(field).disabled=busy||!row;
  $("speakerAudio").disabled=busy||!row||!asset?.hasAudio;
  $("speakerAlpha").disabled=busy||!row||!asset?.matte;
  $("speakerStart").value=row?.start ?? "";
  $("speakerEnd").value=row?.end ?? "";
  $("speakerPosition").value=row?.position || "bottom-right";
  $("speakerAudio").checked=!!row?.voice;
  $("speakerAlpha").checked=!!row?.transparent;
}
function stageSpeaker(asset, at) {
  if(!asset) throw Error("Hãy nhập hoặc chọn video người nói trước.");
  const range=timed(at,asset.duration);
  if(range.end-range.start<.1) throw Error("Chọn vị trí sớm hơn trong video chính.");
  p.presenter={...range,asset:asset.id,position:p.presenter?.position||"bottom-right",
               voice:!!asset.hasAudio,transparent:!!asset.matte};
  output(null);speakerControls();preview();
}
function updateSpeaker() {
  if(!p.presenter)return;
  Object.assign(p.presenter,{start:$("speakerStart").valueAsNumber,end:$("speakerEnd").valueAsNumber,
    position:$("speakerPosition").value,voice:$("speakerAudio").checked,transparent:$("speakerAlpha").checked});
  output(null);preview();
}
function syncMedia(el, file, at, playing) {
  if(!file) {el.pause();return;}
  const url=media(file);
  if(el.getAttribute("src")!==url) el.src=url;
  if(Number.isFinite(el.duration)&&Math.abs(el.currentTime-at)>.12) el.currentTime=Math.min(at,el.duration);
  if(playing&&el.paused) el.play().catch(()=>{});
  if(!playing) el.pause();
}
function speakerPreview(t) {
  const row=p.presenter, asset=row&&p.assets.find(a=>a.id===row.asset);
  const at=t-(row?.start??0), show=asset&&at>=0&&t<row.end&&at<asset.duration;
  const voice=show&&row.voice&&at<asset.audioDuration;
  presenterVideo.hidden=!show;
  if(show) presenterVideo.className="presenter "+row.position+(row.transparent?" matte":"");
  syncMedia(presenterVideo,show&&(row.transparent?asset.matte:asset.file),at,!video.paused);
  syncMedia(presenterVoice,voice&&asset.file,at,!video.paused);
  video.volume=voice ? .25 : 1;
}
function scenePreview(el, kind, t, a, b, ends=true) {
  const edge = Math.min(.28,(b-a)/4);
  const f = edge>0 ? Math.max(0,Math.min(1,(t-a)/edge,ends ? (b-t)/edge : 1)) : 1;
  const u = (1-Math.cos(Math.PI*f))/2;
  el.style.opacity = kind && kind!=="wipe" ? String(u) : "";
  el.style.transform = kind==="slide" ? `translateX(${8*(1-u)}%)` : "";
  el.style.clipPath = kind==="wipe" ? `inset(0 ${100*(1-u)}% 0 0)` : "";
}
function preview() {
  if(!p) return;
  let t=video.currentTime;
  if($("skipCuts").checked&&!video.paused&&!video.seeking&&!p.segments.some(s=>s.keep&&s.start<=t&&t<s.end)){
    const next=p.segments.filter(s=>s.keep&&s.start>t).sort((a,b)=>a.start-b.start)[0];
    if(next){video.currentTime=next.start;t=next.start;}else video.pause();
  }
  $("seek").value=t;$("clock").textContent=t.toFixed(2)+" s";
  $("timeline").style.setProperty("--seek",100*t/p.source.duration+"%");
  const social=p.style==="social-talking-head", theme=p.theme;
  const transition=social ? theme?.transition || "fade" : "";
  const final = p.segments.findLast(s=>s.keep)?.end ?? p.source.duration;
  for(const layer of ["captions","titles","graphics"]){
    const row=current(layer,t), el=$(layer), value=row?.text || "";
    el.dataset.mode=row?.mode || "";
    const starts=layer==="captions"&&p.style==="social-talking-head" ? row?.wordStarts : null;
    if(layer==="captions"){
      const key=value+"|"+(starts?.join(",") || "");
      if(captionKey!==key){
        const line=text("span",starts ? "" : value);
        if(starts) value.split(/\s+/).forEach((word,i)=>{
          const token=text("b",word);token.className="cue-token";
          if(i) line.append(" ");
          line.append(token);
        });
        el.replaceChildren(...(value?[line]:[]));
        captionKey=key;
      }
      if(starts) {
        const index=starts.findLastIndex(start=>start<=t-row.start);
        for(const [i,token] of Array.from(el.firstChild.children).entries()) token.classList.toggle("active",i===index);
      }
    } else {
      if(el.textContent!==value) el.replaceChildren(...(value?[text("span",value)]:[]));
      const card=row?.mode==="card";
      scenePreview(el,card?transition:"",t,row?.start ?? 0,row?.end ?? 0,row?.end<final-1/30);
      if(row && el.firstChild && theme && !card){
        const length=row.end-row.start;
        const fade=Math.min(1,(row.end-t)/Math.min(.18,length/4));
        const u=1-(1-Math.min(1,(t-row.start)/Math.min(.28,length/2)))**2;
        el.firstChild.style.opacity=Math.min(u,fade);
        const remain=1-u;
        el.firstChild.style.transform = theme.motion==="pop" ? `scale(${1-.16*remain})` :
          theme.motion==="rise" ? `translateY(${32/10.8*remain}cqw)` : `translateX(${-40/10.8*remain}cqw)`;
      }
    }
  }
  const zoom=current("zooms",t);
  const ease=zoom ? Math.min((zoom.end-zoom.start)/3,.42) : 1;
  const z=zoom ? Math.min(1,(t-zoom.start)/ease,(zoom.end-t)/ease) : 0;
  const progress=zoom?.mode==="cut" ? 1 : z<.5 ? 2*z*z : 1-2*(1-z)*(1-z);
  video.style.transform="scale("+ (zoom ? 1+(zoom.scale-1)*progress : 1) +")";
  const row=current("brolls",t), a=p.assets.find(a=>a.id===row?.asset);
  const showVideo=a?.kind==="video" && t-row.start<a.duration;
  brollImage.className=brollVideo.className="broll"+(row?.mode==="inset"?" inset":"");
  brollImage.hidden=a?.kind!=="image";brollVideo.hidden=!showVideo;
  const length=row && a ? Math.min(row.end-row.start,a.duration ?? Infinity) : 0;
  for(const el of [brollImage,brollVideo]) scenePreview(el,transition,t,row?.start ?? 0,(row?.start ?? 0)+length);
  if(a && playingAsset!==a.id){
    (a.kind==="image" ? brollImage : brollVideo).src=media(a.file);
    playingAsset=a.id;
  }
  if(showVideo){
    if(Number.isFinite(brollVideo.duration)&&Math.abs(brollVideo.currentTime-(t-row.start))>.12) brollVideo.currentTime=t-row.start;
    if(!video.paused&&brollVideo.paused) brollVideo.play().catch(()=>{});
    if(video.paused) brollVideo.pause();
  } else brollVideo.pause();
  speakerPreview(t);
}
function jump(t){if(p && Number.isFinite(t)) video.currentTime=Math.max(0,Math.min(p.source.duration,t));}
async function poll(gen=generation) {
  if(gen!==generation) return;
  lock(true);
  try{
    const r=await api(route()), task=r.task;
    if (["queued","running"].includes(task?.state)){
      message(task.kind==="render"?"Đang dựng và kiểm tra MP4…":task.kind==="avatar"?"Đang tạo người dẫn có cử chỉ trên HeyGen. Anh có thể mở lại dự án để xem tiến độ.":task.kind==="matte"?"Đang tách nền người nói. Lần đầu có thể tải model; clip dài cần thêm thời gian.":"Đang nhận giọng và tạo bản dựng… Lần đầu có thể tải model.");
      taskTimer=setTimeout(()=>poll(gen),1200); return;
    }
    apply(r);
    if(task?.state==="done"&&task.kind==="avatar") $("speakerBox").open=true;
    const result=task?.state==="failed"?task.error:task?.kind==="render"?"MP4 đã sẵn sàng để tải.":task?.kind==="avatar"?"Đã ghép người dẫn AI. Phát để xem cử chỉ và khẩu hình trước khi xuất.":task?.kind==="matte"?"Đã tách nền và bật lớp người nói trong suốt.":r.transcript?.words.length?"Đã cập nhật bản dựng. Anh có thể xem lại trước khi xuất.":"Không nhận được lời rõ. Video gốc vẫn được giữ.";
    message(result,task?.state==="failed");
    if(waitingChat) chatLine(result,task?.state==="failed"?"error":"answer");
  }catch(e){message(e.message,true);}
  waitingChat=false;
  lock(false);
}
function draft(){return {...p,title:$("title").value};}
async function analyze() {
  await api(route("analyze"),{language:$("language").value}); resetWords(); return poll();
}
const guard=fn=>async(...args)=>{try{await fn(...args);}catch(e){lock(false);message(e.message,true);}};
function chatLine(value, side) {
  const log=$("chatLog"), line=text("p",value);
  line.className=side;
  log.hidden=false;log.append(line);
  if(log.children.length>30)log.firstElementChild.remove();
  log.scrollTop=log.scrollHeight;
}
async function watchGeneration(job) {
  if (!/^[a-f0-9]{32}$/.test(job)) throw Error("Mã yêu cầu tạo video không hợp lệ.");
  const url=new URL(location.href);
  url.searchParams.set("generation",job);
  history.replaceState(null,"",url);
  lock(true);
  const steps={script:"Đang viết lời thoại…",image:"Đang tạo hình người dẫn…",voice:"Đang tạo giọng đọc…",
    transcribe:"Đang nhận lời và dựng theo giọng gốc…",
    animate:"Đang làm khẩu hình và chuyển động đầu. Video dài có thể mất vài phút…",render:"Đang dựng và xuất MP4…"};
  message("Đang chuẩn bị tạo video…");
  try {
    for (;;) {
      const task=await api("/api/generations/"+job);
      if(task.state==="done") {
        await open(job);
        message("Video mới đã sẵn sàng. Bấm Phát để xem hoặc Tải MP4.");
        return;
      }
      if(task.state==="failed") throw Error(task.error || "Không tạo được video.");
      message(steps[task.stage] || "Đang đợi tới lượt tạo video…");
      await new Promise(resolve=>setTimeout(resolve,1800));
    }
  } finally {
    const current=new URL(location.href);
    if(current.searchParams.has("generation")) {
      current.searchParams.delete("generation");
      history.replaceState(null,"",current);
    }
    lock(false);
  }
}
$("generateForm").onsubmit=guard(async e=>{
  e.preventDefault();
  if(busy)return;
  lock(true);
  const input=await generationFields($("videoBrief").value,$("videoScript").value,$("videoPhoto").files[0]);
  const reference=$("videoReference").files[0];
  if(reference) {
    message("Đang nhập video thô để làm cảnh minh họa…");
    input.sourceProject=(await api("/api/projects?name="+encodeURIComponent(reference.name),reference,true)).id;
  }
  const r=await api("/api/generations",input);
  await watchGeneration(r.generationId);
  $("generateForm").reset();
});
async function generationFields(brief,script,photo) {
  if(!brief.trim()&&!script.trim())throw Error("Nhập mô tả hoặc kịch bản trước khi tạo video.");
  if(photo && (!photo.size||photo.size>8*1024*1024))throw Error("Ảnh người dẫn phải nhỏ hơn 8 MB.");
  return {brief,script,image:photo?await base64File(photo):null};
}
async function sendCommand(command, script="", photo=null) {
  if(busy)return;
  if(!command.trim()&&!script.trim())return message("Nhập lệnh, mô tả hoặc kịch bản.",true);
  lock(true);chatLine(command.trim()||"Tạo video từ kịch bản đã nhập","request");
  try {
    const r=photo||script.trim()
      ?await api("/api/generations",{...await generationFields(command,script,photo),sourceProject:id})
      :await api(route("command"),{command,project:draft(),language:$("language").value});
    if(r.generationId) {
      chatLine("Đang tạo dự án mới, dùng video hiện tại làm cảnh minh họa.","answer");
      await watchGeneration(r.generationId);
      return;
    }
    $("command").value="";
    if(r.project) {
      p=r.project;output(null);preview();lock(false);
      $("speakerBox").open=$("speakerBox").open||!!p.presenter;
      chatLine(r.message,"answer");message(r.message);
    } else {
      chatLine(r.kind==="matte"?"Đang xử lý tách nền…":"Đã nhận lệnh, đang xử lý…","answer");
      waitingChat=true;await poll();
    }
  } catch(e) {chatLine(e.message,"error");message(e.message,true);lock(false);}
}
$("chatForm").onsubmit=e=>{e.preventDefault();sendCommand($("command").value,$("chatScript").value,$("chatPhoto").files[0]);};
$("advanced").ontoggle=()=>{
  if(!$("advanced").open && p && !basicLayers.includes(active)){active="segments";table();}
};
$("speakerUpload").onchange=guard(async e=>{
  const f=e.target.files[0];if(!f)return;
  lock(true);message("Đang nhập video người nói…");
  const asset=await api(route("assets")+"?presenter=1&name="+encodeURIComponent(f.name),f,true);
  e.target.value="";p.assets.push(asset);stageSpeaker(asset,0);lock(false);
  message("Đã ghép người nói. Anh có thể đổi góc, tách nền hoặc lưu.");
});
$("speakerPlace").onclick=guard(()=>stageSpeaker(speakerAssets().find(a=>a.id===$("speakerAsset").value),video.currentTime));
$("speakerRemove").onclick=()=>{p.presenter=null;output(null);speakerControls();preview();};
$("speakerMatte").onclick=()=>sendCommand("Tách nền người nói");
function base64File(file) {
  return new Promise((resolve,reject)=>{
    const r=new FileReader();
    r.onerror=()=>reject(Error("Không đọc được tệp đã chọn."));
    r.onload=()=>resolve(r.result.split(",",2)[1]);
    r.readAsDataURL(file);
  });
}
$("avatarForm").onsubmit=guard(async e=>{
  e.preventDefault();
  if(busy)return;
  const image=$("avatarImage").files[0], audio=$("avatarAudio").files[0];
  if(!image||!audio||[image,audio].some(f=>!f.size||f.size>8*1024*1024))
    throw Error("Chọn ảnh và giọng đọc, mỗi tệp tối đa 8 MB.");
  lock(true);message("Đang chuẩn bị ảnh và giọng đọc…");
  const [im,speech]=await Promise.all([base64File(image),base64File(audio)]);
  await api(route("avatar"),{project:draft(),image:im,audio:speech,industry:$("avatarIndustry").value,
                            motion:$("avatarMotion").value,consent:$("avatarConsent").checked});
  $("avatarForm").reset();
  await poll();
});
for(const field of ["speakerPosition","speakerStart","speakerEnd","speakerAudio","speakerAlpha"]) $(field).onchange=updateSpeaker;
$("projects").onchange=guard(e=>open(e.target.value));
$("sample").onclick=guard(()=>open(sampleId));
$("chooseVideo").onclick=$("newVideo").onclick=()=>$("upload").click();
const importVideo=guard(async f=>{
  if(!f || busy)return;
  lock(true); message("Đang chép và chuẩn hóa video…");
  const r=await api("/api/projects?name="+encodeURIComponent(f.name),f,true);
  await open(r.id,true);
});
$("upload").onchange=e=>{
  const f=e.target.files[0];
  e.target.value="";
  importVideo(f);
};
const dropZone=$("dropZone");
dropZone.ondragover=e=>{
  if(!e.dataTransfer.types.includes("Files"))return;
  e.preventDefault(); e.dataTransfer.dropEffect=busy?"none":"copy";
  dropZone.classList.toggle("is-dragover",!busy);
};
dropZone.ondragleave=e=>{if(!dropZone.contains(e.relatedTarget))dropZone.classList.remove("is-dragover");};
dropZone.ondrop=e=>{
  e.preventDefault(); dropZone.classList.remove("is-dragover");
  importVideo(e.dataTransfer.files[0]);
};
$("asset").onchange=guard(async e=>{
  const f=e.target.files[0];if(!f)return;
  lock(true);const asset=await api(route("assets")+"?name="+encodeURIComponent(f.name),f,true);
  e.target.value="";p.assets.push(asset);lock(false); message("Đã nhập cảnh trám. Chọn «Đặt cảnh trám» để chèn vào video.");table();
});
$("place").onclick=()=>add("brolls");
$("split").onclick=split;
$("analyze").onclick=guard(analyze);
$("save").onclick=guard(async()=>{lock(true);p=await api(route("save"),draft());await menu();lock(false);message("Đã lưu dự án.");});
$("downloadProject").onclick=guard(async()=>{
  lock(true);
  p=await api(route("save"),draft());
  const url=URL.createObjectURL(new Blob([JSON.stringify(p,null,2)+"\n"],{type:"application/json"}));
  const a=document.createElement("a");a.download="project.json";a.href=url;a.click();
  setTimeout(()=>URL.revokeObjectURL(url),5000);
  await menu();lock(false);message("Đã lưu và tải project.json.");
});
$("render").onclick=guard(async()=>{lock(true);await api(route("render"),draft());await poll();});
$("title").oninput=e=>{ $("projectName").textContent=e.target.value || "Video quay thô"; output(null); };
$("seek").oninput=e=>jump(Number(e.target.value));
$("skipCuts").onchange=preview;
$("play").onclick=()=>video.paused?video.play().catch(e=>message(e.message,true)):video.pause();
for(const ev of ["timeupdate","seeked","loadeddata","play","pause"]) video.addEventListener(ev,()=>{ $("play").textContent=video.paused?"Phát":"Tạm dừng";preview();});
video.addEventListener("play",()=>{
  function advance(){
    previewFrame=0;
    if(video.paused || video.ended) return;
    preview();
    previewFrame=requestAnimationFrame(advance);
  }
  if(!previewFrame) previewFrame=requestAnimationFrame(advance);
});
guard(async()=>{
  const params=new URL(location.href).searchParams;
  await menu();
  if(params.has("project")) await open(params.get("project"));
  if(params.has("generation")) await watchGeneration(params.get("generation"));
})();
