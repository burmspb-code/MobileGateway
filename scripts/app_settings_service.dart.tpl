// Сгенерировано scripts/prepare_push.py — не редактируйте вручную.
import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

/// Регистрирует сервис открытия настроек разрешений приложения.
class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    if (control.type == 'AppSettings') {
      return AppSettingsService(control: control);
    }
    return null;
  }
}

/// Сервис вызывает системный экран настроек приложения через MethodChannel.
class AppSettingsService extends FletService {
  AppSettingsService({required super.control});

  static const MethodChannel _channel =
      MethodChannel('ru.mib.mobilegateway/settings');

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(invokeMethod);
  }

  /// Обрабатывает вызовы Python-сервиса.
  Future<dynamic> invokeMethod(String name, [dynamic args]) async {
    switch (name) {
      case 'openSettings':
        return await _channel.invokeMethod('open');
      case 'hasPermission':
        return await _channel.invokeMethod('hasPermission');
      case 'requestPermission':
        return await _channel.invokeMethod('requestPermission');
      case 'background':
        return await _channel.invokeMethod('background');
      case 'exit':
        return await _channel.invokeMethod('exit');
      default:
        throw 'Unknown AppSettings method: $name';
    }
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(invokeMethod);
    super.dispose();
  }
}
