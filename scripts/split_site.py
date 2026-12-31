"""Publish a small race index, on-demand details and a cheap update marker."""
import json
from pathlib import Path


def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')


def split(site):
    full=site/'data.json'
    data=json.loads(full.read_text(encoding='utf8'))
    folder=site/'races'
    folder.mkdir(exist_ok=True)
    seen=set()
    for name in ('cards','replay'):
        index=[]
        for row in data[name]:
            key=f"{name}-{row['date']}-{row['venue']}-{row['race']}"
            if '/' in key or key in seen:
                raise ValueError('Invalid or duplicate race key')
            seen.add(key)
            write(folder/(key+'.json'),dict(updated=data['updated'],race=row))
            fields=['date','venue','race','replay','closed','closed_at','invalid','fetched_at',
                    'original_status','last_check','last_reason','post_state','post_saved','post_checked']
            item={k:row[k] for k in fields if k in row}
            item['detailKey']=key
            if name=='cards':
                item['boats']=[{'original_at':b['original_at']} for b in row['boats'] if b.get('original_at')]
                item['preview_counts']={'st':row.get('preview_counts',{}).get('st')}
                if row.get('screen'):
                    item['screen']={k:row['screen'][k] for k in ('ready','pick','grade','mass')}
                if row.get('exacta'):
                    item['bestPair']=row['exacta'][0]
            index.append(item)
        data[name]=index
    write(site/'live.json',data)
    write(site/'version.json',{'updated':data['updated']})
    print('Site JSON bytes:',full.stat().st_size,'index:',(site/'live.json').stat().st_size,
          'largest detail:',max((p.stat().st_size for p in folder.glob('*.json')),default=0))


if __name__=='__main__':
    split(Path('site'))
