import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:vibefit_app/main.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  testWidgets('VibeFit home screen loads', (WidgetTester tester) async {
    await tester.pumpWidget(const VibeFitApp());
    await tester.pumpAndSettle();

    expect(find.text('VibeFit AI'), findsOneWidget);
    expect(find.text('Shopping For'), findsOneWidget);
    expect(find.text('Describe Your Occasion & Vibe'), findsOneWidget);
  });
}
