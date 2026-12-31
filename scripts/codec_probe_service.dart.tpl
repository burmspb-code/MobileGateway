// Сгенерировано scripts/prepare_push.py — не редактируйте вручную.
import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

/// Регистрирует сервис проверки поддерживаемых кодеков Android.
class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    if (control.type == 'CodecProbe') {
      return CodecProbeService(control: control);
    }
    return null;
  }
}

/// Сервис спрашивает у Android, есть ли декодеры H.264 и HEVC.
class CodecProbeService extends FletService {
  CodecProbeService({required super.control});

  static const MethodChannel _channel =
      MethodChannel('ru.mib.mobilegateway/codecs');

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(invokeMethod);
  }

  /// Обрабатывает вызовы Python-сервиса.
  Future<dynamic> invokeMethod(String name, [dynamic args]) async {
    switch (name) {
      case 'supported':
        return await _channel.invokeMethod('supported');
      default:
        throw 'Unknown CodecProbe method: $name';
    }
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(invokeMethod);
    super.dispose();
  }
}
