import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class TokenStorage {
  static const _tokenKey = 'jobsanthai_jwt';
  static const _nameKey = 'jobsanthai_name';
  static const _emailKey = 'jobsanthai_email';
  static const _langKey = 'jobsanthai_lang';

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

  Future<void> clear() => _storage.deleteAll();
}
