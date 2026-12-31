// Сгенерировано scripts/prepare_push.py — не редактируйте вручную.
import 'package:flet/flet.dart';
import 'package:flutter_rustore_push/flutter_rustore_push.dart';

/// Регистрирует сервис RuStore Push в Flet.
class Extension extends FletExtension {
  @override
  FletService? createService(Control control) {
    if (control.type == 'Push') {
      return PushService(control: control);
    }
    return null;
  }
}

/// Сервис RuStore Push: входящие сообщения и подписки на топики.
class PushService extends FletService {
  PushService({required super.control});

  @override
  void init() {
    super.init();
    control.addInvokeMethodListener(invokeMethod);
    RustorePushClient.attachCallbacks(
      onMessageReceived: (message) {
        control.triggerEvent('message', _messageToMap(message));
      },
      onMessageOpenedApp: (message) {
        if (message != null) {
          control.triggerEvent('message', _messageToMap(message, opened: true));
        }
      },
      onError: (error) {
        control.triggerEvent('error', {'message': '$error'});
      },
    );
    _initialize();
  }

  /// Преобразует сообщение плагина в данные события Python.
  Map<String, Object?> _messageToMap(dynamic message, {bool opened = false}) {
    final data = <String, String>{};
    (message.data as Map?)?.forEach((key, value) {
      data['$key'] = '$value';
    });
    return {
      'message_id': message.messageId,
      'title': message.notification?.title,
      'body': message.notification?.body,
      'data': data,
      'opened': opened,
    };
  }

  /// Проверяет доступность RuStore Push и сообщения, открытые при запуске.
  Future<void> _initialize() async {
    try {
      final available = await RustorePushClient.available();
      if (!available) {
        control.triggerEvent('error', {
          'message': 'RuStore Push недоступен: проверьте авторизацию в RuStore',
        });
        return;
      }
      final initial = await RustorePushClient.getInitialMessage();
      if (initial != null) {
        control.triggerEvent('message', _messageToMap(initial, opened: true));
      }
    } catch (e) {
      control.triggerEvent('error', {'message': '$e'});
    }
  }

  /// Обрабатывает вызовы Python-сервиса.
  Future<dynamic> invokeMethod(String name, [dynamic args]) async {
    switch (name) {
      case 'subscribeTopic':
        return await RustorePushClient.subscibeToTopic(args['topic'] as String);
      case 'unsubscribeTopic':
        return await RustorePushClient.unsubscribeFromTopic(args['topic'] as String);
      default:
        throw 'Unknown Push method: $name';
    }
  }

  @override
  void dispose() {
    control.removeInvokeMethodListener(invokeMethod);
    super.dispose();
  }
}
