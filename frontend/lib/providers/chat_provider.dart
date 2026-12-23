import 'package:flutter/foundation.dart';
import '../core/token_storage.dart';
import '../models/chat_models.dart';
import '../models/job_models.dart';
import '../services/ai_search_service.dart';
import '../services/api_client.dart';
import '../services/chat_service.dart';
import '../services/job_service.dart';

enum VoiceInteractionStage {
  idle,
  listening,
  analysing,
  searching,
  speaking,
}

class ChatProvider extends ChangeNotifier {
  final ChatService _chatService;
  final JobService _jobService;
  final AiSearchService _aiSearchService;
  final TokenStorage _tokenStorage;

  int? _sessionId;
  String? _activeUserEmail;
  String? _activeUserName;
  String _language = 'en';
  String _currentStep = 'ROLE';
  bool _profileComplete = false;
  bool _awaitingApplyConfirmation = false;
  bool _aiSearchMode = true;
  bool _isLoading = false;
  VoiceInteractionStage _voiceStage = VoiceInteractionStage.idle;
  String? _error;
  List<ChatMessageModel> _messages = [];
  CandidateProfileModel? _profile;
  List<SuggestedJobModel> _suggestedJobs = [];
  Map<String, dynamic>? _aiSearchContext;
  List<int> _pendingAiJobIds = [];

  ChatProvider({
    required ChatService chatService,
    required JobService jobService,
    AiSearchService? aiSearchService,
    required TokenStorage tokenStorage,
  })  : _chatService = chatService,
        _jobService = jobService,
        _aiSearchService =
            aiSearchService ?? AiSearchService(tokenStorage: tokenStorage),
        _tokenStorage = tokenStorage;

  int? get sessionId => _sessionId;
  String get language => _language;
  String get currentStep => _currentStep;
  bool get profileComplete => _profileComplete;
  bool get awaitingApplyConfirmation => _awaitingApplyConfirmation;
  bool get aiSearchMode => _aiSearchMode;
  bool get isLoading => _isLoading;
  VoiceInteractionStage get voiceStage => _voiceStage;
  String? get error => _error;
  List<ChatMessageModel> get messages => _messages;
  CandidateProfileModel? get profile => _profile;
  List<SuggestedJobModel> get suggestedJobs => _suggestedJobs;

  void setVoiceStage(VoiceInteractionStage stage) {
    _voiceStage = stage;
    notifyListeners();
  }

  /// Always starts a fresh conversation for each new login/session.
  /// Never displays another user's or previous session's messages.
  Future<String?> initChat({
    String? preferredLanguage,
    String? userEmail,
    String? userName,
  }) async {
    final storedEmail = userEmail ?? await _tokenStorage.getEmail();
    final storedName = userName ?? (await _tokenStorage.getName()) ?? 'there';

    // Reset state on user switch or fresh session
    if (_activeUserEmail != storedEmail || _messages.isEmpty) {
      reset(keepActiveUser: false);
      _activeUserEmail = storedEmail;
      _activeUserName = storedName;
    }

    _language =
        preferredLanguage ?? (await _tokenStorage.getLanguage()) ?? 'en';
    _error = null;

    final welcome = _buildWelcomeMessage(storedName, _language);
    _messages = [
      ChatMessageModel(
        sender: 'BOT',
        messageText: welcome,
        language: _language,
      ),
    ];
    notifyListeners();
    return welcome;
  }

  String startFreshChat({String? userName}) {
    final name = userName ?? _activeUserName ?? 'there';
    _activeUserName = name;
    reset(keepActiveUser: true);
    final welcome = _buildWelcomeMessage(name, _language);
    _messages = [
      ChatMessageModel(
        sender: 'BOT',
        messageText: welcome,
        language: _language,
      ),
    ];
    notifyListeners();
    return welcome;
  }

  String _buildWelcomeMessage(String name, String lang) {
    if (lang == 'ta') {
      return 'வணக்கம் $name! JobSanthai AI Job Assistant-க்கு உங்களை வரவேற்கிறேன். நான் உங்களுக்கு வேலை தேட உதவுகிறேன். உங்களுக்கு என்ன மாதிரியான வேலை வேண்டும்?';
    }
    return 'Hello $name! Welcome to JobSanthai. I am your AI Job Assistant. I\'ll help you find suitable job opportunities. What type of job are you looking for?';
  }

  Future<void> setLanguage(String lang) async {
    final normalized = lang == 'ta' ? 'ta' : 'en';
    if (_language == normalized) return;
    _language = normalized;
    await _tokenStorage.saveLanguage(_language);

    if (_aiSearchContext != null) {
      _aiSearchContext = {
        ..._aiSearchContext!,
        'active_language': normalized == 'ta' ? 'Tamil' : 'English',
        'language_manually_selected': true,
      };
    }

    final name = _activeUserName ?? (await _tokenStorage.getName()) ?? 'there';
    if (_messages.length <= 1 &&
        (_messages.isEmpty || _messages.first.isBot)) {
      _messages = [
        ChatMessageModel(
          sender: 'BOT',
          messageText: _buildWelcomeMessage(name, _language),
          language: _language,
        ),
      ];
    }
    notifyListeners();
  }

  Future<void> toggleLanguage() async {
    await setLanguage(_language == 'en' ? 'ta' : 'en');
  }

  void toggleAiSearchMode() {
    _aiSearchMode = !_aiSearchMode;
    notifyListeners();
  }

  Future<String?> sendMessage(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty || _isLoading) return null;

    if (_aiSearchMode) {
      return _sendAiSearchMessage(trimmed);
    }

    _isLoading = true;
    _error = null;
    _messages = [
      ..._messages,
      ChatMessageModel(
          sender: 'USER', messageText: trimmed, language: _language),
    ];
    notifyListeners();

    try {
      final res = await _chatService.sendMessage(
        sessionId: _sessionId,
        message: trimmed,
        language: _language,
      );
      _applyResponse(res);

      if (_profileComplete) {
        _suggestedJobs = await _jobService.getSuggestedJobs();
      }

      if (res.applyConfirmed) {
        final jobIds = _suggestedJobs.map((j) => j.id).toList();
        final applyRes = await _jobService.applyAll(
          jobIds: jobIds,
          language: _language,
        );
        _suggestedJobs = await _jobService.getSuggestedJobs();
        _messages = [
          ..._messages,
          ChatMessageModel(
            sender: 'BOT',
            messageText: applyRes.message,
            language: _language,
          ),
        ];
        return applyRes.message;
      }

      return res.botReply;
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
      return null;
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<String?> _sendAiSearchMessage(String query) async {
    _isLoading = true;
    _voiceStage = VoiceInteractionStage.searching;
    _error = null;
    _messages = [
      ..._messages,
      ChatMessageModel(sender: 'USER', messageText: query, language: _language),
    ];
    notifyListeners();

    try {
      final lower = query.toLowerCase().trim();
      final isExplicitConfirm = _awaitingApplyConfirmation &&
          (lower == 'yes' ||
              lower == 'y' ||
              lower == 'ok' ||
              lower == 'confirm' ||
              lower.contains('ஆம்') ||
              lower.contains('சரி'));
      final res = await _aiSearchService.sendAgentChat(
        message: query,
        language: _language,
        confirmApply: isExplicitConfirm,
        pendingJobIds: _pendingAiJobIds,
        searchContext: _aiSearchContext,
      );
      return _handleAiResult(res);
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
      return null;
    } finally {
      _isLoading = false;
      if (_voiceStage == VoiceInteractionStage.searching) {
        _voiceStage = VoiceInteractionStage.idle;
      }
      notifyListeners();
    }
  }

  /// Transcribes recorded audio via Whisper WITHOUT submitting to the AI Agent.
  Future<String?> transcribeVoiceAudio({
    required List<int> audioBytes,
    required String filename,
  }) async {
    if (_isLoading) return null;

    _isLoading = true;
    _voiceStage = VoiceInteractionStage.analysing;
    _error = null;
    notifyListeners();

    try {
      final transcript = await _aiSearchService.transcribeVoiceAudio(
        audioBytes: audioBytes,
        filename: filename,
        language: 'auto',
      );
      return transcript?.trim();
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
      return null;
    } finally {
      _isLoading = false;
      _voiceStage = VoiceInteractionStage.idle;
      notifyListeners();
    }
  }

  /// Automatically transcribes audio via Whisper and runs the AI Agent workflow.
  Future<AiSearchResult?> sendVoiceAudio({
    required List<int> audioBytes,
    required String filename,
  }) async {
    if (_isLoading) return null;

    _isLoading = true;
    _voiceStage = VoiceInteractionStage.analysing;
    _error = null;
    notifyListeners();

    try {
      final pendingIds = _pendingAiJobIds.isNotEmpty
          ? _pendingAiJobIds
          : _suggestedJobs.map((j) => j.id).toList();

      final res = await _aiSearchService.searchWithVoiceAudio(
        audioBytes: audioBytes,
        filename: filename,
        language: 'auto',
        confirmApply: _awaitingApplyConfirmation,
        pendingJobIds: pendingIds,
      );

      final spokenText = (res.transcript ?? '').trim();
      if (spokenText.isNotEmpty) {
        _messages = [
          ..._messages,
          ChatMessageModel(
            sender: 'USER',
            messageText: spokenText,
            language: res.language.toLowerCase() == 'tamil' ? 'ta' : 'en',
          ),
        ];
      }

      _handleAiResult(res);
      return res;
    } catch (e) {
      _error = ApiClient.extractErrorMessage(e);
      return null;
    } finally {
      _isLoading = false;
      if (_voiceStage == VoiceInteractionStage.analysing ||
          _voiceStage == VoiceInteractionStage.searching) {
        _voiceStage = VoiceInteractionStage.idle;
      }
      notifyListeners();
    }
  }

  String _handleAiResult(AiSearchResult res) {
    _aiSearchContext = res.searchContext ?? _aiSearchContext;
    _awaitingApplyConfirmation = res.requiresConfirmation;
    if (res.pendingJobIds.isNotEmpty) {
      _pendingAiJobIds = res.pendingJobIds;
    } else if (!res.requiresConfirmation && res.toolUsed == 'apply_to_jobs') {
      _pendingAiJobIds = [];
    }

    if (res.toolUsed == 'search_jobs' || res.toolUsed == 'match_jobs') {
      _suggestedJobs = res.jobs;
      _profileComplete = res.jobs.isNotEmpty;
    } else if (res.jobs.isNotEmpty) {
      _suggestedJobs = res.jobs;
      _profileComplete = true;
    }
    if (res.appliedJobIds.isNotEmpty) {
      final appliedSet = res.appliedJobIds.toSet();
      _suggestedJobs = _suggestedJobs
          .map((j) => appliedSet.contains(j.id)
              ? j.copyWith(alreadyApplied: true)
              : j)
          .toList();
    }

    final botLangCode = res.language.toLowerCase() == 'tamil' ? 'ta' : 'en';
    _messages = [
      ..._messages,
      ChatMessageModel(
        sender: 'BOT',
        messageText: res.reply,
        language: botLangCode,
      ),
    ];
    return res.reply;
  }

  void _applyResponse(ChatResponseModel res) {
    _sessionId = res.sessionId;
    _language = res.language;
    _currentStep = res.currentStep;
    _profileComplete = res.profileComplete;
    _awaitingApplyConfirmation = res.awaitingApplyConfirmation;
    _messages = res.messages;
    _profile = res.profile;
  }

  void reset({bool keepActiveUser = false}) {
    if (!keepActiveUser) {
      _activeUserEmail = null;
    }
    _sessionId = null;
    _messages = [];
    _profile = null;
    _suggestedJobs = [];
    _aiSearchContext = null;
    _pendingAiJobIds = [];
    _profileComplete = false;
    _awaitingApplyConfirmation = false;
    _voiceStage = VoiceInteractionStage.idle;
    _error = null;
    notifyListeners();
  }
}
