import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:jobsanthai_app/core/token_storage.dart';
import 'package:jobsanthai_app/main.dart';
import 'package:jobsanthai_app/providers/auth_provider.dart';
import 'package:jobsanthai_app/providers/chat_provider.dart';
import 'package:jobsanthai_app/providers/dashboard_provider.dart';
import 'package:jobsanthai_app/screens/bot_screen.dart';
import 'package:jobsanthai_app/services/api_client.dart';
import 'package:jobsanthai_app/services/auth_service.dart';
import 'package:jobsanthai_app/services/chat_service.dart';
import 'package:jobsanthai_app/services/dashboard_service.dart';
import 'package:jobsanthai_app/services/job_service.dart';
import 'package:jobsanthai_app/services/voice_service.dart';
import 'package:provider/provider.dart';
import 'package:record/record.dart';

class _FakeVoiceService extends VoiceService {
  bool recording = false;

  @override
  Future<List<InputDevice>> refreshInputDevices() async => const [];

  @override
  Future<void> speak(String text, String language) async {}

  @override
  Future<void> stopSpeaking() async {}

  @override
  Future<String?> startLiveListening({
    required String language,
    required void Function(String text, bool isFinal) onLiveText,
    required VoidCallback onListeningStopped,
  }) async {
    return startRecording();
  }

  @override
  Future<String?> startRecording() async {
    recording = true;
    return null;
  }

  @override
  Future<RecordedAudio?> stopRecording() async {
    recording = false;
    return RecordedAudio(
      bytes: Uint8List.fromList([1, 2, 3, 4]),
      filename: 'voice.webm',
    );
  }

  @override
  void dispose() {}
}

class _FakeChatProvider extends ChatProvider {
  final List<String> sentMessages = [];
  int transcribeCalls = 0;

  _FakeChatProvider()
      : super(
          chatService: ChatService(ApiClient(tokenStorage: TokenStorage())),
          jobService: JobService(ApiClient(tokenStorage: TokenStorage())),
          tokenStorage: TokenStorage(),
        );

  @override
  Future<String?> initChat({
    String? preferredLanguage,
    String? userEmail,
    String? userName,
  }) async =>
      null;

  @override
  Future<String?> transcribeVoiceAudio({
    required List<int> audioBytes,
    required String filename,
  }) async {
    transcribeCalls++;
    return 'Driver job';
  }

  @override
  Future<String?> sendMessage(String text) async {
    sentMessages.add(text);
    return 'Which city or area do you prefer?';
  }
}

void main() {
  testWidgets('App renders LoginScreen initially', (WidgetTester tester) async {
    await tester.pumpWidget(const JobSanthaiApp());
    expect(find.text('JobSanthai'), findsOneWidget);
    expect(find.text('Login'), findsOneWidget);
  });

  testWidgets(
      'Voice recording transcribes into input field without auto-submitting and submits after editing',
      (WidgetTester tester) async {
    final tokenStorage = TokenStorage();
    final apiClient = ApiClient(tokenStorage: tokenStorage);
    final authProvider = AuthProvider(
      authService: AuthService(apiClient),
      tokenStorage: tokenStorage,
    );
    final dashboardProvider = DashboardProvider(
      service: DashboardService(tokenStorage: tokenStorage),
    );
    final fakeChat = _FakeChatProvider();
    final fakeVoice = _FakeVoiceService();

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider<AuthProvider>.value(value: authProvider),
          ChangeNotifierProvider<DashboardProvider>.value(
              value: dashboardProvider),
          ChangeNotifierProvider<ChatProvider>.value(value: fakeChat),
        ],
        child: MaterialApp(
          home: BotScreen(voiceService: fakeVoice),
        ),
      ),
    );
    await tester.pump();

    // Tap 1: start recording
    await tester.tap(find.byIcon(Icons.mic));
    await tester.pump();
    expect(fakeVoice.recording, isTrue);
    expect(fakeChat.sentMessages, isEmpty);

    // Tap 2: stop recording -> Whisper transcription fills TextField, does NOT auto-submit
    await tester.tap(find.byIcon(Icons.stop_rounded));
    await tester.pumpAndSettle();
    expect(fakeVoice.recording, isFalse);
    expect(fakeChat.transcribeCalls, 1);
    expect(fakeChat.sentMessages, isEmpty);

    final textField = tester.widget<TextField>(find.byType(TextField));
    expect(textField.controller?.text, 'Driver job');

    // User edits the transcription
    await tester.enterText(find.byType(TextField), 'Driver job in Trichy');
    await tester.pump();

    // User clicks Send
    await tester.tap(find.byIcon(Icons.send));
    await tester.pump();

    expect(fakeChat.sentMessages, ['Driver job in Trichy']);
    expect(textField.controller?.text, isEmpty);
  });
}
