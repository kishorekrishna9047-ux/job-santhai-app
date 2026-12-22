import 'dart:typed_data';
import 'package:dio/dio.dart';

Future<Uint8List> loadAudioBytesFromPath(String path) async {
  final resp = await Dio().get<List<int>>(
    path,
    options: Options(responseType: ResponseType.bytes),
  );
  return Uint8List.fromList(resp.data ?? const <int>[]);
}
