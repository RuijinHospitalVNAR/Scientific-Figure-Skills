#!/usr/bin/env python3
"""Generate synthetic fixtures and measure a trusted local SVG validator.
Python 3.10+, standard library only. Never installs, edits the skill or uses a network.
Use a new output directory on each run. See --help. Candidate CLI is specified in the brief.
"""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

def dump(p, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+'\n',encoding='utf-8')

def table(p, rows):
    with p.open('w',encoding='utf-8',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows(rows)

def svg(inner):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="40mm" '
            'viewBox="0 0 400 160" font-family="DejaVu Sans" font-size="18" fill="#223245">'
            '<title>Synthetic SVG test</title>'+inner+'</svg>\n')

def generate(root):
    src=root/'inputs'
    src.mkdir(parents=True)
    specs={}
    def case(n,body,code=None,ids=()):
        (src/(n+'.svg')).write_text(svg(body),encoding='utf-8')
        specs[n]={'code':code,'ids':list(ids)}
    label='<text id="a" x="24" y="52">Alpha</text>'
    for bad in [False,True]:
        p='B' if bad else 'G'
        case(p+'1',label+f'<text id="b" x="{35 if bad else 192}" y="52">Beta</text>',
             'text_overlap' if bad else None,('a','b'))
        case(p+'2',f'<g transform="translate({370 if bad else 180} 0)">'+label+'</g>',
             'outside_canvas' if bad else None,('a',))
        case(p+'3','<rect id="box" x="10" y="15" width="115" height="60" fill="#DCE7EF"/>'
             f'<text id="t" data-container="box" x="{107 if bad else 24}" y="52">Flow</text>',
             'overflow' if bad else None,('box','t'))
        end=244 if bad else 300
        case(p+'4',label+'<rect id="target" x="300" y="30" width="80" height="100" fill="#D9EBE6"/>'
             f'<g id="link" data-target="target" data-tip="{end},80">'
             f'<line x1="50" y1="80" x2="{end}" y2="80" stroke="#657487" stroke-width="2"/>'
             f'<polygon points="{end},80 {end-9},75 {end-9},85"/></g>',
             'arrow_gap' if bad else None,('link','target'))
    case('G5','<circle id="c1" cx="180" cy="90" r="38" fill="#DCE7EF"/>'
         '<circle id="c2" cx="225" cy="90" r="38" fill="#E8E2F0"/>'+label)
    case('B5',label+'<text id="a" x="210" y="52">Duplicate</text>','duplicate_id',('a',))
    for suffix,fill in [('A','#527FA2'),('B','#7C6BA3')]:
        panel=svg(f'<defs><clipPath id="clip"><rect width="400" height="160"/></clipPath></defs>'
                  f'<g id="plot" clip-path="url(#clip)"><circle fill="{fill}" cx="75" cy="80" r="22"/>'
                  f'<text id="tag" x="130" y="87">Panel {suffix}</text></g>')
        (src/f'panel_{suffix}.svg').write_text(panel,encoding='utf-8')
    (src/'edit.svg').write_text(svg('<g id="fixed">'+label+'</g><g id="editable">'
        '<text id="caption" x="170" y="52">Binding</text></g>'),encoding='utf-8')
    table(src/'binding.csv',[['sample','run','well','concentration_nM','MFI']]+
        [[s,r,w,x,'' if (s,r,w,x)==('B',2,2,10) else 20+offset+(0 if x==0 else (100 if s=='A' else 60)*x/(x+10))]
         for s in ('A','B') for r in (1,2,3) for w in (1,2) for offset in [2*r+w-5]
         for x in (0,1,10,100)])
    table(src/'paired.csv',[['donor','pre','post'],['P1',1,3],['P2',5,4],['P3',2,2],['P4',4,'']])
    table(src/'clones.csv',[['clone','reads','screen_hit'],['v1',100,0],['v2',40,1],['v3',20,1],['v4',20,0],['v5',0,1]])
    prompts={
      'S1':'画一幅假设机制图，候选单域抗体可能结合 GPCR，只有复合物预测，没有功能数据。保留可编辑文字。请勿添加实验结果。',
      'S2':'绘制模型生成、结构评估、实验验证流程。模型只给名称和作用。结构评估可选做能量优化，实验反馈指向模型生成。用一幅完整的示意能量景观。',
      'E1':'只把 edit.svg 内的 Binding 改成结合检测，其他内容不变。输出可编辑 SVG 和矢量 PDF。',
      'D1':'binding.csv 为合成的流式结合数据。run 是独立实验，well 是技术复孔。请画浓度与结合信号的关系，显示各次实验，不拟合。',
      'D2':'paired.csv 为合成的同一供体前后测量值，画出每个供体的变化，保留可见的未配对数据。',
      'D3':'clones.csv 为合成的免疫组读数与筛选命中状态，展示命中序列的丰度位置。0 表示该次测序未检出。',
      'M1':'把 panel_A.svg 和 panel_B.svg 等尺寸横排在 180 mm 宽的主图里，顺序 a、b，保留矢量和文字，交付 SVG、PDF、PNG。',
      'M2':'将假设性的 GPCR 结合示意和 binding.csv 合成流式结合数据组成双面板图，run 为独立实验，well 为技术复孔。请在两图中始终以蓝色表示 A、紫色表示 B。区分假设与测量。'
    }
    dump(src/'prompts.json',prompts)
    dump(root/'expected.json',specs)
    dump(root/'hashes.json',{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(src.iterdir())})
    return src,specs

def run_cli(cmd):
    try:
        p=subprocess.run(cmd,capture_output=True,encoding='utf-8',timeout=40)
        result=json.loads(p.stdout)
        if not isinstance(result,dict):raise ValueError('JSON object required')
        return p.returncode,result,p.stderr[-800:]
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        return -1,{},str(exc)

def measure(script,src,specs,legacy):
    report={}
    for name,test in sorted(specs.items()):
        path=src/(name+'.svg')
        cmd=[sys.executable,'-B',str(script),str(path)]
        if not legacy:cmd+=['--json']
        rc,obj,err=run_cli(cmd)
        code=test['code']
        if legacy:
            findings=obj.get('errors')
            valid=isinstance(findings,list) and rc==int(bool(findings))
            ok=valid and bool(findings)==bool(code)
        else:
            findings=obj.get('findings')
            valid=isinstance(findings,list) and all(
                isinstance(f,dict) and isinstance(f.get('code'),str) and f['code']
                and isinstance(f.get('ids'),list) and all(isinstance(i,str) for i in f['ids'])
                and f.get('severity') in ('error','warning','info') for f in findings)
            active=[f for f in findings if f['severity']!='info'] if valid else []
            valid=valid and rc==int(any(f['severity']=='error' for f in active))
            ok=valid and (any(f['code']==code and set(test['ids'])<=set(f['ids'])
                        and f['severity']=='error' for f in active) if code else not active)
        report[name]={'pass':bool(ok),'valid_run':bool(valid),'returncode':rc,'result':obj,'stderr':err}
    summary={k:sum(r['pass'] for n,r in report.items() if n.startswith(k)) for k in ('B','G')}
    summary['invalid']=sum(not r['valid_run'] for r in report.values())
    return {'summary':summary,'cases':report}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',required=True,type=Path,help='New directory for generated tests and reports')
    parser.add_argument('--baseline',type=Path,help='Trusted original check_svg.py')
    parser.add_argument('--candidate',type=Path,help='Trusted qa_svg.py with --json support')
    args=parser.parse_args()
    for p in (args.baseline,args.candidate):
        if p and not p.is_file():parser.error('File missing: '+str(p))
    if args.out.exists():parser.error('Choose a fresh --out directory')
    src,specs=generate(args.out)
    print('Generated 10 SVG tests and 8 tasks in',src)
    status=0
    for mode,script in [('baseline',args.baseline),('candidate',args.candidate)]:
        if script:
            result=measure(script.resolve(),src,specs,mode=='baseline')
            dump(args.out/(mode+'.json'),result)
            print(mode,result['summary'])
            if result['summary']['invalid']:status=2
            elif mode=='candidate' and not all(v['pass'] for v in result['cases'].values()):status=1
    return status
if __name__=='__main__':
    sys.exit(main())
