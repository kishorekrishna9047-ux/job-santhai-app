import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import '../core/api_config.dart';
import '../core/token_storage.dart';
import '../models/dashboard_models.dart';

class DashboardService {
  final Dio _dio;
  final TokenStorage _tokenStorage;
  VoidCallback? onUnauthorized;

  DashboardService({TokenStorage? tokenStorage, this.onUnauthorized})
      : _tokenStorage = tokenStorage ?? TokenStorage(),
        _dio = Dio(
          BaseOptions(
            baseUrl: ApiConfig.aiServiceUrl,
            connectTimeout: const Duration(seconds: 15),
            receiveTimeout: const Duration(seconds: 30),
          ),
        ) {
    _dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          final token = await _tokenStorage.getToken();
          if (token != null && token.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $token';
          }
          handler.next(options);
        },
        onError: (error, handler) async {
          if (error.response?.statusCode == 401) {
            await _tokenStorage.clear();
            onUnauthorized?.call();
          }
          handler.next(error);
        },
      ),
    );
  }

  Future<DashboardData> fetchMyApplications() async {
    final res = await _dio.get('/api/ai/applications/my');
    final data = res.data as Map<String, dynamic>;
    final summary = ApplicationSummary.fromJson(
      (data['summary'] as Map<String, dynamic>?) ?? {},
    );
    final rawApps = (data['applications'] as List<dynamic>?) ?? [];
    return DashboardData(
      summary: summary,
      applications: rawApps
          .map((e) => AppliedJobItem.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }

  Future<Map<String, dynamic>> fetchMyProfile() async {
    final res = await _dio.get('/api/ai/profile/me');
    return res.data as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> updateMyProfile({
    String? name,
    String? preferredLanguage,
    String? role,
    String? city,
    String? skills,
  }) async {
    final res = await _dio.put(
      '/api/ai/profile/me',
      data: {
        if (name != null) 'name': name,
        if (preferredLanguage != null) 'preferred_language': preferredLanguage,
        if (role != null) 'role': role,
        if (city != null) 'city': city,
        if (skills != null) 'skills': skills,
      },
    );
    return res.data as Map<String, dynamic>;
  }
}
