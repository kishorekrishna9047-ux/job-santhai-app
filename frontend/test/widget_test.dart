import 'package:flutter_test/flutter_test.dart';
import 'package:jobsanthai_app/main.dart';

void main() {
  testWidgets('App renders LoginScreen initially', (WidgetTester tester) async {
    await tester.pumpWidget(const JobSanthaiApp());
    expect(find.text('JobSanthai'), findsOneWidget);
    expect(find.text('Login'), findsOneWidget);
  });
}
