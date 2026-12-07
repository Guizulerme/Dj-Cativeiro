import io
import logging
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from utils.logging_setup import configure_logging, log_failure, LOGGER_NAME


class LoggingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.logger = logging.getLogger(LOGGER_NAME)
        self.addCleanup(self.close_handlers)

    def close_handlers(self):
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
            handler.close()

    def test_writes_utf8_log(self):
        configure_logging(self.directory)
        self.logger.info('Música preparada')
        log = (self.directory / 'dj_cativeiro.log').read_text(encoding='utf-8')
        self.assertIn('[INFO]', log)
        self.assertIn('Música preparada', log)

    def test_rotation_limits_backups(self):
        configure_logging(self.directory, max_bytes=200, backup_count=3)
        with patch.object(self.logger.handlers[0], 'stream', io.StringIO()):
            for _ in range(30):
                self.logger.info('x' * 100)
        self.assertEqual(len(list(self.directory.glob('dj_cativeiro.log*'))), 4)
        self.assertTrue(all(p.stat().st_size <= 200 for p in self.directory.glob('*.log*')))

    def test_reconfigure_does_not_duplicate(self):
        configure_logging(self.directory)
        configure_logging(self.directory)
        self.assertEqual(len(self.logger.handlers), 2)
        self.logger.info('registro único')
        log = (self.directory / 'dj_cativeiro.log').read_text(encoding='utf-8')
        self.assertEqual(log.count('registro único'), 1)

    def test_fallback_to_console(self):
        file = self.directory / 'not_a_directory'
        file.touch()
        with patch('sys.stderr', new_callable=io.StringIO) as stream:
            configure_logging(file)
            self.logger.info('continua funcionando')
            self.assertIn('usando terminal', stream.getvalue())
            self.assertIn('continua funcionando', stream.getvalue())
        self.assertEqual(len(self.logger.handlers), 1)

    def test_failure_does_not_expose_raw_message(self):
        configure_logging(self.directory)
        try:
            raise ValueError('valor-secreto-de-teste')
        except ValueError as error:
            log_failure(self.logger, 'Falha controlada', error)
        log = (self.directory / 'dj_cativeiro.log').read_text(encoding='utf-8')
        self.assertIn('ValueError', log)
        self.assertIn('test_failure_does_not_expose_raw_message', log)
        self.assertNotIn('valor-secreto-de-teste', log)

    def test_debug_hidden_by_default(self):
        configure_logging(self.directory)
        self.logger.debug('detalhe interno')
        self.assertNotIn('detalhe interno', (self.directory / 'dj_cativeiro.log').read_text(encoding='utf-8'))
