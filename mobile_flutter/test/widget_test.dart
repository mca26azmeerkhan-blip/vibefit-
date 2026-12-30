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
    expect(find.text('Accessories'), findsOneWidget);
    expect(find.text('Auto · 0–2'), findsOneWidget);
    expect(find.text('Include · up to 2'), findsOneWidget);
    expect(find.text('Start with'), findsOneWidget);
    expect(
      find.text(
        'Choose the first item. VibeFit matches the other clothes, shoes and suitable accessories around it.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('returning users skip the welcome screen',
      (WidgetTester tester) async {
    SharedPreferences.setMockInitialValues({'vibefit_welcome_seen': true});
    await tester.pumpWidget(const VibeFitApp());
    await tester.pumpAndSettle();

    expect(find.text('Where are you\ngoing today?'), findsOneWidget);
    expect(find.text('Your plans.\nYour style.'), findsNothing);
  });

  testWidgets('Build My Look mode is available without guessing gender',
      (WidgetTester tester) async {
    await tester.pumpWidget(const VibeFitApp());
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Build my look'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Build My Look'));
    await tester.tap(find.text('Build My Look'));
    await tester.pumpAndSettle();

    expect(find.text('Choose my item →'), findsOneWidget);
    expect(find.text('Show my looks →'), findsNothing);
    final genderPicker = find.byWidgetPredicate((widget) =>
        widget is SegmentedButton<String> &&
        widget.segments.any((segment) => segment.value == 'Women') &&
        widget.segments.any((segment) => segment.value == 'Men'));
    expect(genderPicker, findsOneWidget);
    expect(
        tester.widget<SegmentedButton<String>>(genderPicker).selected, isEmpty);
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
            'Myntra':
                'https://www.myntra.com/myntra-fashion-store?rawQuery=retro+sports+jersey',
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
    expect(feed.forGender('Men').map((trend) => trend.id),
        ['retro-sport', 'mens-uniform']);
    expect(
      feed.trends.first.storeLinks.keys,
      containsAll(['Amazon', 'Flipkart', 'Myntra']),
    );
  });

  test('parsed intent keeps accessory mode and build-around selection', () {
    final intent = ParsedIntent.fromJson({
      'raw_query': 'streetwear for college',
      'gender': 'Men',
      'occasion': 'casual',
      'venue': 'campus',
      'style_vibe': 'streetwear',
      'formality_target': 2,
      'allowed_usages': ['casual', 'smart_casual'],
      'preferred_color': null,
      'excluded_colors': [],
      'budget_inr': 5000,
      'accessory_mode': 'include',
      'build_around': 'top',
    });

    expect(intent.accessoryMode, 'include');
    expect(intent.buildAround, 'top');
  });

  test('requested item chips retain their own slot and colour', () {
    final item = RequestedItemSpec.fromJson({
      'slot': 'bottom',
      'article_types': ['Trousers'],
      'color': 'Blue',
      'label': 'Blue trousers',
      'is_owned': false,
      'min_price_inr': null,
      'max_price_inr': null,
    });
    expect(item.slot, 'bottom');
    expect(item.articleTypes, ['Trousers']);
    expect(item.color, 'Blue');
    expect(item.toJson(), {
      'slot': 'bottom',
      'article_types': ['Trousers'],
      'color': 'Blue',
      'label': 'Blue trousers',
      'is_owned': false,
      'min_price_inr': null,
      'max_price_inr': null,
    });

    final unresolvedGender = ParsedIntent.fromJson({
      'raw_query': 'a shirt for office',
      'gender': null,
      'occasion': 'formal',
      'venue': 'office',
      'style_vibe': 'classy',
      'formality_target': 4,
      'allowed_usages': ['formal'],
      'budget_inr': 5000,
    });
    expect(unresolvedGender.gender, isNull);
  });

  test('Build My Look intent keeps parser fields in its API payload', () {
    final intent = BuildLookIntent.fromJson({
      'raw_query': 'a blue shirt for college, no black',
      'gender': 'Men',
      'gender_source': 'prompt',
      'anchor_slot': 'top',
      'anchor_article_types': ['Shirts'],
      'explicit_types_by_slot': {
        'top': ['Shirts'],
        'accessory': ['Earrings'],
      },
      'occasion': 'casual',
      'venue': 'campus',
      'style_vibe': 'streetwear',
      'formality_target': 2,
      'allowed_usages': ['casual', 'smart_casual'],
      'preferred_color': 'Blue',
      'excluded_colors': ['Black'],
      'budget_inr': 3000,
      'season': 'Summer',
    });

    final body = intent.toJson();
    expect(body['gender'], 'Men');
    expect(body['anchor_article_types'], ['Shirts']);
    expect(body['explicit_types_by_slot'], {
      'top': ['Shirts'],
      'accessory': ['Earrings'],
    });
    expect(body['preferred_color'], 'Blue');
    expect(body['excluded_colors'], ['Black']);
    expect(body['budget_inr'], 3000);
    expect(body['formality_target'], 2);
    expect(body['season'], 'Summer');
  });
}
