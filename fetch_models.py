"""Download only the exact public ONNX files used for this study and verify their hashes."""
import hashlib, json, pathlib, urllib.request, shutil
for size in ['135','360']:
    meta=json.loads(pathlib.Path('results',size+'.json').read_text())
    target=pathlib.Path('models',size)
    target.mkdir(exist_ok=True,parents=True)
    for fn,expected in meta['sha256'].items():
        sub='onnx/' if fn.endswith('.onnx') else ''
        url=f'https://huggingface.co/onnx-community/SmolLM2-{size}M-Instruct-ONNX/resolve/main/{sub}{fn}'
        out=target/fn
        if not out.exists():
            with urllib.request.urlopen(url,timeout=180) as src, out.open('wb') as dst:
                shutil.copyfileobj(src,dst)
        if hashlib.sha256(out.read_bytes()).hexdigest()!=expected:
            raise RuntimeError('Model file differs from original study. Inspect '+str(out))
        print(size,fn,'verified')
