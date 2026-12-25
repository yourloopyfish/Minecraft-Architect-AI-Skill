"""Sparse voxel construction and project checks. Coordinates are in world axes."""
import collections, itertools, math, re
from functools import lru_cache

AIR = "minecraft:air"
DIR = ("north", "east", "south", "west")

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def xyz(p):
    require(len(p) == 3 and all(type(v) is int for v in p), "integer XYZ required")
    return tuple(p)

def volume(a, b):
    a, b = xyz(a), xyz(b)
    require(all(l < h for l,h in zip(a,b)), "empty or reversed box")
    return ((x,y,z) for x in range(a[0],b[0]) for y in range(a[1],b[1]) for z in range(a[2],b[2]))

def cells(a, b):
    """Traverse a segment, advancing one axis at a time on ties."""
    require(len(a) == len(b) == 3 and all(math.isfinite(n) for n in (*a,*b)), "bad ray")
    p, end = list(map(math.floor,a)), list(map(math.floor,b))
    delta = [v-u for u,v in zip(a,b)]
    step = [1 if d > 0 else -1 for d in delta]
    yield tuple(p)
    while p != end:
        _,i = min(((p[k]+(step[k]>0)-a[k])/delta[k], k)
                  for k in range(3) if p[k] != end[k])
        p[i] += step[i]
        yield tuple(p)

def line(a,b):
    yield from cells([v+0.5 for v in xyz(a)], [v+0.5 for v in xyz(b)])

def transform(p, turn, flip):
    x,y,z = p
    if flip:
        x = -x
    for _ in range(turn):
        x,z = -z,x
    return x,y,z

@lru_cache(maxsize=8192)
def state(raw, turn=0, flip=False):
    require(isinstance(raw,str),"block state must be a string")
    name,sep,tail = raw.partition("[")
    name = name if ":" in name else "minecraft:"+name
    require(re.fullmatch(r"minecraft:[a-z0-9_]+", name), "invalid block id")
    if not sep:
        return name
    require(tail.endswith("]") and name != AIR, "invalid properties")
    def direction(d):
        i = DIR.index(d)
        return DIR[((-i if flip else i)+turn)%4]
    props = {}
    for pair in tail[:-1].split(","):
        require(re.fullmatch(r"[a-z_0-9]+=[a-z_0-9]+", pair), "invalid property")
        k,v = pair.split("=")
        if k in DIR:
            k = direction(k)
        if k == "facing" and v in DIR:
            v = direction(v)
        if k == "axis" and turn%2 and v in ("x","z"):
            v = "z" if v=="x" else "x"
        if flip and k in ("hinge","type","shape"):
            v = "_".join({"left":"right","right":"left"}.get(w,w) for w in v.split("_"))
        if k == "rotation":
            require(0<=int(v)<16,"rotation out of range")
            v = str((int(v)*(-1 if flip else 1)+4*turn)%16)
        if (turn or flip) and (k=="orientation" or (k=="shape" and "rail" in name)):
            raise ValueError("supply rail or orientation state after transform")
        require(k not in props, "duplicate property")
        props[k] = v
    return name+"["+",".join(k+"="+v for k,v in sorted(props.items()))+"]"

def planar(vertices):
    """Even-odd scan conversion plus explicit connected edges."""
    require(isinstance(vertices,list) and len(vertices)>=3, "need polygon XZ corners")
    pts = [xyz((x,0,z)) for x,z in vertices]
    edges = list(zip(pts,pts[1:]+pts[:1]))
    for a,b in edges:
        for x,_,z in line(a,b):
            yield x,z
    for z in range(min(p[2] for p in pts),max(p[2] for p in pts)):
        cuts = sorted(x+(z-u)*(y-x)/(v-u) for (x,_,u),(y,_,v) in edges
                      if min(u,v)<=z<max(u,v))
        for i in range(0,len(cuts),2):
            for x in range(math.ceil(cuts[i]),math.floor(cuts[i+1])+1):
                yield x,z

def solid(op,args):
    if op=="floor":
        y,depth,corners = args
        require(type(y) is int and type(depth) is int and depth>0,"invalid floor")
        for x,z in planar(corners):
            for j in range(depth):
                yield x,y+j,z
    elif op=="hip":
        start,w,d,rise,curl = args
        x,y,z = xyz(start)
        require(all(type(v) is int for v in (w,d,rise,curl))
                and min(w,d)>=3 and rise>0 and curl>=0,"invalid hip roof")
        run = (min(w,d)-1)//2
        def height(i,j):
            a,b = min(i,w-1-i),min(j,d-1-j)
            return y+round(rise*min(a,b)/run+curl*max(0,1-(a+b)/run)**2)
        for i in range(w):
            for j in range(d):
                top = height(i,j)
                low = min(height(u,v) for u,v in ((i,j),(i-1,j),(i+1,j),(i,j-1),(i,j+1))
                          if 0<=u<w and 0<=v<d)
                for h in range(low,top+1):
                    yield x+i,h,z+j
    elif op=="loft":
        rings,wall = args
        require(type(wall) is int and wall>=0 and len(rings)>=2,"invalid loft")
        for x,y,z,a,b in rings:
            xyz((x,y,z))
            require(type(a) is int and type(b) is int and min(a,b)>0,"invalid radius")
        for (x,y,z,a,b),(X,Y,Z,A,B) in zip(rings,rings[1:]):
            require(Y>y,"loft heights must increase")
            for h in range(y,Y+1):
                f = (h-y)/(Y-y)
                cx,cz,u,v = (round(p+(q-p)*f) for p,q in ((x,X),(z,Z),(a,A),(b,B)))
                for i in range(-u,u+1):
                    for j in range(-v,v+1):
                        if (i/u)**2+(j/v)**2>1:
                            continue
                        if wall and min(u,v)>wall and (i/(u-wall))**2+(j/(v-wall))**2<=1:
                            continue
                        yield cx+i,h,cz+j
    elif op=="flight":
        start,width,count,tread = args
        x,y,z = xyz(start)
        require(all(type(v) is int and v>0 for v in (width,count,tread)),"invalid flight")
        for i in range(width):
            for j in range(count*tread):
                yield x+i,y+j//tread,z+j
    elif op=="tube":
        radius,*controls = args
        require(type(radius) is int and radius>0 and len(controls)>=2,"invalid tube")
        ball = [(i,j,k) for i,j,k in itertools.product(range(-radius,radius+1),repeat=3)
                if i*i+j*j+k*k<=radius*radius]
        for a,b in zip(controls,controls[1:]):
            for x,y,z in line(a,b):
                for i,j,k in ball:
                    yield x+i,y+j,z+k
    else:
        raise ValueError("unknown operation: "+op)

def points(op, args):
    if op == "put":
        p, = args
        yield xyz(p)
    elif op == "box":
        yield from volume(*args)
    elif op == "path":
        require(len(args)>=2, "path needs two points")
        for a,b in zip(args,args[1:]):
            yield from line(a,b)
    elif op in ("arch","dome"):
        center, radius, rise, thick = args
        x,y,z = xyz(center)
        require(all(type(n) is int and n>0 for n in (radius,rise,thick)), "bad shell")
        # Bridge the change in section between successive levels.
        def span(h):
            return round(radius*math.sqrt(max(0,1-(h/rise)**2)))
        for h in range(rise+1):
            outer = span(h)
            core = (span(h+1)+0.5)**2
            for i in range(-outer,outer+1):
                limit = int(math.sqrt((outer+0.5)**2-i*i)) if op=="dome" else 0
                for j in range(-limit,limit+1):
                    if i*i+j*j+thick*(2*max(abs(i),abs(j))+thick) > core:
                        yield x+i,y+h,z+j
    elif op == "gable":
        corner,width,length,rise = args
        x,y,z = xyz(corner)
        require(all(type(n) is int and n>0 for n in (width,length,rise))
                and width>=3, "bad roof")
        for i in range(width):
            d = min(i,width-1-i)
            top = round(rise*d/((width-1)//2))
            low = max(0, round(rise*(d-1)/((width-1)//2)))
            for h in range(low,top+1):
                for j in range(length):
                    yield x+i,y+h,z+j
    else:
        yield from solid(op,args)

def pattern(origin, plane, rows, repeats, palette, turn, flip):
    x,y,z = xyz(origin)
    require(plane in ("xy","zy","xz"), "invalid pattern plane")
    require(isinstance(rows,list) and rows and all(isinstance(s,str) and s for s in rows)
            and len(set(map(len,rows))) == 1, "pattern needs equal nonempty rows")
    require(isinstance(repeats,list) and len(repeats)==2 and
            all(type(n) is int and n>0 for n in repeats), "bad pattern repeats")
    require(isinstance(palette,dict) and all(len(k)==1 and k!="." for k in palette),
            "pattern keys must be single characters other than dot")
    colors = {k:state(v,turn,flip) for k,v in palette.items()}
    require(all(c=="." or c in colors for row in rows for c in row),
            "unmapped pattern symbol")
    tile = [(u,v,colors[c]) for v,row in enumerate(rows)
            for u,c in enumerate(row) if c!="."]
    if not tile:
        return
    for j in range(repeats[1]):
        for i in range(repeats[0]):
            for u,v,block in tile:
                col = i*len(rows[0])+u
                row = j*len(rows)+v
                if plane=="xy":
                    yield (x+col,y-row,z),block
                elif plane=="zy":
                    yield (x,y-row,z+col),block
                else:
                    yield (x+col,y,z+row),block

def placements(ops):
    def draw(commands, offset, turn, flip):
        for op,material,*args in commands:
            if op == "repeat":
                delta = transform(xyz(material),turn,flip)
                n,children = args
                require(type(n) is int and n>0,"invalid repetition count")
                for i in range(n):
                    yield from draw(children,tuple(c+i*d for c,d in zip(offset,delta)),turn,flip)
                continue
            if op == "frame":
                shift = material
                rot,mirror,children = args
                require(type(rot) is int and type(mirror) is bool, "invalid frame")
                delta = transform(xyz(shift),turn,flip)
                new = tuple(u+v for u,v in zip(offset,delta))
                yield from draw(children,new,(turn+(-rot if flip else rot))%4,mirror^flip)
                continue
            if op == "pattern":
                writes = pattern(material,*args,turn,flip)
            else:
                block = state(material,turn,flip)
                writes = ((point,block) for point in points(op,args))
            for local,value in writes:
                p = transform(local,turn,flip)
                yield tuple(u+v for u,v in zip(offset,p)),value
    yield from draw(ops,(0,0,0),0,False)

def build(ops):
    blocks = dict(placements(ops))
    require(blocks, "no blocks")
    return blocks

def inspect(blocks, spec):
    report = {"materials":dict(collections.Counter(blocks.values()))}
    issues = report["issues"] = []
    if "limit" in spec:
        a,b = map(xyz,spec["limit"])
        volume(a,b)
        for p in blocks:
            if not all(l<=c<h for l,c,h in zip(a,p,b)):
                issues.append(["outside",p])
                break
    for a,b in spec.get("protected",[]):
        a,b = xyz(a),xyz(b)
        volume(a,b)
        for p in blocks:
            if all(l<=c<h for l,c,h in zip(a,p,b)):
                issues.append(["protected",p])
                break
    for a,b in spec.get("clear",[]):
        for p in volume(a,b):
            if blocks.get(p) != AIR:
                issues.append(["clear",p,blocks.get(p)])
                break
    transparent = {AIR, *map(state,spec.get("transparent",[]))}
    rays = report["rays"] = []
    for eye,target,want in spec.get("rays",[]):
        require(type(want) is bool,"ray expectation must be boolean")
        hit = next((p for p in cells(eye,target) if blocks.get(p,AIR) not in transparent),None)
        rays.append({"first":hit,"state":blocks.get(hit) if hit is not None else None})
        if (hit is None) != want:
            issues.append(["ray",eye,target,hit])
    if "walk" in spec:
        cfg = spec["walk"]
        floors = set(map(state,cfg["floors"]))
        require(floors and AIR not in floors, "supply solid floor states")
        from continuity import require_support
        for material in floors:
            require_support(material)
        def empty(x,y,z):
            return blocks.get((x,y,z),AIR)==AIR
        def stand(p):
            x,y,z = p
            return (blocks.get((x,y-1,z)) in floors and
                    empty(x,y,z) and empty(x,y+1,z))
        start = xyz(cfg["start"])
        pending = collections.deque()
        distance = {}
        if stand(start):
            distance[start] = 0
            pending.append(start)
        else:
            issues.append(["start",start])
        while pending:
            x,y,z = p = pending.popleft()
            for u,v in ((x+1,z),(x-1,z),(x,z+1),(x,z-1)):
                for dy in (0,1,-1):
                    q = (u,y+dy,v)
                    if q in distance or not stand(q):
                        continue
                    if dy==1 and not empty(x,y+2,z):
                        continue
                    if dy==-1 and not empty(u,y+2,v):
                        continue
                    distance[q] = distance[p]+1
                    pending.append(q)
        report["steps"] = []
        report["reachable_cells"] = len(distance)
        for goal in cfg["goals"]:
            n = distance.get(xyz(goal))
            report["steps"].append(n)
            if n is None:
                issues.append(["unreachable",goal])
    from continuity import audit
    audit(blocks,spec,report)
    return report

def bounds(blocks):
    lo = tuple(min(p[k] for p in blocks) for k in range(3))
    size = tuple(max(p[k] for p in blocks)-lo[k]+1 for k in range(3))
    return lo,size

def drawing(blocks,lo,size,colors):
    colors = {state(k):v for k,v in colors.items()}
    require(all(re.fullmatch(r"#[a-fA-F0-9]{6}",v) for v in colors.values()),"invalid color")
    w,h,d = size
    width = 900
    unit = min(832/max(1,w,d),430/max(1,h,d))
    row = 0
    data = []
    for label,u,v,depth,sign in (("XZ / +Y",0,2,1,1),("XY / +Z",0,1,2,1),("ZY / -X",2,1,0,-1)):
        pixels = {}
        for p,s in blocks.items():
            if s==AIR:
                continue
            a,b = p[u]-lo[u],p[v]-lo[v]
            key = (a,size[v]-1-b if v==1 else b)
            if key not in pixels or p[depth]*sign > pixels[key][0]:
                pixels[key] = p[depth]*sign,s
        row += 38
        data.append(f'<text x="30" y="{row}" fill="#c8dce7" font-size="16">{label}</text>')
        row += 14
        data.append(f'<g transform="translate(30,{row}) scale({unit})" shape-rendering="crispEdges">')
        groups = collections.defaultdict(list)
        for (a,b),(_,s) in pixels.items():
            fallback = "#%06x" % ((sum((i+1)*ord(c) for i,c in enumerate(s))*2654435761 & 0x9f9f9f) | 0x404040)
            groups[colors.get(s,fallback)].append(f"M{a} {b}h1v1h-1z")
        for color,path in groups.items():
            data.append('<path fill="'+color+'" d="'+"".join(path)+'"/>')
        data.append("</g>")
        row += math.ceil(size[v]*unit)+15
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{row}">'
            '<rect width="100%" height="100%" fill="#15222a"/>'+"".join(data)+"</svg>").encode()
