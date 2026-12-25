"""External-memory construction. Each cell belongs to exactly one signed tile."""
import hashlib, json, os, sqlite3, tempfile
from pathlib import Path
from geometry import bounds, inspect, placements, require
from formats import export, check_file, reader

class Store:
    def __init__(self,db,edge):
        self.db=db
        self.edge=edge
        self.names={}
        self.table=[]
        self.db.execute("""create table cells (
            a integer, b integer, c integer, n integer, id integer,
            primary key(b,c,a,n)) without rowid""")

    def locate(self,p):
        x,y,z=p
        k=self.edge
        return x//k,y//k,z//k,((y%k)*k+z%k)*k+x%k

    def expand(self,a,b,c,n):
        k=self.edge
        u,x=divmod(n,k)
        y,z=divmod(u,k)
        return a*k+x,b*k+y,c*k+z

    def populate(self,ops):
        def rows():
            for p,s in placements(ops):
                if s not in self.names:
                    self.names[s]=len(self.table)
                    self.table.append(s)
                yield (*self.locate(p),self.names[s])
        self.db.executemany("insert or replace into cells values (?,?,?,?,?)",rows())
        self.db.commit()
        require(self.table,"empty project")

    def get(self,p,default=None):
        row=self.db.execute("select id from cells where a=? and b=? and c=? and n=?",
                            self.locate(p)).fetchone()
        return default if not row else self.table[row[0]]

    def __iter__(self):
        for row in self.db.execute("select a,b,c,n from cells"):
            yield self.expand(*row)

    def values(self):
        for row in self.db.execute("select id from cells"):
            yield self.table[row[0]]

    def keys_in_order(self):
        return self.db.execute("select a,b,c,count(*) from cells group by b,c,a order by b,c,a")

    def tile(self,key):
        rows=self.db.execute("select n,id from cells where a=? and b=? and c=?",key)
        return {self.expand(*key,n):self.table[i] for n,i in rows}

def partition(spec,directory,edge,resume,stop):
    reader()
    require(1<=edge<=48 and (stop is None or stop>0),"edge must be 1..48, batch must be positive")
    version=spec["data_version"]
    require(type(version) is int and version>0,"set data_version")
    digest=hashlib.sha256(json.dumps([edge,spec],sort_keys=True,separators=(",",":")).encode()).hexdigest()
    marker=directory/"project.json"
    if resume:
        require(marker.is_file() and json.loads(marker.read_text("utf8"))["key"]==digest,
                "resume requires the original task and edge")
    else:
        directory.mkdir()
        marker.write_text(json.dumps(dict(key=digest,edge=edge,data_version=version)),encoding="utf8")
    initial=directory/"status.json"
    if resume and initial.exists():
        require(json.loads(initial.read_text("utf8"))["key"]==digest,"wrong progress file")
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        pending=Path(tmp)/"pending.json"
        pending.write_text(json.dumps(dict(key=digest,complete=False)),encoding="utf8")
        os.replace(pending,initial)
        db=sqlite3.connect(Path(tmp)/"construction.db")
        try:
            db.execute("pragma cache_size=-16384")
            db.execute("pragma temp_store=file")
            db.execute("pragma journal_mode=off")
            table=Store(db,edge)
            table.populate(spec["ops"])
            review=inspect(table,spec)
            if review["issues"]:
                print(json.dumps(review))
                return 1
            total=written=reused=0
            complete=True
            index=Path(tmp)/"tiles.jsonl"
            with index.open("w",encoding="utf8") as out:
                for a,b,c,count in table.keys_in_order():
                    key=(a,b,c)
                    name=f"part_{a}_{b}_{c}.nbt"
                    target=directory/name
                    if not target.exists() and stop and written>=stop:
                        complete=False
                        break
                    blocks=table.tile(key)
                    lo,size=bounds(blocks)
                    if target.exists():
                        require(resume and not target.is_symlink(),"unexpected tile "+name)
                        check_file(target,blocks,version,False)
                        reused+=1
                    else:
                        staged=Path(tmp)/name
                        staged.write_bytes(export(blocks,lo,size,version,False,False))
                        check_file(staged,blocks,version,False)
                        if os.name=="nt":
                            staged.rename(target)
                        else:
                            os.link(staged,target)
                            staged.unlink()
                        written+=1
                    total+=count
                    entry=dict(tile=key,origin=lo,size=size,cells=count,file=name,
                               sha256=hashlib.sha256(target.read_bytes()).hexdigest())
                    out.write(json.dumps(entry)+"\n")
            require(not complete or total==sum(review["materials"].values()),"volume discrepancy")
            info=dict(key=digest,complete=complete,written=written,reused=reused,verified_cells=total,
                      review=review)
            status=Path(tmp)/"status.json"
            status.write_text(json.dumps(info,indent=2),encoding="utf8")
            os.replace(index,directory/"tiles.jsonl")
            os.replace(status,directory/"status.json")
            print(json.dumps(info))
            return 0
        finally:
            db.close()

def load_tile(path):
    from formats import decode_state
    require(path.suffix.lower()==".nbt","expected partition NBT")
    root=reader().load(path)
    size=tuple(map(int,root["size"]))
    require(len(size)==3 and min(size)>0 and max(size)<=48,"tile too large")
    require(not root.get("entities"),"entity data unsupported")
    pal=[decode_state(entry) for entry in root["palette"]]
    ops=[]
    for row in root["blocks"]:
        pos=list(map(int,row["pos"]))
        require(len(pos)==3 and all(0<=v<n for v,n in zip(pos,size)) and "nbt" not in row,
                "expected plain tile cells")
        index=int(row["state"])
        require(0<=index<len(pal),"bad tile palette index")
        ops.append(["put",pal[index],pos])
    return dict(ops=ops,data_version=int(root["DataVersion"]))
