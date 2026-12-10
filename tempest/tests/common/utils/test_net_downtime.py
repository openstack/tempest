#    Licensed under the Apache License, Version 2.0 (the "License"); you may
#    not use this file except in compliance with the License. You may obtain
#    a copy of the License at
#
#         http://www.apache.org/licenses/LICENSE-2.0
#
#    Unless required by applicable law or agreed to in writing, software
#    distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
#    WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
#    License for the specific language governing permissions and limitations
#    under the License.

import io
import signal
from unittest import mock

from tempest.common.utils import net_downtime
from tempest.tests import base


class TestNetDowntimeMeter(base.TestCase):

    def _start(self, **kwargs):
        """Start a meter and return the ping command it ran."""
        popen = self.patch('subprocess.Popen')
        meter = net_downtime.NetDowntimeMeter('10.0.0.10', **kwargs)
        self.useFixture(meter)
        popen.assert_called_once_with(
            mock.ANY, stdout=mock.ANY, stderr=mock.ANY)
        return popen.call_args[0][0]

    def test_ping_command(self):
        self.assertEqual(['ping', '-q', '-s1', '-i0.2', '10.0.0.10'],
                         self._start())

    def test_ping_command_with_interface(self):
        self.assertEqual(
            ['ping', '-q', '-s1', '-i0.5', '-I', 'vrf0', '10.0.0.10'],
            self._start(interval=0.5, interface='vrf0'))

    def _meter(self, stderr):
        """Return a meter whose pinger has written stderr."""
        meter = net_downtime.NetDowntimeMeter('10.0.0.10', interval=0.2)
        meter.ping_process = mock.Mock()
        meter.ping_process.stderr = io.BytesIO(stderr.encode('utf-8'))
        return meter

    def test_get_downtime(self):
        meter = self._meter('264/274 packets, 3% loss\n')
        self.assertAlmostEqual(2.0, meter.get_downtime())
        meter.ping_process.send_signal.assert_called_once_with(
            signal.SIGQUIT)

    def test_get_downtime_skips_messages_before_the_statistics(self):
        # Printed by "ping -I <vrf>", whose device has no address.
        meter = self._meter(
            'ping: Warning: source address might be selected on device '
            'other than: vrf0\n'
            '\n'
            '10/15 packets, 33% loss\n')
        self.assertAlmostEqual(1.0, meter.get_downtime())

    @mock.patch.object(net_downtime.LOG, 'warning')
    def test_get_downtime_without_statistics(self, warning):
        meter = self._meter('ping: connect: Network is unreachable\n')
        self.assertIsNone(meter.get_downtime())
        warning.assert_called_once_with(
            'Unexpected output obtained from the pinger: %s',
            'ping: connect: Network is unreachable')
