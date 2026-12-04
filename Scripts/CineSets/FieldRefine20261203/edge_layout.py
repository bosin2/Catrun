"""One sparse5–10cm near-edge addition, preserving all first-candidate geometry."""
import math,random,sys
from pathlib import Path
if __name__=='__main__':
    from types import SimpleNamespace
    sys.modules.setdefault('unreal',SimpleNamespace(GeometryScript_List=None))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import layout as base

def build():
    meshes,prior=base.build_all();m=meshes['near'];start=len(m.v);rng=random.Random(30303)
    # Conservative paw exclusion encompasses all four feet and15cm clearance.
    # All vertices, including leaning tips, stay outside each guarded eye lane.
    def allowed(x,y):
        return (math.hypot(x,y)>32 and not base.excluded(x,y)
          and all(base.segment_distance(x,y,a,b)>17 for a,b in base.SIGHTLINES))
    for i in range(-21,22):
        for j in range(-14,15):
            x=(i+rng.uniform(-.4,.4))*8;y=(j+rng.uniform(-.4,.4))*8
            ellipse=math.hypot((x+18)/108,(y+3)/75)
            irregular=ellipse+.10*(base.vnoise(x/32,y/32,921)-.5)
            if not .62<irregular<1.8 or not allowed(x,y):continue
            if rng.random()>.24+.30*base.smooth(.7,1.4,irregular):continue
            for _ in range(rng.randint(2,4)):
                bx=x+rng.uniform(-2,2);by=y+rng.uniform(-2,2)
                h=rng.uniform(5,7)+3*base.smooth(.7,1.7,irregular)
                yaw=rng.uniform(-math.pi,math.pi);lean=.08
                if not all(allowed(bx+dx,by+dy) for dx,dy in ((-1,-1),(-1,1),(1,-1),(1,1),(h*lean*math.cos(yaw),h*lean*math.sin(yaw)))):continue
                base.blade(m,bx,by,h,.55,yaw,lean,rng.uniform(.20,.65),rng.uniform(0,.1))
    added=(len(m.v)-start)//5
    assert 100<added<2000, added
    for x,y,z in m.v[start:]:assert allowed(x,y)
    for i in range(start,len(m.v),5):assert 5<=m.v[i+4][2]-m.v[i][2]<=10
    base.validate_mesh(m,True)
    total=sum(len(x.t) for x in meshes.values())
    assert total<.45*sum(prior['original_grass_triangles'].values())
    return m,dict(added_blades=added,added_triangles=added*3,near_triangles=len(m.t),
       total_refinement_triangles=total,prior_refinement_triangles=117978,
       original_grass_triangles=277660,retained_reduction_fraction=1-total/277660,
       paw_exclusion_radius_cm=32,eye_lane_min_distance_cm=17,height_cm=[5,10])

if __name__=='__main__':
    import json
    print(json.dumps(build()[1],indent=2))
