import 'dart:convert';
import 'package:flutter/foundation.dart';
import '../core/token_storage.dart';
import '../services/api_client.dart';
import '../services/auth_service.dart';

class AuthProvider extends ChangeNotifier {
  final AuthService _authService;
  final TokenStorage _tokenStorage;

  bool _isLoading = false;
  bool _isAuthenticated = false;
  String? _userName;
  String? _userEmail;
  String _preferredLanguage = 'en';
  String? _error;

  AuthProvider({
    required AuthService authService,
    required TokenStorage tokenStorage,
  })  : _authService = authService,
        _tokenStorage = tokenStorage;

  bool get isLoading => _isLoading;
  bool get isAuthenticated => _isAuthenticated;
  String? get userName => _userName;
  String? get userEmail => _userEmail;
  String get preferredLanguage => _preferredLanguage;
  String? get error => _error;

  Future<void> checkStoredSession() async {
    final token = await _tokenStorage.getToken();
    if (token != null && token.isNotEmpty) {
      if (_isJwtExpired(token)) {
        await _tokenStorage.clear();
        _isAuthenticated = false;
        notifyListeners();
        return;
      }
      _isAuthenticated = true;
      _userName = await _tokenStorage.getName();
      _userEmail = await _tokenStorage.getEmail();
      _preferredLanguage = (await _tokenStorage.getLanguage()) ?? 'en';
      notifyListeners();
    }
  }

  bool _isJwtExpired(String token) {
    try {
      final parts = token.split('.');
      if (parts.length != 3) return true;
      final normalized = base64Url.normalize(parts[1]);
      final payload = jsonDecode(utf8.decode(base64Url.decode(normalized)))
          as Map<String, dynamic>;
      final exp = payload['exp'];
      if (exp is num) {
        final expiry = DateTime.fromMillisecondsSinceEpoch(exp.toInt() * 1000);
        return DateTime.now().isAfter(expiry);
      }
      return false;
    } catch (_) {
      return true;
    }
  }

  Future<bool> login({required String email, required String password}) async {
    _isLoading = true;
    _error = null;
    notifyListeners();
    try {
      final res = await _authService.login(email: email, password: password);
      await _tokenStorage.saveSession(
        token: res.token,
        name: res.name,
        email: res.email,
        language: res.preferredLanguage,
      );
      _isAuthenticated = true;
      _userName = res.name;
      _userEmail = res.email;
      _preferredLanguage = res.preferredLanguage;
      return true;
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
      return false;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<bool> register({
    required String name,
    required String email,
    required String password,
    required String preferredLanguage,
  }) async {
    _isLoading = true;
    _error = null;
    notifyListeners();
    try {
      final res = await _authService.register(
        name: name,
        email: email,
        password: password,
        preferredLanguage: preferredLanguage,
      );
      await _tokenStorage.saveSession(
        token: res.token,
        name: res.name,
        email: res.email,
        language: res.preferredLanguage,
      );
      _isAuthenticated = true;
      _userName = res.name;
      _userEmail = res.email;
      _preferredLanguage = res.preferredLanguage;
      return true;
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
      return false;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<void> updateUserName(String name) async {
    _userName = name;
    await _tokenStorage.saveName(name);
    notifyListeners();
  }

  Future<void> updatePreferredLanguage(String lang) async {
    _preferredLanguage = lang;
    await _tokenStorage.saveLanguage(lang);
    notifyListeners();
  }

  Future<void> logout() async {
    await _tokenStorage.clear();
    _isAuthenticated = false;
    _userName = null;
    _userEmail = null;
    _error = null;
    notifyListeners();
  }
}
