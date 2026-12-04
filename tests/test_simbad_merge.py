import contextlib,importlib.util,io,json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
PIPELINE=Path(__file__).resolve().parents[1]/'pipeline'
sys.path.insert(0,str(PIPELINE))
from simbad_source import REQUIRED

class SimbadMergeTests(unittest.TestCase):
    def test_high_unknown_redshift_and_duplicate_primary_identifier(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'simbad-query.adql').write_text("SELECT * WHERE b.otype='SN*'")
            original={'name':'SDSS-II SN 12868','aliases':['SDSS-II SN 12868'],'ra':322.418,'dec':-.027444,'redshift':.5}
            (root/'nearby-supernovae.json').write_text(json.dumps([original]))
            rows=[{'main_id':'SDSS-II SN 12868','ra':322.418333,'dec':-.027444,'rvz_redshift':.5},
                  {'main_id':'SN 1999gu','ra':53.250625,'dec':-27.861139,'rvz_redshift':.147},
                  {'main_id':'SN 2000aa','ra':23,'dec':12,'rvz_redshift':None}]
            keys=sorted(REQUIRED)
            (root/'simbad-nearby.json').write_text(json.dumps({'metadata':[{'name':k} for k in keys],
                'data':[[{**r,'otype':'SN*','ids':r['main_id']}.get(k) for k in keys] for r in rows]}))
            (root/'all-jwst-mast.json').write_text('{"data":[]}');(root/'matches.json').write_text('{}')
            with patch.dict(os.environ,{'ECHO_WORK_DIR':d}),contextlib.redirect_stdout(io.StringIO()):
                spec=importlib.util.spec_from_file_location('simbad_under_test',PIPELINE/'merge_simbad.py')
                module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.main()
            result=json.loads((root/'nearby-current.json').read_text())
            self.assertEqual(len(result),3)
            self.assertEqual(result[0],original)
            self.assertEqual(result[1]['redshift'],.147)
            self.assertIsNone(result[2]['redshift'])
            self.assertEqual(len(json.loads((root/'simbad-merge-conflicts.json').read_text())),1)

if __name__=='__main__':unittest.main()
