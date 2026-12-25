"""Discrete sky and emissive channels. All arrays use X,Y,Z in that order."""
from geometry import AIR, bounds, require, state, xyz
import math

def properties(name):
    key,_,rest=name.partition("[")
    return key.split(":")[-1],dict(t.split("=") for t in rest[:-1].split(",") if t)

def emission(key,p):
    if key in ("sea_lantern","lantern","fire","glowstone","lava","jack_o_lantern","shroomlight",
               "beacon","conduit","end_portal","end_gateway","ochre_froglight","verdant_froglight",
               "pearlescent_froglight") or key.endswith("_copper_lantern"):
        return 15
    if key=="light":
        return int(p.get("level",15))
    if key=="respawn_anchor":
        return max(0,int(p.get("charges",0))*4-1)
    if key in ("torch","wall_torch","end_rod","cave_vines","cave_vines_plant"):
        return 14 if p.get("berries","true" if "vines" not in key else "false")=="true" else 0
    if key=="nether_portal":
        return 11
    if key.startswith("soul_") and key!="soul_campfire":
        return 10 if key in ("soul_wall_torch","soul_torch","soul_lantern","soul_fire") else 0
    if key in ("magma_block","glow_lichen","crying_obsidian","enchanting_table","brewing_stand",
               "brown_mushroom","dragon_egg","end_portal_frame"):
        return {"magma_block":3,"glow_lichen":7,"crying_obsidian":10,"enchanting_table":7}.get(key,1)
    if key=="sea_pickle":
        return 3*int(p.get("pickles",1))+3 if p.get("waterlogged","true")=="true" else 0
    if p.get("lit","true" if "campfire" in key or "redstone_torch" in key or key=="redstone_wall_torch" else "false")!="true":
        return 0
    if key.endswith("_bulb"):
        return next((n for s,n in (("oxidized",4),("weathered",8),("exposed",12)) if s in key),15)
    if key.endswith("candle") or key.endswith("candle_cake"):
        return 3*int(p.get("candles",1))
    return {"campfire":15,"soul_campfire":10,"redstone_lamp":15,"furnace":13,"smoker":13,
            "blast_furnace":13,"redstone_torch":7,"redstone_wall_torch":7,
            "redstone_ore":9,"deepslate_redstone_ore":9}.get(key,0)

def optics(name):
    key,p=properties(name)
    blocked=0
    if key in ("tinted_glass","sea_lantern","jack_o_lantern") or (key.endswith("_slab") and p.get("type")=="double"):
        loss=15
    elif key in ("water","ice","frosted_ice","bubble_column","cobweb","powder_snow") or key.endswith("_leaves"):
        loss=1
    elif key.endswith(("_stairs","_slab")):
        loss=0
        blocked=8 if p.get("half",p.get("type"))=="top" else 4
        if key.endswith("_stairs") and not p.get("shape","").startswith("outer"):
            blocked|={"west":1,"east":2,"north":16,"south":32}.get(p.get("facing"),0)
    elif key in ("air","cave_air","void_air","light","lava","chain","iron_bars","ladder","end_rod",
                 "sea_pickle","glow_lichen","grass","short_grass","tall_grass","vine","fire","soul_fire",
                 "poppy","allium","azure_bluet","dandelion","lily_pad","cornflower","blue_orchid","oxeye_daisy",
                 "lily_of_the_valley","wither_rose","sunflower","rose_bush","lilac","peony","grindstone",
                 "nether_portal","barrier","scaffolding","beacon","snow","lantern","conduit","chest",
                 "torch","campfire","flower_pot","redstone_wire","rail","slime_block","honey_block") or key.endswith(
                 ("glass","_tulip","_pane","_door","_trapdoor","_lantern","_candle","_carpet","_fence","_wall","_fence_gate",
                  "_torch","_chain","_sign","_sapling","_button","_pressure_plate","_campfire")) or key=="candle":
        loss=0
    else:
        loss=15
    return max(loss,int(p.get("waterlogged")=="true")),emission(key,p),blocked

def simulate(blocks,overrides=None):
    import numpy as np
    lo,size=bounds(blocks)
    shape=tuple(n+2 for n in size)
    require(math.prod(shape)<=12000000,"light volume too large, use a smaller selection")
    base=tuple(n-1 for n in lo)
    loss=np.zeros(shape,dtype=np.int8)
    glow=np.zeros_like(loss)
    mask=np.zeros_like(loss)
    lookup={state(k):v for k,v in (overrides or {}).items()}
    options={}
    for name in set(blocks.values()):
        a,b,c=optics(name)
        if name in lookup:
            a,b=lookup[name]
            c=0
        require(all(type(k) is int and 0<=k<=15 for k in (a,b)),"light values outside 0..15")
        options[name]=a,b,c
    for (x,y,z),name in blocks.items():
        pos=x-base[0],y-base[1],z-base[2]
        loss[pos],glow[pos],mask[pos]=options[name]
    direct=(loss==0)&((mask&12)==0)
    sky=np.logical_and.accumulate(direct[:,::-1,:],axis=1)[:,::-1,:].astype(np.int8)*15
    def spread(field):
        # Full-value sunlight above opaque edges is seeded before lateral diffusion.
        for step in range(15):
            updated=field.copy()
            for axis in range(3):
                for high in (0,1):
                    src=[slice(None)]*3
                    dst=src.copy()
                    src[axis]=slice(None,-1) if high else slice(1,None)
                    dst[axis]=slice(1,None) if high else slice(None,-1)
                    src,dst=tuple(src),tuple(dst)
                    edge=1<<(axis*2+high)
                    reverse=1<<(axis*2+1-high)
                    clear=((mask[src]&edge)==0)&((mask[dst]&reverse)==0)
                    candidate=field[src]-np.maximum(1,loss[dst])
                    np.maximum(updated[dst],candidate,out=updated[dst],where=clear)
            if np.array_equal(updated,field):
                break
            field=updated
        return field
    return base,spread(sky),spread(glow)

def sample(field,p):
    base,sky,glow=field
    key=tuple(n-a for n,a in zip(xyz(p),base))
    require(all(0<=c<d for c,d in zip(key,sky.shape)),"light probe outside volume")
    return [int(sky[key]),int(glow[key])]

def compare(field,measured):
    result={}
    for i,key in enumerate(("sky","block")):
        errors=[]
        count=0
        for x,y,z,s,b in measured:
            value=(s,b)[i]
            if value is None:
                continue
            count+=1
            calc=sample(field,(x,y,z))[i]
            if calc!=value:
                errors.append([x,y,z,calc,value])
        result[key]=dict(measured=count,matched=count-len(errors),first_errors=errors[:12])
    return result

def report(field,probes):
    base,sky,glow=field
    return dict(origin=base,shape=sky.shape,
                sky_histogram={i:int((sky[1:-1,1:-1,1:-1]==i).sum()) for i in range(16)},
                block_histogram={i:int((glow[1:-1,1:-1,1:-1]==i).sum()) for i in range(16)},
                xyz_sky_block=[[*p,*sample(field,p)] for p in probes])
