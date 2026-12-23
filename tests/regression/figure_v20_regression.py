"""Independent regression probes for the reviewed v2.0 candidate.
Run python -B figure_v20_regression.py review_package/skill --out fresh_folder
Use only on a trusted copy. Requires the candidate dependencies and local Inkscape
for the optional comparison in the review. No changes to input files.
An exit of 1 means at least one unmet property. Rerun against a revised version.
"""
from pathlib import Path
import argparse, json, sys, subprocess, math, os
import xml.etree.ElementTree as ET

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("skill", type=Path)
p.add_argument("--out", type=Path, required=True)
a = p.parse_args()
scripts = a.skill.resolve() / "scripts"
out = a.out.resolve()
out.mkdir(parents=True, exist_ok=False)
sys.dont_write_bytecode = True
sys.path.insert(0, str(scripts))
import qa_svg as qa
import compose_svg as comp
import plot_data as plot
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
results = []

def check(key, passed, evidence):
    results.append(dict(case=key, passed=bool(passed), evidence=evidence))
    print(key, "PASS" if passed else "FAIL", str(evidence)[:240])

def probe(key, func):
    try:
        ok, data = func()
        check(key, ok, data)
    except Exception as e:
        check(key, False, {"exception":repr(e)})

def svg(name, body, vb="0 0 400 160"):
    f = out / (name + ".svg")
    f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" viewBox="{vb}" font-size="18" font-family="DejaVu Sans">{body}</svg>', encoding="utf-8")
    return f

def cli(name,*args):
    return subprocess.run([sys.executable,'-B',str(scripts / name),*map(str,args)],
            capture_output=True, encoding='utf-8',timeout=75,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))

def runqa(f,*extra):
    r=cli("qa_svg.py",f,"--json",*extra)
    j=json.loads(r.stdout)
    return [q["code"] for q in j["findings"]],j

def transform():
    got=[qa.apply(qa.parse_transform(t),x,y) for t,x,y in [
        ("translate(10 20) scale(2)",3,4), ("rotate(90 10 20)",12,20),("skewX(45)",1,2)]]
    return all(math.dist(u,v)<1e-7 for u,v in zip(got,[(16,28),(10,22),(3,2)])),got

def scale():
    f=svg("scale",'<g id="g" transform="translate(10 10) scale(2)"><circle id="fixed" cx="22" cy="20" r="8"/><text id="bad" x="185" y="55">Right</text></g>')
    dest=out/"scale_fixed.svg"
    codes,j=runqa(f,"--fix",dest)
    old=ET.parse(f).getroot()[0].get("transform")
    new=ET.parse(dest).getroot()[0].get("transform")
    return old==new and "outside_canvas" in codes, [old,new,j["fixes"]]

def samepath():
    f=svg("throwaway",'<text id="a" x="390" y="50">Right</text>')
    old=f.read_bytes()
    r=cli("qa_svg.py",f,"--json","--fix",f)
    return f.read_bytes()==old,dict(returncode=r.returncode,changed=f.read_bytes()!=old)

def qa_case(name,body,expect,vb="0 0 400 160"):
    codes,j=runqa(svg(name,body,vb))
    return (expect in codes if expect else not codes), codes

def nested():
    f=svg('nested','<svg x="10" y="10" width="100" height="40" viewBox="0 0 400 160"><text id="t" x="240" y="100">Test</text></svg>')
    doc=qa.Document(ET.parse(f).getroot(),qa.FontToolsEngine())
    t=next(o for o in doc.objects if o['id']=='t')
    vis=doc.visible_box(t)
    return vis is not None and tuple(vis)==tuple(t["box"]),dict(box=t["box"],clips=t["clips"],visible=vis)

def refs():
    f=svg("refs",'<rect id="box" width="100" height="80"/><text x="5" y="30" data-container="box">A</text><g data-tip="100,40" data-target="box" id="arr"/>')
    root,layout=comp.compose([(f,ET.parse(f).getroot())],['a'],100,4,[1],[''],2.8,3.5,2)
    ids={e.get("id") for e in root.iter()}
    links=[v for e in root.iter() for k,v in e.attrib.items() if k in ("data-target","data-container")]
    return len(links)==2 and all(v in ids for v in links),[sorted(filter(None,ids)),links]

def clip():
    f=svg("clip",'<defs><clipPath id="clip"/><clipPath id="a-clip"/></defs><g clip-path="url(#clip)"/>')
    root=ET.parse(f).getroot()
    comp.rewrite_ids(root,"a-")
    ref=root[-1].get('clip-path')
    return ref=='url(#a-clip)',ref

def roles():
    f=pd.DataFrame(dict(sample=[101,102,103],run=[1,1,1],well=[1,1,1],concentration_nM=[0,1,10],MFI=[1,9,30]))
    f.to_csv(out/'roles.csv',index=False)
    r=cli("plot_data.py",out/'roles.csv',"--suggest")
    j=json.loads(r.stdout)["suggestion"]
    return j.get("roles",{}).get("y")=="MFI" or j.get("task")=="generic",j.get('roles')

def dose():
    d=pd.DataFrame([(g,r,x,10+x,2) for g in ['A'] for r in [1,2,3] for x in (0,.01,.1,1,10)], columns=['group','run','dose','value','n_wells'])
    fig=plot.plot_dose_response(d,dict(x='concentration_nM',y='MFI',unit='nM'),90,'en')
    ax=fig.axes[0]
    ticks=[t.get_text() for t in ax.get_xticklabels()]
    ten=[float(z.get_xdata()[-1]) for z in ax.lines if len(z.get_xdata())==4]
    limits=list(map(float,ax.get_xlim()))
    fig.savefig(out/'low-dose.svg')
    plt.close(fig)
    return len(ticks)>=5 and len(ten)==3 and max(ten)-min(ten)<1e-9 and limits[0]<=-2,dict(ticks=ticks,log_x_10=ten,xlim=limits)

def missing():
    df=pd.DataFrame(dict(run=[1]*4,well=[1]*4,dose=[0,1,10,100],MFI=[1,10,None,80]))
    role=dict(x='dose',y='MFI',independent='run',technical='well')
    d,_=plot.prepare('dose-response',df,role)
    fig=plot.plot_dose_response(d,role,90,'en')
    tracks=[list(map(float,z.get_ydata())) for z in fig.axes[0].lines if z.get_marker()=='o']
    plt.close(fig)
    return not any(10 in v and 80 in v and not any(math.isnan(t) for t in v) for v in tracks),str(tracks)

def flag():
    df=pd.DataFrame(dict(clone=['yes','negative','unknown'],reads=[8,4,2],screen_hit=['yes','no',None]))
    roles=dict(label='clone',count='reads',flag='screen_hit')
    d,_=plot.prepare('ranked-counts',df,roles)
    fig=plot.plot_ranked_counts(d,roles,90,'en')
    labs=[t.get_text() for t in fig.axes[0].get_yticklabels()]
    plt.close(fig)
    return sum('†' in t for t in labs)==1 and any('yes' in t and '†' in t for t in labs),labs

def provenance():
    f=out/'unknown.csv'
    f.write_text("donor,pre,post\nP1,1,3\nP2,2,4\nP3,3,5\n",encoding="utf-8")
    r=cli("plot_data.py",f,"--out",out,"--name","unmarked")
    j=json.loads((out/'unmarked_summary.json').read_text())
    synth="Synthetic data" in (out/'unmarked.svg').read_text()
    return not synth,dict(synthetic_added=synth,rc=r.returncode,qa=j['qa_svg']['returncode'])

def exitcode():
    f=out/'wide.csv'
    f.write_text('donor,pre,post\n'+'x'*100+',1,3\nP2,2,4\nP3,3,5\n',encoding='utf-8')
    r=cli("plot_data.py",f,"--out",out,"--name","wide")
    j=json.loads((out/'wide_summary.json').read_text())
    return r.returncode!=0 or j["qa_svg"]["returncode"]==0,dict(rc=r.returncode,qa=j['qa_svg']['returncode'])

def approximate():
    f=svg("approx",'<text id="a" x="10" y="55">Alpha</text><text id="b" x="14" y="55">Beta</text>')
    r=cli("qa_svg.py",f,"--engine","approximate","--json")
    if not r.stdout.strip():return False, r.stderr.splitlines()[-1]
    j=json.loads(r.stdout)
    return r.returncode==0 and not j["engine"]["complete"] and any(x['code']=='measurement_incomplete' for x in j["findings"]),j["summary"]

def mean_control():
    data=pd.DataFrame(dict(run=[1,1,2,2],well=[1,2,1,2],dose=[10]*4,MFI=[8,12,24,None]))
    d,_=plot.prepare('dose-response',data,dict(x='dose',y='MFI',independent='run',technical='well'))
    return list(d["value"])==[10,24] and list(d["n_wells"])==[2,1],d.to_dict("records")

def paired_control():
    d,_=plot.prepare("paired",pd.DataFrame(dict(person=["A","B"],before=[5,9],after=[5,None])),dict(subject="person",pre="before",post="after"))
    return list(d["paired"])==[True,False] and d.delta.iloc[0]==0 and pd.isna(d.delta.iloc[1]),list(d["paired"])

def rank_control():
    d,_=plot.prepare("ranked-counts",pd.DataFrame(dict(clone=["A","B","C","D"],reads=[30,20,20,0],hit=[1,0,1,1])),dict(label="clone",count="reads",flag="hit"))
    return list(d["rank"].iloc[:3])==[1,2,2] and d["not_detected"].iloc[-1],list(d["tie"])

def label_control():
    f=svg("label_control",'<g id="lock"><text x="20" y="40">Keep</text></g><text id="change" x="180" y="40">Old</text>')
    dest=out/"edited.svg"
    r=cli("edit_svg.py",f,"--set-text","change=New","--expect-unchanged","lock","--out",dest,"--json")
    return r.returncode==0 and ET.parse(dest).getroot()[-1].text=="New" and ET.tostring(ET.parse(f).getroot()[0])==ET.tostring(ET.parse(dest).getroot()[0]),r.returncode

probe("technical_mean",mean_control)
probe("paired_missing",paired_control)
probe("rank_ties",rank_control)
probe("edit_lock",label_control)
probe("approximate",approximate)
probe('matrix',transform)
probe('nested_clip',nested)
probe('arc_bounds',lambda: (abs(qa.path_bbox('M0 0A50 50 0 0 1 100 0')[1]+50)<1e-6,qa.path_bbox('M0 0A50 50 0 0 1 100 0')))
probe('nonzero_viewbox',lambda:qa_case("origin",'<text id="ok" x="430" y="60">Safe</text>',None,"100 0 400 160"))
probe('tspan_xy',lambda:qa_case("tspan",'<text x="90" y="60" id="label"><tspan>Inside</tspan></text>',None))
probe('circle',lambda:qa_case("circle",'<circle id="target" cx="200" cy="80" r="50"/><text id="txt" x="20" y="50">A</text><g id="link" data-target="target" data-tip="150,30"><line x1="30" y1="30" x2="150" y2="30"/></g>',"arrow_gap"))
probe('scale_preserved',scale)
probe('input_protected',samepath)
probe('custom_refs',refs)
probe('clip_ref',clip)
probe('response_column',roles)
probe('low_doses',dose)
probe('missing_gap',missing)
probe('hit_flag',flag)
probe('provenance',provenance)
probe('qa_exit',exitcode)
(out/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
sys.exit(int(not all(r['passed'] for r in results)))
