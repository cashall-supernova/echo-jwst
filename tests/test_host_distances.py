import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from host_distances import apply_host_evidence,audit_unknown

class HostDistances(unittest.TestCase):
 def test_reviewed_host_distance_keeps_tns_redshift_blank(self):
  with tempfile.TemporaryDirectory() as root:
   row={'name':'SN2020acli','ra':13.787152,'dec':-37.738846,'redshift':None,'hosts':[]}
   apply_host_evidence([row],root)
   self.assertIsNone(row['redshift'])
   self.assertEqual(row['distance_evidence']['distanceMpc'],1.88)
   self.assertEqual(len(row['distance_evidence']['references']),2)
   self.assertIn('nova',row['classification_note'])
   row['ra']+=.01;apply_host_evidence([row],root)
   self.assertNotIn('distance_evidence',row)
 def test_reported_host_redshift_requires_name_and_coordinate_agreement(self):
  with tempfile.TemporaryDirectory() as root:
   metadata={'SNtest':{'status':'ok','host':'NGC 123','hostRedshift':.01,'ra':10,'dec':20,'sourceUrl':'https://www.wis-tns.org/object/test','checkedAt':'2026-11-30'}}
   Path(root,'tns-host-metadata.json').write_text(json.dumps(metadata))
   row={'name':'SNtest','ra':10,'dec':20,'redshift':None,'hosts':[]}
   apply_host_evidence([row],root,{'hosts':{},'objects':{}})
   self.assertEqual(row['distance_evidence']['redshift'],.01)
   self.assertIsNone(row['redshift'])
   for invalid in ['', 'Unknown', '2017-01-04.6566313']:
    metadata['SNtest']['host']=invalid;Path(root,'tns-host-metadata.json').write_text(json.dumps(metadata))
    apply_host_evidence([row],root,{'hosts':{},'objects':{}})
    self.assertNotIn('distance_evidence',row)
 def test_unknown_audit_retains_unresolved_and_counts_pixel_results(self):
  objects=[{'name':'SNtest','type':'II','source':'TNS','z':None,'observations':[{'status':'outside'}]},
   {'name':'SNhost','type':'II','source':'TNS','z':None,'distanceEvidence':{'distanceMpc':1.88},'observations':[{'status':'ready'}]},
   {'name':'SNknown','type':'II','source':'TNS','z':.01,'observations':[]}]
  audit=audit_unknown({'updatedAt':'2026-11-30','objects':objects})
  self.assertEqual((audit['total'],audit['unresolved'],audit['nearbyByHost']),(2,1,1))
  self.assertEqual((audit['withPublicImaging'],audit['withUsableStamps']),(2,1))

if __name__=='__main__':unittest.main()
