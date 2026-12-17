// Сгенерировано scripts/prepare_push.py — не редактируйте вручную.
import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

/// Регистрирует сервис копирования текста в системный буфер.
class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    if (control.type == 'Clipboard') {
      return ClipboardService(control: control);
    }
    return null;
  }
}

/// Сервис вызывает нативный MethodChannel для копирования текста.
class ClipboardService extends FletService {
  ClipboardService({required super.control});

  static const MethodChannel _channel =
      MethodChannel('ru.mib.mobilegateway/clipboard');

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(invokeMethod);
  }

  /// Обрабатывает вызовы Python-сервиса.
  Future<dynamic> invokeMethod(String name, [dynamic args]) async {
    switch (name) {
      case 'copy':
        final text = args is Map ? args['text']?.toString() ?? '' : '';
        return await _channel.invokeMethod('copy', {'text': text});
      default:
        throw 'Unknown Clipboard method: $name';
    }
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(invokeMethod);
    super.dispose();
  }
}
