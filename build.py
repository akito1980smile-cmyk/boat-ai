"""Build a mobile static race analysis app from official daily archives."""
import selection
import backfill
import capture
import exacta
import venue_weather as wx
import insights
import frame_stats
from grade import report as grade_report
from stage import report as stage_report
import original
import manshu
import manshu_combo
import argparse, collections, datetime as dt, itertools, json, math, pathlib, re, time
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor
ROOT=pathlib.Path(__file__).parent
CACHE=ROOT/'cache'; SITE=ROOT/'site'
VENUES='桐生 戸田 江戸川 平和島 多摩川 浜名湖 蒲郡 常滑 津 三国 びわこ 住之江 尼崎 鳴門 丸亀 児島 宮島 徳山 下関 若松 芦屋 福岡 唐津 大村'.split()
ORDERS=list(itertools.permutations(range(6),3))
def one_group(order):
    """Boat 1 finishes second, third, or outside the top three. Caller excludes winner 1."""
    return 0 if order[1]==1 else 1 if order[2]==1 else 2

def wind_group(r):
    d,s=r.get('wind'),r.get('speed')
    if s is None or d is None: return None
    direction='calm' if d==17 or s==0 else 'tail' if 3<=d<=7 else 'head' if 11<=d<=15 else 'cross'
    return direction, min(2,int(s//3))

def feature_keys(r,b):
    n=b['n']; out=[]
    for field in ('ex','st'):
        vals=[x.get(field) for x in r['boats']]
        if all(x is not None for x in vals):
            # Exhibition flying starts are a separate category, not a speed bonus.
            x=b[field]; rank=sum(y<x for y in vals)+1
            out.append((field,n,'F' if field=='st' and x<0 else rank))
    if b.get('avg_st') is not None: out.append(('avg_st',n,min(5,int(b['avg_st']/.05))))
    if b.get('course') is not None: out.append(('course',n,b['course']))
    for field in ('national','local','motor2','motor3'):
        x=b.get(field)
        if x is not None and (field!='local' or x>0):
            step=1 if field in ('national','local') else 10
            out.append((field,n,int(x//step)))
    w=wind_group(r)
    if w: out.append(('wind',n,r['venue'],*w))
    return out

class Model:
    def __init__(self, use_stats=True):
        self.use_stats=use_stats
        self.counts=collections.defaultdict(lambda:[0,0]); self.n=0
        self.upset_counts=collections.defaultdict(lambda:[0,0,0])
        self.features=collections.defaultdict(lambda:[0,0]); self.methods=collections.defaultdict(lambda:[0]*6); self.st_history=collections.defaultdict(lambda:[0,0.0])
    def fit(self,races):
        for r in races:
            self.n+=1
            winner=r['order'][0]
            for b in r['boats']:
                for k in self.keys(r,b):
                    c=self.features[k]; c[0]+=1; c[1]+=int(b['n']==winner)
                st=(r.get('actual_st') or [None]*6)[b['n']-1]
                if st is not None and st>=0:
                    a=self.st_history[b['id']]; a[0]+=1; a[1]+=st
            if r.get('tech') in range(1,7):
                b=r['boats'][winner-1]
                for k in self.method_keys(r,b): self.methods[k][r['tech']-1]+=1
            if winner!=1:
                group=one_group(r['order'])
                for k in [(winner,), (r['venue'],winner)]: self.upset_counts[k][group]+=1
            for b in r['boats']:
                for k in [('boat',b['n']),('venue',r['venue'],b['n']),('racer',b['id']),('rb',b['id'],b['n'])]:
                    c=self.counts[k]; c[0]+=1; c[1]+=int(b['n']==r['order'][0])
        return self
    def keys(self,r,b):
        return [k for k in feature_keys(r,b) if self.use_stats or k[0] not in ('national','local','motor2','motor3')]
    def rate(self,k,prior,strength):
        n,w=self.counts.get(k,(0,0)); return (w+prior*strength)/(n+strength)
    def method_keys(self,r,b):
        return [("all",),("boat",b['n']),("venue",r['venue'],b['n']),("racer",b['id'],b['n'])]+[("feature",)+k for k in self.keys(r,b)]
    def technique(self,r,b):
        p=[1/6]*6
        for k in self.method_keys(r,b):
            c=self.methods.get(k,[0]*6); n=sum(c)
            if n: p=[(x+60*y)/(n+60) for x,y in zip(c,p)]
        return p
    def winner_probs(self,r):
        vals=[]
        for b in r['boats']:
            g=self.rate(('boat',b['n']),1/6,60)
            v=self.rate(('venue',r['venue'],b['n']),g,80)
            a=self.rate(('racer',b['id']),1/6,40)
            # Relative racer strength adjusts venue/boat baseline; smooth racer-boat observations.
            base=min(.95,max(.005,v*(a/(1/6))**.65))
            score=self.rate(('rb',b['id'],b['n']),base,35)
            for k in self.keys(r,b):
                n,w=self.features.get(k,(0,0)); prior=v if k[0]=='wind' else g
                observed=(w+100*prior)/(n+100)
                score*=max(.4,min(2.5,observed/max(.005,prior)))**.65
            vals.append(score)
        total=sum(vals); return [v/total for v in vals]
    def predict(self,r):
        return self.combinations(r,self.winner_probs(r))
    def combinations(self,r,probs):
        triples=[{'order':[i+1,j+1,k+1],'p':probs[i]*probs[j]/(1-probs[i])*probs[k]/(1-probs[i]-probs[j])} for i,j,k in ORDERS]
        # Preserve every winner marginal; calibrate boat 1's finish given each alternative winner.
        for winner in range(2,7):
            subset=[c for c in triples if c['order'][0]==winner]
            masses=[sum(c['p'] for c in subset if one_group(c['order'])==j) for j in range(3)]
            prior=[m/probs[winner-1] for m in masses]
            global_counts=self.upset_counts.get((winner,),[0,0,0])
            regional=self.upset_counts.get((r['venue'],winner),[0,0,0])
            global_rates=[(c+60*p)/(sum(global_counts)+60) for c,p in zip(global_counts,prior)]
            rates=[(c+80*p)/(sum(regional)+80) for c,p in zip(regional,global_rates)]
            for c in subset:
                j=one_group(c['order']); c['p']*=probs[winner-1]*rates[j]/masses[j]
        triples.sort(key=lambda x:-x['p'])
        return probs,triples

def evaluate(model, races, probabilities=None, forecasts=None):
    n=len(races); w=t=top3=eligible=paid=base=0; loss=0; by=collections.defaultdict(lambda:[0,0,0])
    groups=collections.defaultdict(lambda:[0,0,0]); upsets=upset_w=upset_rank=0; brier=upset_sum=0.0
    for idx,r in enumerate(races):
        p, combos=forecasts[idx][:2] if forecasts is not None else (model.predict(r) if probabilities is None else model.combinations(r,probabilities[idx])); pred=max(range(6),key=lambda i:p[i])+1
        base+=int(r['order'][0]==1)
        hit=pred==r['order'][0]; exact=combos[0]['order']==r['order']; w+=hit; t+=exact
        top3+=any(c['order']==r['order'] for c in combos[:3]); loss-=math.log(max(1e-12,p[r['order'][0]-1])); a=by[r['venue']]; a[0]+=1;a[1]+=hit;a[2]+=exact
        labels=[]
        for field,label in [('ex','展示最速艇'),('st','展示ST最速艇（Fなし）')]:
            vals=[b.get(field) for b in r['boats']]
            if all(x is not None for x in vals) and (field!='st' or min(vals)>=0):
                fastest=[i+1 for i,x in enumerate(vals) if x==min(vals)]
                if len(fastest)==1: labels.append((label+'：'+('1号艇' if fastest[0]==1 else '2〜6号艇')))
        if r.get('wave') is not None: labels.append('波高：'+('0〜2cm' if r['wave']<3 else '3〜5cm' if r['wave']<6 else '6cm以上'))
        if r.get('speed') is not None: labels.append('風速：'+('0〜2m/s' if r['speed']<3 else '3〜5m/s' if r['speed']<6 else '6m/s以上'))
        for label in labels:
            a=groups[label]; a[0]+=1; a[1]+=hit; a[2]+=exact
        non1=r['order'][0]!=1; q=1-p[0]; upset_sum+=q; brier+=(q-int(non1))**2
        if non1:
            upsets+=1; upset_w+=int(max(range(1,6),key=lambda i:p[i])+1==r['order'][0])
            masses=[sum(c['p'] for c in combos if c['order'][0]!=1 and one_group(c['order'])==j) for j in range(3)]
            upset_rank+=int(max(range(3),key=lambda i:masses[i])==one_group(r['order']))
        if 'payout' in r: eligible+=1; paid+=r['payout'] if exact else 0
    return {'baseline':base/n if n else None,'groups':[{'label':k,'n':a[0],'winner':a[1]/a[0],'triple':a[2]/a[0]} for k,a in sorted(groups.items())],'upset':{'n':upsets,'observed':upsets/n if n else None,'predicted_mean':upset_sum/n if n else None,'brier':brier/n if n else None,'winner':upset_w/upsets if upsets else None,'one_rank':upset_rank/upsets if upsets else None},'n':n,'winner':w/n if n else None,'triple':t/n if n else None,'top3':top3/n if n else None,'logloss':loss/n if n else None,'roi':paid/(100*eligible) if eligible else None,'roi_n':eligible,'by_venue':[{'venue':k,'n':a[0],'winner':a[1]/a[0],'triple':a[2]/a[0]} for k,a in sorted(by.items())]}

def publish_live(today,production,st_history,payload,fetcher,strict=False,mode='trained'):
    cards=[]; reports=[]
    checks=backfill.read(capture.LOG)
    local_log=original.CACHE/'checks'/f'{today}.json'
    for k,item in backfill.read(local_log).items():
        if item['at']>checks.get(k,{}).get('at',''):checks[k]=item
    engine=insights.Neighbors(payload.get("_archive",{}))
    for day in (today,today+dt.timedelta(days=1)):
        batch,report=fetcher(day);reports.append(dict(date=str(day),**report))
        original.collect(day,batch)
        if day==today:
            capture.record(batch,checks)
            capture.annotate(batch,checks,backfill.read(capture.POST))
            if strict and checks:backfill.dump(local_log,{k:v for k,v in checks.items() if k[:10]==str(day)})
        if strict and day==today and report['state']=='error':
            raise RuntimeError('当日番組表の取得失敗。前回公開版を保持します: '+str(report.get('error')))
        cutoff=dt.datetime.now(ZoneInfo('Asia/Tokyo')).strftime('%Y-%m-%d %H:%M:%S')
        active=[r for r in batch if not(r['finished'] or r['invalid'] or r['closed_at']<=cutoff)]
        live_probs=iter(production.forecasts(active))
        high_probs=iter(manshu.predict(getattr(production,"manshu",None),active))
        odds=manshu.load_odds(day,batch)
        for r in batch:
            r['closed']=r['finished'] or r['invalid'] or r['closed_at']<=cutoff
            prob=None if r['closed'] else next(live_probs)
            r['preview_counts']={k:sum(b.get(k) is not None for b in r['boats']) for k in ('ex','st','course')+original.FIELDS}
            r['preview_counts']['weather']=int(r.get('wind') is not None and r.get('speed') is not None)
            r['fetched_at']=report.get('fetched_at')
            if not r['closed']:
                if hasattr(production,'weather'):
                    prob,r['weather_effect']=wx.apply(production.weather,r,prob)
                p,triples,methods=prob;r.update(prob=p,triples=triples,exacta=exacta.rank(triples),methods=methods,manshu_prob=next(high_probs))
                r["manshu_combos"]=manshu_combo.rank(getattr(production,"manshu_combos",None),r,triples)
                r["near"]=engine.find(r)
                if "_screen" in payload:r["screen"]=selection.predict(payload["_screen"],r,triples)
                snapshot=odds.get((r["venue"],r["race"]))
                if snapshot:r["manshu_odds"]=snapshot
                for b in r['boats']:
                    n,total=st_history.get(b['id'],(0,0)); b['past_st']=total/n if n else None; b['past_st_n']=n
            for k in ('order','tech','actual_st','actual_course','places','payout','exacta_paid'):r.pop(k,None)
            cards.append(r)
    if strict and today!=dt.datetime.now(ZoneInfo('Asia/Tokyo')).date():raise RuntimeError('日付が変わったため再実行してください')
    payload=dict(payload,cards=cards,live_reports=reports,original_boatcast_enabled=original.os.environ.get('ORIGINAL_BOATCAST')=='true',update_mode=mode,updated=dt.datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(timespec='seconds'))
    payload['collector']=dict(mode=original.mode(),today=str(today),live=original.coverage([r for r in cards if r['date']==str(today)]),archive_days=len(list(original.CACHE.glob('????-??-??.json'))))
    progress=backfill.read(backfill.REPORT)
    if progress.get('asof')!=str(today) or progress.get('days')!=payload.get('requested_days'):progress={}
    payload['backfill']=progress or payload.get('initial_progress',{})
    payload.pop('initial_progress',None)
    payload['history_enabled']=original.os.getenv('HISTORY_ENABLED','true')=='true' and original.os.getenv('ORIGINAL_BOATCAST')=='true'
    payload.pop("_archive",None)
    payload.pop("_screen",None)
    if 'results_csv' in payload:
        (SITE/'results.csv').write_text(payload.pop('results_csv'),encoding='utf-8-sig')
    tmp=SITE/'data.tmp';tmp.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf-8');tmp.replace(SITE/'data.json')
    print('Historical races:',payload['history_n'],'schedule:',len(cards),'mode:',mode,flush=True)


def main():
    from source import fetch, fetch_with_status
    import model_store
    from ml import WinnerML, training_matrix, calibration
    from v6 import RankAI, matrix
    from v7 import ConditionalAI, conditional_metrics
    from v8 import ScenarioAI, scenario_metrics
    ap=argparse.ArgumentParser(); ap.add_argument('--days',type=int,default=730); ap.add_argument('--reuse-model',action='store_true'); ap.add_argument('--force-train',action='store_true'); args=ap.parse_args()
    if not 14<=args.days<=730: ap.error('days must be 14–730')
    today=dt.datetime.now(ZoneInfo('Asia/Tokyo')).date(); SITE.mkdir(exist_ok=True)
    model_path=ROOT/'model-cache'/'daily.json.gz'
    if args.reuse_model and not args.force_train:
        try:
            production,st_history,payload=model_store.load(model_path,today,args.days)
        except Exception as e:
            print('Model cache unavailable; training:',str(e),flush=True)
        else:
            print('MODEL REUSED: daily training skipped',flush=True)
            publish_live(today,production,st_history,payload,fetch_with_status,strict=True,mode='reused')
            return
    history=[]; missing=[]; fetch_reports=[]
    requested=[today-dt.timedelta(days=i) for i in range(args.days,0,-1)]
    def historical(day):
        if args.reuse_model:return fetch_with_status(day,force=(today-day).days<=2)
        rows=fetch(day);return rows,{'state':'ok' if rows else 'empty','count':len(rows)}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for day,(rows,report) in zip(requested,pool.map(historical,requested)):
            if report['state'] in ('error','fallback') or not rows:fetch_reports.append(dict(date=str(day),**report))
            original.merge(rows,original.load_day(day))
            races=[r for r in rows if 'order' in r]; history.extend(races)
            if not races: missing.append(str(day))
            print(day,len(races),flush=True)
    days=sorted(set(r['date'] for r in history)); split=days[-30] if len(days)>=60 else days[max(1,int(len(days)*.8))] if len(days)>=5 else None
    train=[r for r in history if split and r['date']<split]; test=[r for r in history if split and r['date']>=split]
    ready=len(train)>=100 and len(test)>=30
    validation_model=Model().fit(train) if ready else None
    metrics=None; ml=None
    if ready:
        X,y,state,ordered=training_matrix(train)
        ml=WinnerML(X,y,state); probs=ml.probabilities(test)
        metrics=evaluate(validation_model,test,probs)
        v4=evaluate(validation_model,test)
        metrics['model_compare']=[dict(label='v4 統計',**{k:v4[k] for k in ('n','winner','triple','top3','logloss','roi')}),dict(label='v5 LightGBM',**{k:metrics[k] for k in ('n','winner','triple','top3','logloss','roi')})]
        metrics['calibration']=calibration(probs,test)
        metrics['windows']=[]
        for window in (90,180,365,730):
            cutoff=str(dt.date.fromisoformat(split)-dt.timedelta(days=window))
            start=next((i for i,r in enumerate(ordered) if r['date']>=cutoff),len(ordered))
            if start==0: stats=metrics
            else:
                wm=WinnerML(X[start*6:],y[start*6:],state); wp=wm.probabilities(test); stats=evaluate(validation_model,test,wp)
            metrics['windows'].append(dict(days=window,actual_from=ordered[start]['date'],train_n=len(ordered)-start,**{k:stats[k] for k in ('n','winner','triple','top3','logloss','roi')}))
        baseline_metrics=metrics
        del X,y,state,ml
        gate={};prior_screen=None
        # Earlier independent fixed holdout, trained only on preceding days.
        if len(days)>=100:
            earlier=days[-60]; older=[r for r in train if r['date']<earlier]; check=[r for r in train if r['date']>=earlier]
            if len(older)>=100 and len(check)>=30:
                xx,hh,oo=matrix(older); other=ScenarioAI(xx,hh,oo); del xx
                previous=other.forecasts(check);scores=evaluate(validation_model,check,forecasts=previous)
                gate=wx.calibrate(older,check,previous)
                prior_screen=selection.evaluate(older,check,previous)
                del previous
                prior_period=dict(start=earlier,end=check[-1]['date'],**{k:scores[k] for k in ('n','winner','triple','top3','logloss','roi')});del other,hh,oo
        X,state,ordered=matrix(train); base_rank=RankAI(X,state,ordered); conditional=ConditionalAI(X,state,ordered,base_rank); rank=ScenarioAI(X,state,ordered,conditional); del X
        base_forecasts=base_rank.forecasts(test); v6_metrics=evaluate(validation_model,test,forecasts=base_forecasts)
        v7_forecasts=conditional.forecasts(test,base_forecasts); v7_metrics=evaluate(validation_model,test,forecasts=v7_forecasts)
        raw=rank.forecasts(test,v7_forecasts)
        weather_model=dict(tracks=wx.fit(train),gate=gate)
        live_gate=wx.calibrate(train,test,raw)
        comparisons,weather_notes,forecasts=wx.validate(weather_model,test,raw)
        del raw
        probs=[f[0] for f in forecasts]
        metrics=evaluate(validation_model,test,forecasts=forecasts)
        metrics['weather']=dict(groups=comparisons,gate=gate,live=live_gate)
        print('Venue weather holdout',comparisons['all'],'live venues',[k for k,g in live_gate.items() if g['weight']],flush=True)
        metrics['exacta']=exacta.evaluate(test,forecasts)
        print('Exacta holdout:',metrics['exacta']['groups'].get('all'),flush=True)
        metrics['model_compare']=baseline_metrics['model_compare']+[dict(label='v6 着順別アンサンブル',**{k:v6_metrics[k] for k in ('n','winner','triple','top3','logloss','roi')}),dict(label='v7 条件付き着順',**{k:v7_metrics[k] for k in ('n','winner','triple','top3','logloss','roi')}),dict(label='v8 展開・決まり手連動',**{k:metrics[k] for k in ('n','winner','triple','top3','logloss','roi')})]
        metrics['conditional_compare']=[dict(label='v6',**conditional_metrics(test,base_forecasts)),dict(label='v7',**conditional_metrics(test,v7_forecasts)),dict(label='v8',**conditional_metrics(test,forecasts))]
        metrics['scenario_compare']=[dict(label='v7',**scenario_metrics(test,v7_forecasts)),dict(label='v8',**scenario_metrics(test,forecasts))]; del base_forecasts,v7_forecasts
        metrics['windows']=baseline_metrics['windows']; metrics['calibration']=calibration(probs,test)
        def rank_metrics(rs,fs):
            out=[]
            for pos in (1,2):
                hit=0; loss=0
                for r,f in zip(rs,fs):
                    marg=[sum(c['p'] for c in f[1] if c['order'][pos]==n) for n in range(1,7)]
                    hit+=int(np.argmax(marg)+1==r['order'][pos]);loss-=math.log(max(1e-12,marg[r['order'][pos]-1]))
                out.append({'rank':pos+1,'n':len(rs),'accuracy':hit/len(rs),'loss':loss/len(rs)})
            return out
        import numpy as np
        metrics['rank_metrics']=rank_metrics(test,forecasts)
        high_model=manshu.fit(train); high_probs=manshu.predict(high_model,test)
        metrics['manshu']=manshu.report(high_model,train,test,high_probs,forecasts)
        high_combo_model=manshu_combo.fit(train)
        metrics['manshu_combos']=manshu_combo.report(high_combo_model,test,forecasts)
        metrics['grades']=grade_report(test,forecasts)
        metrics['venue_frames']=frame_stats.report(history)
        metrics['stage_analysis']=stage_report(test,forecasts)
        metrics['original_history']=original.coverage(history)
        metrics['original_probe']=original.probe(history,today)
        metrics['original_analysis']=original.report(test)
        without_original={}
        metrics['original_train_n']=sum(original.has_original(r) for r in train)
        metrics['original_test_n']=sum(original.has_original(r) for r in test)
        if metrics['original_train_n'] and metrics['original_test_n']:
            ox,oh,oo=matrix(train,original=False); om=ScenarioAI(ox,oh,oo); del ox
            pairs=[(r,f) for r,f in zip(test,forecasts) if original.has_original(r)]
            subset_r=[r for r,f in pairs]; new_f=[f for r,f in pairs]
            old_forecasts_original=[wx.apply(weather_model,r,f)[0] for r,f in zip(subset_r,om.forecasts(subset_r))]
            without_original={id(r):[dict(order=z['order'],p=z['p']) for z in f[1]] for r,f in zip(subset_r,old_forecasts_original)}
            old_s=evaluate(validation_model,subset_r,forecasts=old_forecasts_original); new_s=evaluate(validation_model,subset_r,forecasts=new_f)
            metrics['original_compare']=[dict(label=l,**{k:a[k] for k in ('n','winner','triple','logloss','roi','roi_n')}) for l,a in [('v12 相当（独自展示なし）',old_s),('v13 独自展示あり',new_s)]]
            del om,oh,oo,new_f,pairs,old_forecasts_original
        else: metrics['original_compare']=[]
        # Exact v11 feature set, same dates, architecture and target, independently fitted.
        bx,bh,bo=matrix(train,extended=False); old=ScenarioAI(bx,bh,bo); del bx
        old_forecasts=[wx.apply(weather_model,r,f)[0] for r,f in zip(test,old.forecasts(test))]; del old,bh,bo
        old_scores=evaluate(validation_model,test,forecasts=old_forecasts)
        metrics['v12_compare']=[dict(label='v11 特徴量再学習',**{k:old_scores[k] for k in ('n','winner','triple','logloss','roi','roi_n')}),dict(label='v13 新特徴量',**{k:metrics[k] for k in ('n','winner','triple','logloss','roi','roi_n')})]
        del old_forecasts
        metrics["screens"]=[]
        metrics['periods']=[dict(start=split,end=test[-1]['date'],**{k:metrics[k] for k in ('n','winner','triple','top3','logloss','roi')})]
        if prior_screen:
            metrics['screens'].append(prior_screen)
            metrics['periods'].insert(0,prior_period)
    replay=[]
    def complete(r): return all(b.get('ex') is not None and b.get('st') is not None for b in r['boats']) and wind_group(r) is not None
    if ready:
        m=validation_model; subset=[r for r in test if complete(r)]
        stripped=lambda r:dict(r,wind=None,speed=None,wave=None,air=None,water=None,boats=[dict(b,ex=None,st=None,course=None,**{k:None for k in original.FIELDS}) for b in r['boats']])
        a=evaluate(m,subset,forecasts=[f for r,f in zip(test,forecasts) if complete(r)]); masked=[stripped(r) for r in subset]; b=evaluate(m,masked,forecasts=rank.forecasts(masked)); techniques=[(r,f) for r,f in zip(test,forecasts) if r.get('tech') in range(1,7)]
        metrics['preview']={'n':len(subset),'with':a['logloss'],'without':b['logloss'],'winner_with':a['winner'],'winner_without':b['winner'],'tech_n':len(techniques),'tech_acc':sum(max(range(6),key=lambda i:f[2][r['order'][0]-1][i])+1==r['tech'] for r,f in techniques)/len(techniques) if techniques else None}
        base_model=Model(use_stats=False).fit(train)
        base_metrics=evaluate(base_model,test)
        metrics['stats_compare']={'n':len(test),'with':v4['winner'],'without':base_metrics['winner'],'loss_with':v4['logloss'],'loss_without':base_metrics['logloss']}
        # Fixed holdout model, never fitted to replay outcomes. Last three available test dates.
        replay_days=set(sorted({r['date'] for r in test})[-3:])
        for r,forecast,high_p,weather_note in zip(test,forecasts,high_probs,weather_notes,strict=True):
            if r['date'] not in replay_days: continue
            p,triples,methods=forecast
            record={k:v for k,v in r.items() if k not in ('order','tech','actual_st','actual_course','places','payout','exacta_paid')}
            record["boats"]=[dict(b) for b in r["boats"]]
            record.update(weather_effect=weather_note,replay=True,closed=False,prob=p,triples=triples,exacta=exacta.rank(triples),methods=methods,actual_order=r['order'],actual_tech=r.get('tech'),manshu_prob=high_p)
            record["manshu_combos"]=manshu_combo.rank(high_combo_model,r,triples)
            record["actual_manshu"]=manshu_combo.label(r)
            replay.append(record)
        metrics["holdout"]=insights.validate(train,test,forecasts,replay)
        metrics["screens"].insert(0,selection.evaluate(train,test,forecasts,replay,without_original))
        del without_original
    model=Model().fit(history) if ready else None
    production=None
    if ready:
        X,state,ordered=matrix(history); production=ScenarioAI(X,state,ordered); del X
        production.weather=dict(tracks=wx.fit(history),gate=live_gate)
        production.manshu=manshu.fit(history)
        production.manshu_combos=manshu_combo.fit(history)
    if not ready: raise RuntimeError('学習・検証データ不足。既存公開版を保持します。')
    payload={'version':21,'model':'LightGBM グレード・展示・万舟3連単分析','status':'ready','trained_at':dt.datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(timespec='seconds'),'history_n':len(history),'train_n':len(train),'from':days[0],'to':days[-1],'test_from':split,'missing':missing,'history_reports':fetch_reports,'requested_days':args.days,'metrics':metrics,'replay':replay,'stats_n':sum(all(all(b.get(k) is not None for k in ('national','local','motor2','motor3')) for b in r['boats']) for r in history),'original_history_n':sum(original.has_original(r) for r in history),'preview_n':sum(complete(r) for r in history),'tech_n':sum(r.get('tech') in range(1,7) for r in history)}
    payload['results_csv']=frame_stats.results_csv(history)
    payload["_archive"]=insights.archive(history)
    metrics["insights"]=insights.summary(history)
    metrics['weather']['tracks']={v:{k:counts[:7] for k,counts in bins.items()} for v,bins in production.weather['tracks'].items()}
    plan=backfill.make_plan(history,today,args.days)
    if args.reuse_model:backfill.dump(backfill.PLAN,plan)
    db=backfill.read(backfill.DB)
    capture.merge_post(db,plan)
    payload['initial_progress']=backfill.progress(plan,db,time.time(),dict(attempts=0,new=0,stopped=False))
    del plan
    # The primary model, strict holdouts and replay were finalized before this point.
    payload["_screen"]=selection.fit(history)
    metrics["screen_meta"]=payload["_screen"]["meta"]
    # Auxiliary analysis is the only pass allowed to attach post-event values.
    metrics['retro']=backfill.train_extra(history,train,test,forecasts,db)
    del db
    if args.reuse_model:
        model_store.save(model_path,today,args.days,production,dict(model.st_history),payload)
        (model_path.parent/'trained.flag').write_text('trained',encoding='utf-8')
        print('MODEL TRAINED: daily cache created',flush=True)
        publish_live(today,production,model.st_history,payload,fetch_with_status,strict=True,mode='trained')
    else:
        publish_live(today,production,model.st_history,payload,lambda day:(fetch(day),{'state':'test_or_local'}),mode='trained')
if __name__=='__main__': main()
