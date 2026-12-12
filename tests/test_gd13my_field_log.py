from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from summarize_gd13my_field_log import LOG_LIMIT, summarize


class FieldLogSummary(unittest.TestCase):
    def test_samples_pair_by_event_order_across_ticks(self):
        report = summarize(b'10 perf_ms_frames 5000 25\n11 decode_calls_ms 50 400\n'
                           b'11 display_dropped_suppressed 1 3\n'
                           b'11 system_busy_ms_ram_free 1000 2000000\n12 ram_total_va_free 4000000 900000\n'
                           b'13 usb_transfer_status 1 1460\n13 usb_transfer_status 1 1460\n'
                           b'14 perf_ms_frames 1000 5\n14 decode_calls_ms 10 100\n'
                           b'14 display_dropped_suppressed 0 1\n'
                           b'14 system_busy_ms_ram_free 4294967295 1800000\n14 ram_total_va_free 4000000 800000\n')
        self.assertEqual((report['complete_samples'], report['frames_presented'], report['fps']), (2, 30, 5))
        self.assertEqual(report['system_cpu_busy_percent'], 20)
        self.assertEqual((report['render_dropped'], report['render_suppressed']), (1, 4))
        self.assertEqual(report['min_available_physical_bytes'], 1800000)
        self.assertEqual(report['event_parameters'], [{'event': 'usb_transfer_status', 'a': 1, 'b': 1460, 'count': 2}])

    def test_partial_and_invalid_records_cannot_create_a_sample(self):
        report = summarize(b'8 ram_total_va_free 1 1\n9 perf_ms_frames 5 10\n'
                           b'garbled\n11 decode_calls_ms 11 12\n'
                           b'3 perf_ms_frames 5 10\n4 bad_value 4294967296 0\n'
                           b'5 perf_ms_frames 5 10\n')
        self.assertEqual((report['malformed_lines'], report['incomplete_samples']), (2, 3))
        self.assertEqual(report['guest_tick_decreases'], 1)
        self.assertIsNone(report['fps'])
        with self.assertRaisesRegex(ValueError, '128 KiB'):
            summarize(bytes(LOG_LIMIT + 1))

    def test_torn_final_line_cannot_be_counted_as_a_complete_sample(self):
        blob = (b'1 perf_ms_frames 5000 25\n1 decode_calls_ms 50 400\n'
                b'1 display_dropped_suppressed 1 3\n1 system_busy_ms_ram_free 1000 2000000\n'
                b'1 ram_total_va_free 4000000 9')
        report = summarize(blob)
        self.assertEqual((report['complete_samples'], report['incomplete_samples'], report['malformed_lines']),
                         (0, 1, 1))
        self.assertIsNone(report['min_available_virtual_bytes'])
        self.assertEqual(summarize(blob + b'00000\n')['min_available_virtual_bytes'], 900000)


    def test_audio_totals_require_complete_uint32_records(self):
        from gd13my_field_accel_log import summarize as accel
        sample = (b'1 perf_ms_frames 5000 25\n1 decode_calls_ms 50 400\n'
                  b'1 display_dropped_suppressed 1 3\n1 system_busy_ms_ram_free 1000 2000000\n'
                  b'1 ram_total_va_free 4000000 900000\n1 pcm_rx_queued_bytes 8192 3840\n'
                  b'1 pcm_busy_unfocused_bytes 1 4\n1 mic_sent_bytes_acks 640 1\n')
        self.assertEqual(accel(sample[:-1])['audio'], 'UNKNOWN')
        self.assertEqual(accel(sample.replace(b'640', b'4294967296'))['audio'], 'UNKNOWN')
        self.assertEqual(accel(sample + sample)['audio'],
                         dict(windows=2, pcm_received_bytes=16384, waveout_queued_bytes=7680,
                              waveout_busy_blocks=2, pcm_unfocused_bytes=8, mic_sent_bytes=1280, mic_acks=2))
        self.assertEqual(accel(b'3 projection_cleanup 100 1')['last_observed_session_cleanup'], 'UNKNOWN')

    def test_sessions_keep_rotation_and_missing_teardown_visible(self):
        from gd13my_field_accel_log import sessions
        data = (b'4 projection_cleanup 9 1\n5 video_mode 68 0\n6 projection_cleanup 10 1\n'
                b'9 video_mode 83 0\n10 projection_cleanup 4294967296 1\n'
                b'1 video_mode 78 0\n2 projection_cleanup 3 1')
        reports = sessions(data)
        self.assertEqual([(r['start_observed'], r['cleanup_observed']) for r in reports],
                         [(False, True), (True, True), (True, False), (True, False)])
        self.assertEqual(reports[1]['requested_modes'], ['DirectDraw/software'])
        self.assertEqual(reports[-1]['last_observed_session_cleanup'], 'UNKNOWN')
        with self.assertRaises(ValueError):
            sessions(bytes(LOG_LIMIT + 1))

    def test_stage_totals_do_not_mix_ticks_or_missing_records(self):
        from gd13my_field_accel_log import summarize as accel
        base = (b'1 perf_ms_frames 5000 25\n1 decode_calls_ms 50 400\n'
                b'1 display_dropped_suppressed 1 3\n1 system_busy_ms_ram_free 1000 2000000\n'
                b'1 ram_total_va_free 4000000 900000\n')
        sample = base + (b'1 rx_calls_bytes 10 5120\n1 rx_waits_ms 1 11\n1 tls_chunks_ms 4 14\n'
                         b'1 plain_copy_bytes_ms 5000 12\n1 aap_messages_ms 2 42\n'
                         b'1 video_bytes_ack_ms 3000 2\n1 bgra_gdi_ms 20 100\n1 ddraw_copy_send_ms 5 6\n')
        for bad in (base, sample[:-1], sample.replace(b'1 rx_waits', b'9 rx_waits')):
            self.assertEqual(accel(bad)['guest_stage_totals'], 'UNKNOWN')
        totals = accel(sample + base + sample)['guest_stage_totals']
        self.assertEqual(totals['elapsed_ms'], 10000)
        self.assertEqual(totals['rx_calls_bytes'], [20, 10240])
        self.assertEqual(totals['decode_calls_ms'], [100, 800])
