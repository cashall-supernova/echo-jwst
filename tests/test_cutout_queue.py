import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from cutout_queue import select_tasks,audit

def field(name,source='Open Supernova Catalog'):
    return {'name':name,'source':source,'observations':[
        {'id':name+str(i),'start':i,'status':'pending'} for i in range(3)]}

class CutoutQueueTests(unittest.TestCase):
    def test_budget_fairness_and_resume(self):
        s={'objects':[field('old'),field('tns','TNS')]}
        selected=select_tasks(s,3)
        self.assertEqual([sn['name'] for sn,o in selected],['tns','old','tns'])
        self.assertEqual([o['start'] for sn,o in selected],[2,2,1])
        for sn,o in selected:o['status']='ready'
        self.assertEqual(len(select_tasks(s,10)),3)
        self.assertEqual(audit(s,3)['pending'],3)

    def test_explicit_priority_completes_field_before_other_targets(self):
        s={'objects':[field('old'),field('SN1999gu')]}
        self.assertEqual([sn['name'] for sn,o in select_tasks(s,3,['SN1999gu'])],['SN1999gu']*3)

    def test_old_ready_images_stay_available_and_rechecks_follow_new_products(self):
        s={'objects':[field('old'),field('new')]}
        for o in s['objects'][0]['observations']:o.update(status='ready',needsRevalidation=True)
        self.assertEqual([sn['name'] for sn,o in select_tasks(s,3)],['new']*3)
        self.assertEqual(len(select_tasks(s,0)),6)
        self.assertEqual(audit(s,3)['ready'],3)

if __name__=='__main__':unittest.main()
