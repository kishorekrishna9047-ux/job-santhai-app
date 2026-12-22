import 'dart:io';
import 'dart:typed_data';

Future<Uint8List> loadAudioBytesFromPath(String path) async {
  final file = File(path);
  return await file.readAsBytes();
}
