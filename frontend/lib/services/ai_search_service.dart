import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import '../core/api_config.dart';
import '../core/token_storage.dart';
import '../models/job_models.dart';

class AiSearchResult {
  final String reply;
  final String intent;
  final String language;
  final String toolUsed;
  final List<SuggestedJobModel> jobs;
  final bool requiresConfirmation;
  final List<int> pendingJobIds;
  final List<int> appliedJobIds;
  final Map<String, dynamic>? searchContext;
  final String? transcript;

  AiSearchResult({
    required this.reply,
    required this.intent,
    required this.language,
    this.toolUsed = 'search_jobs',
    required this.jobs,
    this.requiresConfirmation = false,
    this.pendingJobIds = const [],
    this.appliedJobIds = const [],
    this.searchContext,
    this.transcript,
  });
}

class AiSearchService {
  final Dio _dio;
  final TokenStorage _tokenStorage;
  VoidCallback? onUnauthorized;

  AiSearchService({TokenStorage? tokenStorage, this.onUnauthorized})
      : _tokenStorage = tokenStorage ?? TokenStorage(),
        _dio = Dio(
          BaseOptions(
            baseUrl: ApiConfig.aiServiceUrl,
            connectTimeout: const Duration(seconds: 15),
            receiveTimeout: const Duration(seconds: 60),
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

  Future<AiSearchResult> sendAgentChat({
    required String message,
    required String language,
    bool confirmApply = false,
    List<int> pendingJobIds = const [],
    Map<String, dynamic>? searchContext,
  }) async {
    final res = await _dio.post(
      '/api/ai/agent/chat',
      data: {
        'message': message,
        'language': language,
        'confirm_apply': confirmApply,
        if (pendingJobIds.isNotEmpty) 'pending_job_ids': pendingJobIds,
        if (searchContext != null) 'search_context': searchContext,
      },
    );
    return _parseAgentResponse(res.data as Map<String, dynamic>, language);
  }

  Future<AiSearchResult> searchWithText({
    required String query,
    required String language,
    Map<String, dynamic>? searchContext,
  }) async {
    return sendAgentChat(
      message: query,
      language: language,
      searchContext: searchContext,
    );
  }

  Future<String?> transcribeVoiceAudio({
    required List<int> audioBytes,
    required String filename,
    String language = 'auto',
  }) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(audioBytes, filename: filename),
      'language': language,
    });
    final res = await _dio.post('/api/ai/voice/transcribe', data: formData);
    final data = res.data as Map<String, dynamic>;
    return data['transcript'] as String?;
  }

  Future<AiSearchResult> searchWithVoiceAudio({
    required List<int> audioBytes,
    required String filename,
    String language = 'auto',
    bool confirmApply = false,
    List<int> pendingJobIds = const [],
  }) async {
    final formData = FormData.fromMap({
      'file': MultipartFile.fromBytes(audioBytes, filename: filename),
      'language': language,
      'confirm_apply': confirmApply.toString(),
      if (pendingJobIds.isNotEmpty)
        'pending_job_ids': pendingJobIds.join(','),
    });
    final res = await _dio.post('/api/ai/voice/agent', data: formData);
    final data = res.data as Map<String, dynamic>;
    final agent = (data['agent_response'] as Map<String, dynamic>?) ?? {};
    return _parseAgentResponse(
      agent,
      language,
      transcript: data['transcript'] as String?,
    );
  }

  AiSearchResult _parseAgentResponse(
    Map<String, dynamic> data,
    String defaultLanguage, {
    String? transcript,
  }) {
    final rawJobs = (data['jobs'] as List<dynamic>?) ?? [];
    final toolResult = (data['tool_result'] as Map<String, dynamic>?) ?? {};
    final pendingIds = ((data['pending_job_ids'] as List<dynamic>?) ?? [])
        .map((e) => (e as num).toInt())
        .toList();
    final appliedIds = ((toolResult['applied_job_ids'] as List<dynamic>?) ?? [])
        .map((e) => (e as num).toInt())
        .toList();

    return AiSearchResult(
      transcript: transcript,
      reply: (data['reply'] as String?) ?? '',
      intent: (data['intent'] as String?) ?? 'search_jobs',
      language: (data['language'] as String?) ?? defaultLanguage,
      toolUsed: (data['tool_used'] as String?) ?? 'none',
      jobs: rawJobs
          .map((e) => SuggestedJobModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      requiresConfirmation: (data['requires_confirmation'] as bool?) ?? false,
      pendingJobIds: pendingIds,
      appliedJobIds: appliedIds,
      searchContext: data['search_context'] as Map<String, dynamic>?,
    );
  }
}
