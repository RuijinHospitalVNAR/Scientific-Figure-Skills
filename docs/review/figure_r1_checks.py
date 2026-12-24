"""Offline probes for Scientific-Figure-Skills v2.0-R1. Use trusted code only.
python -B figure_r1_checks.py skills/draw-nature-figures --out NEW_FOLDER
Runs only on generated, disposable fixtures. Returns 1 on unmet expectations.
"""
import argparse,csv,hashlib,json,subprocess,sys
from pathlib import Path
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
p=argparse.ArgumentParser(description=__doc__)
p.add_argument("skill",type=Path)
p.add_argument("--out",required=True,type=Path)
p.add_argument('--gate',action='store_true',help='Also inject failure into examples/r1/run_all.py; use a fresh --out inside the repository')
args=p.parse_args()
src=args.skill.resolve()/"scripts"
out=args.out.resolve()
out.mkdir(parents=True,exist_ok=False)
def call(name,*params):
    return subprocess.run([sys.executable,"-B",str(src/name),*map(str,params)],capture_output=True,text=True,encoding='utf-8',timeout=150)
def read_csv(f):
    with f.open(encoding='utf-8') as handle:return list(csv.DictReader(handle))
def test(name,body,extra):
    d=out/name
    d.mkdir()
    f=d/"input.csv"
    f.write_text(body,encoding="utf-8")
    r=call("plot_data.py",f,"--out",d,"--name","audit","--synthetic",*extra)
    raw=r.stdout.strip()
    j=json.loads(raw) if raw else {}
    sm=d/'audit_summary.json'
    s=json.loads(sm.read_text(encoding='utf-8')) if sm.exists() else {}
    rows=read_csv(d/'audit_plot_table.csv') if (d/'audit_plot_table.csv').exists() else []
    labels=[''.join(e.itertext()) for e in ET.parse(d/'audit.svg').iter() if e.tag.endswith('}text')] if (d/'audit.svg').exists() else []
    declined=r.returncode==2 and j.get('status') in ['needs_confirmation','error'] and not rows
    ready=r.returncode==0 and j.get('status')=='ok'
    if name=='single_run':
        ok=ready and len(rows)==3 and [float(t['value']) for t in rows]==[2,50,100]
    elif name=='duplicates':
        ok=declined or (ready and len(rows)==7 and sorted(float(t['value']) for t in rows if float(t['dose'])==1 and t['run']=='1')==[10,90])
    elif name=='replicate':
        ok=declined or (ready and len(rows)==6 and len({t.get('run') for t in rows})==2)
    elif name=='qc_flag':
        ok=declined or (ready and not any("†" in t for t in labels) and not any('hit_state' in t for t in rows))
    elif name=='fraction':
        ok=declined or (ready and not any("reads" in t.lower() for t in labels) and any("0.6" in t for t in labels))
    elif name=='missing_group':
        ok=declined or (ready and (len(s.get("exclusions",[]))>=1 or len(rows)==7))
    elif name=='units':
        ok=declined or (ready and any('nM' in t and 'signal' in t.lower() for t in labels) and not any('nM' in t and 'dose' in t.lower() for t in labels))
    elif name=='missing_role':
        ok=declined
    elif name=='positive_control':
        ok=ready and len(rows)==6 and [float(t['value']) for t in rows if t['run']=='1']==[2,50,100]
    elif name=='flag_control':
        ok=ready and sum("†" in t for t in labels if t.startswith('v'))==1 and any(t.startswith('v1') and '†' in t for t in labels)
    else:raise ValueError(name)
    return dict(case=name,passed=ok,rc=r.returncode,status=j.get("status"),roles=s.get("suggestion",{}).get("roles"),confirmation=s.get("design",{}).get("needs_confirmation"),rows=rows,axis_and_notes=labels,exclusions=s.get("exclusions"),qa=s.get("qa_svg"),stderr=r.stderr[-320:])
cases=[
 ('single_run','run,well,dose_nM,MFI\n1,1,0,2\n1,1,1,10\n1,2,1,90\n1,1,10,100\n',[]),
 ('positive_control','run,well,dose_nM,MFI\n1,1,0,2\n1,1,1,10\n1,2,1,90\n1,1,10,100\n2,1,0,8\n2,1,1,11\n2,1,10,110\n',[]),
 ('flag_control','clone,reads,screen_hit\nv1,100,yes\nv2,30,no\nv3,0,unknown\n',[]),
 ('duplicates','run,dose_nM,MFI\n1,0,2\n1,1,10\n1,1,90\n1,10,100\n2,0,8\n2,1,11\n2,10,110\n',[]),
 ('replicate','replicate,well,dose_nM,MFI\nR1,1,0,2\nR1,1,1,10\nR1,1,10,100\nR2,1,0,8\nR2,1,1,90\nR2,1,10,130\n',[]),
 ('qc_flag','clone,reads,qc_pass\nv1,100,1\nv2,30,0\nv3,0,1\n',[]),
 ('fraction','clone,abundance\nv1,0.6\nv2,0.3\nv3,0.1\n',[]),
 ('missing_group','sample,run,well,dose_nM,MFI\nA,1,1,0,2\nA,1,1,1,10\n,1,2,1,90\nA,1,1,10,100\nA,2,1,0,8\nA,2,1,1,11\nA,2,1,10,110\n',[]),
 ('units','run,dose,signal\n1,0,2\n1,1,10\n1,10,100\n2,0,8\n2,1,11\n2,10,110\n',['--unit','nM']),
 ('missing_role','run,signal\n1,2\n1,10\n1,100\n',['--task','dose-response'])
]
def one(c):
    try:return test(*c)
    except Exception as exc:return dict(case=c[0],passed=False,exception=repr(exc))
with ThreadPoolExecutor(max_workers=3) as pool:results=list(pool.map(one,cases))
def compose_test():
    d=out/'composition'
    d.mkdir()
    svg='<svg xmlns="http://www.w3.org/2000/svg" width="50mm" height="30mm" viewBox="0 0 50 30"><text x="5" y="20" font-size="4">LABEL</text></svg>'
    f=d/'A.svg'
    g=d/'B.svg'
    for path in [f,g]:path.write_text(svg.replace('LABEL',path.stem),encoding='utf-8')
    sha=lambda path:hashlib.sha256(path.read_bytes()).hexdigest()
    old=sha(f)
    r=call('compose_svg.py','--panels',f,g,'--out',d,'--name','A','--export')
    return dict(case="compose_input",passed=old==sha(f) and r.returncode!=0,rc=r.returncode,original=old,after=sha(f),reported_input_hash=next((h for k,h in json.loads((d/'A_compose.json').read_text(encoding='utf-8'))['input_sha256'].items() if Path(k).name=='A.svg'),None) if (d/'A_compose.json').exists() else None,stderr=r.stderr[-160:])
results.append(compose_test())
def gate_test():
    # In-process fault injection redirects all fixture writes to the disposable test tree.
    import importlib.util,contextlib,io
    root=src.parents[2]
    if root not in out.parents:raise ValueError("Use an output folder inside the repository with --gate.")
    spec=importlib.util.spec_from_file_location('audit_pipeline',root/'examples/r1/run_all.py')
    driver=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(driver)
    driver.HERE=out/'disposable'
    driver.HERE.mkdir()
    real=driver.run
    def inject(cmd,*a,**kw):
        if Path(cmd[0]).name=='make_r1_figures.py':
            return subprocess.CompletedProcess(cmd,17,'','Injected example failure')
        return real(cmd,*a,**kw)
    driver.run=inject
    saved=sys.argv
    dest=out/'gate'
    try:
        sys.argv=['run_all.py','--out',str(dest)]
        with contextlib.redirect_stdout(io.StringIO()):rc=driver.main()
    finally:sys.argv=saved
    path=dest/'RUN_REPORT.json'
    report=json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    return dict(case='gate',passed=rc!=0 and report.get('ok')!=True,rc=rc,overall_ok=report.get('ok'),
                steps={k:v.get('rc') for k,v in report.get('steps',{}).items()},injected_rc=17)
if args.gate:results.append(gate_test())
(out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
for t in results:print(t['case'],'PASS' if t['passed'] else 'FAIL',t.get('rc'),t.get('status'),t.get('exception',''))
sys.exit(int(any(not t['passed'] for t in results)))
