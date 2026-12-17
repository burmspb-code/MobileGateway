// Сгенерировано scripts/prepare_push.py — не редактируйте вручную.
import 'package:flet/flet.dart';
import 'package:flutter/services.dart';

/// Регистрирует сервис ключей устройства в Android Keystore.
class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    if (control.type == 'DeviceKeys') {
      return DeviceKeysService(control: control);
    }
    return null;
  }
}

/// Сервис генерирует Ed25519-ключ в Keystore и подписывает данные.
class DeviceKeysService extends FletService {
  DeviceKeysService({required super.control});

  static const MethodChannel _channel =
      MethodChannel('ru.mib.mobilegateway/devicekeys');

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(invokeMethod);
  }

  /// Обрабатывает вызовы Python-сервиса.
  Future<dynamic> invokeMethod(String name, [dynamic args]) async {
    switch (name) {
      case 'generate':
        return await _channel.invokeMethod('generate');
      case 'publicKey':
        return await _channel.invokeMethod('publicKey');
      case 'sign':
        final data = args is Map ? args['data']?.toString() ?? '' : args?.toString() ?? '';
        return await _channel.invokeMethod('sign', {'data': data});
      default:
        throw 'Unknown DeviceKeys method: $name';
    }
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(invokeMethod);
    super.dispose();
  }
}
