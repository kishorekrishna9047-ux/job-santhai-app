import 'package:flutter/foundation.dart';
import '../core/token_storage.dart';
import '../models/chat_models.dart';
import '../models/job_models.dart';
import '../services/api_client.dart';
import '../services/chat_service.dart';
import '../services/job_service.dart';

class ChatProvider extends ChangeNotifier {
  final ChatService _chatService;
  final JobService _jobService;
  final TokenStorage _tokenStorage;

  int? _sessionId;
  String _language = 'en';
  String _currentStep = 'ROLE';
  bool _profileComplete = false;
  bool _awaitingApplyConfirmation = false;
  bool _isLoading = false;
  String? _error;
  List<ChatMessageModel> _messages = [];
  CandidateProfileModel? _profile;
  List<SuggestedJobModel> _suggestedJobs = [];

  ChatProvider({
    required ChatService chatService,
    required JobService jobService,
    required TokenStorage tokenStorage,
  })  : _chatService = chatService,
        _jobService = jobService,
        _tokenStorage = tokenStorage;

  int? get sessionId => _sessionId;
  String get language => _language;
  String get currentStep => _currentStep;
  bool get profileComplete => _profileComplete;
  bool get awaitingApplyConfirmation => _awaitingApplyConfirmation;
  bool get isLoading => _isLoading;
  String? get error => _error;
  List<ChatMessageModel> get messages => _messages;
  CandidateProfileModel? get profile => _profile;
  List<SuggestedJobModel> get suggestedJobs => _suggestedJobs;

  Future<String?> initChat({String? preferredLanguage}) async {
    _language =
        preferredLanguage ?? (await _tokenStorage.getLanguage()) ?? 'en';
    _isLoading = true;
    _error = null;
    notifyListeners();
    try {
      final res = await _chatService.startChat(language: _language);
      _applyResponse(res);
      if (_profileComplete) {
        _suggestedJobs = await _jobService.getSuggestedJobs();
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

  Future<void> toggleLanguage() async {
    _language = _language == 'en' ? 'ta' : 'en';
    await _tokenStorage.saveLanguage(_language);
    notifyListeners();
  }

  Future<String?> sendMessage(String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return null;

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

      if (_profileComplete && _suggestedJobs.isEmpty) {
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

  void _applyResponse(ChatResponseModel res) {
    _sessionId = res.sessionId;
    _language = res.language;
    _currentStep = res.currentStep;
    _profileComplete = res.profileComplete;
    _awaitingApplyConfirmation = res.awaitingApplyConfirmation;
    _messages = res.messages;
    _profile = res.profile;
  }

  void reset() {
    _sessionId = null;
    _messages = [];
    _profile = null;
    _suggestedJobs = [];
    _profileComplete = false;
    _awaitingApplyConfirmation = false;
    _error = null;
    notifyListeners();
  }
}
