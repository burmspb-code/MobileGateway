// Сгенерировано scripts/prepare_push.py — не редактируйте вручную.
import 'package:flet/flet.dart';
import 'package:flutter/widgets.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

/// Регистрирует сканер QR-кодов как Flet-контрол QrScanner.
class Extension extends FletExtension {
  @override
  Widget? createWidget(Key? key, Control control) {
    if (control.type == 'QrScanner') {
      return QrScannerControl(key: key, control: control);
    }
    return null;
  }
}

/// Виджет сканера: отдаёт первый распознанный код в Python и не повторяет его.
class QrScannerControl extends StatefulWidget {
  final Control control;

  const QrScannerControl({super.key, required this.control});

  @override
  State<QrScannerControl> createState() => _QrScannerControlState();
}

class _QrScannerControlState extends State<QrScannerControl> with FletStoreMixin {
  bool _detected = false;

  /// Отправляет распознанный текст в Python, игнорируя последующие кадры.
  void _onDetect(BarcodeCapture capture) {
    if (_detected) return;
    for (final barcode in capture.barcodes) {
      final raw = barcode.rawValue;
      if (raw == null || raw.isEmpty) continue;
      _detected = true;
      widget.control.triggerEvent('detected', {'raw': raw});
      return;
    }
  }

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(12),
      child: MobileScanner(onDetect: _onDetect),
    );
  }
}
