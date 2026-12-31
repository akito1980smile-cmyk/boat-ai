'use strict';
const $=id=>document.getElementById(id), names='桐生 戸田 江戸川 平和島 多摩川 浜名湖 蒲郡 常滑 津 三国 びわこ 住之江 尼崎 鳴門 丸亀 児島 宮島 徳山 下関 若松 芦屋 福岡 唐津 大村'.split(' ');
let data=null, all=false, manshuAll=false, selected=null;
let raceTicket=0,detailsCache=new Map(),latestDay=null
function clockNow(){return new Date().toLocaleTimeString('ja-JP',{timeZone:'Asia/Tokyo'})}
async function getJSON(url,timeout=12000){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout)
 try{
  const response=await fetch(url,{cache:'no-store',signal:controller.signal,referrerPolicy:'no-referrer'})
  if(!response.ok)throw Error('HTTP '+response.status)
  return await response.json()
 }finally{clearTimeout(timer)}
}
async function renderRace(){
 const item=chosen(),ticket=++raceTicket
 $('quickPreview').hidden=true
 if(!item){$('raceDetail').hidden=true;paintRace(null);return}
 const id=item.detailKey,version=data.updated,cacheKey=version+'/'+id
 selected=null
 $('actual').replaceChildren()
 $('raceDetail').hidden=true
 $('selection').textContent=names[item.venue-1]+' '+item.race+'R を読み込み中…'
 try{
  let row=detailsCache.get(cacheKey)
  if(!row){
   const result=await getJSON('./races/'+id+'.json?v='+encodeURIComponent(version))
   row=result.race
   if(result.updated!==version||row.date!==item.date||row.venue!==item.venue||row.race!==item.race||!!row.replay!==!!item.replay)throw Error('公開データが切り替わりました')
   if(detailsCache.size>=40)detailsCache.delete(detailsCache.keys().next().value)
   detailsCache.set(cacheKey,row)
  }
  if(ticket!==raceTicket)return
  paintRace(row)
  $('raceDetail').hidden=false
  checkPreview(selected)
 }catch(e){
  if(ticket!==raceTicket)return
  selected=null
  $('selection').textContent='レース詳細を取得できません。'+e.message
  const retry=node('button','再取得する','secondary')
  retry.onclick=()=>load(true)
  $('selection').append(retry)
 }
}
async function checkPreview(r){
 const box=$('quickPreview'),ticket=raceTicket
 if(!r||r.replay||r.closed||r.invalid||fresh19(r))return
 const end=Date.parse(r.closed_at.replace(' ','T')+'+09:00')
 if(!Number.isFinite(end)||end<=Date.now()||end-Date.now()>35*60000)return
 box.hidden=false
 box.textContent='直前の展示・気象情報を確認中…'
 try{
  const day=r.date.replaceAll('-','')
  if(!latestDay||latestDay.day!==day||Date.now()-latestDay.at>60000){
   latestDay={day,at:Date.now(),request:getJSON('https://boatraceopenapi.github.io/api/v1/'+day.slice(0,4)+'/'+day+'.json',8000)}
  }
  const source=latestDay,raw=await source.request
  if(ticket!==raceTicket||selected!==r)return
  if(Date.now()>=end){box.hidden=true;return}
  const lookup=(map,n)=>map?.[n]??map?.[String(n).padStart(2,'0')]
  const race=lookup(lookup(raw.programs?.stadiums,r.venue)?.races,r.race)
  if(!race||race.date!==r.date||race.stadium_number!==r.venue||race.race_number!==r.race||
    !r.boats.every(b=>lookup(race.racers,b.n)?.number===b.id))throw Error('照合不可')
  if(race.closed_at!==r.closed_at||race.result?.refunds?.length||Object.values(race.result?.racers||{}).some(x=>x?.place_number>0)){
   box.textContent='締切・出走情報に変更の可能性があります。公式情報をご確認ください。'
   return
  }
  const p=race.preview||{},val=(v,u)=>Number.isFinite(v)?v+u:'—'
  box.replaceChildren(node('h3','直前情報の照会　'+new Date(source.at).toLocaleTimeString('ja-JP',{timeZone:'Asia/Tokyo'})))
  note19(box,'Boatrace Open APIの掲載情報。照会時刻は観測時刻と異なります。下のAI予想には未反映です。')
  const d=p.wind_direction_number
  const wind=p.wind_speed===0||d===17?'無風':!Number.isInteger(d)||d<1||d>16?'—':d>=3&&d<=7?'追い風':d>=11&&d<=15?'向かい風':'横風寄り'
  note19(box,[wind,val(p.wind_speed,'m/s'),val(p.air_temperature,'℃'),val(p.wave_height,'cm')].join(' ／ '))
  if(!r.boats.some(b=>Number.isFinite(lookup(p.racers,b.n)?.exhibition_time)))note19(box,'展示タイムは未掲載です。')
  else addTable(box,['艇','展示秒','展示ST','進入'],r.boats.map(b=>{
   const x=lookup(p.racers,b.n)||{}
   return [b.n,seconds(x.exhibition_time),stText(x.start_timing),x.course_number??'—']
  }))
 }catch(e){
  if(ticket!==raceTicket)return
  latestDay=null
  box.textContent='直前情報を確認できません。下の予想は公開時点の参考値です。'
 }
}

const activeCards=()=> $('mode').value==='replay'?(data.replay||[]):data.cards;
const fmt=x=>Number.isFinite(x)?(x*100).toFixed(1)+'%':'—';
function node(tag,txt,cls){const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n}
function options(id,vals,label){let s=$(id), prev=s.value;s.replaceChildren();if(!vals.length){s.add(new Option('データなし',''));s.disabled=true;return}for(const v of vals)s.add(new Option(label(v),v));s.disabled=false;if(vals.map(String).includes(prev))s.value=prev}
function unique(arr){return [...new Set(arr)]}
function num(n){return node('span',String(n),'number n'+n)}
function dates(){options('date',unique(activeCards().map(r=>r.date)).sort(),v=>v);venues()}
function venues(){options('venue',unique(activeCards().filter(r=>r.date===$('date').value).map(r=>r.venue)).sort((a,b)=>a-b),v=>names[v-1]);races()}
function races(jump){const firstLoad=!$('race').value;options('race',unique(activeCards().filter(r=>r.date===$('date').value&&r.venue===Number($('venue').value)).map(r=>r.race)).sort((a,b)=>a-b),v=>v+'R');if(firstLoad&&$('mode').value==='live'){const next=activeCards().find(r=>r.date===$('date').value&&r.venue===Number($('venue').value)&&!r.closed&&Date.parse(r.closed_at.replace(' ','T')+'+09:00')>Date.now());if(next)$('race').value=next.race}if(Number.isInteger(jump))$('race').value=jump;return renderRace()}
function chosen(){return activeCards().find(r=>r.date===$('date').value&&r.venue===Number($('venue').value)&&r.race===Number($('race').value))}
function paintRace(row){selected=row;all=false;manshuAll=false;if(selected&&!selected.replay&&selected.closed_at&&Date.now()>=Date.parse(selected.closed_at.replace(' ','T')+'+09:00'))selected={...selected,closed:true,prob:null,triples:null,methods:null};weatherRace();showPairs();showRetro();showCollection();renderScreen();renderInsights();$('boats').replaceChildren();$('selection').textContent=selected?`${selected.replay?'過去検証・再現：':''}${names[selected.venue-1]} ${selected.race}R ${selected.name||''} ／ ${gradeName(selected.grade)} ／ ${selected.stage||"不明"}`:'公開済みの番組表がありません。過去レース再現に切り替えてください。';if(!selected){$('boats').append(node('p','出走表の取得後に表示します。','muted'))}else{selected.boats.forEach((b,i)=>{const p=selected.prob?.[i],line=node('div',undefined,'boat'),body=node('div');body.append(node('strong',b.name||'登録番号 '+b.id),node('div','登録番号 '+b.id,'muted'));if(Number.isFinite(p)){const t=node('div',undefined,'track'),f=node('div',undefined,'fill');f.style.width=(p*100)+'%';t.append(f);body.append(t)}line.append(num(b.n),body,node('div',fmt(p),'value'));$('boats').append(line)})}renderCombos();renderUpset();renderPreview();renderStats();renderActual();renderRankProb();renderScenario();renderManshu()}
function renderCombos(){$('combos').replaceChildren();const c=selected?.triples||[];$('toggle').classList.toggle('hide',!c.length);$('toggle').textContent=all?'上位10通りだけ表示':'全120通りを表示';if(!c.length){$('combos').append(node('p',selected?.closed?'締切済みです。':'学習済みデータが不足しているため確率を表示できません。','muted'));return}for(const x of c.slice(0,all?120:10)){const line=node('div',undefined,'combo'),l=node('div');x.order.forEach(n=>l.append(num(n)));line.append(l,node('strong',fmt(x.p)));$('combos').append(line)}}
const group1=o=>o[1]===1?0:o[2]===1?1:2;
const rankLabels=['1号艇が2着','1号艇が3着','1号艇が4着以下'];
function sumP(cs){return cs.reduce((a,c)=>a+c.p,0)}
function ranksBox(parent,cs,total){for(let i=0;i<3;i++){const p=sumP(cs.filter(c=>group1(c.order)===i))/total,line=node('div',undefined,'rankline');line.append(node('span',rankLabels[i]),node('strong',fmt(p)));const track=node('div',undefined,'track'),fill=node('div',undefined,'fill');fill.style.width=(p*100)+'%';track.append(fill);parent.append(line,track)}}
function renderUpset(){const root=$('upset');root.replaceChildren();const cs=selected?.triples||[];if(cs.length!==120){root.append(node('p',selected?.closed?'締切済みです。':'学習済みの出走表が取得できると表示します。','muted'));return}
const non=cs.filter(c=>c.order[0]!==1),q=sumP(non);if(!Number.isFinite(q)||q<=0){root.append(node('p','条件付き確率を計算できません。','muted'));return}
const hero=node('div',undefined,'scenario-hero');hero.append(node('small','1号艇が1着にならない推定確率'),node('b',fmt(q)),node('div','1号艇1着：'+fmt(1-q),'muted'));root.append(hero,node('h3','1号艇が負けた場合の着順'),node('p','以下は1号艇が負けると仮定した場合の条件付き確率です。','muted'));ranksBox(root,non,q);if(selected.methods){const mix=Array.from({length:6},(_,j)=>selected.methods.slice(1).reduce((a,m,i)=>a+m[j]*selected.prob[i+1]/q,0));root.append(node('h3','1号艇敗戦時の決まり手'),methodRows(mix));}
const wins=[2,3,4,5,6].map(n=>({n,cs:non.filter(c=>c.order[0]===n)})).map(x=>({...x,p:sumP(x.cs)})).sort((a,b)=>b.p-a.p);
root.append(node('h3','代わりに勝つ艇・決まり手予測'),node('p','各艇を開くと1号艇の着順内訳を確認できます。','muted'));
for(const [i,x] of wins.entries()){const detail=node('details',undefined,'scenario');detail.open=i===0;const summary=node('summary');summary.append(num(x.n),document.createTextNode(' '+(selected.boats.find(b=>b.n===x.n)?.name||x.n+'号艇')+' ／ 条件付き '+fmt(x.p/q)));detail.append(summary,node('p','全レースでの1着推定：'+fmt(x.p),'muted'),node('p',methodText(x.n)),node('p',x.n+'号艇が1着の場合の1号艇着順','muted'));if(x.p>0)ranksBox(detail,x.cs,x.p);root.append(detail)}
root.append(node('h3','1号艇が1着でない着順の内訳'),node('p','各パターンの推定確率が高い順。条件付き確率と全体確率を区別しています。','muted'));
for(let i=0;i<3;i++){const set=non.filter(c=>group1(c.order)===i).sort((a,b)=>b.p-a.p);const d=node('details',undefined,'scenario');d.open=i===0;d.append(node('summary',rankLabels[i]+' ／ '+fmt(sumP(set)/q)));for(const c of set.slice(0,3)){const row=node('div',undefined,'combo'),l=node('div'),v=node('div');c.order.forEach(n=>l.append(num(n)));v.append(node('strong',fmt(c.p/q)),node('div','全体 '+fmt(c.p),'muted'));row.append(l,v);d.append(row)}root.append(d)}
}
const techniques=['逃げ','差し','まくり','まくり差し','抜き','恵まれ'];
const seconds=x=>Number.isFinite(x)?x.toFixed(2):'—';
const stText=x=>Number.isFinite(x)?(x<0?'F'+Math.abs(x).toFixed(2):x.toFixed(2)):'—';
function methodText(n){const p=selected?.methods?.[n-1];if(!p)return '決まり手：学習データなし';return '勝った場合の決まり手：'+p.map((x,i)=>({x,i})).sort((a,b)=>b.x-a.x).slice(0,3).map(o=>techniques[o.i]+' '+fmt(o.x)).join(' ／ ')}
function methodRows(p){const box=node('div');p.map((x,i)=>({x,i})).sort((a,b)=>b.x-a.x).forEach(o=>{const row=node('div',undefined,'rankline');row.append(node('span',techniques[o.i]),node('strong',fmt(o.x)));box.append(row)});return box}
function renderPreview(){const root=$('preview');root.replaceChildren();if(!selected){root.append(node('p','出走表取得後に表示します。','muted'));return}const d=selected.wind,s=selected.speed;const w=!Number.isFinite(d)||!Number.isFinite(s)?'未取得':d===17||s===0?'無風':d>=3&&d<=7?'追い風':d>=11&&d<=15?'向かい風':'横風寄り';root.append(node('p','風向：'+w+' ／ 風速：'+(Number.isFinite(s)?s+' m/s':'未取得')+' ／ 気温：'+(Number.isFinite(selected.air)?selected.air+'℃':'未取得')+' ／ 波高：'+(Number.isFinite(selected.wave)?selected.wave+' cm':'未取得')),node('p',selected.closed?'締切済み：新規予測を停止しました。':selected.replay?'過去検証：当時の最終版展示・風情報を使用。':(selected.boats.every(b=>Number.isFinite(b.ex)&&Number.isFinite(b.st))&&w!=='未取得'?'展示・風データ取得済み':'未取得項目は欠損値として処理。展示は公表後に反映。'),'muted'));
const t=node('table'),h=node('tr');['艇','展示秒','一周','半周','回り足','直線','展示ST','展示進入','平均ST','過去本番ST'].forEach(x=>h.append(node('th',x)));t.append(h);for(const b of selected.boats){const tr=node('tr');[b.n,seconds(b.ex),seconds(b.lap_time),seconds(b.half_lap_time),seconds(b.turn_time),seconds(b.straight_time),stText(b.st),b.course??'—',seconds(b.avg_st),seconds(b.past_st)].forEach(x=>tr.append(node('td',String(x))));t.append(tr)}root.append(node('h3','オリジナル展示タイム（秒）'),node('p',`取得：${selected.boats.filter(b=>b.original_at).length}/6艇 ／ 学習用独自展示レース ${data.original_history_n??0}件。取得設定：${data.original_boatcast_enabled?'ON':'OFF（CSVのみ）'}。未計測・未取得は —。半周と一周は別項目。`,'muted'));const wrap=node('div');wrap.style.overflowX='auto';wrap.append(t);root.append(wrap,node('p','平均STは出走表公表値。過去本番STは取得期間中の正常スタート平均（参考）。展示STのFは別分類。','muted'));if(selected.methods&&selected.prob){const mix=Array.from({length:6},(_,j)=>selected.methods.reduce((a,m,i)=>a+m[j]*selected.prob[i],0));root.append(node('h3','全体の決まり手推定'),methodRows(mix));}}
function previewMetrics(){const r=$('previewmetrics');r.replaceChildren();const m=data.metrics?.preview;if(!m){r.append(node('p','未検証','muted'));return}const t=node('table');for(const row of [['直前情報が揃う検証件数',m.n],['1着的中率（直前あり）',fmt(m.winner_with)],['1着的中率（直前なし）',fmt(m.winner_without)],['対数損失（直前あり）',Number.isFinite(m.with)?m.with.toFixed(3):'—'],['対数損失（直前なし）',Number.isFinite(m.without)?m.without.toFixed(3):'—'],['決まり手検証件数',m.tech_n],['実際の勝者を条件とした決まり手的中率',fmt(m.tech_acc)]]){const tr=node('tr');row.forEach(x=>tr.append(node('td',String(x))));t.append(tr)}r.append(t)}
function upsetMetrics(m){const root=$('upsetmetrics');root.replaceChildren();if(!m){root.append(node('p','v8の学習・検証後に表示します。','muted'));return}const g=node('div',undefined,'kpis');for(const [k,v] of [['1号艇敗戦レース数',String(m.n)],['実際の敗戦率',fmt(m.observed)],['平均予測敗戦率',fmt(m.predicted_mean)],['敗戦確率 Brier',Number.isFinite(m.brier)?m.brier.toFixed(3):'—'],['代替勝者の的中率',fmt(m.winner)],['1号艇着順区分の的中率',fmt(m.one_rank)]]){const c=node('div',undefined,'kpi');c.append(node('small',k),node('b',v));g.append(c)}root.append(g)}
function metrics(){const m=data.metrics;upsetMetrics(m?.upset);$('metrics').replaceChildren();$('venues').replaceChildren();if(!m){$('metrics').append(node('p','学習・検証に必要な実データがまだありません。','muted'));$('split').textContent='未計測';return}const grid=node('div',undefined,'kpis');for(const [k,v] of [['検証レース数',m.n.toLocaleString()],['1着的中率',fmt(m.winner)],['1号艇固定の1着的中率',fmt(m.baseline)],['3連単1点的中率',fmt(m.triple)],['3連単3点的中率',fmt(m.top3)],['3連単1点回収率',fmt(m.roi)],['払戻確認レース',String(m.roi_n)],['1着対数損失',m.logloss.toFixed(3)]]){const c=node('div',undefined,'kpi');c.append(node('small',k),node('b',v));grid.append(c)}$('metrics').append(grid);$('split').textContent=`学習期間：${data.from} 〜 ${data.test_from}の前日（${data.train_n.toLocaleString()}レース）。検証期間：${data.test_from} 〜 ${data.to}。検証時は未来の結果を学習に使用せず、公開予測用には取得済み全期間を再学習。回収率は払戻確認済みレースの最上位1点に各100円を仮定した過去検証です。`;const t=node('table'),head=node('tr');['場','件数','1着','3連単1点'].forEach(s=>head.append(node('th',s)));t.append(head);for(const v of m.by_venue){const tr=node('tr');[names[v.venue-1],v.n,fmt(v.winner),fmt(v.triple)].forEach(s=>tr.append(node('td',String(s))));t.append(tr)}$('venues').append(t)}
async function load(manual=false){
 if($('reload').disabled)return
 $('reload').disabled=true
 try{
  if(data && !manual){
   const marker=await getJSON('./version.json?ts='+Date.now())
   if(marker.updated===data.updated){
    $('updateCheck').textContent='更新確認 '+clockNow()+' ｜ 公開データに変更なし'
    if(!selected&&chosen())renderRace()
    else if(selected)checkPreview(selected)
    return
   }
  }
  const next=await getJSON('./live.json?ts='+Date.now())
  if(!Array.isArray(next.cards)||!next.updated||!next.metrics)throw Error('配信データの形式が不正です')
  data=next
  $('updateCheck').textContent='更新確認 '+clockNow()
  if(data.status==='ready'&&data.version!==21)throw Error('旧版データ：再公開が必要です');if(!Array.isArray(data.cards))throw Error('データ形式が不正です');$('status').textContent=data.status==='ready'?`学習済み ${data.version===21?"v21.6 高速更新LightGBM・2連単・3連単予想":data.version===8?"v8 展開連動LightGBM":data.version===7?"v7 条件付きLightGBM":data.version===6?"v6 着順別LightGBM":data.version===5?"v5 LightGBM":"旧モデル"} • ${data.history_n.toLocaleString()}レース / 展示・風完備 ${data.preview_n||0} / 決まり手 ${data.tech_n||0} / 番組表 ${data.cards.length}レース`:data.status==='uninitialized'?'初回データ更新前です。GitHub Actionsでデータ更新を実行してください。':'学習データ不足：実際の予想確率はまだ表示できません。';$('coverage').textContent=data.updated?`更新：${data.updated.slice(0,19).replace('T',' ')} JST　対象：${data.from||'—'} 〜 ${data.to||'—'}　取得なしの日：${data.missing.length}/${data.requested_days}`:'架空データや架空の的中率は表示しません。';if(!data.cards.some(r=>!r.closed&&Date.parse(r.closed_at.replace(' ','T')+'+09:00')>Date.now())&&data.replay?.length){$('mode').value='replay'}dates();metrics();previewMetrics();extraMetrics();modelMetrics();scenarioMetrics();gradeMetrics();stageMetrics();originalMetrics();manshuMetrics();manshuComboMetrics();venueFrameMetrics();pairTest();weatherTest();freshness()}catch(e){if(data){$('updateCheck').textContent='更新失敗。前回のデータを表示しています。';console.warn(e);return}$('status').textContent='読み込み失敗：'+e.message+'。公開URLまたはデータ更新を確認してください。';if(!data){for(const id of ['date','venue','race'])options(id,[],String)}}finally{$('reload').disabled=false}}
$('mode').onchange=dates;$('date').onchange=venues;$('venue').onchange=races;$('race').onchange=renderRace;$('reload').onclick=()=>load(true);$('toggle').onclick=()=>{all=!all;renderCombos()};for(const [id,other,panel,hide] of [['predtab','testtab','pred','test'],['testtab','predtab','test','pred']])$(id).onclick=()=>{$(id).setAttribute('aria-pressed','true');$(other).setAttribute('aria-pressed','false');$(panel).classList.remove('hide');$(hide).classList.add('hide')};load();if('serviceWorker'in navigator&&location.protocol==='https:')navigator.serviceWorker.register('./sw.js').catch(()=>{});

setInterval(()=>{if(selected?.closed_at&&!selected.replay&&!selected.closed&&Date.now()>=Date.parse(selected.closed_at.replace(" ","T")+"+09:00"))renderRace()},15000);

function addTable(root,headers,rows){const t=node('table'),h=node('tr');headers.forEach(x=>h.append(node('th',x)));t.append(h);for(const row of rows){const tr=node('tr');row.forEach(x=>tr.append(node('td',String(x))));t.append(tr)}root.append(t)}
function renderStats(){const root=$('stats');root.replaceChildren();if(!selected){root.append(node('p','出走表取得後に表示','muted'));return}addTable(root,['艇','全国勝率','当地勝率','モーター2連','モーター3連'],selected.boats.map(b=>[b.n,seconds(b.national),seconds(b.local),Number.isFinite(b.motor2)?b.motor2.toFixed(1)+'%':'—',Number.isFinite(b.motor3)?b.motor3.toFixed(1)+'%':'—']))}
function renderActual(){const root=$('actual');root.replaceChildren();if(!selected?.replay)return;const d=node('details');d.append(node('summary','実際の結果を表示（過去検証専用）'),node('p','着順：'+selected.actual_order.join(' - ')),node('p','決まり手：'+(techniques[selected.actual_tech-1]||'未取得')),node('p','万舟結果：'+(selected.actual_manshu===1?'1万円以上':selected.actual_manshu===0?'1万円未満':'払戻未取得')),node('p','検証期間前のデータのみで学習した固定モデル。実際の公開時点の情報・配信遅延を再現するものではありません。','muted'));root.append(d)}
function extraMetrics(){const root=$('extraMetrics');root.replaceChildren();const m=data.metrics;if(!m)return;const c=m.stats_compare;if(c){addTable(root,['比較項目','追加あり','追加なし'],[['1着的中率',fmt(c.with),fmt(c.without)],['対数損失',c.loss_with.toFixed(3),c.loss_without.toFixed(3)]]);root.append(node('p','同じ '+c.n+' レースを比較。追加項目が全6艇に揃う学習・検証レース合計：'+(data.stats_n||0),'muted'))}if(m.groups?.length)addTable(root,['条件','件数','1着','3連単1点'],m.groups.map(g=>[g.label,g.n,fmt(g.winner),fmt(g.triple)]))}

function modelMetrics(){const m=data.metrics;const cm=$('conditionalMetrics');cm.replaceChildren();if(m?.conditional_compare)addTable(cm,['モデル','件数','条件付き2着','条件付き3着','2着対数損失','3着対数損失','3連単対数損失'],m.conditional_compare.map(r=>[r.label,r.n,fmt(r.second),fmt(r.third),r.second_loss.toFixed(3),r.third_loss.toFixed(3),r.joint_loss.toFixed(3)]));for(const id of ['modelCompare','windows','calibration','rankMetrics','periodMetrics'])$(id).replaceChildren();if(!m?.model_compare){$('modelCompare').append(node('p','v8の学習後に表示します。','muted'));return}const f=x=>Number.isFinite(x)?x.toFixed(3):'—';addTable($('rankMetrics'),['着順','件数','的中率','対数損失'],(m.rank_metrics||[]).map(r=>[r.rank+'着',r.n,fmt(r.accuracy),f(r.loss)]));addTable($('periodMetrics'),['検証期間','件数','1着','3連単1点','対数損失'],(m.periods||[]).map(r=>[r.start+'〜'+r.end,r.n,fmt(r.winner),fmt(r.triple),f(r.logloss)]));addTable($('modelCompare'),['モデル','件数','1着','3連単1点','3連単3点','回収率','対数損失'],m.model_compare.map(r=>[r.label,r.n,fmt(r.winner),fmt(r.triple),fmt(r.top3),fmt(r.roi),f(r.logloss)]));addTable($('windows'),['学習枠','開始日','学習数','1着','3連単1点','対数損失'],m.windows.map(r=>[r.days+'日',r.actual_from,r.train_n,fmt(r.winner),fmt(r.triple),f(r.logloss)]));addTable($('calibration'),['確率帯','艇数','平均推定','実勝率'],m.calibration.map(r=>[r.label,r.n,fmt(r.pred),fmt(r.actual)]))}

function renderRankProb(){renderConditional();const root=$('rankProb');root.replaceChildren();if(!selected?.triples?.length){root.append(node('p','着順確率は学習・出走表取得後に表示します。','muted'));return}const rows=selected.boats.map(b=>[b.n,...[0,1,2].map(j=>fmt(selected.triples.reduce((a,c)=>a+(c.order[j]===b.n?c.p:0),0)))]);addTable(root,['艇','1着','2着','3着'],rows)}

function renderConditional(){const root=$('conditionalRace');root.replaceChildren();if(!selected?.triples?.length||(!selected.replay&&(selected.closed||Date.parse(selected.closed_at.replace(' ','T')+'+09:00')<=Date.now()))){root.append(node('p','条件付き確率は有効な予測がある場合に表示します。','muted'));return;}const winner=node('select'),second=node('select'),result=node('div');for(let i=1;i<=6;i++){const o=node('option',i+'号艇');o.value=String(i);winner.append(o);}root.append(node('p','1着を仮定'),winner,node('p','2着を仮定（3着確率の条件）'),second,result);function update(){const w=+winner.value,s=+second.value;const rows=selected.triples.filter(c=>c.order[0]===w),both=rows.filter(c=>c.order[1]===s),total=rows.reduce((a,c)=>a+c.p,0),subtotal=both.reduce((a,c)=>a+c.p,0);result.replaceChildren();addTable(result,['艇','2着｜仮定1着','3着｜仮定1・2着'],Array.from({length:6},(_,j)=>{const n=j+1;return[n+'号艇',n===w?'—':fmt(rows.filter(c=>c.order[1]===n).reduce((a,c)=>a+c.p,0)/total),n===w||n===s?'—':fmt(both.filter(c=>c.order[2]===n).reduce((a,c)=>a+c.p,0)/subtotal)];}));}function options2(){second.replaceChildren();for(let i=1;i<=6;i++)if(i!==+winner.value){const o=node('option',i+'号艇');o.value=String(i);second.append(o);}update();}winner.onchange=options2;second.onchange=update;options2();}
function svgEl(tag,attrs={},text){const e=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==undefined)e.textContent=text;return e}
const boatColors=['#fff','#222','#e53935','#1769d1','#f5d62f','#168347'];
function diagram(label,h){const s=svgEl('svg',{viewBox:`0 0 360 ${h}`,width:'100%',role:'img','aria-label':label});s.append(svgEl('rect',{width:360,height:h,rx:10,fill:'#dceef7'}));return s}
function svgText(s,x,y,t,fill='#183c55'){s.append(svgEl('text',{x,y,fill,'font-size':12},t))}
function drawBoat(s,x,y,n){s.append(svgEl('path',{d:`M${x-27} ${y-9} h25 l14 9 -14 9 h-25 Z`,fill:boatColors[n-1],stroke:'#536b80'}));svgText(s,x-15,y+4,n,n===1||n===5?'#222':'#fff')}
function startDiagram(b,valid){const box=node('div');if(!valid){box.append(node('p','展示進入未取得：正確な隊形は表示できません。','muted'));return box;}const s=diagram('展示進入とスタートタイミングの模式図',230);s.append(svgEl('path',{d:'M235 12 V220',stroke:'#bc6300','stroke-width':2,'stroke-dasharray':'5 4'}));svgText(s,239,14,'基準線');b.forEach((a,i)=>{const y=36+i*33;svgText(s,8,y+4,`${a.course}コース`);if(Number.isFinite(a.st)){const x=221-Math.max(-.25,Math.min(.35,a.st))*280;drawBoat(s,x,y,a.n)}else{svgText(s,100,y+4,`${a.n}号艇 ST未取得`)}svgText(s,310,y+4,stText(a.st))});box.append(s,node('p','ST差を模式的に表示。Fは基準線の先、欠損は位置を描画しません。実測距離ではありません。','muted'));return box}
function renderScenario(){
 const root=$('scenarioRace');root.replaceChildren();if(!selected){root.append(node('p','出走表取得後に表示します。','muted'));return;}
 const b=[...selected.boats],valid=b.every(x=>Number.isInteger(x.course)&&x.course>=1&&x.course<=6)&&new Set(b.map(x=>x.course)).size===6;
 b.sort((a,c)=>valid?a.course-c.course:a.n-c.n);const legal=b.filter(x=>Number.isFinite(x.st)&&x.st>=0);
 const fast=legal.length?Math.min(...legal.map(x=>x.st)):null;
 if(!selected.replay){const c=selected.preview_counts||{};root.append(node('p',`取得時刻：${jst(selected.fetched_at)} ／ 展示タイム ${c.ex??0}/6・展示ST ${c.st??0}/6・進入 ${c.course??0}/6・風情報 ${c.weather?'あり':'なし'}。未取得の理由は配信元から確定できません。`,'muted'));}root.append(node('p',valid?(b.every((x,i)=>x.n===i+1)?'展示進入：枠なり':'展示進入：枠番と異なる'):'展示進入未取得：艇番順に表示','muted'));
 addTable(root,['展示順','艇','展示ST','最速正常STとの差','隣の内側艇との差'],b.map((x,i)=>[valid?x.course:'—',x.n+'号艇',stText(x.st),fast!==null&&Number.isFinite(x.st)&&x.st>=0?(x.st-fast).toFixed(2)+'秒':'—',i&&Number.isFinite(x.st)&&x.st>=0&&Number.isFinite(b[i-1].st)&&b[i-1].st>=0?(x.st-b[i-1].st).toFixed(2)+'秒':'—']));
 root.append(node('h3','スタート展示隊形（公表値）'),startDiagram(b,valid));
 if(selected.closed&&!selected.replay){root.append(node('p','締切済み：展示記録のみ表示。展開予測は停止しています。','muted'));return;}
 const rows=selected.triples||[];if(!rows.length||!rows.every(x=>Array.isArray(x.method_p)&&x.method_p.length===6)){root.append(node('p','v8の展開連動データ取得後に表示します。','muted'));return;}
 const totals=techniques.map((_,i)=>rows.reduce((a,x)=>a+x.method_p[i],0));root.append(node('h3','決まり手の推定確率'),methodRows(totals));
 const method=node('select'),result=node('div');techniques.forEach((t,i)=>{const o=node('option',t+' '+fmt(totals[i]));o.value=String(i);method.append(o)});method.value=String(totals.indexOf(Math.max(...totals)));root.append(node('h3','決まり手を仮定した着順別確率'),method,result);
 function update(){result.replaceChildren();const m=Number(method.value),total=totals[m];if(!(total>0)){result.append(node('p','該当確率なし','muted'));return;}addTable(result,['艇','1着','2着','3着'],Array.from({length:6},(_,i)=>[i+1,...[0,1,2].map(k=>fmt(rows.reduce((a,x)=>a+(x.order[k]===i+1?x.method_p[m]:0),0)/total))]));result.append(node('p','仮定した決まり手が発生した場合の条件付き分布です。実際の1マーク位置は予測していません。','muted'));}method.onchange=update;update();
}
function scenarioMetrics(){const root=$('scenarioMetrics');root.replaceChildren();const rows=data.metrics?.scenario_compare;if(!rows){root.append(node('p','v8学習後に表示します。','muted'));return;}const f=x=>Number.isFinite(x)?x.toFixed(3):'—';addTable(root,['モデル','件数','全体決まり手的中率','決まり手対数損失','勝者条件付き対数損失','着順・決まり手同時対数損失'],rows.map(r=>[r.label,r.n,fmt(r.method_acc),f(r.method_loss),f(r.method_given_winner_loss),f(r.joint_method_loss)]));}

function jst(x){return x?new Date(x).toLocaleString('ja-JP',{timeZone:'Asia/Tokyo'})+' JST':'未確認'}
function freshness(){const root=$('freshness');if(!root||!data)return;root.replaceChildren();const age=data.updated?Math.max(0,Math.floor((Date.now()-Date.parse(data.updated))/60000)):null;root.append(node('p',`AI学習：${jst(data.trained_at)} ／ 直前情報更新：${jst(data.updated)} ／ ${data.update_mode==='reused'?'モデル再利用（再学習なし）':data.update_mode==='trained'?'新規学習':'未更新'}`));if(age!==null)root.append(node('p',`公開データの経過：${age}分${age>40?'（更新が遅れています。公式情報を確認してください）':''}`));for(const r of data.live_reports||[])root.append(node('p',`${r.date}：${({ok:'取得成功',empty:'番組なし',error:'取得失敗',cache:'キャッシュ',fallback:'キャッシュに退避'})[r.state]||r.state} ／ ${r.count}レース ／ ${jst(r.fetched_at)}`));const reports=data.history_reports||[];if(reports.length){const d=node('details');d.append(node('summary',`過去データ取得警告：${reports.length}日`));for(const r of reports)d.append(node('p',`${r.date}：${r.state} ${r.error||''}`));root.append(d)}const open=(data.cards||[]).filter(r=>!r.closed&&r.date===new Date().toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'})&&Date.parse(r.closed_at.replace(' ','T')+'+09:00')>Date.now());root.append(node('p',`本日締切前の番組：${open.length}件 ／ 展示ST全艇取得：${open.filter(r=>r.preview_counts?.st===6).length}件`))}
// Read newly published data only. This never triggers server-side learning.
setInterval(()=>{if(!document.hidden&&!$('reload').disabled)load()},60000);
setInterval(()=>{if(data)freshness()},60000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&!$('reload').disabled)load()});

function gradeName(g){return ({1:'SG',2:'G1',3:'G2',4:'G3',5:'一般',6:'PG1'})[g]||'不明'}
function gradeMetrics(){const root=$('gradeMetrics');root.replaceChildren();const rows=data.metrics?.grades;if(!rows){root.append(node('p','v13再学習後に表示します。','muted'));return;}const rate=(a,b)=>b?fmt(a/b):'—';root.append(node('p','時系列の未学習検証期間のみ。回収率は払戻確認済みレースの最上位3連単1点を各100円と仮定した過去検証。','muted'));addTable(root,['グレード','件数','1着的中','3連単的中','回収率','払戻件数'],rows.map(r=>[r.label,r.n,fmt(r.winner),fmt(r.triple),fmt(r.roi),r.roi_n]));const sel=node('select'),detail=node('div');rows.forEach((r,i)=>{const o=node('option',r.label+' ('+r.n+'件)');o.value=String(i);sel.append(o)});root.append(sel,detail);function update(){const r=rows[Number(sel.value)];detail.replaceChildren();if(!r.n){detail.append(node('p','検証データなし','muted'));return;}if(r.n<30)detail.append(node('p','少数データ：参考値','muted'));detail.append(node('h3','本番コース別実績'));addTable(detail,['コース','件数','1着率','2連対率','3連対率'],r.courses.map((a,i)=>[i+1,a[0],...a.slice(1).map(x=>rate(x,a[0]))]));detail.append(node('h3','決まり手分布'));addTable(detail,['決まり手','件数','割合'],r.methods.map((x,i)=>[techniques[i],x,rate(x,r.methods.reduce((a,b)=>a+b,0))]));detail.append(node('h3','展示・モーター指標と実際の1着'));addTable(detail,['指標','対象件数','該当艇1着率'],['ex','st','motor2'].map((k,i)=>[['展示最速','展示ST最速（Fなし）','モーター2連対率最高'][i],r.factors[k][0],rate(r.factors[k][1],r.factors[k][0])]));detail.append(node('h3','競艇場別'));addTable(detail,['場','件数','1着的中','3連単的中','回収率','払戻件数'],r.venues.map(v=>[names[v.venue-1],v.n,fmt(v.winner),fmt(v.triple),fmt(v.roi),v.roi_n]));}sel.onchange=update;update();}

function stageMetrics(){
 const root=$('stageMetrics');root.replaceChildren();const rows=data.metrics?.stage_analysis,cmp=data.metrics?.v12_compare;
 if(!rows){root.append(node('p','v13学習後に表示します。','muted'));return;}
 const val=x=>Number.isFinite(x)?x.toFixed(3):'—';
 const cols=['区分','件数','1号艇1着率','AI1着的中','3連単的中','回収率','払戻件数'];
 const table=(target,rs)=>addTable(target,cols,rs.map(r=>[String(r.label)+(r.n>0&&r.n<30?' ※':''),r.n,fmt(r.baseline),fmt(r.winner),fmt(r.triple),fmt(r.roi),r.roi_n]));
 root.append(node('p','未学習期間で集計。※30件未満は参考値。1号艇固定の基準は本番コースではなく枠番。過去検証の回収率は将来を保証しません。','muted'));
 if(cmp){root.append(node('h3','v11・v13 同一期間比較'));addTable(root,['モデル','件数','1着的中','3連単的中','回収率','対数損失'],cmp.map(r=>[r.label,r.n,fmt(r.winner),fmt(r.triple),fmt(r.roi),val(r.logloss)]));}
 const sel=node('select'),detail=node('div');rows.forEach((r,i)=>{const o=node('option',r.label+' ('+r.n+'件)');o.value=String(i);sel.append(o)});root.append(sel,detail);
 function update(){const r=rows[Number(sel.value)];detail.replaceChildren();table(detail,[r]);
  for(const [key,label] of [['stages','レース区分別'],['preview','展示データ充足状況'],['ex_fast','展示最速艇別'],['st_fast','展示ST最速艇別（同率・F・欠損を区別）'],['wind','風向別'],['speed','風速別（m/s）'],['wave','波高別（cm）']]){detail.append(node('h3',label));table(detail,r[key]);}
  detail.append(node('h3','競艇場×グレード×本番コース成績'));const venue=node('select'),body=node('div');if(!r.venues.length){detail.append(node('p','検証データなし','muted'));return;}
  r.venues.forEach((v,i)=>{const o=node('option',names[v.label-1]+' ('+v.n+'件)');o.value=String(i);venue.append(o)});detail.append(venue,body);function show(){body.replaceChildren();const a=r.venues[Number(venue.value)];table(body,[{...a,label:names[a.label-1]}]);addTable(body,['本番コース','件数','1着率','2連対率','3連対率'],a.courses.map((c,i)=>[i+1,c[0],...c.slice(1).map(x=>c[0]?fmt(x/c[0]):'—')]));}venue.onchange=show;show();
 }sel.onchange=update;update();
}

function originalMetrics(){const root=$('originalMetrics');root.replaceChildren();const m=data.metrics,rows=m?.original_analysis;if(!rows){root.append(node('p','再学習後に表示します。','muted'));return;}root.append(node('p',`学習期間の独自展示取得レース ${m.original_train_n??0}件／未学習検証期間 ${m.original_test_n??0}件。過去データがない場合は学習効果を検証できません。`,'muted'));const sel=node('select'),out=node('div');rows.forEach((r,i)=>{const o=node('option',r.label+'（'+r.n+'件）');o.value=String(i);sel.append(o)});root.append(sel,out);function show(){const r=rows[Number(sel.value)];out.replaceChildren();addTable(out,['項目','取得艇数','6艇完備','単独最速件数','1着率','2連対率','3連対率'],r.measures.map(a=>[a.label,a.present,a.full,a.n,fmt(a.winner),fmt(a.top2),fmt(a.top3)]));}sel.onchange=show;show();root.append(node('p','同率最速・欠損レースは最速艇の成績集計から除外。場ごとの測定距離が異なります。','muted'));if(m.original_compare?.length){root.append(node('h3','同一検証レース・独自展示あり／なし'));addTable(root,['モデル','件数','1着的中','3連単的中','回収率','対数損失'],m.original_compare.map(r=>[r.label,r.n,fmt(r.winner),fmt(r.triple),fmt(r.roi),Number.isFinite(r.logloss)?r.logloss.toFixed(3):'—']));}else root.append(node('p','独自展示の比較検証に必要な過去データがありません。','muted'));}

function renderManshu(){
 const root=$('manshuRace');root.replaceChildren();
 if(!selected||selected.closed||(!selected.replay&&Date.now()>=Date.parse(selected.closed_at.replace(' ','T')+'+09:00'))||!selected.triples?.length){root.append(node('p','有効な予測データがありません。','muted'));return;}
 root.append(node('h3','過去実績に基づく万舟3連単候補'),node('p','着順推定確率 × その組み合わせが的中したときの万舟推定率。実オッズとは異なります。','muted'));
 const rows=selected.manshu_combos||[];
 if(rows.length){
   root.append(node('p','全120通りのうち万舟的中推定順 上位'+(manshuAll?'120':'10')+'通り'));
   const detail=node('div',undefined,'manshu-scroll');
   addTable(detail,['組み合わせ','着順確率','条件付き万舟率','万舟的中推定','場別実績件数'],rows.slice(0,manshuAll?120:10).map(c=>[c.order.join('-'),precise(c.p),fmt(c.high_given),precise(c.joint_high),c.venue_n]));
   root.append(detail);
   const toggle=node('button',manshuAll?'上位10通りに戻す':'全120通りを表示','secondary');toggle.onclick=()=>{manshuAll=!manshuAll;renderManshu()};root.append(toggle);
   root.append(node('p','組み合わせ別の万舟的中推定の合計：'+fmt(rows.reduce((s,c)=>s+c.joint_high,0))+'。過去実績が少ない場合は全国実績等で平滑化。','muted'));
 }else root.append(node('p','払戻確認済み学習データ不足、または着順確率未取得のため推定を保留。','muted'));
 root.append(node('h3','レース全体の万舟発生推定（別モデル）'),node('p',fmt(selected.manshu_prob)),node('p','1号艇敗戦確率：'+fmt(Number.isFinite(selected.prob?.[0])?1-selected.prob[0]:null),'muted'));
 if(!Number.isFinite(selected.manshu_prob))root.append(node('p','払戻確認済み学習データ不足。推定は保留。','muted'));
 root.append(node('h3','実オッズ100倍以上の組み合わせ'));
 const snap=selected.manshu_odds,age=snap?(Date.now()-Date.parse(snap.captured_at))/60000:Infinity;
 if(selected.replay||!snap||!Number.isFinite(age)||age<0||age>10){root.append(node('p','有効な直前オッズなし。100倍以上かどうかは確認できません。','muted'));return;}
 const items=selected.triples.filter(c=>Number.isFinite(snap.odds[c.order.join('-')])&&snap.odds[c.order.join('-')]>=100);
 root.append(node('p',`オッズ入力時刻 ${snap.captured_at} ／ ${snap.coverage}/120通り。推定着順確率順。締切まで変動します。`,'muted'));
 if(items.length)addTable(root,['組み合わせ','推定着順確率','入力オッズ（倍）'],items.map(c=>[c.order.join('-'),precise(c.p),snap.odds[c.order.join('-')].toFixed(1)]));else root.append(node('p','登録されたオッズに100倍以上の組み合わせはありません。','muted'));
 if(snap.coverage===120)root.append(node('p','100倍以上の組み合わせの着順モデル確率合計：'+fmt(items.reduce((s,c)=>s+c.p,0))+'（入力時点のオッズによる分類）','muted'));
}
function precise(x){return Number.isFinite(x)?(x>0&&x<.0001?'0.01%未満':(x*100).toFixed(2)+'%'):'—'}
function manshuComboMetrics(){
 const root=$('manshuComboMetrics');root.replaceChildren();const m=data.metrics?.manshu_combos;
 if(!m||!m.n){root.append(node('p','払戻付き検証データまたは学習データ不足。','muted'));return}
 root.append(node('p',`学習：${m.train_n}件（万舟${m.train_positive}件）／未学習期間の検証：${m.n}件（万舟${m.high_n}件）。`,'muted'));
 const scroll=node('div',undefined,'manshu-scroll');
 addTable(scroll,['上位点数','万舟的中件数','通常順位の万舟的中件数','全検証レースでの万舟的中率','実万舟の捕捉率'],m.top.map(x=>[x.k,x.hits,x.base_hits,fmt(x.rate),fmt(x.coverage)]));root.append(scroll);
 root.append(node('p','万舟発生率（実績 / 組み合わせ推定合計）：'+fmt(m.actual)+' / '+fmt(m.pred)+' ／ Brier損失：'+m.event_brier.toFixed(4),'muted'),node('p','通常の着順確率順と同じ点数で比較した過去検証。購入推奨や直前オッズを用いた検証ではありません。','muted'));
}
function manshuMetrics(){const root=$('manshuMetrics');root.replaceChildren();const m=data.metrics?.manshu;if(!m){root.append(node('p','v14再学習後に表示します。','muted'));return;}const v=x=>Number.isFinite(x)?x.toFixed(4):'—';root.append(node('p',`学習：払戻確認 ${m.train_n}/${m.train_total} 件（万舟 ${m.train_positive} 件）／検証：${m.test_labeled}/${m.test_total} 件（万舟 ${m.test_positive} 件）。欠損は除外。`,'muted'));addTable(root,['モデル','検証件数','実際の万舟率','平均推定','Brier損失','対数損失'],[['v21 万舟',m.model],['学習期間発生率固定',m.baseline]].map(([l,a])=>[l,a.n,fmt(a.actual),fmt(a.pred),v(a.brier),v(a.loss)]));root.append(node('p',`通常着順モデル最上位の組み合わせが実際の万舟的中となった件数：${m.top_combo_high_hits} ／ ${m.test_labeled}（${fmt(m.top_combo_high_rate)}）。過去オッズによる買い目選別の検証ではありません。`,'muted'));if(m.flagged_diagnostic){const d=m.flagged_diagnostic;root.append(node('h3','固定条件の過去検証（万舟推定50%以上）'));addTable(root,['対象件数','通常3連単1点的中率','うち万舟的中件数','回収率'],[[d.n,fmt(d.hit_rate),d.high_hits,fmt(d.roi)]]);root.append(node('p','払戻確認済みの対象レースに通常着順モデルの最上位1点を各100円と仮定。50%は固定の診断条件で、買い目推奨やオッズ選別の結果ではありません。','muted'));}if(m.bins.length){root.append(node('h3','確率帯別の検証'));addTable(root,['確率帯','件数','平均推定','実際の発生率'],m.bins.map(a=>[a.label,a.n,fmt(a.pred),fmt(a.actual)]));}if(m.groups.length){root.append(node('h3','競艇場・グレード・レース区分別'));addTable(root,['分類','区分','件数','実際の発生率','平均推定'],m.groups.map(a=>[a.kind,a.kind==='場'?names[a.key-1]:a.key,a.n,fmt(a.actual),fmt(a.pred)]));}root.append(node('p',`独自展示あり・払戻確認済み：学習 ${m.original_train_n} 件／検証 ${m.original_test_n} 件。`,'muted'));if(m.original_compare.length)addTable(root,['モデル','件数','Brier損失','対数損失'],m.original_compare.map(a=>[a.label,a.n,v(a.brier),v(a.loss)]));else root.append(node('p','独自展示あり・なしの比較に必要なデータが不足しています。','muted'));}
setInterval(()=>{if(selected)renderManshu()},30000);

function venueFrameMetrics(){const root=$('venueFrameMetrics');root.replaceChildren();const rows=data.metrics?.venue_frames;if(!rows){root.append(node('p','v15再学習後に表示します。','muted'));return;}const sel=node('select'),kind=node('select'),detail=node('div');rows.forEach(r=>{const o=node('option',names[r.venue-1]+'（'+r.n+'件）');o.value=String(r.venue);sel.append(o)});for(const [v,l] of [['frames','枠番'],['courses','本番進入コース']]){const o=node('option',l);o.value=v;kind.append(o)}root.append(node('p',`集計期間：${data.from} ～ ${data.to}／取得済み正常6艇レース。学習・検証期間を含む記述統計で、AIの予測値ではありません。`,'muted'),node('label','競艇場'),sel,node('label','集計区分'),kind,detail);const rate=(x,n)=>n?fmt(x/n):'—';function update(){const r=rows.find(x=>x.venue===Number(sel.value)),key=kind.value;detail.replaceChildren();if(!r)return;detail.append(node('p',`対象 ${key==='frames'?r.n:r.course_n}件。進入コース不明のレースはコース集計から除外。`,'muted'));addTable(detail,[key==='frames'?'枠番':'コース','件数','1着率','2連対率','3連対率'],r[key].map((a,i)=>[i+1,a[0],...a.slice(1).map(x=>rate(x,a[0]))]));}sel.onchange=kind.onchange=update;update();root.append(node('h3','全国24場・枠番別1着率'));addTable(root,['競艇場','件数','1号艇','2号艇','3号艇','4号艇','5号艇','6号艇'],rows.map(r=>[names[r.venue-1],r.n,...r.frames.map(a=>rate(a[1],a[0]))]));}

function renderInsights(){
 const r=selected, m=data.metrics||{}, d=m.insights, box=$('near'), lab=$('lab'), check=$('holdout')
 const rate=(x,n)=>n?fmt(x/n):'—', money=n=>n==null?'—':n.toLocaleString()+'円'
 const note=(root,s)=>root.append(node('p',s,'muted'))
 const section=(root,title)=>{const el=node('details');el.append(node('summary',title));root.append(el);return el}
 const table=(root,headers,rows)=>{const div=node('div',undefined,'scroll');root.append(div);addTable(div,headers.split(' '),rows)}
 const menu=(root,items,fn)=>{const el=node('select');el.setAttribute('aria-label',root.firstChild.textContent);items.forEach((t,i)=>el.add(new Option(t,i)));const dest=node('div');root.append(el,dest);el.onchange=()=>{dest.replaceChildren();fn(dest,+el.value)};el.onchange()}
 const old=[...lab.querySelectorAll('details'),...box.querySelectorAll('details')].map(x=>[x.firstChild.textContent,x.open,x.querySelector('select')?.value])
 const same=lab.dataset.race===[r?.date,r?.venue,r?.race,!!r?.replay].join('/')
 lab.dataset.race=[r?.date,r?.venue,r?.race,!!r?.replay].join('/')
 for(const el of [lab,box,check])el.replaceChildren()
 const h=m.holdout
 check.hidden=!h
 if(h){
  check.append(node('h2','3連単　従来AIと場別予想の比較'))
  const ids=['',...Object.keys(h.venues||{})]
  menu(check,ids.map(v=>v?names[v-1]:'全場集計'),(root,i)=>{
   const scores=i?h.venues[ids[i]]:h.scores,n=scores['AI 1点'][1]/100
   note(root,data.test_from+' 〜 '+data.to+' ｜ 場別予想と払戻が揃った '+n+'件で比較。')
   table(root,'方式 的中数 的中率 回収率',Object.entries(scores).map(([label,[hits,cost,ret]])=>[label,hits,rate(hits,n),rate(ret,cost)]))
   note(root,'学習期間を固定した過去検証。各組100円で上位1組または最大5組を購入した想定。回収率は総払戻額÷総購入額。')
   const q=section(root,'購入額と払戻額')
   table(q,'方式 購入額 払戻額',Object.entries(scores).map(([label,[hits,cost,ret]])=>[label,money(cost),money(ret)]))
  })
  const sel=check.querySelector('select')
  sel.value=Math.max(0,ids.indexOf(check.dataset.venue||''))
  sel.onchange()
  sel.addEventListener('change',()=>check.dataset.venue=ids[+sel.value])
 }
 box.hidden=!r;lab.hidden=true
 if(!r)return
 box.append(node('h2','場別3連単予想　'+names[r.venue-1]))
 const a=r.near
 if(r.closed)note(box,'締切済みのため予想を停止しました。')
 else if(a?.top&&!a.start)note(box,'場別データを更新中です。')
 else if(!a?.top)note(box,'比較対象 '+(a?.n||0)+'件。30件未満のため場別予想は表示しません。')
 else{
  box.append(node('div',names[r.venue-1]+' '+r.race+'R ｜ '+a.n.toLocaleString()+'件 ｜ '+a.start+' 〜 '+a.end,'banner'))
  note(box,[r.distance?r.distance+'m':'距離不明',a.weather?'気象反映':'気象なし',a.exhibition?'展示反映':'展示未反映','万舟率 '+rate(a.high,a.paid)+'（'+a.high+'/'+a.paid+'件）'].join(' ・ '))
  for(const [order,p,count] of a.top){
   const row=node('div',undefined,'combo'),left=node('div')
   order.forEach(n=>left.append(num(n)))
   row.append(left,node('span','過去 '+count+'回','muted'),node('strong',fmt(p)));box.append(row)
  }
  note(box,'過去の出現回数と、当日の条件で重み付けした出現率（右端）を表示。上位最大5組。')
  const q=section(box,'枠別1着率・集計条件')
  table(q,'枠 1着数 1着率',a.wins.map((x,i)=>[i+1,x,rate(x,a.n)]))
  note(q,'この場の過去分のみを使用。距離判明時は同距離に限定。レース番号、グレード、レース種別、風向・風速・波高・気温、各艇の当地勝率、機材2連率、展示タイムの平均との差が近いほど重く集計。予想対象の欠損項目は省略。従来AIの確率は使用しません。')
 }
 const v=d?.venues?.[r.venue]
 if(v&&!r.replay){
  lab.hidden=false
  lab.append(node('h2',names[r.venue-1]+'の傾向と出走選手'))
  note(lab,data.from+' 〜 '+data.to+' ｜ 場内 '+v.n.toLocaleString()+'レース。選手成績のみ全国集計。')
  const player=section(lab,'選手別の進入コース成績')
  menu(player,r.boats.map(b=>b.n+'号艇　'+(b.name||b.id)),(dest,i)=>{
   const b=r.boats[i],p=d.players[b.id]
   note(dest,'登録番号 '+b.id+' ／ 展示進入 '+(b.course||'未取得')+' ／ 実際の進入が全艇判明した過去レース')
   if(p)table(dest,'コース 出走 1着率 3連対率',p.map(([n,w,t],j)=>[j+1,n,rate(w,n),rate(t,n)]))
   else note(dest,'対象記録なし')
  })
  const orders=section(lab,'枠別の3連単出現率')
  menu(orders,['全組み合わせ',...r.boats.map(b=>b.n+'号艇が1着')],(dest,i)=>{
   const list=Object.entries(v.orders).filter(([k])=>!i||k.startsWith(i+'-')).sort((a,b)=>b[1]-a[1])
   const total=list.reduce((s,x)=>s+x[1],0)
   note(dest,'出現した組の上位10組。条件内は該当 '+total+'件が分母です。')
   table(dest,'3連単 回数 場全体 条件内',list.slice(0,10).map(([k,n])=>[k,n,rate(n,v.n),rate(n,total)]))
  })
  const equip=section(lab,'モーター・ボートの性能')
  const pc=x=>Number.isFinite(x)?x.toFixed(1)+'%':'—'
  table(equip,'枠 モーター番号 モーター2連率 ボート2連率',r.boats.map(b=>[b.n,b.motor??'—',pc(b.motor2),pc(b.boat2)]))
  note(equip,'出走時の機材2連率ごとに、その後の実着順を集計。機材交換や選手・枠の影響は未調整。')
  table(equip,'2連率帯 出走 1着率 3連対率',Object.entries(v.equipment).sort().map(([k,[n,w,t]])=>[k,n,rate(w,n),rate(t,n)]))
  if(!Object.keys(v.equipment).length)note(equip,'機材の過去記録なし')
  const weather=section(lab,'風向・風速・波高と万舟発生条件')
  note(weather,'万舟率は払戻判明分のうち1万円以上の割合。各条件は個別集計で重複があります。気象不明は該当区分から除外。')
  table(weather,'条件 件数 1枠1着 判明 万舟率',Object.entries(v.conditions).sort((x,y)=>x[0].localeCompare(y[0],'ja',{numeric:true})).map(([k,[n,w,p,t]])=>[k,n,rate(w,n),p,rate(t,p)]))
  const ex=section(lab,'展示タイムと着順の相関')
  ex.append(node('p',v.corr==null?'記録不足または変動なし':'相関係数 '+v.corr.toFixed(3),'banner'))
  note(ex,'全6艇の展示と1〜6着が判明した '+v.time_n.toLocaleString()+'艇（30艇以上で算出）。展示秒数と着順のピアソン相関。正なら短いタイムほど上位の傾向。')
 }
 if(same)for(const el of [...lab.querySelectorAll('details'),...box.querySelectorAll('details')]){
  const prev=old.find(x=>x[0]===el.firstChild.textContent)
  if(prev){el.open=prev[1];const sel=el.querySelector('select');if(sel&&prev[2]!=null){sel.value=prev[2];sel.onchange()}}
 }
}

function details19(el,title){
 const d=node('details');d.append(node('summary',title));el.append(d);return d
}
function note19(el,text){el.append(node('p',text,'legend'))}
function rate19(n,d){return d?fmt(n/d):'—'}
function fresh19(r){
 if(r.replay)return true
 const age=Date.now()-Date.parse(r.fetched_at||data.updated)
 return Number.isFinite(age)&&age>=-60000&&age<=15*60000
}
function list19(){
 const list=$('shortlist'), date=$('date').value
 list.replaceChildren()
 list.hidden=$('mode').value!=='live'
 if(list.hidden)return
 const live=data.cards.filter(r=>r.date===date&&!r.closed&&Date.parse(r.closed_at.replace(' ','T')+'+09:00')>Date.now())
 const picks=live.filter(r=>r.screen?.pick&&fresh19(r)).sort((a,b)=>b.screen.mass-a.screen.mass)
 const wait=live.filter(r=>!r.screen?.ready).length
 list.append(node('h2','全場の候補　'+picks.length+'件'))
 note19(list,(date||'開催なし')+' ｜ 締切前 '+live.length+'件 ・ 展示待ち '+wait+'件 ・ 見送り等 '+(live.length-picks.length-wait)+'件')
 if(!picks.length)note19(list,'現在、全艇の展示が揃った信頼度S・Aの候補はありません。')
 picks.forEach(r=>{
  const b=node('button',r.screen.grade+'　'+names[r.venue-1]+' '+r.race+'R　'+r.closed_at.slice(11,16)+' 締切　上位5組 '+fmt(r.screen.mass),'candidate')
  b.onclick=async()=>{$('venue').value=r.venue;await races(r.race);$('decision').scrollIntoView({block:'start'})}
  list.append(b)
 })
}
function renderScreen(){
 list19();compare19()
 const el=$('decision'),r=selected,s=r?.screen
 const same=el.dataset.key===[r?.date,r?.venue,r?.race,r?.replay].join('/')
 const opened=[...el.querySelectorAll('details')].map(d=>d.open)
 el.dataset.fresh=String(!!r&&fresh19(r))
 el.dataset.key=[r?.date,r?.venue,r?.race,r?.replay].join('/')
 el.replaceChildren();el.hidden=!r;if(!r)return
 el.append(node('h2','3連単　レース判定'))
 if(r.closed||!s){note19(el,r.closed?'締切済みです。':'判定データなし');return}
 const fresh=fresh19(r), ok=fresh&&s.pick
 const status=!fresh?'見送り（参考値）':!s.ready?'展示待ち':ok?'選別候補':'見送り'
 const banner=node('div',undefined,'rankbox'+(ok?' ok':''))
 banner.append(node('b',status+'　'+(s.ready?'信頼度 '+s.grade:'暫定 '+s.grade)),node('p',(r.replay?'過去検証 ｜ ':'')+names[r.venue-1]+' '+r.race+'R　上位5組の合計 '+fmt(s.mass)),node('p',s.local?'従来AI 75% ＋ 場別モデル 25%':'従来AI 75% ＋ 全国補助モデル 25%'))
 el.append(banner)
 note19(el,'上位5組の推定確率の合計で判定。S 55%以上、A 45%以上、B 35%以上、C 25%以上、D 25%未満。全艇の展示タイムが揃ったS・Aを選別します。利益の見込みを示す指標ではありません。')
 const pred=details19(el,'3連単 上位10組と展開予測')
 pred.open=true
 const stamp=r.fetched_at||data.updated
 if(!r.replay){
  const at=Number.isFinite(Date.parse(stamp))?jst(stamp):'取得時刻不明'
  note19(pred,(fresh?(s.ready?'展示反映済み':'展示待ち・暫定予想'):'参考値・更新から15分超または時刻不明。選別対象外')+' ｜ '+at)
 }
 if(Array.isArray(s.top)&&s.top.length===10){
  const t=pred;let total=0
  addTable(t,['順位','3連単','推定','累計'],s.top.map(([o,p],i)=>[i+1,o.join('-'),fmt(p),fmt(total+=p)]))
  if(Array.isArray(s.methods)&&s.methods.length===6&&s.methods.some(x=>x>0))addTable(t,['決まり手','推定確率'],s.methods.map((p,i)=>[techniques[i],fmt(p)]).sort((a,b)=>parseFloat(b[1])-parseFloat(a[1])))
  else note19(t,'決まり手の推定データがありません。')
  note19(t,'下の場別3連単予想・従来AIと別に計算したv21の順位です。')
 }else note19(pred,'上位10組のデータが不足しています。')
 if(!r.replay&&(!fresh||s.top?.length!==10)){
  const reload=node('button','公開データを再読み込み','secondary')
  reload.onclick=()=>{if(!$('reload').disabled)load(true)}
  pred.append(reload)
  note19(pred,'公開元の更新前は、再読み込み後も同じ取得時刻が表示されます。')
 }
 const st=details19(el,'選手の進入傾向・本番ST')
 note19(st,'全国の実進入を集計。展示進入が不明なら枠番を仮使用。STはフライングを除いた平均秒数。')
 addTable(st,['艇','想定コース','進入数','ST件数','平均ST','1着率'],s.details.map(([c,n,k,avg,w],i)=>[i+1,c,n,k,avg==null?'—':avg.toFixed(3),rate19(w,n)]))
 note19(st,'今回と同じ枠番からの各コース進入率')
 addTable(st,['艇','1','2','3','4','5','6'],s.details.map((a,i)=>[i+1,...a[9].map(k=>rate19(k,a[9].reduce((u,v)=>u+v,0)))]))
 const motor=details19(el,'モーター直近30日間の成績')
 note19(motor,'対象日の前日まで、同場・同番号で集計。交換による番号再利用は区別できません。')
 addTable(motor,['艇','番号','出走','1着率','2連率','3連率'],s.details.map((a,i)=>[i+1,r.boats[i].motor??'—',a[5],...a.slice(6,9).map(k=>rate19(k,a[5]))]))
 if(same)[...el.querySelectorAll('details')].forEach((d,i)=>{if(opened[i]!=null)d.open=opened[i]})
}
function compare19(){
 const root=$('comparison'),m=data.metrics,windows=m?.screens
 root.hidden=!windows?.length;if(root.hidden||root.dataset.version===data.updated&&root.childElementCount)return
 const old=[...root.querySelectorAll('select')].map(e=>e.value)
 root.dataset.version=data.updated;root.replaceChildren()
 root.append(node('h2','締切前データでの選別比較'))
 const form=node('div',undefined,'row2'),out=node('div')
 function menu(label,values,idx){
  const l=node('label',label),s=node('select')
  values.forEach((v,i)=>s.add(new Option(v,i)))
  if(old[idx]&&+old[idx]<values.length)s.value=old[idx]
  l.append(s);form.append(l);s.onchange=update;return s
 }
 const period=menu('検証期間',windows.map(w=>w.start+' 〜 '+w.end),0)
 const count=menu('比較点数',['1点','3点','5点','10点'],1)
 if(!old.length)count.value='2'
 root.append(form,out)
 function update(){
  const w=windows[+period.value],g=w.groups,k=+count.value+1,sizes=[1,3,5,10]
  const n=key=>g[key]?.[0]||0
  function stats(key,j=k){
   const [hits,ret]=g[key]?.[j]||[0,0]
   return [n(key),hits,rate19(hits,n(key)),rate19(ret,n(key)*100*sizes[j-1])]
  }
  out.replaceChildren()
  out.append(node('p','選別 '+n('pick')+' / '+w.paid+'件　対象率 '+rate19(n('pick'),w.paid),'banner'))
  note19(out,'検証 '+w.total+'件中、払戻判明分のみ。各組100円。上位5組の推定確率と展示の有無で選別し、購入点数だけを変更。実運用の通信遅延は再現していません。')
  addTable(out,['方式','対象','的中','的中率','回収率'],[['従来AI',...stats('base')],['v21全件',...stats('all')],['v21選別',...stats('pick')]])
  out.append(node('h3','点数別の比較'))
  addTable(out,['点数','全的中率','選別的中率','全回収率','選別回収率'],sizes.map((size,i)=>{
   const a=stats('all',i+1),p=stats('pick',i+1);return [size,a[2],p[2],a[3],p[3]]
  }))
  out.append(node('h3','信頼度別　'+sizes[k-1]+'点'))
  addTable(out,['区分','対象','的中','的中率','回収率'],[...'SABCD','waiting'].map(key=>[key==='waiting'?'展示不足':key,...stats(key)]))
  const places=details19(out,'競艇場別　従来AI・v21・選別後')
  note19(places,'各場の行を開くと的中数と回収率が見られます。学習300件未満の場には全国補助モデルを使います。')
  names.forEach((name,i)=>{
   const v=String(i+1)
   if(!n('all'+v))return
   const d=details19(places,name+'　'+(w.local.includes(v)?'場別':'全国')+' ／ 選別 '+n('pick'+v)+'件')
   addTable(d,['方式','対象','的中','的中率','回収率'],[['従来AI',...stats('base'+v)],['v21全件',...stats('all'+v)],['v21選別',...stats('pick'+v)]])
  })
  note19(out,'少数例や高額払戻で率が大きく変わります。後日取得分を除き、検証期間より前のデータで学習し、進入・ST・モーター集計は各検証日の前日まで更新。')
 }
 update()
 const meta=m.screen_meta
 const weights=details19(root,'オリジナル展示の学習状況')
 note19(weights,'予想用の補助モデル（締切前のみ）。全艇の計測が揃い差があるレースが項目別に100件以上なら、全国の1着予測誤差を小さくする係数を学習。入力は各艇の秒数とレース平均との差を0.15秒単位に換算。')
 addTable(weights,['項目','有効レース','係数'],['一周','半周','回り足','直線'].map((label,i)=>[label,meta.counts[i],meta.counts[i]>=100?meta.weights[i].toFixed(3):'データ不足']))
}
setInterval(()=>{
 if(!data?.cards)return
 list19()
 if(selected&&!selected.replay)showPairs()
 if(selected?.screen&&!selected.closed&&!selected.replay&&$('decision').dataset.fresh!==String(fresh19(selected)))renderScreen()
},15000)

function showCollection(){
 const c=data.collector,m=data.metrics,el=$('collection'),race=$('splitTimes'),r=selected
 const field=['lap_time','half_lap_time','turn_time','straight_time'],titles=['一周','半周','回り足','直線']
 const status={enabled:'自動収集 ON',disabled:'自動収集 OFF（CSVのみ）',adapter:'取得用PHPまたはライブラリ未準備',complete:'予定項目が全艇で揃いました',partial:'一部取得・次回再確認',unsupported:'独自展示の提供対象外',early:'収集開始前（締切35分前から）',invalid:'無効または締切不明',closed:'締切までに揃わず',late:'応答時に締切済み',empty:'未掲載・未計測または不足',identity:'選手または艇番を照合できず',provider:'取得元または通信エラー',timeout:'通信時間超過',schema:'応答形式またはレース情報の不一致',budget:'処理時間超過・次回再確認',missing:'照合できる番組なし',found:'6艇分の計測値あり'}
 const detail=(root,label)=>{const d=details19(root,label);d.dataset.section=label;return d}
 const getOpen=root=>[...root.querySelectorAll('details[open]')].map(d=>d.dataset.section)
 const restore=(root,keys)=>root.querySelectorAll('details').forEach(d=>d.open=keys.includes(d.dataset.section))
 const opened=getOpen(el),shown=getOpen(race)
 el.replaceChildren();race.replaceChildren();race.hidden=!r;el.hidden=!c
 if(!c)return
 if(r){
  race.append(node('h2','オリジナル展示　順位と平均との差'))
  const actual=field.map(k=>r.boats.map(b=>b[k]).filter(Number.isFinite))
  note19(race,r.replay?'過去の締切前記録':status[r.original_status]||'取得状況不明')
  const expected=m.original_history[r.venue-1].expected
  const latest=r.boats.map(b=>b.original_at).filter(Boolean).sort().pop()
  if(latest)note19(race,'最終記録 '+jst(latest))
  const info=titles.map((name,i)=>name+' '+(!expected[i]&&!actual[i].length?'対象外':actual[i].length+'/6')).join('　')
  race.append(node('p',info,'banner'))
  field.forEach((k,i)=>{
   const a=actual[i];if(!a.length)return
   const mean=a.reduce((s,x)=>s+x,0)/a.length
   const d=detail(race,titles[i]+(a.length===6?'　平均 '+mean.toFixed(3)+'秒':'　取得途中'))
   addTable(d,['艇','計測秒','順位','平均との差'],r.boats.map(b=>{
    const x=b[k];if(!Number.isFinite(x))return [b.n,'—','—','—']
    const diff=+(x-mean).toFixed(3)
    return [b.n,x.toFixed(2),a.length===6?1+a.filter(q=>q<x).length:'—',a.length===6?(diff>0?'+':'')+diff.toFixed(3):'—']
   }))
  })
  if(actual.some(a=>a.length))note19(race,'各項目を開くと6艇の内訳を確認できます。差がマイナスなら平均より速く、同タイムは同順位です。')
  restore(race,shown)
 }
 const total=(arr,k)=>arr.reduce((n,x)=>n+x[k],0)
 el.append(node('h2','締切前のオリジナル展示'),node('p',status[c.mode]+' ｜ 記録ファイル '+c.archive_days+'日分','banner'))
 note19(el,c.today+'　当日番組 '+total(c.live,'n')+'件 ／ 一部以上 '+total(c.live,'any')+'件 ／ 場別の予定項目完備 '+total(c.live,'full')+'件')
 note19(el,'学習対象期間 '+data.from+' 〜 '+data.to+' ｜ 独自展示あり '+total(m.original_history,'any')+'件。今日の記録は次回以降の学習に反映。')
 const meta=m.screen_meta
 addTable(el,['項目','締切前完備','締切前有効','補助係数'],titles.map((t,i)=>[t,m.original_history.reduce((s,v)=>s+v.fields[i],0),meta.counts[i],meta.counts[i]>=100?meta.weights[i].toFixed(3):'あと'+(100-meta.counts[i])+'件']))
 note19(el,'予想用の係数は締切前の記録だけで学習します。全艇が揃いタイム差のあるレースが各100件以上で係数を学習。半周は桐生で計測。住之江は直線なし、江戸川は独自展示なし。')
 const log=detail(el,'本日の取得状況・欠損理由')
 const today=data.cards.filter(x=>x.date===c.today)
 const tally={}
 today.forEach(x=>{const k=status[x.original_status]||'不明';tally[k]=(tally[k]||0)+1})
 if(today.length)addTable(log,['最新状態','レース数'],Object.entries(tally))
 else note19(log,'当日番組がありません。')
 const last=x=>x.boats.map(b=>b.original_at).filter(Boolean).sort().pop()
 const time=x=>x?jst(x):'—'
 const why=x=>{
  if(x.original_status!=='closed')return status[x.original_status]||'不明'
  if(last(x))return '締切済み・一部取得'
  return x.last_reason?'締切済み・'+(status[x.last_reason]||'原因不明'):'締切済み・照会記録なし'
 }
 const rates=detail(el,'競艇場別　締切前の取得成功率')
 note19(rates,'締切済みの有効レースのうち、場ごとの予定項目が全艇揃った割合です。提供対象外と締切不明は除外。時刻は日本時間です。')
 const rateRows=names.map((name,i)=>{
  const all=today.filter(x=>x.venue===i+1)
  const ended=all.filter(x=>x.closed&&!x.invalid&&c.live[i].expected.some(Boolean)&&Number.isFinite(Date.parse(x.closed_at.replace(' ','T'))))
  const n=ended.length,ok=ended.filter(x=>x.original_status==='complete').length
  return [name,n,ok,n?(100*ok/n).toFixed(1)+'%':'—',time(all.map(last).filter(Boolean).sort().pop())]
 })
 addTable(rates,['場','締切済','完備','成功率','最終取得'],rateRows)
 if(today.length){
  note19(log,'照会記録なしは、締切前の試行履歴が残っていないレースです。補完は予想・成功率に含めません。')
  const post=x=>x.post_state?((x.post_state==='done'?'完備':x.post_state==='partial'?'一部':status[x.post_state]||'未取得')+' '+time((x.post_saved||x.post_checked)*1000)):'—'
  addTable(log,['場・R','締切前の状態','最終照会','最終取得','締切後の補完'],today.map(x=>[names[x.venue-1]+x.race+'R',why(x),time(x.last_check),time(last(x)),post(x)]))
 }
 for(const [title,rows] of [['24場別　今日の記録',c.live],['24場別　過去の記録',m.original_history]]){
  const d=detail(el,title)
  note19(d,'各項目は6艇揃ったレース数。対象外は —、計測値があれば対象外でも表示。')
  addTable(d,['場','対象',...titles],rows.map((a,i)=>[names[i],a.n,...a.fields.map((n,j)=>a.expected[j]||n?n:'—')]))
 }
 const probe=detail(el,'過去730日の取得可否・抜き取り調査')
 note19(probe,'学習時に過去7時点で各1レースを照合。過去の応答は学習には使用しません。全期間の取得を保証する検査ではありません。')
 if(m.original_probe.length)addTable(probe,['日付','場・R','結果'],m.original_probe.map(q=>[q.day,q.venue?names[q.venue-1]+q.race+'R':'—',status[q.state]]))
 else note19(probe,'自動収集設定またはライブラリを確認してください。')
 el.append(node('h3','締切前の展示あり・なしの比較'))
 const g=m.screens[0].groups
 if(g.with&&g.without){
  note19(el,data.test_from+' 〜 '+data.to+' ／ 独自展示が一部以上あり、払戻判明の同一 '+g.with[0]+'件。両方式を別々に学習。各組100円、選別前。')
  addTable(el,['点数','なし的中','あり的中','なし回収','あり回収'],[1,3,5,10].map((n,i)=>{
   const a=g.without,b=g.with,j=i+1
   return [n,rate19(a[j][0],a[0]),rate19(b[j][0],b[0]),rate19(a[j][1],100*n*a[0]),rate19(b[j][1],100*n*b[0])]
  }))
 }else note19(el,'比較には学習期間と検証期間の両方に独自展示が必要です。学習 '+m.original_train_n+'件 ／ 検証 '+m.original_test_n+'件。')
 restore(el,opened)
}

function showRetro(){
 const el=$('retro'),p=data.backfill,m=data.metrics?.retro
 el.hidden=!p?.venues||!m
 if(el.hidden)return
 const open=[...el.querySelectorAll('details')].map(d=>d.open)
 el.replaceChildren()
 const sum=k=>p.venues.reduce((n,v)=>n+v[k],0)
 const n=sum('n'),tried=sum('tried'),done=sum('done'),use=sum('usable'),fail=sum('failed')
 const flag=!data.history_enabled?'収集設定 OFF':!n?'対象なし':p.run.stopped?'連続エラーで今回の処理を停止':done===n?'全件完備':tried===n&&tried===done+fail?'一巡完了・欠損あり':tried?'分割収集中':'初回収集待ち'
 el.append(node('h2','過去'+p.days+'日間のオリジナル展示'))
 const head=node('div',undefined,'rankbox ok')
 head.append(node('b',flag),node('p','完備 '+done.toLocaleString()+' / '+n.toLocaleString()+'件　'+rate19(done,n)))
 const bar=node('progress');bar.max=n||1;bar.value=done;bar.style.width='100%';bar.style.accentColor='#90efce';bar.setAttribute('aria-label','予定項目の完備率')
 head.append(bar);el.append(head)
 addTable(el,['未処理','再試行待ち','上限到達','1項目以上'],[[n-tried,tried-done-fail,fail,use]])
 note19(el,'完備は場ごとの予定項目が全艇分揃った件数。1項目以上には完備と一部取得を含みます。対象は番組・結果が揃ったレースで江戸川を除きます。')
 note19(el,'対象リスト '+p.asof+' 更新 ｜ '+(p.run.attempts?'前回 '+jst(p.updated*1000)+' ／ 照会 '+p.run.attempts+'件・新規 '+p.run.new+'件':'照会結果は次回の公開更新時にも反映されます。'))
 const byPlace=details19(el,'24場別の進捗・再試行の理由')
 addTable(byPlace,['場','対象','照会済','完備','完備率'],p.venues.map((v,i)=>[names[i],i===2?'対象外':v.n,v.tried,v.done,rate19(v.done,v.n)]))
 const errors={partial:'一部不足',provider:'通信・取得元エラー',identity:'選手・艇番の照合不可',schema:'レース情報・形式不一致',empty:'全艇揃う項目なし'}
 if(Object.keys(p.errors).length)addTable(byPlace,['最新の未完備理由','件数'],Object.entries(p.errors).map(([k,v])=>[errors[k]||k,v]))
 note19(byPlace,'未完備は30分後、次は6時間後から再試行。初回を含め最大3回。毎回の処理数には上限があります。')
 const fields=['lap_time','half_lap_time','turn_time','straight_time']
 el.append(node('h3','後日取得分の学習状況'))
 addTable(el,['項目','収集済み','参考分析に追加','締切前有効'],['一周','半周','回り足','直線'].map((label,i)=>[label,p.counts[fields[i]]||0,m.fields[fields[i]]||0,data.metrics.screen_meta.counts[i]]))
 note19(el,'収集済みは6艇分の記録。再学習時に締切前の計測がない項目だけ追加します。締切後の記録は参考分析専用です。締切前有効は予想用の全艇が揃い差のある件数です。')
 const g=m.groups
 el.append(node('h3','参考検証　補助モデルへの展示の効果'))
 note19(el,'後日取得分の追加レース　学習 '+m.train+'件 ／ 検証 '+m.test+'件。'+data.test_from+' 〜 '+data.to+' の検証期間は学習から除外。')
 if(g.on&&g.off){
  addTable(el,['点数','なし的中','あり的中','なし回収','あり回収'],[1,3,5,10].map((k,i)=>{
   const a=g.off,b=g.on,j=i+1
   return [k,rate19(a[j][0],a[0]),rate19(b[j][0],b[0]),rate19(a[j][1],a[0]*100*k),rate19(b[j][1],b[0]*100*k)]
  }))
  note19(el,'払戻判明の同じ '+g.on[0]+'件で比較。主モデルは固定し、補助モデルの独自展示4項目を除外した場合と使用した場合を比較。各組100円想定。')
 }else note19(el,'後日取得分が学習期間と検証期間の両方に揃い、払戻結果を確認できると表示します。')
 note19(el,'後日の記録が締切前にも同じだったかは確認できません。下の締切前データのみの検証と区別してください。')
 ;[...el.querySelectorAll('details')].forEach((d,i)=>d.open=!!open[i])
}

function pairOpen(r){
 return !r.closed&&!r.invalid&&(r.bestPair||r.exacta?.length===30)&&(r.replay||Date.parse(r.closed_at.replace(' ','T')+'+09:00')>Date.now())
}
function pairStage(r){
 if(r.replay)return '過去検証'
 if(!fresh19(r))return '参考値・更新から15分超または時刻不明'
 return (r.detailKey?r.screen?.ready:r.boats.every(b=>Number.isFinite(b.ex)))?'展示反映済み':'展示待ち・暫定'
}
function pairBadge(a,b){
 const badge=node('span',undefined,'pair')
 badge.append(num(a),node('span','→'),num(b))
 return badge
}
function showPairs(){
 const el=$('exacta'),r=selected
 const key=[r?.date,r?.venue,r?.race,r?.replay].join('/')
 const opened=el.dataset.key===key&&el.querySelector('[data-rest]')?.open
 const expanded=el.dataset.day===$('date').value&&el.querySelector('[data-list]')?.open
 el.dataset.key=key;el.dataset.day=$('date').value
 el.replaceChildren();el.hidden=!r
 if(!r)return
 el.append(node('h2','2連単予想　'+names[r.venue-1]+' '+r.race+'R'))
 if(pairOpen(r)){
  const [first,second,p]=r.exacta[0]
  const name=n=>r.boats.find(b=>b.n===n)?.name||n+'号艇'
  note19(el,pairStage(r)+(r.replay?'':' ｜ '+r.closed_at.slice(11,16)+' 締切 ｜ データ '+jst(r.fetched_at||data.updated)))
  const lead=node('div',undefined,'leader')
  lead.append(pairBadge(first,second),node('strong',fmt(p)),node('small',name(first)+' → '+name(second)))
  el.append(lead)
  const header=node('div',undefined,'pairrow')
  for(const t of ['位','1着→2着','推定確率','累計'])header.append(node('small',t))
  el.append(header)
  let total=0,root=el,hit=0
  r.exacta.forEach(([a,b,prob],i)=>{
   if(i===5){root=details19(el,'6〜30位を表示');root.dataset.rest='1';root.open=!!opened}
   const correct=r.replay&&r.actual_order?.[0]===a&&r.actual_order?.[1]===b
   if(correct)hit=i+1
   const row=node('div',undefined,'pairrow'+(correct?' hit':''))
   row.append(node('span',i+1),pairBadge(a,b),node('strong',fmt(prob)),node('span',fmt(total+=prob)))
   root.append(row)
  })
  if(hit)note19(el,'実際の2連単 '+r.actual_order.slice(0,2).join('→')+' は予想'+hit+'位です。')
  note19(el,'従来AIの3連単120通りを1・2着ごとに合算。累計はその順位までの推定確率です。3連単の信頼度判定は適用しません。')
 }else note19(el,r.invalid?'無効レースです。':r.closed?'締切済みです。':'予想データがありません。')
 if(r.replay)return
 const list=details19(el,'全場の2連単ランキング　上位10レース')
 list.dataset.list='1';list.open=!!expanded
 const candidates=data.cards.filter(x=>x.date===r.date&&pairOpen(x)).sort((a,b)=>b.bestPair[2]-a.bestPair[2]).slice(0,10)
 note19(list,r.date+' ｜ 締切前の本命1点の推定確率順。暫定・参考値を含みます。')
 if(!candidates.length)note19(list,'締切前の候補はありません。')
 for(const x of candidates){
  const [a,b,p]=x.bestPair
  const btn=node('button',names[x.venue-1]+' '+x.race+'R　'+x.closed_at.slice(11,16)+'締切　'+a+'→'+b+'　'+fmt(p)+'　'+pairStage(x),'candidate')
  btn.onclick=async()=>{$('venue').value=x.venue;await races(x.race);el.scrollIntoView({block:'start'})}
  list.append(btn)
 }
}
function pairTest(){
 const el=$('exactaTest'),m=data.metrics?.exacta
 const prev=el.querySelector('select')?.value
 el.replaceChildren();el.append(node('h2','2連単　的中率・回収率'))
 if(!m?.groups?.all){note19(el,'検証データの更新待ちです。');return}
 note19(el,data.test_from+' 〜 '+data.to+' ｜ 検証期間より前のデータで学習')
 const label=node('label','競艇場'),menu=node('select'),out=node('div')
 menu.add(new Option('全国','all'))
 names.forEach((name,i)=>{if(m.groups[i+1])menu.add(new Option(name,i+1))})
 if(m.groups[prev])menu.value=prev
 label.append(menu);el.append(label,out)
 menu.onchange=()=>{
  const g=m.groups[menu.value]
  out.replaceChildren()
  note19(out,'検証 '+g.n.toLocaleString()+'件 ／ 2連単払戻判明 '+g.paid.toLocaleString()+'件')
  addTable(out,['上位','的中数','的中率','回収率'],m.sizes.map((n,i)=>[n+'点',g.hits[i],rate19(g.hits[i],g.n),rate19(g.returns[i],g.paid*n*100)]))
  note19(out,'的中率は検証全件、回収率は2連単払戻判明分のみで各組100円換算。払戻不明は回収率から除外します。締切前の通信遅延は再現していません。')
 }
 menu.onchange()
}

function weatherRace(){
 const root=$('weatherRace'),r=selected,w=r?.weather_effect,m=data.metrics?.weather
 const key=[r?.date,r?.venue,r?.race,r?.replay].join('/')
 const open=root.dataset.key===key&&root.querySelector('details')?.open
 root.dataset.key=key
 root.replaceChildren();root.hidden=!r||!m
 if(root.hidden)return
 root.append(node('h2',names[r.venue-1]+'　気象と水面の影響'))
 const grid=node('div',undefined,'readings')
 const unit=(x,u)=>Number.isFinite(x)?x+u:'未取得'
 const d=r.wind
 const wind=d===17||r.speed===0?'無風':!Number.isInteger(d)?'未取得':d>=3&&d<=7?'追い風':d>=11&&d<=15?'向かい風':'横風寄り'
 for(const [label,value] of [['風向',wind],['風速',unit(r.speed,'m/s')],['気温',unit(r.air,'℃')],['波高',unit(r.wave,'cm')]]){
  const box=node('div');box.append(node('small',label),node('b',value));grid.append(box)
 }
 root.append(grid)
 if(!w||r.closed){note19(root,r.closed?'締切済みです。':'補正データの取得待ちです。');return}
 const gate=(r.replay?m.gate:m.live)[r.venue]
 const reason=!w.used.length?(Object.keys(w.counts).length===1?'気象データ待ち':'条件別の記録不足'):!gate||gate.n<60?'検証件数不足':'検証で誤差の改善なし'
 const text=w.applied?'場別補正あり ｜ '+w.used.join('・'):'場別補正なし ｜ '+reason
 note19(root,(r.replay?'過去検証 ｜ ':!fresh19(r)?'参考値 ｜ ':'')+text)
 const info=details19(root,'各艇の1着予想と条件別の実績')
 info.open=!!open
 addTable(info,['艇','補正前','補正後','変化'],r.prob.map((v,i)=>{
  const diff=(v-w.before[i])*100
  return [i+1,fmt(w.before[i]),fmt(v),(diff>=.005?'+':'')+diff.toFixed(2)+'pt']
 }))
 note19(info,'1着確率の変化はポイント差。2連単・3連単と展開予測の元になる120通りを補正します。')
 addTable(info,['同場の条件','件数','1号艇1着率'],Object.entries(w.counts).map(([label,a])=>[label,a[0],rate19(a[1],a[0])]))
 note19(info,'各条件は個別に集計し、同じレースを含む場合があります。未取得の項目は追加補正に使いません。')
}

function weatherTest(){
 const root=$('weatherTest'),m=data.metrics?.weather
 const prev=root.querySelector('select')?.value
 root.hidden=!m;root.replaceChildren()
 if(!m)return
 root.append(node('h2','場別の気象分析と予測精度'))
 const menu=node('select'),label=node('label','競艇場'),out=node('div')
 menu.add(new Option('全国の検証結果','all'))
 names.forEach((name,i)=>menu.add(new Option(name,i+1)))
 if(prev)menu.value=prev
 label.append(menu);root.append(label,out)
 menu.onchange=()=>{
  const key=menu.value,g=m.groups[key],track=m.tracks[key],gate=m.live[key]
  out.replaceChildren()
  note19(out,data.test_from+' 〜 '+data.to+' ｜ 検証前のデータで補正の採否を決定')
  if(g){
   note19(out,'検証 '+g.n.toLocaleString()+'件 ／ 場別補正を適用 '+g.applied.toLocaleString()+'件')
   addTable(out,['指標','補正前','補正後'],['1着的中率','2連単1点','3連単1点','3連単の対数損失'].map((name,i)=>[name,...[g.before,g.after].map(a=>i===3?(a[i]/g.n).toFixed(4):rate19(a[i],g.n))]))
   note19(out,'従来AIの気象入力に場別補正を加えた比較です。対数損失は小さいほど良好。3連単は選別モデルとの合成前の1点です。')
  }else note19(out,'この期間は検証対象がありません。')
  if(key==='all'){
   note19(out,'競艇場を選ぶと風向・風速・気温・波高ごとに全6艇の枠別1着率を確認できます。')
   addTable(out,['場','判定件数','現在の追加補正'],names.map((n,i)=>[n,m.live[i+1]?.n||0,m.live[i+1]?.weight?'条件一致時に適用':(m.live[i+1]?.n||0)<60?'記録不足':'適用なし']))
  }else{
   note19(out,'現在の判定 '+(gate?.n||0)+'件 ／ '+(gate?.weight?'条件一致時に適用':(gate?.n||0)<60?'記録不足':'改善なし・適用見送り'))
   if(track){
    out.append(node('h3','条件別の枠別1着率'))
    note19(out,data.from+' 〜 '+data.to+' ｜ 各条件は個別集計。横にスクロールできます。')
    const scroll=node('div',undefined,'wxScroll');out.append(scroll)
    addTable(scroll,['条件','件数','1枠','2枠','3枠','4枠','5枠','6枠'],Object.entries(track).map(([s,a])=>[s,a[0],...a.slice(1).map(w=>rate19(w,a[0]))]))
   }
  }
  note19(out,'場別300件・条件別40件以上を使用。現在の判定は直近30日分で60件以上を比較でき、3連単の対数損失が改善した場に限ります。検証時の判定期間とは異なります。')
 }
 menu.onchange()
}
