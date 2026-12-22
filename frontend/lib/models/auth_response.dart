class AuthResponse {
  final String token;
  final int userId;
  final String name;
  final String email;
  final String preferredLanguage;

  AuthResponse({
    required this.token,
    required this.userId,
    required this.name,
    required this.email,
    required this.preferredLanguage,
  });

  factory AuthResponse.fromJson(Map<String, dynamic> json) {
    return AuthResponse(
      token: json['token'] as String,
      userId: (json['userId'] as num).toInt(),
      name: json['name'] as String,
      email: json['email'] as String,
      preferredLanguage: (json['preferredLanguage'] as String?) ?? 'en',
    );
  }
}
