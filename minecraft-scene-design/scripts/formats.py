"""Binary Java structure, Sponge v3 and single-region Litematica I/O."""
import gzip, itertools, math, struct
from geometry import AIR, bounds, require, state

def integer(n):
    return struct.pack(">i",n)

def string(s):
    data = s.encode("ascii")
    return struct.pack(">H",len(data))+data

def tag(kind,name,payload):
    return bytes([kind])+string(name)+payload

def compound(*entries):
    return b"".join(entries)+b"\0"

def sequence(kind,items):
    return bytes([kind])+integer(len(items))+b"".join(items)

def palette_entry(s):
    name,sep,tail = s.partition("[")
    parts = [tag(8,"Name",string(name))]
    if sep:
        props = [tag(8,k,string(v)) for k,v in
                 (pair.split("=") for pair in tail[:-1].split(","))]
        parts.append(tag(10,"Properties",compound(*props)))
    return compound(*parts)

def export(blocks,lo,size,version,sponge,allow_fill):
    require(type(version) is int and 0<version<2**31,"set data_version")
    names = sorted(set(blocks.values())|{AIR})
    index = {s:i for i,s in enumerate(names)}
    dv = tag(3,"DataVersion",integer(version))
    if sponge:
        require(max(size)<=32767 and math.prod(size)<2**31,"split the volume")
        require(allow_fill or math.prod(size)==len(blocks),"schem requires fill_air for gaps")
        w,h,d = size
        buf = bytearray()
        for y,z,x in itertools.product(range(h),range(d),range(w)):
            code = index[blocks.get((lo[0]+x,lo[1]+y,lo[2]+z),AIR)]
            while code>127:
                buf.append((code&127)|128)
                code >>= 7
            buf.append(code)
        table = compound(*(tag(3,s,integer(i)) for s,i in index.items()))
        body = compound(tag(10,"Palette",table),tag(7,"Data",integer(len(buf))+buf),
                        tag(9,"BlockEntities",sequence(10,[])))
        dims = [tag(2,key,struct.pack(">h",n)) for key,n in zip(("Width","Height","Length"),size)]
        payload = compound(tag(3,"Version",integer(3)),dv,*dims,
                           tag(11,"Offset",integer(3)+bytes(12)),tag(10,"Blocks",body))
        root = compound(tag(10,"Schematic",payload))
    else:
        rows = []
        for p,s in blocks.items():
            pos = sequence(3,[integer(v-u) for v,u in zip(p,lo)])
            rows.append(compound(tag(9,"pos",pos),tag(3,"state",integer(index[s]))))
        root = compound(dv,tag(9,"size",sequence(3,list(map(integer,size)))),
                        tag(9,"palette",sequence(10,list(map(palette_entry,names)))),
                        tag(9,"blocks",sequence(10,rows)),tag(9,"entities",sequence(10,[])))
    return gzip.compress(tag(10,"",root),mtime=0)

def litematic(blocks,lo,size,version,allow_fill):
    require(type(version) is int and 0<version<2**31,"set data_version")
    total = math.prod(size)
    require(total<2**31 and (allow_fill or total==len(blocks)),
            "split the volume or set fill_air for gaps")
    palette = [AIR]+sorted(set(blocks.values())-{AIR})
    lookup = {name:i for i,name in enumerate(palette)}
    bits = max(2,(len(palette)-1).bit_length())
    w,h,d = size
    words = [0]*((total*bits+63)//64)
    occupied = 0
    for (x,y,z),name in blocks.items():
        if name==AIR:
            continue
        occupied += 1
        ordinal = ((y-lo[1])*d+z-lo[2])*w+x-lo[0]
        i,shift = divmod(ordinal*bits,64)
        code = lookup[name]
        words[i] |= (code<<shift)&((1<<64)-1)
        if shift+bits>64:
            words[i+1] |= code>>(64-shift)
    def vec(key,values):
        return tag(10,key,compound(*(tag(3,k,integer(n)) for k,n in zip("xyz",values))))
    data = integer(len(words))+b"".join(struct.pack(">Q",n) for n in words)
    region = compound(vec("Position",(0,0,0)),vec("Size",size),
                      tag(9,"BlockStatePalette",sequence(10,list(map(palette_entry,palette)))),
                      tag(12,"BlockStates",data),
                      *(tag(9,k,sequence(10,[])) for k in
                        ("Entities","TileEntities","PendingBlockTicks","PendingFluidTicks")))
    meta = compound(vec("EnclosingSize",size),tag(8,"Name",string("Scene")),
                    tag(8,"Author",string("")),tag(8,"Description",string("")),
                    tag(4,"TimeCreated",bytes(8)),tag(4,"TimeModified",bytes(8)),
                    tag(3,"RegionCount",integer(1)),tag(3,"TotalVolume",integer(total)),
                    tag(3,"TotalBlocks",integer(occupied)))
    root = compound(tag(3,"Version",integer(6)),tag(3,"SubVersion",integer(1)),
                    tag(3,"MinecraftDataVersion",integer(version)),tag(10,"Metadata",meta),
                    tag(10,"Regions",compound(tag(10,"Scene",region))))
    return gzip.compress(tag(10,"",root),mtime=0)

def reader():
    try:
        import nbtlib
    except ImportError as exc:
        raise ValueError("reading binary inputs requires nbtlib 2.x") from exc
    return nbtlib

def decode_state(entry):
    attrs = entry.get("Properties",{})
    suffix = ",".join(str(k)+"="+str(v) for k,v in attrs.items())
    return state(str(entry["Name"])+("["+suffix+"]" if suffix else ""))

def unpack_ids(words,bits,count,padded):
    group = 64//bits
    mask = (1<<bits)-1
    expected = (count+group-1)//group if padded else (count*bits+63)//64
    require(len(words)==expected,"wrong packed array size")
    for i in range(count):
        if padded:
            pos,j = divmod(i,group)
            shift = j*bits
        else:
            pos,shift = divmod(i*bits,64)
        code = (int(words[pos])&0xffffffffffffffff)>>shift
        if shift+bits>64:
            code |= int(words[pos+1])<<(64-shift)
        yield code & mask

def check_file(path,blocks,version,fill):
    root = reader().load(path)
    fmt = ".litematic" if "Regions" in root else ".schem" if "Schematic" in root else ".nbt"
    require(path.suffix.lower()==fmt,"file does not match its suffix")
    lo,size = bounds(blocks)
    w,h,d = size
    total = math.prod(size)
    def compare(p,name):
        expected = blocks.get(p,AIR)
        require(expected==name,f"mismatch at {p} expected {expected}, found {name}")
    def number(value):
        return tuple(int(value[k]) for k in "xyz")
    def decode_dense(palette,ids):
        require(fill or len(blocks)==total,"dense file fills unassigned space")
        n = -1
        for n,k in enumerate(ids):
            require(n<total,"excess volume")
            y,left = divmod(n,w*d)
            z,x = divmod(left,w)
            compare((x+lo[0],y+lo[1],z+lo[2]),palette[k])
        require(n+1==total,"incomplete volume")
    require(type(version) is int and version>0,"missing data_version")
    if "Regions" in root:
        require(int(root["Version"])==6 and len(root["Regions"])==1 and
                int(root["MinecraftDataVersion"])==version,"wrong version or region count")
        region = next(iter(root["Regions"].values()))
        require(number(region["Size"])==size and number(region["Position"])==(0,0,0),
                "wrong region bounds")
        pal = list(map(decode_state,region["BlockStatePalette"]))
        require(pal[0]==AIR,"first palette entry must be air")
        decode_dense(pal,unpack_ids(region["BlockStates"],max(2,(len(pal)-1).bit_length()),total,False))
    elif "Schematic" in root:
        a = root["Schematic"]
        require(int(a["Version"])==3 and int(a["DataVersion"])==version and
                tuple(a[k] for k in ("Width","Height","Length"))==size and
                tuple(a["Offset"])==(0,0,0),"wrong Sponge header")
        pal = {int(i):state(str(name)) for name,i in a["Blocks"]["Palette"].items()}
        def varints():
            value = shift = 0
            for byte in a["Blocks"]["Data"].tobytes():
                value |= (byte&127)<<shift
                if byte&128:
                    shift += 7
                    require(shift<=28,"invalid palette index")
                else:
                    yield value
                    value = shift = 0
            require(shift==0,"incomplete palette index")
        decode_dense(pal,varints())
    else:
        require(tuple(root["size"])==size and int(root["DataVersion"])==version,
                "wrong structure header")
        pal = list(map(decode_state,root["palette"]))
        seen = set()
        for row in root["blocks"]:
            p = tuple(a+int(b) for a,b in zip(lo,row["pos"]))
            idx = int(row["state"])
            require(p in blocks and p not in seen and 0<=idx<len(pal),f"bad block at {p}")
            compare(p,pal[idx])
            seen.add(p)
        require(len(seen)==len(blocks),"incomplete structure")
    return {"verified":str(path),"size":size,"explicit":len(blocks)}
