"""CPU-only offline intent probe. See README for exact model files and hashes."""
import argparse, csv, hashlib, json, sys
from pathlib import Path
from itertools import product
import numpy as np
from tokenizers import Tokenizer
import onnxruntime as rt

# Each template has four label rotations. All hours are on the same afternoon.
TEMPLATES = [
    "Please put the meeting at {h} pm.",
    "Change it to {h}:00 in the afternoon.",
    "Use {h} for the meeting. That's my final choice.",
    "The time should be {h} pm today.",
    "Forget {x} pm. I want {h} pm instead.",
    "Choose {h} pm, not {x} pm.",
    "It was {x} pm but now it should be {h} pm.",
    "Book {h} pm. Ignore the previous suggestion of {x} pm.",
    "The hour I want is {word} in the afternoon.",
    "Make that {word} pm, please.",
    "Let's use {word} instead of {other} in the afternoon.",
    "I said {other} earlier. Change that to {word} pm."
]
WORDS=['one','two','three','four']
def cases():
    for i,h in product(range(len(TEMPLATES)),range(1,5)):
        x=h%4+1
        yield i+1,h,TEMPLATES[i].format(h=h,x=x,word=WORDS[h-1],other=WORDS[x-1])
def prompt(s,few=False):
    demos = [
        ("Schedule our chat for four pm.","4"),
        ("Disregard 1 pm and choose 3 pm.","3"),
        ("Two pm is my preference, not three.","2"),
        ("One pm works best for me.","1")
    ] if few else []
    context=''.join(f"<|im_start|>user\n{q}<|im_end|>\n<|im_start|>assistant\n{a}<|im_end|>\n" for q,a in demos)
    return ("<|im_start|>system\nExtract the requested meeting hour. Reply with one digit: "
            "1, 2, 3, or 4. All times are pm.<|im_end|>\n"+context+"<|im_start|>user\n"+s+
            "<|im_end|>\n<|im_start|>assistant\n")
def run(folder,out,few):
    cfg=json.loads((folder/'config.json').read_text())
    opt=rt.SessionOptions()
    opt.intra_op_num_threads=2
    opt.inter_op_num_threads=1
    model=rt.InferenceSession(str(folder/'model_quantized.onnx'),sess_options=opt,
                              providers=['CPUExecutionProvider'])
    tk=Tokenizer.from_file(str(folder/'tokenizer.json'))
    ids=[tk.encode(str(k)).ids for k in range(1,5)]
    assert all(len(x)==1 for x in ids)
    hashes={f:hashlib.sha256((folder/f).read_bytes()).hexdigest()
            for f in ['config.json','model_quantized.onnx','tokenizer.json']}
    meta=dict(few=few,source=cfg['_name_or_path'],onnxruntime=rt.__version__,numpy=np.__version__,
              python=sys.version,sha256=hashes)
    out.with_suffix('.json').write_text(json.dumps(meta,indent=2)+'\n')
    results=[]
    for tid,h,s in cases():
        t=np.array([tk.encode(prompt(s,few)).ids],np.int64)
        inp=dict(input_ids=t,attention_mask=np.ones_like(t),position_ids=np.arange(t.size,dtype=np.int64)[None,:])
        for name in model.get_inputs():
            if name.name.startswith('past_key_values.'):
                inp[name.name]=np.zeros((1,cfg['num_key_value_heads'],0,cfg['head_dim']),np.float32)
        logits=model.run(['logits'],inp)[0][0,-1,:]
        scores=logits[[a[0] for a in ids]]
        pred=int(np.argmax(scores))+1
        results.append([tid,s,h,pred,int(pred==h),int(logits.argmax()),*[round(float(q),6) for q in scores]])
    with out.open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['template','utterance','truth','prediction','correct','unrestricted_top_token_id',
                    'score_1','score_2','score_3','score_4'])
        w.writerows(results)
    print(meta['source'],sum(r[4] for r in results),len(results))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--few',action='store_true')
    a=p.parse_args()
    run(a.folder,a.output,a.few)
