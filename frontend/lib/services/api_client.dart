import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import '../core/api_config.dart';
import '../core/token_storage.dart';

class ApiClient {
  final Dio dio;
  final TokenStorage tokenStorage;
  VoidCallback? onUnauthorized;

  ApiClient({TokenStorage? tokenStorage, this.onUnauthorized})
      : tokenStorage = tokenStorage ?? TokenStorage(),
        dio = Dio(
          BaseOptions(
            baseUrl: ApiConfig.baseUrl,
            connectTimeout: const Duration(seconds: 15),
            receiveTimeout: const Duration(seconds: 30),
            headers: {'Content-Type': 'application/json'},
          ),
        ) {
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) async {
          if (!options.path.startsWith('/api/auth/')) {
            final token = await this.tokenStorage.getToken();
            if (token != null && token.isNotEmpty) {
              options.headers['Authorization'] = 'Bearer $token';
            }
          }
          handler.next(options);
        },
        onError: (error, handler) async {
          if (error.response?.statusCode == 401 &&
              !error.requestOptions.path.startsWith('/api/auth/')) {
            await this.tokenStorage.clear();
            onUnauthorized?.call();
          }
          handler.next(error);
        },
      ),
    );
  }

  static String extractErrorMessage(Object error) {
    if (error is DioException) {
      final data = error.response?.data;
      if (data is Map<String, dynamic> && data['message'] != null) {
        return data['message'].toString();
      }
      if (error.type == DioExceptionType.connectionError ||
          error.type == DioExceptionType.connectionTimeout) {
        return 'Cannot reach server at ${ApiConfig.baseUrl}. Is the backend running?';
      }
      return error.message ?? 'Network error';
    }
    return error.toString();
  }
}
