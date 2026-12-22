import '../models/chat_models.dart';
import 'api_client.dart';

class ChatService {
  final ApiClient _client;

  ChatService(this._client);

  Future<ChatResponseModel> startChat({required String language}) async {
    final res = await _client.dio.post(
      '/api/chat/start',
      data: {'language': language},
    );
    return ChatResponseModel.fromJson(res.data as Map<String, dynamic>);
  }

  Future<ChatResponseModel> sendMessage({
    required int? sessionId,
    required String message,
    required String language,
  }) async {
    final res = await _client.dio.post(
      '/api/chat/message',
      data: {
        'sessionId': sessionId,
        'message': message,
        'language': language,
      },
    );
    return ChatResponseModel.fromJson(res.data as Map<String, dynamic>);
  }
}
