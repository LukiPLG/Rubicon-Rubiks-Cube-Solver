"""Exercise the flashing shell script with fake build and upload tools."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'tools/flash-arduino.sh'


class FlashTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.log = self.directory / 'calls.log'
        self.env = os.environ.copy()
        self.env.update(PATH=str(self.directory) + os.pathsep + os.environ.get('PATH', ''),
                        FLASH_TEST_LOG=str(self.log), TMPDIR=str(self.directory))
        self.tool('arduino-builder', '''
            printf 'builder\\n' >> "$FLASH_TEST_LOG"
            printf '%s\\n' "$@" >> "$FLASH_TEST_LOG"
            [ "${FAIL_BUILD:-0}" = 0 ] || exit 1
            while [ "$#" -gt 0 ]; do
              if [ "$1" = -build-path ]; then
                shift; : > "$1/Arduino_Protocol.ino.hex"; break
              fi
              shift
            done
        ''')
        self.tool('flock', '''
            printf 'flock\\n%s\\n%s\\n' "$1" "$2" >> "$FLASH_TEST_LOG"
            shift 2
            [ "${FAIL_LOCK:-0}" = 0 ] || exit 1
            exec "$@"
        ''')
        self.tool('avrdude', '''
            printf 'avrdude\\n' >> "$FLASH_TEST_LOG"
            printf '%s\\n' "$@" >> "$FLASH_TEST_LOG"
        ''')

    def tool(self, name, content):
        path = self.directory / name
        path.write_text('#!/bin/sh\nset -eu\n' + content)
        path.chmod(0o755)

    def run_script(self, *args):
        return subprocess.run(['sh', str(SCRIPT), *args], env=self.env,
                              capture_output=True, text=True)

    def test_limit_is_built_in_then_flashed_under_lock(self):
        result = self.run_script('--limit', '0012', '--port', '/dev/fake')
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = self.log.read_text().splitlines()
        self.assertIn('compiler.cpp.extra_flags=-DMOVE_LIMIT=12', lines)
        self.assertEqual(lines[lines.index('flock') + 1:lines.index('flock') + 3],
                         ['-n', '/tmp/rubicon-agent-bench.lock'])
        self.assertIn('avrdude', lines)
        self.assertIn('/dev/fake', lines)
        self.assertTrue(any(line.startswith('flash:w:') and line.endswith('/Arduino_Protocol.ino.hex:i') for line in lines))
        self.assertIn('limit is 12', result.stdout)
        self.assertEqual(list(self.directory.glob('rubicon-build.*')), [])

    def test_failed_build_never_flashes(self):
        self.env['FAIL_BUILD'] = '1'
        self.assertNotEqual(self.run_script('--limit', '6').returncode, 0)
        self.assertNotIn('avrdude', self.log.read_text())
        self.assertEqual(list(self.directory.glob('rubicon-build.*')), [])

    def test_failed_lock_never_flashes(self):
        self.env['FAIL_LOCK'] = '1'
        self.assertNotEqual(self.run_script('--limit', '6').returncode, 0)
        self.assertNotIn('avrdude', self.log.read_text())

    def test_invalid_limit_is_rejected_before_build(self):
        for limit in ('0', '1025', '-1', 'abc', '9999999999999999999999999999999999'):
            with self.subTest(limit=limit):
                self.assertNotEqual(self.run_script('--limit', limit).returncode, 0)
        self.assertFalse(self.log.exists())


if __name__ == '__main__':
    unittest.main()
