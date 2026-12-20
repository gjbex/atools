#!/usr/bin/env python

from contextlib import redirect_stderr
from dataclasses import FrozenInstanceError
from datetime import datetime
from io import StringIO
from pathlib import Path
import unittest


class TestLogParser(unittest.TestCase):
    '''Test stuff implemented in vsc.atools.log_parser'''

    def test_constructor_and_log_format(self):
        from vsc.atools.log_parser import LogEvent

        stamp = '2016-09-02 11:47:46'
        event = LogEvent(stamp, 'started', '004', 'node-1')
        self.assertEqual(event.item_id, '004')
        self.assertEqual(str(event), f'004 started by node-1 at {stamp}')
        failed = LogEvent(time_stamp=stamp, event_type='failed', item_id=4,
                          slave_id='node-1', exit_status=17)
        self.assertEqual(str(failed), f'4 failed by node-1 at {stamp}: 17')
        self.assertEqual(failed.time_stamp, datetime(2016, 9, 2, 11, 47, 46))

    def test_log_round_trip(self):
        from vsc.atools.log_parser import LogEvent

        for path in Path('data').glob('*.log'):
            for line in path.read_text().splitlines():
                with self.subTest(path=path, line=line):
                    self.assertEqual(str(LogEvent.parse_str(line)), line)

    def test_parse_file_sorts_stably(self):
        from vsc.atools.log_parser import LogParser

        lines = [
            '2 completed by node at 2025-01-01 10:00:02',
            '2 started by node at 2025-01-01 10:00:00',
            '1 started by node at 2025-01-01 10:00:00',
        ]
        events = LogParser().parse_file(lines)
        self.assertEqual([str(e) for e in events], lines[1:] + lines[:1])

    def test_datetime_constructor_and_immutable_event(self):
        from vsc.atools.log_parser import LogEvent

        stamp = datetime(2016, 9, 2, 11, 47, 46)
        event = LogEvent(stamp, 'completed', 4, 'node', 0)
        self.assertEqual(event, LogEvent.parse_str(str(event)))
        with self.assertRaises(FrozenInstanceError):
            event.item_id = 9

    def test_events_are_lazy_and_in_file_order(self):
        from vsc.atools.log_parser import InvalidLogEntryError, LogParser

        lines = iter(['2 completed by node at 2025-01-01 10:00:02',
                      '1 started by node at 2025-01-01 10:00:00',
                      'invalid'])
        events = LogParser().iter_events(lines)
        self.assertEqual(next(events).item_id, 2)
        self.assertEqual(next(events).item_id, 1)
        with self.assertRaises(InvalidLogEntryError):
            next(events)

    def test_ignore_invalid_keeps_valid_events(self):
        from vsc.atools.log_parser import LogParser

        lines = ['2 completed by node at bad-time',
                 '1 started by node at 2025-01-01 10:00:00',
                 '3 failed by node at 2025-01-01 10:00:00']
        with redirect_stderr(StringIO()) as diagnostics:
            events = LogParser().parse_file(lines, ignore_invalid=True)
        self.assertEqual([event.item_id for event in events], [1])
        self.assertEqual(diagnostics.getvalue().count('### warning:'), 2)

    def test_invalid_event(self):
        from vsc.atools.log_parser import LogEvent, InvalidLogEntryError
        event_str = 'bla bla bla'
        try:
            _ = LogEvent.parse_str(event_str)
            self.assertTrue(False)
        except InvalidLogEntryError:
            pass

    def test_invalid_event_type(self):
        from vsc.atools.log_parser import LogEvent, InvalidLogEventError
        event_str = '4 flabbered by r1i1n3 at 2016-09-02 11:47:46'
        try:
            _ = LogEvent.parse_str(event_str)
            self.assertTrue(False)
        except InvalidLogEventError:
            pass

    def test_start_event(self):
        from vsc.atools.log_parser import LogEvent
        expected_type = 'started'
        expected_item_id = 4
        expected_slave_id = 'r1i1n3'
        expected_time = datetime(2016, 9, 2, 11, 47, 46 )
        event_str = '4 started by r1i1n3 at 2016-09-02 11:47:46'
        event = LogEvent.parse_str(event_str)
        self.assertEqual(expected_type, event.type)
        self.assertEqual(expected_item_id, event.item_id)
        self.assertEqual(expected_slave_id, event.slave_id)
        self.assertEqual(expected_time, event.time_stamp)
        
    def test_failed_event(self):
        from vsc.atools.log_parser import LogEvent
        expected_type = 'failed'
        expected_item_id = 5
        expected_slave_id = 'r1i1n3'
        expected_time = datetime(2016, 9, 2, 11, 47, 47 )
        expected_exit_status = 1
        event_str = '5 failed by r1i1n3 at 2016-09-02 11:47:47: 1'
        event = LogEvent.parse_str(event_str)
        self.assertEqual(expected_type, event.type)
        self.assertEqual(expected_item_id, event.item_id)
        self.assertEqual(expected_slave_id, event.slave_id)
        self.assertEqual(expected_time, event.time_stamp)
        self.assertEqual(expected_exit_status, event.exit_status)

    def test_completed_event(self):
        from vsc.atools.log_parser import LogEvent
        expected_type = 'completed'
        expected_item_id = 10
        expected_slave_id = 'r1i1n3'
        expected_time = datetime(2016, 9, 2, 11, 47, 53 )
        expected_exit_status = 0
        event_str = '10 completed by r1i1n3 at 2016-09-02 11:47:53'
        event = LogEvent.parse_str(event_str)
        self.assertEqual(expected_type, event.type)
        self.assertEqual(expected_item_id, event.item_id)
        self.assertEqual(expected_slave_id, event.slave_id)
        self.assertEqual(expected_time, event.time_stamp)
        self.assertEqual(expected_exit_status, event.exit_status)

    def test_parse_file(self):
        from vsc.atools.log_parser import LogParser
        expected_nr_events = 18
        expected_nr_started = 10
        expected_nr_completed = 3
        expected_nr_failed = 5
        file_name = 'data/test.log'
        log_parser = LogParser()
        events = log_parser.parse(file_name)
        self.assertEqual(expected_nr_events, len(events))
        self.assertEqual(expected_nr_started,
                         len(list(filter(lambda x: x.type == 'started',
                                         events))))
        self.assertEqual(expected_nr_completed,
                         len(list(filter(lambda x: x.type == 'completed',
                                         events))))
        self.assertEqual(expected_nr_failed,
                         len(list(filter(lambda x: x.type == 'failed',
                                         events))))
        last_time = datetime.now()
        for event in reversed(events):
            self.assertTrue(last_time >= event.time_stamp)
            last_time = event.time_stamp

    def test_hopper_parse_file(self):
        from vsc.atools.log_parser import LogParser
        expected_nr_events = 18
        expected_nr_started = 10
        expected_nr_completed = 3
        expected_nr_failed = 5
        file_name = 'data/test_hopper.log'
        log_parser = LogParser()
        events = log_parser.parse(file_name)
        self.assertEqual(expected_nr_events, len(events))
        self.assertEqual(expected_nr_started,
                         len(list(filter(lambda x: x.type == 'started',
                                         events))))
        self.assertEqual(expected_nr_completed,
                         len(list(filter(lambda x: x.type == 'completed',
                                         events))))
        self.assertEqual(expected_nr_failed,
                         len(list(filter(lambda x: x.type == 'failed',
                                         events))))
        last_time = datetime.now()
        for event in reversed(events):
            self.assertTrue(last_time >= event.time_stamp)
            last_time = event.time_stamp

    def test_parse_non_existent(self):
        from vsc.atools.log_parser import LogParser
        log_parser = LogParser()
        try:
            events = log_parser.parse('blabla')
            self.assertTrue(False)
        except IOError:
            pass 


if __name__ == '__main__':
    unittest.main()
