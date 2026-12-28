"""Check generated project inputs before packing, with no personal models."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

import numpy as np
from PIL import Image

import editable
import generic
import rigexport


class EditorTests(unittest.TestCase):
    def test_project(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root/'tiny.inx'
            generic.fixture(src, 'PNG')
            dest = root/'Editor'
            with patch.object(editable, 'save', wraps=editable.save) as save:
                report = rigexport.run(src,dest,editable=True)
            path, xml, images = save.call_args.args
            project = dest/report['editable']['file']
            self.assertEqual(project.read_bytes()[:4],b'CAFF')
            self.assertEqual(len(images),2)
            for item in images:
                Image.open(io.BytesIO(item['content'])).verify()
            doc = ET.fromstring(xml)
            self.assertEqual(len(doc.findall('.//CParameterSource')),4)
            bounds = doc.findall(".//CRect[@xs.n='boundsOnImageDoc']")
            offsets = doc.findall(".//CAffine[@xs.n='_materialLocalToCanvasTransform']")
            self.assertEqual(len(offsets),2)
            for rect, affine in zip(bounds, offsets, strict=True):
                self.assertEqual([rect[0].text,rect[1].text],[affine.get('m02'),affine.get('m12')])
            self.assertEqual(doc.find(".//i[@xs.n='targetVersionNo']").text,'5000000')
            meshes = doc.findall('shared/CArtMeshSource')
            self.assertEqual(len(meshes),2)
            target = next(m for m in meshes if m.find(".//CDrawableId").get('idstr')=='Mesh53')
            self.assertEqual(len(target.find(".//*[@xs.n='clipGuidList']")),1)
            forms = target.findall('./carray_list/CArtMeshForm')
            self.assertEqual(len(forms),36)
            grids = doc.findall('shared/KeyformGridSource')
            grid = next(g for g in grids if len(g[0])==36)
            key = [int(k.text) for k in grid[0][1].findall('.//i')]
            self.assertEqual(key,[1,0,0,0])
            self.assertEqual({float(f.find(".//*[@xs.n='opacity']").text) for f in forms},{0,1})
            centers = [np.fromstring(f.find("./float-array").text,sep=' ').reshape(-1,2).mean(0)
                       for f in forms]
            np.testing.assert_allclose(np.ptp(centers,axis=0),[76,69],atol=.01)
            self.assertFalse(report['editable']['omittedBindings'])
            self.assertNotIn(str(root),xml.decode())
            runtime = root/'Runtime'
            rigexport.run(src,runtime)
            self.assertFalse((runtime/'Editable').exists())
            self.assertEqual(next(dest.glob('*.moc3')).read_bytes(),next(runtime.glob('*.moc3')).read_bytes())
            with self.assertRaises(FileExistsError):
                rigexport.run(src,dest,editable=True)

    def test_warp_overflow(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root/'warp.inp'
            generic.fixture(src,'TGA')
            original = rigexport.Rig
            def extra_axes(path):
                r = original(path)
                for j in range(4):
                    r.params['Offset'+str(j)] = dict(r.params['Lift'],name='Offset'+str(j),uuid=500+j)
                return r
            with patch.object(rigexport,'Rig',extra_axes), patch.object(editable,'save',wraps=editable.save) as save:
                info = rigexport.run(src,root/'Rig',editable=True)['editable']
            self.assertGreater(info['warpDeformers'],0)
            self.assertFalse(info['omittedBindings'])
            xml = ET.fromstring(save.call_args.args[1])
            for warp in xml.findall('shared/CWarpDeformerSource'):
                count = np.prod([1+int(warp.find(f"./i[@xs.n='{dim}']").text) for dim in ('col','row')])
                forms = warp.findall('./carray_list/CWarpDeformerForm')
                self.assertEqual(len(forms),2)
                for form in forms:
                    self.assertEqual(len(form.find('float-array').text.split()),2*count)
