import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:record/record.dart';
import '../core/api_config.dart';
import 'audio_bytes_loader.dart';
import 'web_audio_player.dart';

class RecordedAudio {
  final Uint8List bytes;
  final String filename;

  RecordedAudio({required this.bytes, required this.filename});
}

class TtsSegment {
  final String text;
  final String locale;

  TtsSegment({required this.text, required this.locale});
}

class VoiceService {
  final AudioRecorder _recorder = AudioRecorder();
  final FlutterTts _tts = FlutterTts();
  final Dio _ttsDio = Dio(
    BaseOptions(
      baseUrl: ApiConfig.aiServiceUrl,
      connectTimeout: const Duration(seconds: 10),
      receiveTimeout: const Duration(seconds: 30),
    ),
  );

  bool _ttsInitialized = false;
  bool _ttsEnabled = true;
  bool _isRecording = false;
  int _speechGeneration = 0;
  AudioEncoder _activeEncoder = AudioEncoder.opus;

  List<InputDevice> _inputDevices = [];
  InputDevice? _selectedDevice;

  static final RegExp _tamilCharRegex = RegExp(r'[\u0B80-\u0BFF]');
  static final RegExp _latinCharRegex = RegExp(r'[A-Za-z]');

  bool get ttsEnabled => _ttsEnabled;
  bool get isListening => _isRecording;
  List<InputDevice> get inputDevices => List.unmodifiable(_inputDevices);
  InputDevice? get selectedDevice => _selectedDevice;

  String get selectedDeviceLabel {
    final label = _selectedDevice?.label.trim() ?? '';
    if (label.isNotEmpty) return label;
    return 'Default Microphone';
  }

  void setTtsEnabled(bool enabled) {
    _ttsEnabled = enabled;
    if (!enabled) {
      stopSpeaking();
    }
  }

  String localeFor(String language) {
    final lower = language.toLowerCase();
    return (lower == 'ta' || lower == 'tamil') ? 'ta-IN' : 'en-IN';
  }

  /// Splits mixed Tamil + English text into ordered segments so both Tamil
  /// and English words are spoken completely in sequence without skipping.
  List<TtsSegment> splitBilingualSegments(String text, String hintLanguage) {
    final trimmed = text.trim();
    if (trimmed.isEmpty) return const [];

    final hasTamil = _tamilCharRegex.hasMatch(trimmed);
    final hasLatin = _latinCharRegex.hasMatch(trimmed);

    if (!hasTamil) {
      return [TtsSegment(text: trimmed, locale: 'en-IN')];
    }
    if (!hasLatin) {
      return [TtsSegment(text: trimmed, locale: 'ta-IN')];
    }

    final tokens = trimmed.split(RegExp(r'\s+'));
    final segments = <TtsSegment>[];
    String? currentLocale;
    final buffer = StringBuffer();

    for (final token in tokens) {
      final tokTamil = _tamilCharRegex.hasMatch(token);
      final tokLatin = _latinCharRegex.hasMatch(token);

      String tokLocale;
      if (tokTamil && !tokLatin) {
        tokLocale = 'ta-IN';
      } else if (tokLatin && !tokTamil) {
        tokLocale = 'en-IN';
      } else if (tokTamil && tokLatin) {
        if (buffer.isNotEmpty && currentLocale != null) {
          segments.add(
            TtsSegment(text: buffer.toString().trim(), locale: currentLocale),
          );
          buffer.clear();
        }
        final parts =
            RegExp(r'[\u0B80-\u0BFF]+|[A-Za-z0-9]+|[^\u0B80-\u0BFFA-Za-z0-9]+')
                .allMatches(token)
                .map((m) => m.group(0)!)
                .toList();
        for (final p in parts) {
          final pLocale = _tamilCharRegex.hasMatch(p)
              ? 'ta-IN'
              : (_latinCharRegex.hasMatch(p)
                  ? 'en-IN'
                  : (currentLocale ?? localeFor(hintLanguage)));
          if (currentLocale == null || currentLocale == pLocale) {
            currentLocale = pLocale;
            buffer.write(p);
          } else {
            if (buffer.isNotEmpty) {
              segments.add(
                  TtsSegment(text: buffer.toString().trim(), locale: currentLocale));
              buffer.clear();
            }
            currentLocale = pLocale;
            buffer.write(p);
          }
        }
        buffer.write(' ');
        continue;
      } else {
        tokLocale = currentLocale ?? localeFor(hintLanguage);
      }

      if (currentLocale == null || currentLocale == tokLocale) {
        currentLocale = tokLocale;
        if (buffer.isNotEmpty) buffer.write(' ');
        buffer.write(token);
      } else {
        segments.add(
            TtsSegment(text: buffer.toString().trim(), locale: currentLocale));
        buffer.clear();
        currentLocale = tokLocale;
        buffer.write(token);
      }
    }

    if (buffer.isNotEmpty && currentLocale != null) {
      final rem = buffer.toString().trim();
      if (rem.isNotEmpty) {
        segments.add(TtsSegment(text: rem, locale: currentLocale));
      }
    }
    return segments;
  }

  Future<void> _ensureTtsInitialized() async {
    if (_ttsInitialized) return;
    _ttsInitialized = true;
    try {
      await _tts.awaitSpeakCompletion(true);
    } catch (_) {}
  }

  /// Speaks the complete sentence (Tamil, English, or mixed Tamil+English).
  /// On Web, uses FastAPI's Neural TTS (/api/ai/voice/tts) so Tamil + English
  /// are both spoken clearly even when Windows lacks a local Tamil SAPI voice.
  Future<void> speak(String text, String language) async {
    if (!_ttsEnabled || text.trim().isEmpty) return;

    final gen = ++_speechGeneration;
    await stopSpeakingInternal();

    if (kIsWeb) {
      try {
        final resp = await _ttsDio.post<List<int>>(
          '/api/ai/voice/tts',
          data: {'text': text, 'language': language},
          options: Options(responseType: ResponseType.bytes),
        );
        if (gen != _speechGeneration || !_ttsEnabled) return;
        final bytes = Uint8List.fromList(resp.data ?? const <int>[]);
        if (bytes.isNotEmpty) {
          final played = await playAudioBytes(bytes, 'audio/mpeg');
          if (played) return;
        }
      } catch (_) {
        // Fallback to browser speechSynthesis below if backend TTS is offline
      }
    }

    await _ensureTtsInitialized();
    final segments = splitBilingualSegments(text, language);
    for (final seg in segments) {
      if (gen != _speechGeneration || !_ttsEnabled) break;
      try {
        var targetLocale = seg.locale;
        final available = await _tts.isLanguageAvailable(targetLocale);
        if (available != true) {
          if (targetLocale == 'ta-IN') {
            final taAlt = await _tts.isLanguageAvailable('ta');
            targetLocale = taAlt == true ? 'ta' : 'en-IN';
          } else {
            targetLocale = 'en-US';
          }
        }
        await _tts.setLanguage(targetLocale);
        await _tts.setSpeechRate(0.5);
        await _tts.setPitch(1.0);
        await _tts.speak(seg.text);
      } catch (_) {
        try {
          await _tts.setLanguage('en-US');
          await _tts.speak(seg.text);
        } catch (_) {}
      }
    }
  }

  Future<void> stopSpeakingInternal() async {
    try {
      await stopWebAudio();
    } catch (_) {}
    try {
      await _tts.stop();
    } catch (_) {}
  }

  Future<void> stopSpeaking() async {
    _speechGeneration++;
    await stopSpeakingInternal();
  }

  Future<List<InputDevice>> refreshInputDevices() async {
    try {
      final devices = await _recorder.listInputDevices();
      _inputDevices = devices;

      if (devices.isEmpty) {
        _selectedDevice = null;
        return devices;
      }

      if (_selectedDevice != null) {
        final match = devices.where((d) => d.id == _selectedDevice!.id).toList();
        if (match.isNotEmpty) {
          _selectedDevice = match.first;
          return devices;
        }
      }

      final headsetMatch = devices.where((d) {
        final l = d.label.toLowerCase();
        return l.contains('headset') ||
            l.contains('headphone') ||
            l.contains('earphone') ||
            l.contains('hands-free') ||
            l.contains('bluetooth') ||
            l.contains('airpods') ||
            l.contains('usb') ||
            l.contains('external');
      }).toList();

      _selectedDevice = headsetMatch.isNotEmpty ? headsetMatch.first : devices.first;
    } catch (_) {
      _inputDevices = [];
      _selectedDevice = null;
    }
    return _inputDevices;
  }

  void selectInputDevice(InputDevice? device) {
    _selectedDevice = device;
  }

  Future<AudioEncoder> _pickSupportedWebEncoder() async {
    for (final enc in [
      AudioEncoder.opus,
      AudioEncoder.wav,
      AudioEncoder.aacLc,
    ]) {
      try {
        if (await _recorder.isEncoderSupported(enc)) {
          return enc;
        }
      } catch (_) {}
    }
    return AudioEncoder.opus;
  }

  Future<String?> startRecording() async {
    if (_isRecording) return null;
    await stopSpeaking();

    try {
      final hasPermission = await _recorder.hasPermission();
      if (!hasPermission) {
        return 'Microphone permission denied. Please allow microphone access in your browser address bar.';
      }

      await refreshInputDevices();
      _activeEncoder =
          kIsWeb ? await _pickSupportedWebEncoder() : AudioEncoder.wav;

      final config = kIsWeb
          ? RecordConfig(
              encoder: _activeEncoder,
              device: _selectedDevice,
              echoCancel: true,
              noiseSuppress: true,
              autoGain: true,
            )
          : RecordConfig(
              encoder: AudioEncoder.wav,
              sampleRate: 16000,
              device: _selectedDevice,
            );

      final path = kIsWeb
          ? ''
          : '${DateTime.now().millisecondsSinceEpoch}.wav';

      try {
        await _recorder.start(config, path: path);
      } catch (_) {
        _selectedDevice = null;
        final fallbackConfig = kIsWeb
            ? RecordConfig(encoder: _activeEncoder)
            : const RecordConfig(encoder: AudioEncoder.wav, sampleRate: 16000);
        await _recorder.start(fallbackConfig, path: path);
      }

      _isRecording = true;
      return null;
    } catch (e) {
      _isRecording = false;
      return 'Unable to start microphone recording: $e';
    }
  }

  Future<RecordedAudio?> stopRecording() async {
    if (!_isRecording) return null;
    _isRecording = false;
    try {
      final path = await _recorder.stop();
      if (path == null || path.isEmpty) return null;
      final bytes = await loadAudioBytesFromPath(path);
      if (bytes.isEmpty) return null;
      final ext = kIsWeb
          ? (_activeEncoder == AudioEncoder.wav
              ? 'wav'
              : (_activeEncoder == AudioEncoder.aacLc ? 'm4a' : 'webm'))
          : 'wav';
      return RecordedAudio(
        bytes: bytes,
        filename: 'voice_query_${DateTime.now().millisecondsSinceEpoch}.$ext',
      );
    } catch (_) {
      return null;
    }
  }

  void dispose() {
    stopSpeaking();
    if (_isRecording) {
      _isRecording = false;
      _recorder.stop().catchError((_) => null);
    }
    _recorder.dispose();
  }
}
