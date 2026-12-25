"""Continuity checks over final geometry, including previously unassigned cells."""
from collections import deque
from functools import lru_cache
from geometry import AIR, xyz, state, require, volume

EMPTY={AIR,"minecraft:cave_air","minecraft:void_air","minecraft:light","minecraft:structure_void",
       "minecraft:water","minecraft:lava","minecraft:fire","minecraft:soul_fire"}

@lru_cache(maxsize=4096)
def shape(s):
    # Occupied octants for full cubes, slabs and straight staircase profiles.
    name,_,tail=s.partition("[")
    if name in EMPTY:
        return 0
    if name.endswith("_slab"):
        if "type=bottom" in tail:
            return 0x33
        if "type=top" in tail:
            return 0xcc
    if name.endswith("_stairs") and "shape=straight" in tail:
        for d,bits in (("east",0xaa),("west",0x55),("south",0xf0),("north",0x0f)):
            if "facing="+d in tail:
                return (0xcc if "half=top" in tail else 0x33)|bits
    return 255

def touches(a,b,axis):
    return ((shape(a)>>(1<<axis))&shape(b)&(0x55,0x33,0x0f)[axis])!=0

def shifted(p,axis,n):
    q=list(p)
    q[axis]+=n
    return tuple(q)

def scan_groups(blocks,anchors):
    # Keep only seams with an occupied neighbor in a later tile.
    groups={}
    frontier={}
    label=0
    def root(i):
        while type(groups[i]) is int:
            groups[i]=groups[groups[i]] if type(groups[groups[i]]) is int else groups[i]
            i=groups[i]
        return i
    def merge(i,j):
        i,j=root(i),root(j)
        if i==j:
            return i
        if groups[i][0]<groups[j][0]:
            i,j=j,i
        groups[i][0]+=groups[j][0]
        groups[i][1]=min(groups[i][1],groups[j][1])
        groups[i][2]|=groups[j][2]
        groups[j]=i
        return i
    tiled=hasattr(blocks,"keys_in_order")
    parts=((key[:3],blocks.tile(key[:3])) for key in blocks.keys_in_order()) if tiled else [(None,blocks)]
    for key,part in parts:
        remaining={p for p,v in part.items() if shape(v)}
        while remaining:
            label+=1
            first=remaining.pop()
            groups[label]=[0,first,False]
            i=label
            todo=[first]
            while todo:
                p=todo.pop()
                g=groups[i]
                g[0]+=1
                g[1]=min(g[1],p)
                g[2]|=p in anchors
                for axis in range(3):
                    for sign in (-1,1):
                        q=shifted(p,axis,sign)
                        if q in remaining:
                            a,b=(p,q) if sign==1 else (q,p)
                            if touches(part[a],part[b],axis):
                                remaining.remove(q)
                                todo.append(q)
                        elif tiled and q[axis]//blocks.edge!=key[axis]:
                            if sign>0:
                                if shape(blocks.get(q,AIR)):
                                    frontier[(q,axis)]=(i,part[p])
                            else:
                                left=frontier.pop((p,axis),None)
                                if left and touches(left[1],part[p],axis):
                                    i=merge(i,left[0])
    return sorted((g for g in groups.values() if type(g) is list),key=lambda g:(-g[0],g[1]))

def check_joints(blocks,spec,issues):
    passed=0
    for i,item in enumerate(spec.get("joints",[])):
        require(isinstance(item,list) and len(item) in (2,3),"joint needs two endpoints and optional states")
        a,b=map(xyz,item[:2])
        axes=[k for k in range(3) if a[k]!=b[k]]
        require(len(axes)==1,"joint must follow one axis")
        axis=axes[0]
        a,b=sorted((a,b))
        allowed=set(map(state,item[2])) if len(item)==3 else None
        previous=None
        for j in range(b[axis]-a[axis]+1):
            p=shifted(a,axis,j)
            material=blocks.get(p,AIR)
            if not shape(material) or (allowed is not None and material not in allowed):
                issues.append(["joint_gap",i,p,material])
                break
            if previous is not None and not touches(previous,material,axis):
                issues.append(["joint_face",i,shifted(p,axis,-1),p])
                break
            previous=material
        else:
            passed+=1
    return passed

def structural(blocks,spec,report):
    issues=report["issues"]
    anchors=set(map(xyz,spec.get("islands",[])))
    for p in sorted(anchors):
        if not shape(blocks.get(p,AIR)):
            issues.append(["empty_anchor",p])
    groups=scan_groups(blocks,anchors)
    unexpected=[g for g in (groups if anchors else groups[1:]) if not g[2]]
    for count,p,_ in unexpected[:32]:
        issues.append(["detached",p,count])
    passed=check_joints(blocks,spec,issues)
    report["structure"]=dict(components=len(groups),unexpected=len(unexpected),
                             largest=groups[:8],joints_passed=passed)

def require_support(material):
    key=material.partition("[")[0].split(":")[-1]
    fragile={"poppy","allium","dandelion","azure_bluet","torch","lantern","chain","end_rod",
             "lily_pad","cornflower","wither_rose","oxeye_daisy","lily_of_the_valley","blue_orchid",
             "sunflower","lilac","rose_bush","peony","cactus","bamboo","vine","redstone_wire",
             "iron_bars","ladder","rail","short_grass","tall_grass","fern","large_fern","flower_pot",
             "scaffolding","cobweb","candle","snow","sweet_berry_bush","sugar_cane","nether_portal"}
    thin=("_torch","_tulip","_fence","_wall","_fence_gate","_pane","_door","_trapdoor","_chain",
          "_carpet","_rail","_sapling","_lantern","_button","_sign","_candle","_pressure_plate",
          "_banner","_mushroom","_coral_fan","_coral","_flower","_bush","_candle_cake")
    require(shape(material)!=0 and key not in fragile and not key.endswith(thin)
            and not key.startswith("potted_"),"unsupported walking surface: "+material)

@lru_cache(maxsize=1024)
def tread(material):
    key,_,tail=material.partition("[")
    props=dict(pair.split("=") for pair in tail[:-1].split(",") if pair)
    require_support(material)
    if key.endswith("_slab"):
        require(props.get("type") in ("bottom","top","double"),"specify slab type")
        return 1 if props["type"]=="bottom" else 2,None
    if key.endswith("_stairs"):
        require(props.get("half")=="bottom" and props.get("shape")=="straight",
                "road stairs require straight bottom profile")
        require(props.get("facing") in ("north","east","south","west"),"specify horizontal stair facing: "+material)
        return 2,{"east":(0,1),"west":(0,-1),"north":(2,-1),"south":(2,1)}[props["facing"]]
    require(shape(material)==255,"unsupported road floor: "+material)
    return 2,None

def roads(blocks,spec,report):
    results=report["roads"]=[]
    for i,cfg in enumerate(spec.get("roads",[])):
        require(isinstance(cfg,dict) and set(cfg)<={"box","floors","start","goals","lines","step","height","names"},
                "unknown road field")
        lo,hi=map(xyz,cfg["box"])
        volume(lo,hi)
        step=cfg.get("step",1)
        height=cfg.get("height",2)
        require(type(step) in (int,float) and step in (0,0.5,1) and type(height) is int and height>=2,
                "road step must be 0, 0.5 or 1 and height at least 2")
        floors=set(map(state,cfg["floors"]))
        require(floors,"road floor states missing")
        for material in floors:
            tread(material)
        start=xyz(cfg["start"])
        goals=list(map(xyz,cfg["goals"]))
        require(goals,"road destinations missing")
        def inside(p):
            return all(a<=n<b for a,n,b in zip(lo,p,hi))
        def obstacle(p,extra=0):
            for h in range(1,height+extra+1):
                q=shifted(p,1,h)
                if blocks.get(q,AIR)!=AIR:
                    return q
        def error(code,*values):
            nonlocal failures
            failures+=1
            if failures<=24:
                report["issues"].append([code,i,*values])
        failures=0
        # Coordinates here are pavement cells. Only the designated road surface counts.
        surface=set()
        for p in blocks:
            if inside(p) and blocks.get(p) in floors:
                above=obstacle(p)
                if above:
                    error("road_blocked",p,above)
                else:
                    surface.add(p)
        for p in [start,*goals]:
            if p not in surface:
                error("road_endpoint",p)
        def permitted(p,q):
            # Compare the two edges touching at the boundary, in half-block units.
            axis=0 if p[0]!=q[0] else 2
            sign=q[axis]-p[axis]
            def edge(cell,side):
                rise,facing=tread(blocks.get(cell))
                if facing and (facing[0]!=axis or step==0):
                    return None
                return cell[1]*2+rise-int(bool(facing and facing[1]!=side))
            a,b=edge(p,sign),edge(q,-sign)
            if a is None or b is None or abs(b-a)>2*step:
                return False
            if a!=b:
                low=p if a<b else q
                if max(a,b)>2*(low[1]+1) and obstacle(low,1):
                    return False
            return True
        distance={}
        queue=deque()
        if start in surface:
            queue.append(start)
            distance[start]=0
        while queue:
            p=queue.popleft()
            for axis in (0,2):
                for sign in (-1,1):
                    near=shifted(p,axis,sign)
                    for dy in ((0,) if step==0 else (0,1,-1)):
                        q=shifted(near,1,dy)
                        if q in distance or q not in surface:
                            continue
                        if not permitted(p,q):
                            continue
                        distance[q]=distance[p]+1
                        queue.append(q)
        for g in goals:
            if g in surface and g not in distance:
                error("road_unreachable",g)
        outside=surface.difference(distance)
        if outside:
            error("road_fragment",min(outside),len(outside))
        # An alternative route must not hide a break on a required span.
        tracks=[]
        names=cfg.get("names",[""]*len(cfg.get("lines",[])))
        require(isinstance(names,list) and len(names)==len(cfg.get("lines",[])) and
                all(isinstance(n,str) and len(n)<=60 for n in names),"supply one short name per road line")
        for idx,points in enumerate(cfg.get("lines",[])):
            require(len(points)>=2,"road line needs two surface points")
            prev=xyz(points[0])
            track=[prev]
            for target in map(xyz,points[1:]):
                axes=[a for a in (0,2) if prev[a]!=target[a]]
                require(len(axes)==1,"road line turns need intermediate points")
                axis=axes[0]
                delta=target[axis]-prev[axis]
                dy=target[1]-prev[1]
                require(abs(dy)<=abs(delta),"road line too steep")
                a=prev
                if len(track)==1 and a not in surface:
                    error("road_gap",idx,a)
                for j in range(1,abs(delta)+1):
                    q=shifted(shifted(a,axis,j if delta>0 else -j),1,((2*(a[1]*abs(delta)+j*dy)+abs(delta))//(2*abs(delta)))-a[1])
                    if q not in surface:
                        error("road_gap",idx,q)
                    elif prev in surface and not permitted(prev,q):
                        error("road_step",idx,prev,q)
                    track.append(q)
                    prev=q
            tracks.append(track)
        results.append(dict(tracks=tracks,names=names,surface=len(surface),reachable=len(distance),failures=failures,
                            distances=[distance.get(g) for g in goals]))

def audit(blocks,spec,report):
    structural(blocks,spec,report)
    for i,area in enumerate(spec.get("covers",[])):
        require(isinstance(area,dict) and set(area)<={"box","materials"},"bad cover fields")
        lo,hi=map(xyz,area["box"])
        volume(lo,hi)
        allowed=set(map(state,area["materials"]))
        require(allowed and all(shape(m) for m in allowed),"supply solid cover materials")
        holes=0
        for x in range(lo[0],hi[0]):
            for z in range(lo[2],hi[2]):
                if not any(blocks.get((x,y,z),AIR) in allowed for y in range(lo[1],hi[1])):
                    if holes<12:
                        report["issues"].append(["cover_gap",i,x,z])
                    holes+=1
        report.setdefault("covers",[]).append(dict(columns=(hi[0]-lo[0])*(hi[2]-lo[2]),gaps=holes))
    roads(blocks,spec,report)
