// ignore_for_file: avoid_web_libraries_in_flutter, deprecated_member_use
import 'dart:async';
import 'dart:html' as html;
import 'dart:typed_data';

html.AudioElement? _activeAudio;
String? _activeUrl;

Future<bool> playAudioBytes(Uint8List bytes, String mimeType) async {
  await stopWebAudio();
  if (bytes.isEmpty) return false;

  final blob = html.Blob([bytes], mimeType);
  final url = html.Url.createObjectUrlFromBlob(blob);
  final audio = html.AudioElement(url);
  _activeAudio = audio;
  _activeUrl = url;

  final completer = Completer<bool>();
  late StreamSubscription<html.Event> endedSub;
  late StreamSubscription<html.Event> errSub;

  void cleanup(bool ok) {
    endedSub.cancel();
    errSub.cancel();
    if (_activeUrl == url) {
      html.Url.revokeObjectUrl(url);
      _activeUrl = null;
      _activeAudio = null;
    }
    if (!completer.isCompleted) completer.complete(ok);
  }

  endedSub = audio.onEnded.listen((_) => cleanup(true));
  errSub = audio.onError.listen((_) => cleanup(false));

  try {
    await audio.play();
  } catch (_) {
    cleanup(false);
  }
  return completer.future;
}

Future<void> stopWebAudio() async {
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
}
