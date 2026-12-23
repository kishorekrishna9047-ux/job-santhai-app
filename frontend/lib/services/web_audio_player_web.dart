// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use
import 'dart:async';
import 'dart:html' as html;
import 'dart:typed_data';

html.AudioElement? _activeAudio;
String? _activeUrl;
Completer<bool>? _activeCompleter;
StreamSubscription<html.Event>? _activeEndedSub;
StreamSubscription<html.Event>? _activeErrSub;

Future<bool> playAudioBytes(Uint8List bytes, String mimeType) async {
  await stopWebAudio();
  if (bytes.isEmpty) return false;

  final blob = html.Blob([bytes], mimeType);
  final url = html.Url.createObjectUrlFromBlob(blob);
  final audio = html.AudioElement(url);
  final completer = Completer<bool>();
  _activeAudio = audio;
  _activeUrl = url;
  _activeCompleter = completer;

  void cleanup(bool ok) {
    _activeEndedSub?.cancel();
    _activeErrSub?.cancel();
    _activeEndedSub = null;
    _activeErrSub = null;
    if (_activeUrl == url) {
      html.Url.revokeObjectUrl(url);
      _activeUrl = null;
      _activeAudio = null;
      _activeCompleter = null;
    }
    if (!completer.isCompleted) completer.complete(ok);
  }

  _activeEndedSub = audio.onEnded.listen((_) => cleanup(true));
  _activeErrSub = audio.onError.listen((_) => cleanup(false));

  try {
    await audio.play();
  } catch (_) {
    cleanup(false);
  }
  return completer.future;
}

Future<void> stopWebAudio() async {
  _activeEndedSub?.cancel();
  _activeErrSub?.cancel();
  _activeEndedSub = null;
  _activeErrSub = null;

  final audio = _activeAudio;
  if (audio != null) {
    audio.pause();
    audio.currentTime = 0;
    _activeAudio = null;
  }
  final url = _activeUrl;
  if (url != null) {
    html.Url.revokeObjectUrl(url);
    _activeUrl = null;
  }
  final completer = _activeCompleter;
  _activeCompleter = null;
  if (completer != null && !completer.isCompleted) {
    // Complete with true so callers treat explicit stop cleanly without fallback TTS
    completer.complete(true);
  }
}
