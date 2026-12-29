"""Synthetic regression cases. No model files or user settings are needed."""
import json
import math
from pathlib import Path
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
import generic
import bindings
import bridge
from controls import schema, semantic
from engine import Rig, evaluate
from geometry import JointPoses


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name)/'sample.inx'
        generic.fixture(self.file, 'PNG')

    def test_nested_folders(self):
        data = self.file.read_bytes()
        end = 12+int.from_bytes(data[8:12], 'big')
        obj = json.loads(data[12:end])
        items = obj['param']
        obj['param'] = [dict(groupUUID=20, children=[items[0],
                        dict(groupUUID=21, children=items[1:])])]
        body = json.dumps(obj).encode()
        self.file.write_bytes(data[:8]+generic.u(len(body))+body+data[end:])
        self.assertEqual(list(Rig(self.file).params), ['Comet Tail','Fade','Lift'])

    def test_transform_cross_term(self):
        r = Rig(self.file)
        r.params['Scale'] = dict(r.params['Fade'], name='Scale', uuid=98,
            bindings=[dict(node=900,param_name='transform.s.x',values=[[1.],[2.]])])
        axes, index = schema(r,{})
        joint = JointPoses(r,53,axes,index,{'Comet Tail','Scale'},
                           {900:[('Scale',r.params['Scale']['bindings'][0])],810:[],53:[]})
        got = joint.lookup([('Comet Tail',5),('Scale',1)])
        def pos(**pose):
            return evaluate(r,pose)[53][0]
        want = pos(**{'Comet Tail':[1,0],'Scale':1})
        np.testing.assert_allclose(got,want)
        self.assertGreater(np.max(abs(got-pos(Scale=1)-pos(**{'Comet Tail':[1,0]})+pos())),30)
        self.assertIsNone(joint.lookup([('Comet Tail',4),('Scale',1)]))

    def test_semantics(self):
        self.assertEqual(semantic('Head XY',2),('ParamAngleX','ParamAngleY'))
        self.assertEqual(semantic('head tilt',1),['ParamAngleZ'])
        self.assertEqual(semantic('Eye :: Right :: open',1),['ParamEyeROpen'])
        self.assertEqual(semantic('Left Eye XY',2),['ParamEyeBallLX','ParamEyeBallLY'])

    def test_bone(self):
        def osc(s):
            raw = s.encode()+bytes(1)
            return raw+bytes(-len(raw)%4)
        head = osc('/VMC/Ext/Bone/Pos')+osc(',sfffffff')+osc('Head')
        for i,key in enumerate(('Pitch','Yaw','Roll')):
            xyz = [0.,0.,0.]
            xyz[i] = math.sin(math.pi/12)
            msg = head+struct.pack('>7f',0,0,0,*xyz,math.cos(math.pi/12))
            self.assertAlmostEqual(dict(bridge.parse_osc(msg))['@VMC.Head.'+key],30,places=4)
            self.assertFalse(list(bridge.parse_osc(msg[:-2])))

    def config(self,independent):
        rig = SimpleNamespace(path=self.file,params={})
        data, axes = [], []
        for i in range(140):
            name = 'Test'+str(i)
            rig.params[name] = {'uuid':i}
            axes.append(dict(source=name,label=name,id='Param'+name,axis=0,min=0,max=1,
                             default=0,sourceKeys=[0,1],targetKeys=[0,1]))
            data.append(dict(name=name,sourceType='Blendshape',sourceName='sig'+str(i%independent),
                             param=i,bindingType='RatioBinding',inRange=[0,1],outRange=[0,1],
                             dampenLevel=i//70*10))
        vt = dict(FileReferences={'Model':'sample.model3.json'},ParameterSettings=[])
        with patch.object(bindings,'extensions',return_value={'bindings':data}):
            return bindings.build(rig,axes,vt),vt

    def test_share_and_register(self):
        cfg,vt = self.config(70)
        settings = vt['ParameterSettings']
        self.assertEqual(len(settings),140)
        self.assertEqual(settings[0]['Input'],settings[70]['Input'])
        self.assertNotEqual(settings[0]['Smoothing'],settings[70]['Smoothing'])
        self.file.write_text(json.dumps(cfg),encoding='utf8')
        cfg = bridge.load_config(self.file)
        calls = []
        bridge.Client.register(SimpleNamespace(call=lambda _,q:calls.append(q['parameterName'])),cfg)
        values = list(bindings.Engine(cfg).packet({'sig0':.7},0))
        self.assertEqual(len(calls),70)
        self.assertEqual(len(values),70)
        self.assertEqual(set(calls),{v['id'] for v in values})
        self.assertAlmostEqual(values[0]['value'],.7)
        cfg['rules']['ParamTest70']['inverse']=True
        self.file.write_text(json.dumps(cfg),encoding='utf8')
        with self.assertRaises(ValueError):
            bridge.load_config(self.file)

    def test_distinct_signals(self):
        with self.assertRaisesRegex(ValueError,'101 distinct'):
            self.config(101)
