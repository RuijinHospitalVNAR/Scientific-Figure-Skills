"""Blind variants for qa_svg: 4 defect/control pairs + CJK, Greek, subscript and font-substitution probes.
Generated independently of the checker; the answer key stays in expected.json and is never read by qa_svg.
Usage: python make_variants.py OUT_DIR
"""
import json, sys
from pathlib import Path

def svg(body, vbw=200, vbh=80, w=80, h=32):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {vbw} {vbh}" '
            f'font-family="Arial" fill="#223245">' + body + "</svg>\n")

def main(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=False)
    wide = dict(vbw=400, vbh=160, w=100, h=40)   # 0.25 mm per unit
    narrow = dict(vbw=200, vbh=80, w=80, h=32)   # 0.4 mm per unit
    cases = {}
    # V1: different text/ids on one baseline; control has clear separation
    t1 = '<text id="title" x="20" y="40" font-size="13">Hypothetical binding model</text>'
    cases["V1_bad"] = svg(t1 + '<text id="note" x="120" y="40" font-size="10">schematic</text>', **wide)
    cases["V1_good"] = svg(t1 + '<text id="note" x="260" y="40" font-size="10">schematic</text>', **wide)
    # V2: nested translate + scale on a differently scaled canvas
    inner = '<g transform="scale(1.5)"><text id="lbl" x="40" y="20" font-size="10">Scaled label</text></g>'
    cases["V2_bad"] = svg('<g transform="translate(90 30)">' + inner + '</g>', **narrow)
    cases["V2_good"] = svg('<g transform="translate(20 30)">' + inner + '</g>', **narrow)
    # V3: container height; control sits inside, defect hangs below the frame
    frame = '<rect id="frame" x="20" y="20" width="60" height="30" fill="#DCE7EF"/>'
    cases["V3_bad"] = svg(frame + '<text id="cap" data-container="frame" x="30" y="52" font-size="12">Assay</text>', **narrow)
    cases["V3_good"] = svg(frame + '<text id="cap" data-container="frame" x="30" y="40" font-size="12">Assay</text>', **narrow)
    # V4: downward arrow inside a translated group; control tip touches the top edge
    stage = '<text id="cap" x="20" y="30" font-size="12">Stage transition</text><rect id="stage" x="150" y="120" width="100" height="30" fill="#D9EBE6"/>'
    cases["V4_bad"] = svg(stage + '<g id="flow" data-target="stage" data-tip="200,105" transform="translate(20 5)">'
                          '<line x1="200" y1="20" x2="200" y2="105" stroke="#657487" stroke-width="2"/>'
                          '<polygon points="200,105 195,96 205,96"/></g>', **wide)
    cases["V4_good"] = svg(stage + '<g id="flow" data-target="stage" data-tip="200,115" transform="translate(20 5)">'
                           '<line x1="200" y1="20" x2="200" y2="115" stroke="#657487" stroke-width="2"/>'
                           '<polygon points="200,115 195,106 205,106"/></g>', **wide)
    # probes: CJK, Greek + tspans, subscript, unresolved font family
    zh = 'font-family="Noto Sans SC, Microsoft YaHei, sans-serif"'
    cjk = f'<text id="zh1" x="20" y="40" font-size="14" {zh}>假设结合模式</text>'
    cases["P_cjk_bad"] = svg(cjk + f'<text id="zh2" x="78" y="40" font-size="14" {zh}>示意图</text>', **wide)
    cases["P_cjk_good"] = svg(cjk + f'<text id="zh2" x="130" y="40" font-size="14" {zh}>示意图</text>', **wide)
    cases["P_greek"] = svg('<text id="g" x="20" y="40" font-size="14">αβγ δε Δ K<tspan font-size="10" dy="4">D</tspan><tspan dy="-4"> (schematic)</tspan></text>', **wide)
    cases["P_sub"] = svg('<text id="s" x="20" y="40" font-size="14">EC<tspan baseline-shift="sub" font-size="10">50</tspan> = 12 nM</text>', **wide)
    cases["P_font"] = svg('<text id="f" x="20" y="40" font-size="14" font-family="NoSuchFont XYZ, Arial, sans-serif">Fallback test</text>', **wide)
    for name, content in cases.items():
        (out / f"{name}.svg").write_text(content, encoding="utf-8")
    expected = {
        "V1_bad": {"code": "text_overlap", "ids": ["title", "note"]}, "V1_good": None,
        "V2_bad": {"code": "outside_canvas", "ids": ["lbl"]}, "V2_good": None,
        "V3_bad": {"code": "overflow", "ids": ["frame", "cap"]}, "V3_good": None,
        "V4_bad": {"code": "arrow_gap", "ids": ["flow", "stage"]}, "V4_good": None,
        "P_cjk_bad": {"code": "text_overlap", "ids": ["zh1", "zh2"]}, "P_cjk_good": None,
        "P_greek": None, "P_sub": None, "P_font": None,
    }
    (out / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", len(cases), "variants to", out)

if __name__ == "__main__":
    main(sys.argv[1])
