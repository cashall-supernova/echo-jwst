import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'pipeline'))
from normalize import normalize
from merge_tns import merge
from geometry import FootprintMatcher,unit


def historical(name,redshifts):
    return {'name':name,'alias':[{'value':name}], 'ra':[{'value':'03:33:00.15'}],
            'dec':[{'value':'-27:51:40.1'}], 'claimedtype':[{'value':'II'}],
            'redshift':redshifts}


class HistoricalCatalogueTests(unittest.TestCase):
    def test_high_and_unknown_redshift_historical_events_reach_footprint_matching(self):
        rows,audit=normalize([historical('SN1999gu',[{'value':'.147','kind':'host'}]),
                              historical('SN2000aa',[]),historical('SN2000ab',[{'value':'.02'}])])
        self.assertEqual([r['redshift'] for r in rows],[.147,None,.02])
        self.assertEqual(audit['scope'],'all-redshifts')
        self.assertEqual(audit['unknown_redshift_count'],1)
        tns={'name':'2026eqf','name_prefix':'SN','ra':'53.251362','declination':'-27.861039',
             'redshift':'.147','type':'SN IIn','internal_names':''}
        combined,_,_=merge(rows,[tns],'2026-12-04T00:00:00Z')
        matcher=FootprintMatcher(unit([r['ra'] for r in combined],[r['dec'] for r in combined]))
        found=matcher.contains('CIRCLE ICRS 53.250625 -27.861139 0.01')
        self.assertEqual({combined[i]['name'] for i in found},{'SN1999gu','SN2000aa','SN2000ab','SN2026eqf'})

    def test_redshift_choice_does_not_select_a_nearby_value_to_pass_a_cut(self):
        rows,_=normalize([historical('SN1999gu',[{'value':'.147'},{'value':'.01'}])])
        self.assertEqual(rows[0]['redshift'],.147)
        self.assertTrue(rows[0]['redshift_boundary_conflict'])

    def test_photometric_only_values_remain_labelled_and_unknown_is_not_zero(self):
        rows,_=normalize([historical('SN2000aa',[{'value':'.4','kind':'photometric'}]),
                          historical('SN2000ab',[{'value':'nan'}])])
        self.assertEqual(rows[0]['redshift'],.4)
        self.assertEqual(rows[0]['redshift_kind'],'photometric')
        self.assertIsNone(rows[1]['redshift'])

    def test_valid_alternative_coordinate_is_used_and_missing_position_is_audited(self):
        row=historical('SN1999gu',[]);row['ra'].insert(0,{'value':'invalid'})
        bad=historical('SN2000aa',[]);bad['dec']=[]
        rows,audit=normalize([row,bad])
        self.assertEqual([r['name'] for r in rows],['SN1999gu'])
        self.assertEqual(audit['excluded']['invalid_or_missing_coordinates'],1)

    def test_conflicting_historical_alias_cannot_merge_two_current_tns_events(self):
        event=historical('SN2019zhs',[{'value':'.0228'}])
        event['alias'] += [{'value':'AT2020af'},{'value':'Gaia20aaj'}]
        rows,_=normalize([event])
        one={'name':'2019zhs','name_prefix':'SN','ra':'234.7325','declination':'4.576639',
             'redshift':'.0228','type':'SN Ia-pec','internal_names':''}
        two={**one,'name':'2020af','ra':'234.731167','declination':'4.578069',
             'redshift':'0','type':'SN Ia','internal_names':'Gaia20aaj'}
        for order in ([one,two],[two,one]):
            combined,audit,_=merge(rows,order,'2026-12-04T00:00:00Z')
            self.assertEqual({r['name']:r['ra'] for r in combined},
                             {'SN2019zhs':234.7325,'SN2020af':234.731167})
            self.assertEqual(audit['representedSn'],2)
            self.assertTrue(audit['conflictingHistoricalAliases'])


if __name__=='__main__':unittest.main()
