"""Regression checks using only the repository's synthetic geometry."""
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
import editable
import generic
import rigexport
from engine import Rig, evaluate
from sampler import refine_rotations, sample


class MotionTests(unittest.TestCase):
    def test_long_reach(self):
        from geometry import reach_fit
        from controls import schema
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'reach.inx'
            generic.fixture(src,'PNG')
            rig=Rig(src)
            for row in rig.params['Comet Tail']['bindings'][0]['values']:
                for shape in row:
                    for point in shape:
                        point[0]*=14
                        point[1]=0
            axes,index=schema(rig,{})
            base,slices,groups=sample(rig)
            from geometry import ordered
            v=base[53][0]
            changes={name:ordered(data[:,slices[53]]-v,index[name],axes) for name,data in groups.items()}
            lo,span,ny,nx,forms,error=reach_fit(rig,53,v,changes,'Comet Tail',None,'Lift',axes,index,1.)
            self.assertGreater(span[0],1000)
            self.assertLess(error,.01)
            for x in (0,1,-1):
                pose={'Comet Tail':[x,0]}
                points=evaluate(rig,pose)[53][0]
                target=evaluate(rig,dict(pose,Lift=1))[53][0]
                uv=(points-lo)/span*[nx,ny]
                ix,iy=np.floor(uv).astype(int).T
                fx,fy=uv.T-[ix,iy]
                field=(forms[-1]-forms[0]).reshape(ny+1,nx+1,2)
                motion=sum(field[iy+j,ix+i]*weight[:,None] for i,j,weight in
                           [(0,0,(1-fx)*(1-fy)),(1,0,fx*(1-fy)),(0,1,(1-fx)*fy),(1,1,fx*fy)])
                np.testing.assert_allclose(points+motion,target,atol=.05)

    def test_rotation_arc(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/'arc.inx'
            generic.fixture(file,'PNG')
            rig=Rig(file)
            rig.params['Spin']=dict(rig.params['Fade'],name='Spin',uuid=96,bindings=[
                dict(node=53,param_name='transform.r.z',values=[[0.],[math.tau]],interpolate_mode='Linear')])
            samples=sample(rig)
            middle=evaluate(rig,{'Spin':.5})[53][0]
            extra=refine_rotations(rig,samples)
            self.assertGreater(extra['Spin'],10)
            frames=samples[2]['Spin'][:,samples[1][53]]
            np.testing.assert_allclose(frames[len(frames)//2],middle,atol=.001)
            np.testing.assert_allclose(frames[0],frames[-1],atol=.001)

    def test_physics_parity(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'motion.inx'
            generic.fixture(src,'PNG')
            rig=Rig(src)
            for i,target in enumerate([70,70,999]):
                rig.nodes[700+i]=dict(uuid=700+i,type='SimplePhysics',param=target,output_scale=[.4,-.8])
            dest=Path(d)/'Export'
            config={'axes':{'Lift':{'id':'ParamBodyAngleY'}}}
            with patch.object(rigexport,'Rig',return_value=rig),patch.object(editable,'save',wraps=editable.save) as save:
                report=rigexport.run(src,dest,config,editable=True)
            self.assertEqual(len(report['skippedPhysics']),2)
            self.assertEqual(report['editable']['physicsGroups'],1)
            ph=json.loads(next(dest.glob('*.physics3.json')).read_text())
            self.assertEqual(ph['Meta']['VertexCount'],3)
            group=ph['PhysicsSettings'][0]
            self.assertEqual([o['VertexIndex'] for o in group['Output']],[1,2])
            self.assertEqual([o['Reflect'] for o in group['Output']],[False,True])
            self.assertEqual(group['Input'][0]['Type'],'X')
            xml=save.call_args.args[1]
            self.assertIn(b'<?version CModelSource:14?>',xml)
            root=ET.fromstring(xml)
            self.assertEqual(len(root.findall('.//CPhysicsVertex')),3)
            outputs=root.findall('.//CPhysicsOutput')
            self.assertEqual(len(outputs),2)
            for output,item in zip(outputs,group['Output']):
                self.assertEqual(float(output.find("./f[@xs.n='angleScale']").text),item['Scale'])
                self.assertEqual(int(output.find("./i[@xs.n='vertexIndex']").text),item['VertexIndex'])
