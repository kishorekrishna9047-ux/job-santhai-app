import 'package:flutter_test/flutter_test.dart';
import 'package:jobsanthai_app/services/voice_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('splitBilingualSegments preserves all Tamil and English words in order', () {
    final service = VoiceService();
    const mixed =
        'உங்களுக்கு Driver job கிடைத்துள்ளது. இந்த வேலை Trichy-ல் உள்ளது.';
    final segments = service.splitBilingualSegments(mixed, 'ta');

    expect(segments.length, greaterThanOrEqualTo(4));
    expect(segments[0].locale, 'ta-IN');
    expect(segments[0].text, contains('உங்களுக்கு'));
    expect(segments[1].locale, 'en-IN');
    expect(segments[1].text, contains('Driver job'));
    expect(segments.any((s) => s.locale == 'en-IN' && s.text.contains('Trichy')),
        isTrue);
    expect(segments.any((s) => s.locale == 'ta-IN' && s.text.contains('உள்ளது.')),
        isTrue);
  });
}
