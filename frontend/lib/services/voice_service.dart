import 'dart:async';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:record/record.dart';
import 'package:speech_to_text/speech_to_text.dart';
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
  final SpeechToText _speech = SpeechToText();
  final FlutterTts _tts = FlutterTts();
  final Dio _ttsDio = Dio(
    BaseOptions(
      baseUrl: kIsWeb ? 'http://127.0.0.1:8000' : 'http://10.0.2.2:8000',
      connectTimeout: const Duration(seconds: 5),
      receiveTimeout: const Duration(seconds: 15),
    ),
  );

  final Map<String, Uint8List> _ttsAudioCache = {};
  bool _ttsInitialized = false;
  bool _speechInitialized = false;
  bool _ttsEnabled = true;
  bool _isSpeaking = false;
  String? _lastSpokenText;
  bool _isRecording = false;
  bool _usingLiveStt = false;
  int _speechGeneration = 0;
  AudioEncoder _activeEncoder = AudioEncoder.opus;

  List<InputDevice> _inputDevices = [];
  InputDevice? _selectedDevice;

  static final RegExp _tamilCharRegex = RegExp(r'[\u0B80-\u0BFF]');
  static final RegExp _latinCharRegex = RegExp(r'[A-Za-z]');

  bool get ttsEnabled => _ttsEnabled;
  bool get isSpeaking => _isSpeaking;
  String? get currentSpeakingText => _isSpeaking ? _lastSpokenText : null;
  bool get isListening => _isRecording;
  bool get usingLiveStt => _usingLiveStt;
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

  List<String> _splitIntoSentences(String text) {
    final parts = text
        .split(RegExp(r'(?<=[.!?\n])\s+'))
        .map((s) => s.trim())
        .where((s) => s.isNotEmpty)
        .toList();
    return parts.isEmpty ? [text.trim()] : parts;
  }

  Future<Uint8List?> _fetchTtsAudio(String sentence, String language) async {
    final key = '$language::$sentence';
    final cached = _ttsAudioCache[key];
    if (cached != null) return cached;
    try {
      final resp = await _ttsDio.post<List<int>>(
        '/api/ai/voice/tts',
        data: {'text': sentence, 'language': language},
        options: Options(responseType: ResponseType.bytes),
      );
      final bytes = Uint8List.fromList(resp.data ?? const <int>[]);
      if (bytes.isNotEmpty) {
        if (_ttsAudioCache.length > 40) {
          _ttsAudioCache.remove(_ttsAudioCache.keys.first);
        }
        _ttsAudioCache[key] = bytes;
        return bytes;
      }
    } catch (_) {}
    return null;
  }

  Future<void> _ensureTtsInitialized() async {
    if (_ttsInitialized) return;
    _ttsInitialized = true;
    try {
      await _tts.awaitSpeakCompletion(true);
    } catch (_) {}
  }

  /// Toggles playback for a specific message: stops if already playing it,
  /// otherwise stops any other speech and plays this message.
  Future<bool> toggleSpeak(String text, String language) async {
    final cleaned = text.trim();
    if (cleaned.isEmpty) return false;
    if (_isSpeaking && _lastSpokenText == cleaned) {
      await stopSpeaking();
      return false;
    }
    await speak(cleaned, language);
    return true;
  }

  /// Fast sentence-level TTS: starts playing sentence 1 immediately while
  /// prefetching sentence 2 in parallel, with caching and safe fallback.
  Future<void> speak(String text, String language) async {
    final cleaned = text.trim();
    if (!_ttsEnabled || cleaned.isEmpty) return;

    final gen = ++_speechGeneration;
    _isSpeaking = true;
    _lastSpokenText = cleaned;
    await stopSpeakingInternal();

    final sentences = _splitIntoSentences(cleaned);

    try {
      if (kIsWeb) {
        Future<Uint8List?> nextAudioFuture =
            _fetchTtsAudio(sentences[0], language);
        for (var i = 0; i < sentences.length; i++) {
          if (gen != _speechGeneration || !_ttsEnabled) return;
          final currentBytes = await nextAudioFuture;
          // Prefetch next sentence in parallel while current sentence plays
          if (i + 1 < sentences.length) {
            nextAudioFuture = _fetchTtsAudio(sentences[i + 1], language);
          }
          if (gen != _speechGeneration || !_ttsEnabled) return;

          if (currentBytes != null && currentBytes.isNotEmpty) {
            final played = await playAudioBytes(currentBytes, 'audio/mpeg');
            if (played) continue;
          }
          // Fallback for this sentence only if backend TTS failed before playback
          await _speakViaDeviceTts(sentences[i], language, gen);
        }
        return;
      }

      for (final s in sentences) {
        if (gen != _speechGeneration || !_ttsEnabled) break;
        await _speakViaDeviceTts(s, language, gen);
      }
    } finally {
      if (gen == _speechGeneration) {
        _isSpeaking = false;
      }
    }
  }

  Future<void> _speakViaDeviceTts(String text, String language, int gen) async {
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
    _isSpeaking = false;
    _lastSpokenText = null;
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

  /// Starts Google-Search-style live speech recognition streaming interim
  /// words into [onLiveText], or falls back to audio recording for Whisper.
  Future<String?> startLiveListening({
    required String language,
    required void Function(String text, bool isFinal) onLiveText,
    required VoidCallback onListeningStopped,
  }) async {
    if (_isRecording) return null;
    await stopSpeaking();

    try {
      if (!_speechInitialized) {
        _speechInitialized = await _speech.initialize(
          onStatus: (status) {
            if ((status == 'notListening' || status == 'done') &&
                _isRecording &&
                _usingLiveStt) {
              _isRecording = false;
              _usingLiveStt = false;
              onListeningStopped();
            }
          },
          onError: (_) {
            if (_isRecording && _usingLiveStt) {
              _isRecording = false;
              _usingLiveStt = false;
              onListeningStopped();
            }
          },
        );
      }

      if (_speechInitialized) {
        _usingLiveStt = true;
        _isRecording = true;
        await _speech.listen(
          localeId: localeFor(language),
          listenOptions: SpeechListenOptions(
            listenMode: ListenMode.dictation,
            partialResults: true,
            cancelOnError: false,
          ),
          onResult: (res) {
            onLiveText(res.recognizedWords, res.finalResult);
          },
        );
        return null;
      }
    } catch (_) {
      _usingLiveStt = false;
      _isRecording = false;
    }

    // Fallback to full audio capture -> Whisper STT
    _usingLiveStt = false;
    return startRecording();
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

  /// Stops either live STT or audio recording. Returns RecordedAudio only when
  /// Whisper fallback was used; returns null for live STT (text already in input).
  Future<RecordedAudio?> stopRecording() async {
    if (!_isRecording) return null;
    _isRecording = false;

    if (_usingLiveStt) {
      _usingLiveStt = false;
      try {
        await _speech.stop();
      } catch (_) {}
      return null;
    }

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
      if (_usingLiveStt) {
        _speech.stop();
      } else {
        _recorder.stop().catchError((_) => null);
      }
    }
    _recorder.dispose();
  }
}
