class ChatMessageModel {
  final int? id;
  final String sender; // 'USER' or 'BOT'
  final String messageText;
  final String language;

  ChatMessageModel({
    this.id,
    required this.sender,
    required this.messageText,
    required this.language,
  });

  bool get isBot => sender.toUpperCase() == 'BOT';

  factory ChatMessageModel.fromJson(Map<String, dynamic> json) {
    return ChatMessageModel(
      id: (json['id'] as num?)?.toInt(),
      sender: (json['sender'] as String?) ?? 'BOT',
      messageText: (json['messageText'] as String?) ?? '',
      language: (json['language'] as String?) ?? 'en',
    );
  }
}

class CandidateProfileModel {
  final String? role;
  final String? city;
  final String? skills;
  final String? experience;
  final String? shift;
  final int? expectedSalary;

  CandidateProfileModel({
    this.role,
    this.city,
    this.skills,
    this.experience,
    this.shift,
    this.expectedSalary,
  });

  factory CandidateProfileModel.fromJson(Map<String, dynamic> json) {
    return CandidateProfileModel(
      role: json['role'] as String?,
      city: json['city'] as String?,
      skills: json['skills'] as String?,
      experience: json['experience'] as String?,
      shift: json['shift'] as String?,
      expectedSalary: (json['expectedSalary'] as num?)?.toInt(),
    );
  }
}

class ChatResponseModel {
  final int sessionId;
  final String language;
  final String currentStep;
  final bool profileComplete;
  final bool awaitingApplyConfirmation;
  final bool applyConfirmed;
  final String botReply;
  final List<ChatMessageModel> messages;
  final CandidateProfileModel? profile;

  ChatResponseModel({
    required this.sessionId,
    required this.language,
    required this.currentStep,
    required this.profileComplete,
    required this.awaitingApplyConfirmation,
    required this.applyConfirmed,
    required this.botReply,
    required this.messages,
    this.profile,
  });

  factory ChatResponseModel.fromJson(Map<String, dynamic> json) {
    final rawMessages = (json['messages'] as List<dynamic>?) ?? [];
    return ChatResponseModel(
      sessionId: (json['sessionId'] as num).toInt(),
      language: (json['language'] as String?) ?? 'en',
      currentStep: (json['currentStep'] as String?) ?? 'ROLE',
      profileComplete: (json['profileComplete'] as bool?) ?? false,
      awaitingApplyConfirmation:
          (json['awaitingApplyConfirmation'] as bool?) ?? false,
      applyConfirmed: (json['applyConfirmed'] as bool?) ?? false,
      botReply: (json['botReply'] as String?) ?? '',
      messages: rawMessages
          .map((e) => ChatMessageModel.fromJson(e as Map<String, dynamic>))
          .toList(),
      profile: json['profile'] != null
          ? CandidateProfileModel.fromJson(
              json['profile'] as Map<String, dynamic>)
          : null,
    );
  }
}
