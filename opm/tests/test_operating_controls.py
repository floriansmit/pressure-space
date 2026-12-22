"""Validate allowed controls and independent annual well schedules."""
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from operation_config import configuration,key

try:
    from operating_scenarios import make_deck
except ModuleNotFoundError:
    make_deck=None


class ConfigTests(unittest.TestCase):
    def test_key_and_switches(self):
        c=configuration(.5,10,False,False,'11')
        self.assertEqual(key(c),'a0-r0p5-d10-b11-g0')

    def test_requested_rates_and_durations(self):
        for rate in (1,2,3):
            for duration in (20,25,30,35,40):
                self.assertEqual(configuration(rate,duration)['years'],duration)

    def test_reject_invalid_settings(self):
        for kwargs in [dict(rate=float('nan')),dict(rate=.23),dict(rate=4),dict(years=7),dict(years=True),dict(alpha=1),dict(geothermal='false'),dict(mode='../')]:
            with self.subTest(kwargs=kwargs),self.assertRaises((ValueError,TypeError)):configuration(**kwargs)


@unittest.skipIf(make_deck is None,'Run schedule checks in Ubuntu with OPM bindings')
class ScheduleTests(unittest.TestCase):
    fixture='RUNSPEC\nDIMENS\n1 1 1 /\nSCHEDULE\nWELSPECS\nINJ1 STORAGE 1 1 1* GAS /\n/\nCOMPDAT\nINJ1 1 1 1 1 OPEN /\n/\nTSTEP\n20*365 /\nEND\n'

    def schedule(self,config,control=False):
        with patch('operating_scenarios.scenario',return_value=self.fixture):
            text=make_deck({},config,control)
        return text.split('TSTEP\n365 /\n')[:-1]

    def test_alpha_duration_does_not_change_other_wells(self):
        blocks=self.schedule(configuration(.5,5,True,True,'11'))
        self.assertEqual(len(blocks),60)
        self.assertIn('INJ1 GAS OPEN RATE 732046',blocks[4])
        self.assertIn('INJ1 GAS SHUT RATE 0',blocks[5])
        self.assertIn('THORNING GAS OPEN',blocks[19])
        self.assertIn('AARI WATER OPEN',blocks[19])
        self.assertIn('THORNING GAS SHUT',blocks[20])
        self.assertIn('AARI WATER SHUT',blocks[20])

    def test_all_plants_off_and_alpha_off(self):
        blocks=self.schedule(configuration(2,30,False,False,'00'))
        for block in blocks:
            self.assertNotIn(' GAS OPEN ',block)
            self.assertNotIn(' WATER OPEN ',block)
            self.assertNotIn(' OPEN WRAT ',block)

    def test_control_has_no_gas_but_retains_geothermal(self):
        blocks=self.schedule(configuration(2,40,True,True,'11'),True)
        self.assertNotIn(' GAS OPEN ',''.join(blocks))
        self.assertIn('SILI WATER OPEN',blocks[19])
        self.assertIn('SILP OPEN WRAT',blocks[19])

    def test_new_shut_in_years(self):
        for duration in (25,30,35,40):
            with self.subTest(duration=duration):
                blocks=self.schedule(configuration(3,duration,True,True,'00'))
                self.assertIn('INJ1 GAS OPEN RATE 4392274',blocks[duration-1])
                self.assertIn('INJ1 GAS SHUT RATE 0',blocks[duration])
                self.assertIn('AARI WATER SHUT RATE 0',blocks[20])

    def test_shared_control_is_identical_for_all_requested_operations(self):
        reference=self.schedule(configuration(1,20,True,True,'00'),True)
        for rate in (1,2,3):
            for duration in (20,25,30,35,40):
                self.assertEqual(self.schedule(configuration(rate,duration,True,True,'00'),True),reference)


if __name__=='__main__':unittest.main()
