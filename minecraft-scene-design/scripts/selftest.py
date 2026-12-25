"""Offline checks with synthetic block data and a disposable region."""
import os, importlib.util, json, subprocess, sys, tempfile, zlib
from pathlib import Path
from geometry import AIR, build, inspect, state
from formats import unpack_ids

def check(ok):
    if not ok:
        raise AssertionError("unexpected check result")

def main():
    has_reader = importlib.util.find_spec("nbtlib") is not None
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        def run(args,code=0):
            proc = subprocess.run([sys.executable,"-B",str(Path(__file__).with_name("scene.py")),*args],
                                  cwd=root,capture_output=True,env={k:v for k,v in os.environ.items() if k.upper()!="MINECRAFT_CLIENT_JAR"})
            if proc.returncode!=code:
                raise RuntimeError(proc.stderr.decode(errors="replace")+str(proc.stdout[:250]))
            return json.loads(proc.stdout) if proc.stdout else None
        task = root/"input.json"
        def set_job(ops,**kwargs):
            task.write_text(json.dumps(dict(data_version=4671,ops=ops,**kwargs)),encoding="utf8")
        from textures import Library
        # A preview must fail closed, even when a custom diagram colour exists.
        set_job([["put","stone",[0,0,0]]],colors={"stone":"#00ff00"})
        page=root/"view.html"
        req=["build",task,"--html",page]
        run(req,2)
        check(not page.exists())
        import zipfile
        jar=root/"resources.jar"
        def fixture(version,include_model=False,texture=None):
            with zipfile.ZipFile(jar,"w") as z:
                z.writestr("version.json",json.dumps(dict(id="test",world_version=version)))
                prefix="assets/minecraft/"
                z.writestr(prefix+"blockstates/stone.json",json.dumps({"variants":{"":{"model":"block/a"}}}))
                if include_model:
                    cell={"from":[0,0,0],"to":[16,16,16],"faces":{"up":{"texture":"#surface"}}}
                    z.writestr(prefix+"models/block/a.json",json.dumps({"elements":[cell],"textures":{"surface":"block/test"}}))
                if texture:
                    z.writestr(prefix+"textures/block/test.png",texture)
        fixture(4671)
        check(run(["resources","--client",jar])==dict(version="test",data_version=4671))
        fixture(0)
        args=req+["--client",jar]
        check(run(args,1)["issues"][0][0]=="data_version" and not page.exists())
        if importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL"):
            import base64,io
            from PIL import Image
            for flag in [False,True]:
                fixture(4671,flag)
                run(args,2)
                check(not page.exists())
            tmp=io.BytesIO()
            pixels=bytes(range(16))
            Image.frombytes("RGBA",(2,2),pixels).save(tmp,format="PNG")
            fixture(4671,True,tmp.getvalue())
            info=run(args)["web"]
            check(info["textures"]==1 and info["unresolved"]==0)
            payload=page.read_text(encoding="utf8").split("const model=",1)[1].split(",ui=k=>",1)[0]
            data=json.loads(payload)
            check(base64.b64decode(data["atlas"]["rgba"])==pixels and data["palette"][0]["faces"])
            with zipfile.ZipFile(jar) as z:
                reader=Library(z,strict=True)
                reader.json=lambda cat,k: {"multipart":[{"when":{"north":"true"},"apply":{"model":"block/a"}}]}
                try:
                    reader.mesh("minecraft:oak_fence")
                except ValueError as err:
                    check("north" in str(err))
                else:
                    raise AssertionError("unresolved fence joins accepted")
            print("OK missing resources, wrong version, absent model and texture, original RGBA recovery")
        else:
            print("SKIP WebGL asset packing (NumPy and Pillow needed)")
        pieces=[["box","stone",[0,0,0],[4,1,1]],["box","bricks",[0,3,0],[4,4,1]],
                ["box","oak_log",[0,1,0],[1,3,1]],["put","oak_log",[3,1,0]]]
        joints=[[[x,0,0],[x,3,0]] for x in (0,3)]
        set_job(pieces,joints=joints)
        broken=run(["build",task,"--nbt","broken.nbt"],1)
        check(broken["structure"]["components"]==1 and broken["issues"][0][:3]==["joint_gap",1,[3,2,0]])
        check(not (root/"broken.nbt").exists())
        pieces.append(["put","oak_log",[3,2,0]])
        check(not inspect(build(pieces),dict(joints=joints))["issues"])
        check(inspect(build([["put","stone",[0,0,0]],["put","glass",[1,1,0]]]),{})["issues"])
        half=build([["put","oak_slab[type=bottom]",[0,0,0]],["put","stone",[0,1,0]]])
        check(inspect(half,dict(joints=[[[0,0,0],[0,1,0]]]))["issues"][-1][0]=="joint_face")
        lane=[["box","stone",[-4,-1,0],[4,0,2]],["box","bricks",[-4,0,0],[4,1,2]]]
        roads=[dict(box=[[-4,0,0],[4,1,2]],floors=["bricks"],start=[-4,0,0],
                    goals=[[3,0,0]],lines=[[[-4,0,0],[3,0,0]]])]
        def road_result(extra):
            return inspect(build(lane+extra),dict(roads=roads))
        check(road_result([])["roads"][0]["distances"]==[7])
        detour=road_result([["put","air",[0,0,0]]])
        check(detour["roads"][0]["distances"]==[9] and detour["issues"]==[["road_gap",0,0,(0,0,0)]])
        missing=road_result([["box","air",[0,0,0],[1,1,2]]])
        check({"road_unreachable","road_fragment","road_gap"}=={issue[0] for issue in missing["issues"]})
        check("road_blocked" in {e[0] for e in road_result([["put","glass",[0,2,1]]])["issues"]})
        steep=[["box","stone",[0,-1,0],[2,0,1]],["put","bricks",[0,0,0]],
               ["put","stone",[1,0,0]],["put","bricks",[1,1,0]]]
        slope=dict(box=[[0,0,0],[2,2,1]],floors=["bricks"],start=[0,0,0],
                   goals=[[1,1,0]],lines=[[[0,0,0],[1,1,0]]])
        check(not inspect(build(steep),dict(roads=[slope]))["issues"])
        for side in (False,True):
            rule=dict(slope,start=[1,1,0],goals=[[0,0,0]]) if side else slope
            low=inspect(build(steep+[["put","stone",[0,3,0]]]),dict(roads=[rule]))
            check({"road_unreachable","road_step"}<={issue[0] for issue in low["issues"]})
        half_lane="stone_slab[type=bottom]"
        up="stone_stairs[facing=east,half=bottom,shape=straight]"
        down=up.replace("east","west")
        mixed=[["box","stone",[0,-1,0],[6,0,1]],["put","stone",[1,0,0]],["put","bricks",[0,0,0]],
               ["put",half_lane,[1,1,0]],["put","bricks",[2,1,0]],
               ["put",up,[3,2,0]],["put","bricks",[4,2,0]],["put","bricks",[5,2,0]],
               ["box","stone",[2,0,0],[6,2,1]],["put","bricks",[2,1,0]]]
        path=[[0,0,0],[1,1,0],[2,1,0],[3,2,0],[5,2,0]]
        route=dict(box=[[0,0,0],[6,3,1]],floors=["bricks",half_lane,up,down],
                   start=path[0],goals=[path[-1]],lines=[path,path[::-1]],step=.5)
        ok=inspect(build(mixed),dict(roads=[route]))
        check(not ok["issues"] and ok["roads"][0]["distances"]==[5])
        check(ok["roads"][0]["tracks"][0]==ok["roads"][0]["tracks"][1][::-1])
        for material,pos in ((down,[3,2,0]),("bricks",[1,1,0])):
            bad=inspect(build(mixed+[["put",material,pos]]),dict(roads=[route]))
            check("road_step" in {item[0] for item in bad["issues"]})
        from continuity import tread
        for thin in ["torch","iron_chain[axis=y]","poppy","oak_fence","end_rod[facing=up]","stone_stairs[half=bottom,shape=straight]"]:
            try:
                tread(state(thin))
            except ValueError:
                pass
            else:
                raise AssertionError("accepted unsafe paving "+thin)
        cover={"box":[[0,2,0],[4,5,1]],"materials":["bricks"]}
        check(inspect(build(pieces),dict(covers=[cover]))["covers"]==[dict(columns=4,gaps=0)])
        hole=inspect(build(pieces+[["put","air",[2,3,0]]]),dict(covers=[cover]))
        check(["cover_gap",0,2,0] in hole["issues"])
        check(inspect(build(mixed),dict(roads=[dict(route,names=["in","out"])]))["roads"][0]["names"]==["in","out"])
        set_job([["box","stone",[0,0,0],[49,1,1]]])
        check(run(["build",task,"--nbt","long.nbt"])["warnings"]==[["structure_size",[49,1,1],48]])
        print("OK version query, structure size, roof gaps, route labels, unsuitable paving")
        print("OK half-height ramp, straight stairs, reverse route, wrong facing and step")
        separate=build([["put","stone",[0,0,0]],["put","stone",[0,5,0]]])
        check(not inspect(separate,dict(islands=[[0,0,0],[0,5,0]]))["issues"])
        check(inspect(separate,dict(islands=[[0,0,0]]))["structure"]["unexpected"]==1)
        print("OK detachment, contact faces, independent joints, road gaps, headroom and alternate route")
        ops = [["box","stone",[-2,-1,0],[5,0,3]],["box","air",[-2,0,0],[5,2,3]],
               ["repeat",[2,0,0],3,[["put","glass",[-1,1,2]]]],
               ["frame",[1,4,2],1,True,[["pattern",[0,0,0],"xy",[".a","ba"],[2,1],
                {"a":"oak_stairs[facing=east]","b":"air"}]]]]
        ops.extend([["box","stone",[-1,0,2],[4,1,3]],["box","stone",[1,-1,-1],[2,3,0]],
                    ["box","stone",[1,0,1],[2,3,2]]])
        result = build(ops)
        check(result[1,4,1]=="minecraft:oak_stairs[facing=north]" and (1,4,2) not in result)
        check(result[1,3,2]==AIR)
        check(state("oak_log[axis=x]",1)=="minecraft:oak_log[axis=z]")
        cfg = dict(clear=[[[-2,0,0],[5,2,1]]],walk=dict(start=[-2,0,0],goals=[[4,0,0]],floors=["stone"]),
                   rays=[[[-1.5,1.5,.5],[4.5,1.5,.5],True]])
        check(inspect(result,cfg)["steps"]==[6])
        check(inspect(result,{"limit":[[0,0,0],[1,1,1]]})["issues"])
        set_job(ops,fill_air=True,protected=[[[0,3,1],[1,4,2]]])
        check(run(["build",task,"--schem","unsafe.schem"],1)["issues"][0][0]=="fill_protected")
        check(not (root/"unsafe.schem").exists())
        set_job(ops,fill_air=True,**cfg)
        files = ["out.nbt","out.schem","out.litematic"]
        cmd = ["build",task,"--nbt",files[0],"--schem",files[1],"--litematic",files[2],
               "--svg","view.svg","--csv","bill.csv","--report","report.json"]
        check(run(cmd)["steps"]==[6])
        run(cmd,2)

        check(all((root/path).stat().st_size>0 for path in files+["bill.csv","report.json","view.svg"]))
        check(list(unpack_ids([0xffffffffffffffff,1],5,13,False))[-1]==31)
        print("OK geometry, transforms, boundaries, route, visibility, previews, exports")
        if importlib.util.find_spec("numpy"):
            from lighting import simulate,sample
            lamp=build([["put","sea_lantern",[0,1,0]],["put","air",[3,1,0]],
                        ["put","tinted_glass",[2,2,0]]])
            field=simulate(lamp)
            check(sample(field,(0,1,0))==[0,15] and sample(field,(1,1,0))==[15,14])
            check(sample(field,(2,1,0))==[14,13])
            print("OK two light channels")
        else:
            print("SKIP lighting (optional numpy missing)")
        if not has_reader:
            print("SKIP readback, partition and terrain (optional nbtlib missing)")
            return
        check(len(run(["check",task,*files])["readback"])==3)
        from partition import load_tile
        large=["partition",task,"parts","--edge","3"]
        first=run(large+["--batch","1"])
        check(first["written"]==1 and not first["complete"])
        final=run(large+["--resume"])
        check(final["reused"]==1 and final["complete"] and final["verified_cells"]==len(result))
        rebuilt={}
        for line in (root/"parts"/"tiles.jsonl").read_text("utf8").splitlines():
            entry=json.loads(line)
            tile=load_tile(root/"parts"/entry["file"])
            for point,value in build(tile["ops"]).items():
                pos=tuple(a+b for a,b in zip(point,entry["origin"]))
                check(pos not in rebuilt)
                rebuilt[pos]=value
        check(rebuilt==result)
        set_job(lane,roads=roads,joints=[[[-4,-1,0],[3,-1,0]]])
        lane_report=run(["partition",task,"street","--edge","2"])["review"]
        check(lane_report["roads"][0]["distances"]==[7] and lane_report["structure"]["joints_passed"]==1)
        set_job(lane+[["put","air",[0,0,0]]],roads=roads)
        fault=run(["partition",task,"gap","--edge","2"],1)
        check(fault["issues"]==[["road_gap",0,0,[0,0,0]]] and not list((root/"gap").glob("*.nbt")))
        print("OK signed tiles, cross-border path, resume, reassembly")
        set_job(ops+[["put","bricks",[1,0,1]]],fill_air=True)
        for file in files:
            run(["check",task,file],2)
        import nbtlib as nb
        data = nb.File({"xPos":nb.Int(-1),"zPos":nb.Int(0),"DataVersion":nb.Int(4671),
                        "Status":nb.String("minecraft:full"),
                        "sections":nb.List[nb.Compound]([nb.Compound({
                          "Y":nb.Byte(-1),"block_states":nb.Compound({
                          "palette":nb.List[nb.Compound]([nb.Compound({"Name":nb.String("minecraft:stone")})])
                        })})])})
        import io
        stream = io.BytesIO()
        data.write(stream)
        payload = b"\x02"+zlib.compress(stream.getvalue())
        header = bytearray(8192)
        header[124:128] = (513).to_bytes(4,"big")
        region = root/"r.-1.0.mca"
        original = header+((len(payload)).to_bytes(4,"big")+payload).ljust(4096,b"\0")
        region.write_bytes(original)
        info = run(["survey",root,"surface.json","--box","-2","0","1","3"])
        check(info["unknown"]==3 and info["range"]==[-1,-1] and region.read_bytes()==original)
        set_job([["put","stone",[-2,0,0]]])
        check(run(["check",task,"--site","surface.json"])["site"]["counts"]=={"contact":1})
        print("OK 3 readbacks, changed-state detection, negative chunk, missing area, site fit")

if __name__=="__main__":
    main()
