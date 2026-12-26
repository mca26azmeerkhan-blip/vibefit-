import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:vibefit_app/main.dart';
import 'package:vibefit_app/models/vibefit_models.dart';
import 'package:vibefit_app/services/api_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  testWidgets(
      'first launch welcomes and continues to the connected home screen',
      (WidgetTester tester) async {
    await tester.pumpWidget(const VibeFitApp());
    await tester.pumpAndSettle();

    expect(find.text('Your plans.\nYour style.'), findsOneWidget);
    final continueButton = find.widgetWithText(FilledButton, 'Build my look');
    expect(tester.widget<FilledButton>(continueButton).onPressed, isNotNull);
    await tester.tap(continueButton);
    await tester.pumpAndSettle();

    expect(find.text('Where are you\ngoing today?'), findsOneWidget);
    expect(find.text('Pick an occasion'), findsOneWidget);
    expect(find.text('Show my looks →'), findsOneWidget);
  });

  testWidgets('returning users skip the welcome screen',
      (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({'vibefit_welcome_seen': true});
    await tester.pumpWidget(const VibeFitApp());
    await tester.pumpAndSettle();

    expect(find.text('Where are you\ngoing today?'), findsOneWidget);
    expect(find.text('Your plans.\nYour style.'), findsNothing);
  });

  test(
      'backend URL normalization strips trailing slash and rejects invalid URL',
      () {
    expect(
      ApiService.normalizeBaseUrl(' http://localhost:8000/ '),
      'http://localhost:8000',
    );
    expect(
      () => ApiService.normalizeBaseUrl('localhost:8000'),
      throwsFormatException,
    );
  });

  test('requested outfit count is read from the prompt and bounded', () {
    expect(ApiService.requestedOutfitCount('I need 2 outfits for Holi'), 2);
    expect(ApiService.requestedOutfitCount('give me 2 out fit for Holi'), 2);
    expect(ApiService.requestedOutfitCount('show me two different looks'), 2);
    expect(ApiService.requestedOutfitCount('Holi outfit'), 3);
    expect(
      () => ApiService.requestedOutfitCount('show me 6 outfits'),
      throwsFormatException,
    );
  });

  test('requested budget is extracted from the prompt when present', () {
    expect(ApiService.requestedBudgetInr('Holi outfit under 2000'), 2000);
    expect(ApiService.requestedBudgetInr('date night below 3.5k'), 3500);
    expect(ApiService.requestedBudgetInr('formal look ₹4,500'), 4500);
    expect(ApiService.requestedBudgetInr('Holi outfit'), isNull);
  });

  test('trend feed parses update date, audience, and store search links', () {
    final feed = TrendFeed.fromJson({
      'last_updated': '2026-12-27',
      'trends': [
        {
          'id': 'retro-sport',
          'name': 'Retro Sport Mix',
          'gender': 'All',
          'search_words': ['retro sports jersey relaxed jeans'],
          'occasion': 'college',
          'date_added': '2026-12-27',
          'source_name': 'Editorial report',
          'source_url': 'https://example.com/trends',
          'store_links': {
            'Amazon': 'https://www.amazon.in/s?k=retro+sports+jersey',
            'Flipkart': 'https://www.flipkart.com/search?q=retro+sports+jersey',
            'Myntra': 'https://www.myntra.com/myntra-fashion-store?rawQuery=retro+sports+jersey',
          },
        },
        {
          'id': 'mens-uniform',
          'name': 'Modern Uniform for Men',
          'gender': 'Men',
          'search_words': ['men crisp shirt relaxed trousers'],
          'occasion': 'office',
          'date_added': '2026-12-27',
          'source_name': 'Editorial report',
          'source_url': 'https://example.com/trends',
          'store_links': {
            'Amazon': 'https://www.amazon.in/s?k=men+crisp+shirt',
          },
        },
      ],
    });

    expect(feed.lastUpdated, '2026-12-27');
    expect(feed.forGender('Women').map((trend) => trend.id), ['retro-sport']);
    expect(feed.forGender('Men').map((trend) => trend.id), ['retro-sport', 'mens-uniform']);
    expect(
      feed.trends.first.storeLinks.keys,
      containsAll(['Amazon', 'Flipkart', 'Myntra']),
    );
  });
}
