"""Check structural properties of an editable SVG; render and inspect separately."""
import argparse
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def inspect_svg(path, allow_raster=False):
    root=ET.parse(path).getroot()
    errors=[]
    if root.tag.split("}")[-1]!="svg":
        errors.append("Root element must be svg")
    try:
        values=[float(x) for x in root.attrib.get("viewBox","").replace(","," ").split()]
        if len(values)!=4 or not all(math.isfinite(x) for x in values) or min(values[2:])<=0:
            errors.append("A finite positive viewBox is required")
    except ValueError:
        errors.append("viewBox must contain four numbers")
    seen=set()
    texts=[]
    image_count=0
    for node in root.iter():
        name=node.tag.split("}")[-1]
        ident=node.attrib.get("id")
        if ident:
            if ident in seen:errors.append("Duplicate object id: "+ident)
            seen.add(ident)
        if name=="text":
            text="".join(node.itertext()).strip()
            if text:texts.append(text)
        if name=="image":image_count+=1
    if not texts:errors.append("No editable text objects found")
    if image_count and not allow_raster:
        errors.append("Raster image objects found; review whether they are intended")
    return {"file":str(path),"editable_text_objects":len(texts),
            "raster_images":image_count,"named_objects":len(seen),"errors":errors}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("svg",type=Path)
    parser.add_argument("--allow-raster",action="store_true")
    args=parser.parse_args()
    try:
        result=inspect_svg(args.svg,args.allow_raster)
    except (OSError,ET.ParseError) as exc:
        print(json.dumps({"file":str(args.svg),"errors":[str(exc)]},ensure_ascii=False))
        return 1
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(bool(result["errors"]))


if __name__=="__main__":
    sys.exit(main())
