"""Read selected modern Java chunks without opening the world for writing."""
import gzip, io, json, zlib
from collections import Counter
from geometry import AIR, require
from formats import reader, unpack_ids

def chunk(folder,cx,cz):
    file = folder/f"r.{cx//32}.{cz//32}.mca"
    if not file.is_file():
        return None
    with file.open("rb") as f:
        f.seek(4*((cx%32)+(cz%32)*32))
        data = f.read(4)
        require(len(data)==4,"short region header")
        sector = int.from_bytes(data[:3],"big")
        if not sector:
            return None
        require(sector>=2 and data[3],"bad chunk offset")
        f.seek(4096*sector)
        header = f.read(5)
        require(len(header)==5,"short chunk header")
        size = int.from_bytes(header[:4],"big")
        require(1<=size<=4096*data[3]-4,"bad chunk length")
        method = header[4]
        require(method in (1,2,3),"external or unsupported chunk compression")
        raw = f.read(size-1)
        require(len(raw)==size-1,"short chunk")
    if method==1:
        raw = gzip.decompress(raw)
    if method==2:
        raw = zlib.decompress(raw)
    root = reader().File.parse(io.BytesIO(raw))
    require((int(root["xPos"]),int(root["zPos"]))==(cx,cz),"chunk coordinates disagree")
    require("sections" in root,"expected modern Java section layout")
    return root

def survey(folder,box,ignored):
    require(folder.is_dir(),"supply the dimension's region directory")
    x0,z0,x1,z1 = box
    require(x0<x1 and z0<z1 and (x1-x0)*(z1-z0)<=1048576,"split survey into smaller areas")
    ignore = {AIR,"minecraft:void_air","minecraft:cave_air",*ignored}
    surface = {}
    missing = []
    versions = set()
    for cx in range(x0//16,(x1-1)//16+1):
        for cz in range(z0//16,(z1-1)//16+1):
            data = chunk(folder,cx,cz)
            if data is None or str(data.get("Status","")).split(":")[-1]!="full":
                missing.append([cx,cz])
                continue
            versions.add(int(data["DataVersion"]))
            for layer in sorted(data["sections"],key=lambda s:-int(s["Y"])):
                block = layer.get("block_states")
                if not block:
                    continue
                names = [str(t["Name"]) for t in block["palette"]]
                if all(name in ignore for name in names):
                    continue
                indexes = ([0]*4096 if len(names)==1 else list(unpack_ids(
                    block["data"],max(4,(len(names)-1).bit_length()),4096,True)))
                for x in range(max(x0,16*cx),min(x1,16*cx+16)):
                    for z in range(max(z0,16*cz),min(z1,16*cz+16)):
                        if (x,z) in surface:
                            continue
                        for j in reversed(range(16)):
                            name = names[indexes[256*j+(z%16)*16+x%16]]
                            if name not in ignore:
                                surface[x,z] = (16*int(layer["Y"])+j,name)
                                break
    heights = sorted(y for y,name in surface.values())
    return dict(box=box,versions=sorted(versions),missing_chunks=missing,
                unknown=(x1-x0)*(z1-z0)-len(surface),ignored=sorted(ignore),
                range=[heights[0],heights[-1]] if heights else None,
                median=heights[len(heights)//2] if heights else None,
                materials=dict(Counter(name for y,name in surface.values())),
                columns=[[x,z,y,name] for (x,z),(y,name) in sorted(surface.items())])

def compare_site(path,blocks):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    surface = {(x,z):(y,name) for x,z,y,name in data["columns"]}
    bottoms = {}
    for (x,y,z),name in blocks.items():
        if name!=AIR:
            bottoms[x,z] = min(y,bottoms.get((x,z),y))
    counts = Counter()
    positions = {}
    for key,y in bottoms.items():
        offset = y-surface[key][0]-1 if key in surface else None
        label = "unknown" if offset is None else "gap" if offset>0 else "cut" if offset<0 else "contact"
        counts[label] += 1
        positions.setdefault(label,[key[0],y,key[1],offset])
    return {"footprint":len(bottoms),"counts":dict(counts),"first_xyz_delta":positions}
