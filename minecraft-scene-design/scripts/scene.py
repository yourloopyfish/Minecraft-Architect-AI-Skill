"""Command-line interface for the Minecraft scene design skill."""
import argparse, sys, collections, csv, io, json, math, struct, zipfile, zlib
from pathlib import Path
from geometry import AIR, build, inspect, bounds, drawing, require, state
from formats import export, litematic, check_file
from terrain import survey, compare_site

def browser(blocks,lo,size,client,roads,report,field):
    from textures import web_assets
    ids={s:i for i,s in enumerate(sorted(set(blocks.values())-{AIR,"minecraft:void_air","minecraft:cave_air"}))}
    with zipfile.ZipFile(client) as jar:
        shapes,atlas,info=web_assets(jar,ids)
    report["web"]={**report["client"],**info}
    base,sky,glow=field
    import base64
    data=dict(lo=lo,size=size,roads=roads,palette=shapes,atlas=atlas,version=report["client"]["version"],
              light=base64.b64encode((sky*16+glow).astype("uint8").tobytes()).decode("ascii"),
              cells=[[*p,ids[s]] for p,s in blocks.items() if s in ids])
    template=Path(__file__).with_name("view.html").read_text(encoding="utf8")
    return template.replace("__SCENE__",json.dumps(data,separators=(",",":")).replace("<",r"\u003c")).encode()

def quantities(blocks):
    stream = io.StringIO()
    csvout = csv.writer(stream)
    csvout.writerow(["block_id","placed_cells","state_variants"])
    total = collections.Counter()
    variants = collections.defaultdict(set)
    for s in blocks.values():
        if s==AIR:
            continue
        key = s.partition("[")[0]
        total[key] += 1
        variants[key].add(s)
    for key,n in total.most_common():
        csvout.writerow([key,n,len(variants[key])])
    return stream.getvalue().encode("utf-8-sig")

def check_client(path,version,blocks,report):
    prefix = "assets/minecraft/blockstates/"
    with zipfile.ZipFile(path) as jar:
        meta = json.loads(jar.read("version.json"))
        ids = {"minecraft:"+name[len(prefix):-5] for name in jar.namelist()
               if name.startswith(prefix) and name.endswith(".json")}
    require(ids and type(meta.get("world_version")) is int,"unsupported client jar")
    ids.update({"minecraft:air","minecraft:void_air","minecraft:cave_air"})
    report["client"] = {"version":meta.get("id"),"data_version":meta["world_version"]}
    if version is not None and meta["world_version"]!=version:
        report["issues"].append(["data_version",version,meta["world_version"]])
    missing = set()
    for pos,block in blocks.items():
        key = block.partition("[")[0]
        if key not in ids and key not in missing:
            report["issues"].append(["no_block_model",pos,key])
            missing.add(key)

def run(args):
    import os
    if args.command=="resources" or (args.command=="build" and args.html):
        if not args.client and os.environ.get("MINECRAFT_CLIENT_JAR"):
            args.client=Path(os.environ["MINECRAFT_CLIENT_JAR"])
        require(args.client and args.client.is_file(),"Set --client to an existing local vanilla JAR or set MINECRAFT_CLIENT_JAR.")
        if args.command=="resources":
            result={"issues":[]}
            check_client(args.client,None,{},result)
            print(json.dumps(result["client"]))
            return 0
    if args.command=="survey":
        require(not args.output.exists(),"output already exists")
        data = survey(args.region,args.box,[state(v) for v in args.ignore])
        with args.output.open("x",encoding="utf8") as f:
            json.dump(data,f,ensure_ascii=False)
        data.pop("columns")
        print(json.dumps(data))
        return 0
    spec = json.loads(args.job.read_text(encoding="utf-8-sig"))
    require(isinstance(spec,dict) and set(spec)<={
        "ops","walk","rays","clear","colors","transparent","data_version",
        "fill_air","protected","limit","optics","probes","joints","islands","roads","covers"
    },"unknown job field")
    require(isinstance(spec["ops"],list),"ops must be an array")
    if "walk" in spec:
        require(set(spec["walk"])=={"start","floors","goals"} and
                isinstance(spec["walk"]["goals"],list) and spec["walk"]["goals"],
                "walk needs start, floors and goals")
    if args.command=="partition":
        from partition import partition
        return partition(spec,args.output,args.edge,args.resume,args.batch)
    blocks = build(spec["ops"])
    lo,size = bounds(blocks)
    report = inspect(blocks,spec)
    report.update(origin=lo,size=size,explicit=len(blocks),unassigned=math.prod(size)-len(blocks))
    fill = spec.get("fill_air") is True
    if args.command=="build" and args.html:
        require(type(spec.get("data_version")) is int,"HTML requires integer data_version matching the vanilla JAR")
    if args.client:
        check_client(args.client,spec.get("data_version"),blocks,report)
    if args.site:
        report["site"] = compare_site(args.site,blocks)
    if args.command=="check":
        dense = any(path.suffix.lower()!=".nbt" for path in args.files)
    else:
        dense = bool(args.schem or args.litematic)
    if dense and report["unassigned"]:
        if not fill:
            raise ValueError("dense export requires fill_air for gaps")
        for a,b in spec.get("protected",[]):
            if all(l+n>start and l<stop for l,n,start,stop in zip(lo,size,a,b)):
                report["issues"].append(["fill_protected",a,b])
    if report["issues"]:
        print(json.dumps(report))
        return 1
    version = spec.get("data_version")
    if args.command=="check":
        for path in args.files:
            require(path.suffix.lower() in (".nbt",".schem",".litematic"),"bad format suffix")
        report["readback"] = [check_file(path,blocks,version,fill) for path in args.files]
    else:
        if args.nbt and max(size)>48:
            print("Warning: dimensions exceed 48 blocks. For structure blocks use partition JOB DIRECTORY --edge 48.",file=sys.stderr)
            report.setdefault("warnings",[]).append(["structure_size",size,48])
        outputs = {key:getattr(args,key) for key in ("png","light","nbt","schem","litematic","svg","html","csv","report")
                   if getattr(args,key)}
        require(len(set(p.resolve() for p in outputs.values()))==len(outputs),"duplicate output path")
        for key,path in outputs.items():
            require(not path.exists() and path.parent.is_dir(),f"output unavailable {path}")
            if key in ("nbt","schem","litematic"):
                require(path.suffix.lower()=="."+key,"wrong format suffix")
        colors = spec.get("colors",{})
        if args.png or args.light or args.html:
            from lighting import simulate,report as light_report
            field=simulate(blocks,spec.get("optics"))
            lighting=light_report(field,spec.get("probes",[]))
            report["light_probes"]=lighting["xyz_sky_block"]
        if args.png:
            from textures import render
            require(args.client is not None,"PNG requires --client")
            png,report["render"]=render(blocks,field,args.client,args.yaw,args.pitch,
                                         args.pixels,args.sun,args.cut)
        if args.html:
            html=browser(blocks,lo,size,args.client,report["roads"],report,field)
        def make(key):
            if key=="png":
                return png
            if key=="light":
                return json.dumps(lighting,indent=2).encode()
            if key=="html":
                return html
            if key=="svg":
                return drawing(blocks,lo,size,colors)
            if key=="csv":
                return quantities(blocks)
            if key=="report":
                return json.dumps(report,indent=2).encode()
            if key=="litematic":
                return litematic(blocks,lo,size,version,fill)
            return export(blocks,lo,size,version,key=="schem",fill)
        data = {path:make(key) for key,path in outputs.items()}
        for path,content in data.items():
            with path.open("xb") as f:
                f.write(content)
    print(json.dumps(report))
    return 0

def main():
    cli = argparse.ArgumentParser(description="Minecraft 建筑建模与离线检查")
    sub = cli.add_subparsers(dest="command",required=True)
    resources=sub.add_parser("resources",help="只读查询本地原版 JAR 的版本与 data_version")
    resources.add_argument("--client",type=Path,help="本地 JAR 路径，可由 MINECRAFT_CLIENT_JAR 指定")
    site = sub.add_parser("survey",help="只读获取 Java 区块表面")
    site.add_argument("region",type=Path)
    site.add_argument("output",type=Path)
    site.add_argument("--box",nargs=4,type=int,required=True,metavar=("X0","Z0","X1","Z1"))
    site.add_argument("--ignore",action="append",default=[])
    large=sub.add_parser("partition",help="磁盘分区施工与自动回读")
    large.add_argument("job",type=Path)
    large.add_argument("output",type=Path)
    large.add_argument("--edge",default=32,type=int)
    large.add_argument("--batch",type=int)
    large.add_argument("--resume",action="store_true")
    for name,description in (("build","建模、预览、导出"),("check","检查设计并逐格核对结构文件")):
        cmd = sub.add_parser(name,help=description)
        cmd.add_argument("job",type=Path)
        cmd.add_argument("--site",type=Path)
        cmd.add_argument("--client",type=Path,help="只读原版资源 JAR，网页预览必需，可设 MINECRAFT_CLIENT_JAR")
        if name=="check":
            cmd.add_argument("files",nargs="*",type=Path)
        else:
            for flag in ("png","light","nbt","schem","litematic","svg","html","csv","report"):
                cmd.add_argument("--"+flag,type=Path)
            cmd.add_argument("--yaw",type=float,default=37)
            cmd.add_argument("--pitch",type=float,default=28)
            cmd.add_argument("--pixels",type=int,default=1200)
            cmd.add_argument("--sun",type=int,default=15)
            cmd.add_argument("--cut",type=int)
    args = cli.parse_args()
    try:
        return run(args)
    except (ImportError,KeyError,TypeError,ValueError,OSError,OverflowError,struct.error,
            IndexError,EOFError,zipfile.BadZipFile,zlib.error,AttributeError,RecursionError) as exc:
        cli.error(str(exc))

if __name__=="__main__":
    raise SystemExit(main())
