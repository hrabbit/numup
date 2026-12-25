// In-app QR code scanner screen for joining a hosted NumUp LAN room (Android / iOS).

import 'package:flutter/material.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../theme/numup_theme.dart';

class QrScannerScreen extends StatefulWidget {
  const QrScannerScreen({super.key});

  @override
  State<QrScannerScreen> createState() => _QrScannerScreenState();
}

class _QrScannerScreenState extends State<QrScannerScreen> {
  bool _handled = false;

  void _onDetect(BarcodeCapture capture) {
    if (_handled) return;
    for (final barcode in capture.barcodes) {
      final raw = barcode.rawValue?.trim();
      if (raw == null || raw.isEmpty) continue;
      final parsed = parseNumUpJoinUri(raw);
      if (parsed != null) {
        _handled = true;
        Navigator.pop(context, parsed);
        return;
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: NumUpColors.bgDeep,
      appBar: AppBar(
        backgroundColor: NumUpColors.surface,
        title: const Text('Scan Room QR Code'),
      ),
      body: Stack(
        children: [
          MobileScanner(onDetect: _onDetect),
          Center(
            child: Container(
              width: 240,
              height: 240,
              decoration: BoxDecoration(
                border: Border.all(color: NumUpColors.sky, width: 3),
                borderRadius: BorderRadius.circular(18),
              ),
            ),
          ),
          const Positioned(
            bottom: 32,
            left: 24,
            right: 24,
            child: Text(
              'Point your camera at the Host\'s QR code to join automatically.',
              textAlign: TextAlign.center,
              style: TextStyle(
                color: Colors.white,
                fontWeight: FontWeight.w700,
                backgroundColor: Color(0x990F172A),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// Parse a `numup://192.168.1.42:54321` or `192.168.1.42:54321` string into (host, port).
(String, int)? parseNumUpJoinUri(String raw) {
  final trimmed = raw.trim();
  final uri = Uri.tryParse(trimmed.contains('://') ? trimmed : 'numup://$trimmed');
  if (uri == null || uri.host.isEmpty || !uri.hasPort || uri.port <= 0) {
    return null;
  }
  return (uri.host, uri.port);
}
