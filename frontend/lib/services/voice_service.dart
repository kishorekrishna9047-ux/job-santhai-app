import 'package:flutter_tts/flutter_tts.dart';
import 'package:speech_to_text/speech_to_text.dart';

class VoiceService {
  final SpeechToText _speech = SpeechToText();
  final FlutterTts _tts = FlutterTts();

  bool _speechInitialized = false;
  bool _ttsEnabled = true;

  bool get ttsEnabled => _ttsEnabled;
  bool get isListening => _speech.isListening;

  void setTtsEnabled(bool enabled) {
    _ttsEnabled = enabled;
    if (!enabled) {
      _tts.stop();
    }
  }

  String localeFor(String language) => language == 'ta' ? 'ta-IN' : 'en-IN';

  Future<void> speak(String text, String language) async {
    if (!_ttsEnabled || text.trim().isEmpty) return;
    await _tts.stop();
    await _tts.setLanguage(localeFor(language));
    await _tts.setSpeechRate(0.48);
    await _tts.setPitch(1.0);
    await _tts.speak(text);
  }

  Future<void> stopSpeaking() async {
    await _tts.stop();
  }

  Future<bool> startListening({
    required String language,
    required void Function(String recognizedText) onResult,
    required void Function(String status) onStatus,
  }) async {
    await stopSpeaking();
    if (!_speechInitialized) {
      _speechInitialized = await _speech.initialize(
        onStatus: onStatus,
        onError: (_) => onStatus('error'),
      );
    }
    if (!_speechInitialized) return false;

    await _speech.listen(
      localeId: localeFor(language),
      listenOptions: SpeechListenOptions(
        listenMode: ListenMode.confirmation,
        partialResults: true,
      ),
      onResult: (result) {
        onResult(result.recognizedWords);
      },
    );
    return true;
  }

  Future<void> stopListening() async {
    if (_speech.isListening) {
      await _speech.stop();
    }
  }

  void dispose() {
    _tts.stop();
    _speech.stop();
  }
}
