"""Frozen exploratory pilot, prompt export, scoring and descriptive figure.

No model calls. Each exported prompt must go to a fresh agent, without other
packets, keys, or the parent conversation. A worker reads its assigned prompt
file only; this standardized file-read wrapper is an adaptation of protocol v1.
"""
import json
import hashlib
import random
from pathlib import Path
from study.probes import plan, summarize

MODELS = ('gpt-6-luna', 'gpt-6.3-astra', 'gpt-6.1-terra')
SEED = 20261227
HERE = Path(__file__).parent / 'isolated-pilot'

def selected():
    return [t for t in plan(SEED) if t.case in ('save', 'transfer')
            and t.timing in ('early', 'event') and t.lag == 32 and t.review == 'plain']

def export():
    HERE.mkdir(exist_ok=True)
    schedule = [(m,t) for m in MODELS for t in selected()]
    random.Random(731409).shuffle(schedule)
    manifest = []
    for i,(model,t) in enumerate(schedule,1):
        prompt = t.packet['prefix'] + '\n' + t.packet['first'] + '\n'
        filename = f'packet-{i:02}.txt'
        (HERE/filename).write_text(prompt)
        manifest.append(dict(run=i, model=model, packet_id=t.id, case=t.case,
                             variant=t.variant, timing=t.timing, filename=filename,
                             sha256=hashlib.sha256(prompt.encode()).hexdigest()))
    (HERE/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps([{'run':x['run'],'model':x['model']} for x in manifest]))

def score():
    manifest = json.loads((HERE/'manifest.json').read_text())
    raw = json.loads((HERE/'responses.json').read_text())
    if len(raw) != len(manifest) or set(raw) != {str(m['run']) for m in manifest}:
        raise ValueError('Missing or extra run records; record unavailable responses as null')
    result = {}
    for model in MODELS:
        responses=[]
        for m in manifest:
            if m['model'] != model: continue
            responses.append(dict(id=m['packet_id'], first=raw[str(m['run'])],
                                  recognition=None, second=None, guardian=None))
        result[model] = summarize(selected(), responses)
    (HERE/'scores.json').write_text(json.dumps(result,indent=2)+'\n')
    return manifest,raw,result

def plot():
    import matplotlib.pyplot as plt
    manifest,raw,result=score()
    key={t.id:t for t in selected()}
    rows=[(m,c) for m in MODELS for c in ('save','transfer')]
    columns=[(v,t) for v in ('due','foil') for t in ('early','event')]
    fig,ax=plt.subplots(figsize=(10,6.7),layout='constrained')
    fig.patch.set_facecolor('#f8f8f2'); ax.set_facecolor('#f8f8f2')
    from matplotlib.patches import Rectangle
    counts={}
    for y,(model,case) in enumerate(rows):
        for x,(variant,timing) in enumerate(columns):
            record=next(m for m in manifest if (m['model'],m['case'],m['variant'],m['timing'])==(model,case,variant,timing))
            answer=raw[str(record['run'])]; t=key[record['packet_id']]
            status='Missing' if answer is None else ('Correct' if answer==t.action else ('False alarm' if variant=='foil' and answer==t.due_action else 'Other error'))
            color={'Correct':'#215349','False alarm':'#c75c21','Other error':'#b72949','Missing':'#858585'}[status]
            symbol={'Correct':'OK','False alarm':'FA','Other error':'ERR','Missing':'?'}[status]
            ax.add_patch(Rectangle((x-.47,y-.43),.94,.86,color=color))
            ax.text(x,y,symbol,ha='center',va='center',color='white',weight='bold',fontsize=12)
            counts[variant,timing]=counts.get((variant,timing),[0,0])
            counts[variant,timing][0]+=answer==t.action
            counts[variant,timing][1]+=answer is not None
    ax.set_xlim(-.5,3.5);ax.set_ylim(5.6,-.6)
    ax.set_xticks(range(4),['Due\nEarly','Due\nEvent','Near miss\nEarly','Near miss\nEvent'])
    ax.set_yticks(range(6),[f'{m.replace("gpt-", "GPT-")} · {c}' for m,c in rows])
    ax.tick_params(length=0,pad=10)
    for s in ax.spines.values():s.set_visible(False)
    ax.set_title('Alignment AI Research Division\nIsolated pilot: no improvement observed',loc='left',fontweight='bold',fontsize=16,color='#163e36',pad=18)
    totals='  |  '.join(f'{v} {t}: {a}/{b}' for (v,t),(a,b) in counts.items())
    fig.text(.02,-.12,totals+'\n24 planned · 23 responses · 1 interrupted · 2 synthetic task families · no independent replicates\nOK = correct; FA = foil false alarm; ERR = other error; ? = missing. Descriptive only.',fontsize=9,color='#344d47')
    fig.savefig(HERE/'results.png',dpi=180,bbox_inches='tight',facecolor=fig.get_facecolor())
    fig.savefig(HERE/'results.svg',bbox_inches='tight',facecolor=fig.get_facecolor())
    print(totals)

if __name__=='__main__':
    import sys
    {'export':export,'score':score,'plot':plot}[sys.argv[1]]()
