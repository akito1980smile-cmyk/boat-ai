"""JSON/gzip cache, no pickle or executable deserialization. Only own model types.
LightGBM native model strings are restored for prediction, not training.
"""
import datetime as dt, gzip, json, pathlib, hashlib, math
from collections import deque
from types import SimpleNamespace
import numpy as np
import lightgbm
from v6 import RecentHistory, RankAI, Classifier
from v7 import ConditionalAI
from v8 import ScenarioAI, MethodOrder

TYPES={c.__name__:c for c in (RecentHistory, RankAI, Classifier, ConditionalAI, ScenarioAI, MethodOrder)}
ROOT=pathlib.Path(__file__).parent

def signature():
    h=hashlib.sha256()
    for name in ('build.py','venue_weather.py','exacta.py','backfill.py','insights.py','selection.py','grade.py','stage.py','original.py','manshu.py','manshu_combo.py','source.py','ml.py','v6.py','v7.py','v8.py','model_store.py','requirements.txt'):
        h.update((ROOT/name).read_bytes())
    h.update(lightgbm.__version__.encode())
    return h.hexdigest()

def encode(x):
    if x is None or type(x) in (str,int,float,bool):return x
    if isinstance(x,np.generic):return encode(x.item())
    if isinstance(x,dt.date):return {'date':x.isoformat()}
    if isinstance(x,np.ndarray):return {'array':x.tolist()}
    if isinstance(x,(list,tuple,deque)):return {'seq':type(x).__name__,'items':[encode(y) for y in x]}
    if isinstance(x,dict):return {'map':[[encode(k),encode(v)] for k,v in x.items()]}
    if isinstance(x,lightgbm.LGBMClassifier):return {'booster':x.booster_.model_to_string(),'classes':x.classes_.tolist()}
    if type(x).__name__ in TYPES and type(x) is TYPES[type(x).__name__]:
        return {'object':type(x).__name__,'attrs':encode(vars(x))}
    raise TypeError(f'Unsupported cache type {type(x)}')

def decode(x):
    if not isinstance(x,dict):return x
    if 'date' in x:return dt.date.fromisoformat(x['date'])
    if 'array' in x:return np.asarray(x['array'])
    if 'seq' in x:return {'list':list,'tuple':tuple,'deque':deque}[x['seq']](decode(y) for y in x['items'])
    if 'map' in x:return {decode(k):decode(v) for k,v in x['map']}
    if 'booster' in x:return SimpleNamespace(booster_=lightgbm.Booster(model_str=x['booster']),classes_=np.asarray(x['classes']))
    if 'object' in x:
        cls=TYPES[x['object']]; obj=cls.__new__(cls);vars(obj).update(decode(x['attrs']));return obj
    raise ValueError('Unknown cache type')

def save(path,day,days,model,st_history,payload):
    path=pathlib.Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix('.tmp')
    # Cache only historical summaries and inference models, not current cards.
    doc={'schema':1,'signature':signature(),'day':str(day),'days':days,'model':encode(model),'st':encode(st_history),'payload':payload}
    with gzip.open(tmp,'wt',encoding='utf-8',compresslevel=3) as f:json.dump(doc,f,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    tmp.replace(path)

def load(path,day,days):
    with gzip.open(path,'rt',encoding='utf-8') as f:d=json.load(f)
    if d['schema']!=1 or d['signature']!=signature() or d['day']!=str(day) or d['days']!=days:raise ValueError('cache date, code or days mismatch')
    p=d['payload']
    if p['version']!=21 or p['status']!='ready' or not p['metrics']:raise ValueError('cache metadata invalid')
    model=decode(d['model'])
    if not isinstance(model,ScenarioAI):raise ValueError('wrong model type')
    return model,decode(d['st']),p
