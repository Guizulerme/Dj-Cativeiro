import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord

from utils.interaction_errors import handle_interaction_error


class InteractionErrorTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.interaction = SimpleNamespace(
            response=SimpleNamespace(is_done=Mock(return_value=False),
                                     send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock())
        )

    @patch('utils.interaction_errors.log_failure')
    async def test_initial_response(self, log):
        await handle_interaction_error(self.interaction, ValueError('secret'), source='test')
        self.interaction.response.send_message.assert_awaited_once()
        self.interaction.followup.send.assert_not_awaited()
        args, kwargs = self.interaction.response.send_message.call_args
        self.assertNotIn('secret', args[0])
        self.assertTrue(kwargs['ephemeral'])
        log.assert_called_once()

    @patch('utils.interaction_errors.log_failure')
    async def test_followup_after_defer(self, log):
        self.interaction.response.is_done.return_value = True
        await handle_interaction_error(self.interaction, RuntimeError(), source='test')
        self.interaction.followup.send.assert_awaited_once()
        self.interaction.response.send_message.assert_not_awaited()

    @patch('utils.interaction_errors.log_failure')
    async def test_response_failure_is_logged(self, log):
        self.interaction.response.send_message.side_effect = discord.DiscordException('expired')
        await handle_interaction_error(self.interaction, RuntimeError(), source='test')
        self.assertEqual(log.call_count, 2)
