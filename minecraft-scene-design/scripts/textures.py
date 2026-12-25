"""Local vanilla model reader and orthographic textured rasterizer."""
import io, json, math, zipfile
from geometry import AIR, bounds, require
from lighting import properties, sample, optics

# Face center normal, image-right and image-down in model coordinates.
AXES={"up":((0,1,0),(1,0,0),(0,0,1)),"down":((0,-1,0),(1,0,0),(0,0,-1)),
      "north":((0,0,-1),(-1,0,0),(0,-1,0)),"south":((0,0,1),(1,0,0),(0,-1,0)),
      "west":((-1,0,0),(0,0,1),(0,-1,0)),"east":((1,0,0),(0,0,-1),(0,-1,0))}

def matches(query,props):
    for key,value in query.items():
        if key in ("AND","OR"):
            if not (all if key=="AND" else any)(matches(c,props) for c in value):
                return False
        elif props.get(key) not in str(value).split("|"):
            return False
    return True

def rotation(axis,angle):
    import numpy as np
    m=np.eye(3)
    a=math.radians(angle)
    i=("xyz".index(axis)+1)%3
    j=(i+1)%3
    m[i,i]=m[j,j]=math.cos(a)
    m[i,j],m[j,i]=-math.sin(a),math.sin(a)
    return m

class Library:
    def __init__(self,jar,strict=False):
        self.strict=strict
        self.defaults=set()
        self.jar=jar
        self.warnings=set()
        self.textures={}
        self.meshes={}
        self.models={}

    def json(self,category,key):
        name=key.removeprefix("minecraft:")
        return json.loads(self.jar.read(f"assets/minecraft/{category}/{name}.json"))

    def model(self,key,depth=0):
        require(depth<32,"model inheritance too deep")
        if key not in self.models:
            obj=self.json("models",key)
            parent=obj.get("parent")
            elements,slots=self.model(parent,depth+1) if parent and "builtin/" not in parent else ([],{})
            self.models[key]=obj.get("elements",elements),{**slots,**obj.get("textures",{})}
        return self.models[key]

    def texture(self,key,tint):
        import numpy as np
        from PIL import Image
        label=key,tint
        if label not in self.textures:
            path=key.removeprefix("minecraft:")
            try:
                raw=self.jar.read("assets/minecraft/textures/"+path+".png")
                img=Image.open(io.BytesIO(raw)).convert("RGBA")
                w,h=img.size
                a=np.array(img.crop((0,0,w,min(w,h))))
            except KeyError:
                require(not self.strict,"missing vanilla texture "+key)
                self.warnings.add("texture "+key)
                a=np.array([[[210,30,155,255],[48,28,48,255]],[[48,28,48,255],[210,30,155,255]]],dtype=np.uint8)
            if tint and not self.strict:
                a[:,:,:3]=(a[:,:,:3]*np.array(tint)).astype(np.uint8)
            self.textures[label]=a
        return self.textures[label]

    def mesh(self,name):
        import numpy as np
        if name in self.meshes:
            return self.meshes[name]
        key,p=properties(name)
        result=[]
        try:
            definition=self.json("blockstates",key)
            if self.strict:
                defaults={}
                if key.endswith(("_log","_wood","_froglight","_stem","_hyphae","_pillar","_chain")) or key in ("chain","basalt","polished_basalt","hay_block","bone_block"):
                    defaults["axis"]="y"
                if key in ("grass_block","mycelium","podzol"):
                    defaults["snowy"]="false"
                if key=="barrel":
                    defaults.update(open="false",facing="north")
                if key=="chiseled_bookshelf":
                    defaults.update({f"slot_{i}_occupied":"false" for i in range(6)})
                for k,v in defaults.items():
                    if k not in p:
                        self.defaults.add(f"{key}.{k}={v}")
                        p[k]=v
                def validate(query):
                    for k,val in query.items():
                        if k in ("AND","OR"):
                            for sub in val:
                                validate(sub)
                        else:
                            require(k in p,f"missing multipart property {k} for {name}")
                for part in definition.get("multipart",[]):
                    validate(part.get("when",{}))
            choices=[]
            if "variants" in definition:
                for q,item in definition["variants"].items():
                    query=dict(s.split("=") for s in q.split(",") if s)
                    if matches(query,p):
                        choices=[item]
                        break
                if not choices:
                    require(not self.strict,"missing or invalid block state: "+name)
                    self.warnings.add("incomplete variant "+name)
                    choices=[next(iter(definition["variants"].values()))]
            for part in definition.get("multipart",[]):
                if matches(part.get("when",{}),p):
                    choices.append(part["apply"])
            for choice in choices:
                item=choice[0] if isinstance(choice,list) else choice
                elements,slots=self.model(item["model"])
                turn=rotation("y",-item.get("y",0))@rotation("x",-item.get("x",0))
                for part in elements:
                    a,b=np.array(part["from"]),np.array(part["to"])
                    half=(b-a)/2
                    for side,face in part["faces"].items():
                        normal,u,v=map(np.array,AXES[side])
                        center=(a+b)/2+normal*half
                        right,down=u*half,v*half
                        verts=np.array([center-right-down,center+right-down,center-right+down])
                        start=[8+(verts[0]-8)@u,8+(verts[0]-8)@v]
                        uv=face.get("uv",start+[start[0]+2*right@u,start[1]+2*down@v])
                        rot=part.get("rotation")
                        if rot:
                            axis=rot["axis"]
                            matrix=rotation(axis,rot["angle"])
                            pivot=np.array(rot["origin"])
                            offset=verts-pivot
                            if rot.get("rescale"):
                                for i,k in enumerate("xyz"):
                                    if k!=axis:
                                        offset[:,i]/=math.cos(math.radians(rot["angle"]))
                            verts=offset@matrix.T+pivot
                            normal=matrix@normal
                        normal=turn@normal
                        verts=((verts-8)@turn.T)/16
                        ref=face["texture"]
                        for _ in range(20):
                            if not ref.startswith("#"):
                                break
                            ref=slots[ref[1:]]
                        tint=None
                        if "tintindex" in face:
                            tint=(.443,.655,.302) if "leaves" in key else (.569,.741,.349)
                            if key in ("cherry_leaves","azalea_leaves","flowering_azalea_leaves"):
                                tint=None
                            elif key=="birch_leaves":
                                tint=(128/255,167/255,85/255)
                            elif key=="spruce_leaves":
                                tint=(97/255,153/255,97/255)
                            elif key=="lily_pad":
                                tint=(.125,.502,.188)
                        image=self.texture(ref,tint)
                        angle=face.get("rotation",0)//90
                        if item.get("uvlock") and not rot:
                            desired=next(d for n,d,_ in AXES.values() if np.dot(n,normal)>.999)
                            angle+=int(np.argmax([np.dot(turn@k,desired) for k in (u,v,-u,-v)]))
                        result.append((verts,normal,image,uv,angle%4))
        except (KeyError,StopIteration):
            require(not self.strict,"missing model or texture binding: "+name)
            self.warnings.add("model "+name)
        if not result and key not in ("light","barrier","structure_void"):
            if self.strict:
                require(key in ("water","lava") and p.get("level","0")=="0","unsupported special model: "+name)
            else:
                self.warnings.add("cube proxy "+name)
            ref="block/"+key+("_still" if key in ("water","lava") else "")
            image=self.texture(ref,(63/255,118/255,228/255) if key=="water" else None)
            for n,u,v in AXES.values():
                n,u,v=map(np.array,(n,u,v))
                verts=np.array([n-u-v,n+u-v,n-u+v])*.5
                if self.strict:
                    verts[:,1]=(verts[:,1]+.5)*8/9-.5
                result.append((verts,n,image,[0,0,16,16],0))
        self.meshes[name]=result
        return result

def render(blocks,field,client,yaw=37,pitch=28,pixels=1200,sun=15,cut=None):
    import numpy as np
    from PIL import Image
    require(128<=pixels<=4096 and 0<=sun<=15 and -90<=pitch<=90,"invalid render options")
    a,b=map(math.radians,(yaw,pitch))
    eye=np.array([math.sin(a)*math.cos(b),math.sin(b),math.cos(a)*math.cos(b)])
    horizontal=np.array([math.cos(a),0,-math.sin(a)])
    camera=np.stack([horizontal,np.cross(horizontal,eye),eye])
    lo,size=bounds(blocks)
    origin=np.array(lo)+(np.array(size)-1)/2
    box=np.abs(camera)@np.array(size)
    scale=(pixels-32)/max(box[:2])
    w,h=map(int,np.ceil(box[:2]*scale)+32)
    rgb=np.empty((h,w,3),dtype=np.uint8)
    rgb[:]=np.linspace([29,43,59],[66,85,95],h)[:,None,:]
    depth=np.full((h,w),-np.inf,dtype=np.float32)
    count=0
    translucent=[]
    def raster(poly,image,uv,angle,brightness,blend):
        nonlocal count
        pa,pb,pc=poly
        u,v=pb-pa,pc-pa
        det=u[0]*v[1]-v[0]*u[1]
        if abs(det)<1e-7:
            return
        x0,y0=np.maximum(0,np.floor(pa[:2]+np.minimum(0,u[:2])+np.minimum(0,v[:2])).astype(int))
        x1,y1=np.minimum((w,h),np.ceil(pa[:2]+np.maximum(0,u[:2])+np.maximum(0,v[:2])).astype(int))
        if x0>=x1 or y0>=y1:
            return
        yi,xi=np.ogrid[y0:y1,x0:x1]
        dx,dy=xi+.5-pa[0],yi+.5-pa[1]
        s,t=(dx*v[1]-dy*v[0])/det,(dy*u[0]-dx*u[1])/det
        z=pa[2]+u[2]*s+v[2]*t
        region=depth[y0:y1,x0:x1]
        ok=(s>=-1e-7)&(s<=1.0000001)&(t>=-1e-7)&(t<=1.0000001)&(z>=region-1e-5)
        if not ok.any():
            return
        for i in range(angle):
            s,t=t,1-s
        a,b,c,d=uv
        tx=np.floor((a+(c-a)*s)*image.shape[1]/16).astype(int).clip(0,image.shape[1]-1)
        ty=np.floor((b+(d-b)*t)*image.shape[0]/16).astype(int).clip(0,image.shape[0]-1)
        tex=image[ty,tx]
        ok &= tex[:,:,3]>0
        dest=rgb[y0:y1,x0:x1]
        alpha=tex[ok,3:4]/255
        dest[ok]=np.clip(tex[ok,:3]*brightness*alpha+dest[ok]*(1-alpha),0,255)
        if not blend:
            region[ok]=z[ok]
        count+=1
    with zipfile.ZipFile(client) as jar:
        lib=Library(jar)
        opaque={name:optics(name)[0]==15 for name in set(blocks.values())}
        for p,name in blocks.items():
            if name==AIR or (cut is not None and p[1]>cut):
                continue
            center=camera@(np.array(p)-origin)
            emitted=sample(field,p)[1]
            for verts,n,image,uv,angle in lib.mesh(name):
                if n@eye<1e-7:
                    continue
                step=np.rint(n).astype(int)
                q=tuple(int(a+i) for a,i in zip(p,step))
                other=blocks.get(q,AIR) if cut is None or q[1]<=cut else AIR
                outer=(verts[0]@n>=.4999 and np.abs(step).sum()==1)
                if outer and (opaque.get(other,False) or ("glass" in name and other==name)):
                    continue
                sky,glow=sample(field,q if outer else p)
                shade=.79+.21*n[1]-.13*abs(n[0])
                power=max(glow,emitted)
                direct=sky*sun/225
                lamp=power/15
                light=.13+.87*np.maximum(direct*np.array([.95,.98,1]),lamp*np.array([1,.84,.64]))
                brightness=light*(1 if optics(name)[1] else shade)
                poly=verts@camera.T+center
                poly[:,:2]=poly[:,:2]*scale+[w/2,h/2]
                if "glass" in name or "water" in name:
                    translucent.append((poly,image,uv,angle,brightness))
                else:
                    raster(poly,image,uv,angle,brightness,False)
        for args in sorted(translucent,key=lambda item:item[0][:,2].mean()):
            raster(*args,True)
        buf=io.BytesIO()
        Image.fromarray(rgb).save(buf,format="PNG")
        return buf.getvalue(),dict(faces=count,textures=len(lib.textures),warnings=sorted(lib.warnings),
                                   camera=[yaw,pitch],sun=sun,cut=cut)

def web_assets(jar,states):
    """Compile validated model faces and an RGBA atlas for local WebGL use."""
    import base64, hashlib
    import numpy as np
    lib=Library(jar,strict=True)
    shapes=[]
    index={}
    for name in states:
        faces=[]
        opaque=set()
        key,props=properties(name)
        require(props.get("waterlogged")!="true","waterlogged models unsupported: "+name)
        for verts,n,image,uv,angle in lib.mesh(name):
            tid=index.setdefault(id(image),len(index))
            a,b,c=verts+.5
            quad=np.array([a,b,c,b+c-a])
            normal=np.rint(n).astype(int)
            outer=np.allclose(normal,n) and np.isclose((verts[0]@n),.5)
            if outer and image[:,:,3].min()==255 and np.isclose(np.linalg.norm(np.cross(b-a,c-a)),1):
                opaque.add(tuple(normal))
            faces.append([quad.round(7).tolist(),n.round(7).tolist(),tid,list(map(float,uv)),int(angle),bool(outer)])
        shapes.append(dict(name=name,faces=faces,full=len(opaque)==6,emission=optics(name)[1]))
    require(not lib.warnings,"unresolved models: "+", ".join(sorted(lib.warnings)))
    require(index,"no textured faces found")
    stride=max(max(a.shape[:2]) for a in lib.textures.values())
    side=math.ceil(math.sqrt(len(index)))
    require(side*stride<=4096,"texture atlas too large, split selection")
    atlas=np.zeros((side*stride,side*stride,4),dtype=np.uint8)
    slots=[None]*len(index)
    for (path,tint),a in lib.textures.items():
        i=index[id(a)]
        x,y=i%side*stride,i//side*stride
        h,w=a.shape[:2]
        atlas[y:y+h,x:x+w]=a
        slots[i]=[x,y,w,h,tint or (1,1,1),path]
    raw=atlas.tobytes()
    details=dict(states=len(states),textures=len(slots),unresolved=0,
                 atlas_sha256=hashlib.sha256(raw).hexdigest(),defaults=sorted(lib.defaults),
                 resources=sorted({s[-1] for s in slots}))
    return shapes,dict(side=side*stride,slots=slots,rgba=base64.b64encode(raw).decode("ascii")),details

