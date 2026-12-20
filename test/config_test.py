#!/usr/bin/env python

import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import aenv
from vsc.atools.config import (
    ConfigFileError,
    Configuration,
    get_default_shell,
    get_mode_config,
    get_var_config,
)


class TestConfig(unittest.TestCase):
    """Check the legacy configuration queries against a Torque site."""

    def test_get_var_config_torque(self):
        var_expected = {
            'array_idx_var': 'PBS_ARRAYID',
            'job_id_var': 'PBS_JOBID',
            'job_name_var': 'PBS_JOBNAME',
        }
        file_name = 'data/atools_torque.conf'
        var_names = get_var_config(file_name)
        self.assertLessEqual(var_expected.items(), var_names.items())

    def test_get_mode_config_default(self):
        scripts_expected = ('empty_text', 'reduce_text')
        file_name = 'data/atools_torque.conf'
        scripts = get_mode_config(file_name)
        self.assertEqual(scripts_expected, scripts)

    def test_get_mode_config_text(self):
        scripts_expected = ('empty_text', 'reduce_text')
        file_name = 'data/atools_torque.conf'
        scripts = get_mode_config(file_name, 'text')
        self.assertEqual(scripts_expected, scripts)

    def test_get_mode_config_csv(self):
        scripts_expected = ('empty_csv', 'reduce_csv')
        file_name = 'data/atools_torque.conf'
        scripts = get_mode_config(file_name, 'csv')
        self.assertEqual(scripts_expected, scripts)


class TestSiteConfiguration(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.path = Path(work.name) / 'site.conf'

    def assert_config_error(self, error, detail):
        """Check the library diagnostic and its translation by aenv."""
        self.assertEqual(error.errno, 51)
        self.assertIn(str(self.path), str(error))
        self.assertIn(detail, str(error))

        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = aenv.main(['--conf', str(self.path), '--data',
                              'data/data.csv'])
        self.assertEqual(code, 51)
        self.assertEqual(out.getvalue(), '')
        self.assertEqual(err.getvalue(), f'### error: {error}\n')

    def test_missing_global_section(self):
        self.path.write_text('[site]\narray_idx_var = TASK\n')
        with self.assertRaises(ConfigFileError) as caught:
            Configuration(self.path)
        self.assert_config_error(caught.exception, '[global]')

    def test_invalid_scheduler_settings(self):
        for settings, detail in [
            ('', 'batch_system'),
            ('batch_system =   \n', 'empty [global] batch_system'),
            ('batch_system = torque\n', 'torque'),
            ('batch_system = site\n[site]\n', 'array_idx_var'),
            ('batch_system = site\n[site]\narray_idx_var = \n',
             'array_idx_var'),
        ]:
            with self.subTest(settings=settings):
                self.path.write_text('[global]\n' + settings)
                config = Configuration(self.path)
                with self.assertRaises(ConfigFileError) as caught:
                    config.variables('array_idx_var')
                self.assert_config_error(caught.exception, detail)

    def test_invalid_shell_and_explicit_override(self):
        for shell, detail in [('', 'empty [global] shell'),
                              ('fish', "unknown shell 'fish'")]:
            with self.subTest(shell=shell):
                self.path.write_text(f'[global]\nshell = {shell}\n')
                config = Configuration(self.path)
                with self.assertRaises(ConfigFileError) as caught:
                    config.shell()
                self.assert_config_error(caught.exception, detail)
                self.assertEqual(config.shell('sh'), 'sh')

    def test_legacy_shell_query_and_bash_fallback(self):
        self.path.write_text('[global]\n')
        self.assertIsNone(get_default_shell(self.path))
        self.assertEqual(Configuration(self.path).shell(), 'bash')

        self.path.write_text('[global]\nshell = tcsh\n')
        self.assertEqual(get_default_shell(str(self.path)), 'tcsh')
        self.assertEqual(Configuration(self.path).shell(), 'tcsh')


if __name__ == '__main__':
    unittest.main()
