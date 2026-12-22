import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStorage {
  static const _tokenKey = 'jobsanthai_jwt';
  static const _nameKey = 'jobsanthai_name';
  static const _emailKey = 'jobsanthai_email';
  static const _langKey = 'jobsanthai_lang';
  static const _mobileKey = 'jobsanthai_mobile';
  static const _notifKey = 'jobsanthai_notif';

  final FlutterSecureStorage _storage;

  TokenStorage({FlutterSecureStorage? storage})
      : _storage = storage ?? const FlutterSecureStorage();

  Future<void> saveSession({
    required String token,
    required String name,
    required String email,
    required String language,
  }) async {
    await _storage.write(key: _tokenKey, value: token);
    await _storage.write(key: _nameKey, value: name);
    await _storage.write(key: _emailKey, value: email);
    await _storage.write(key: _langKey, value: language);
  }

  Future<String?> getToken() => _storage.read(key: _tokenKey);
  Future<String?> getName() => _storage.read(key: _nameKey);
  Future<String?> getEmail() => _storage.read(key: _emailKey);
  Future<String?> getLanguage() => _storage.read(key: _langKey);

  Future<void> saveLanguage(String language) =>
      _storage.write(key: _langKey, value: language);

  Future<void> saveName(String name) =>
      _storage.write(key: _nameKey, value: name);

  Future<String?> getMobile() => _storage.read(key: _mobileKey);
  Future<void> saveMobile(String mobile) =>
      _storage.write(key: _mobileKey, value: mobile);

  Future<bool> getNotificationsEnabled() async =>
      (await _storage.read(key: _notifKey)) != 'false';
  Future<void> saveNotificationsEnabled(bool enabled) =>
      _storage.write(key: _notifKey, value: enabled ? 'true' : 'false');

  Future<void> clear() => _storage.deleteAll();
}
