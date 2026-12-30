import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import '../models/vibefit_models.dart';

class ApiClarificationException implements Exception {
  final String message;
  const ApiClarificationException(this.message);
  @override
  String toString() => message;
}

class ApiService {
  // Web (Chrome on Mac): localhost:8000
  // Android Emulator: 10.0.2.2:8000
  // Real Android phone (same Wi-Fi): change via gear icon in app to http://<Mac-IP>:8000
  String baseUrl;

  ApiService({String? baseUrl})
      : baseUrl = normalizeBaseUrl(
          baseUrl ??
              (kIsWeb ? 'http://localhost:8000' : 'http://10.0.2.2:8000'),
        );

  static String normalizeBaseUrl(String value) {
    final trimmed = value.trim();
    final uri = Uri.tryParse(trimmed);
    if (uri == null ||
        !uri.hasAuthority ||
        !{'http', 'https'}.contains(uri.scheme) ||
        uri.hasQuery ||
        uri.hasFragment) {
      throw const FormatException(
        'Enter a backend URL such as http://localhost:8000.',
      );
    }
    return trimmed.replaceFirst(RegExp(r'/+$'), '');
  }

  static int requestedOutfitCount(String query) {
    final match = RegExp(
      r'\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:different\s+)?(?:out\s*fits?|looks?)\b',
      caseSensitive: false,
    ).firstMatch(query);
    if (match == null) return 3;

    const words = {
      'one': 1,
      'two': 2,
      'three': 3,
      'four': 4,
      'five': 5,
      'six': 6,
      'seven': 7,
      'eight': 8,
      'nine': 9,
      'ten': 10,
    };
    final token = match.group(1)!.toLowerCase();
    final count = int.tryParse(token) ?? words[token]!;
    if (count < 1 || count > 5) {
      throw const FormatException('Request between 1 and 5 outfits.');
    }
    return count;
  }

  static int? requestedBudgetInr(String query) {
    final cleaned = query.toLowerCase().replaceAll(',', '');
    final match = RegExp(
      r'(?:under|below|within|budget|around|rs\.?|inr|₹)\s*(\d+(?:\.\d+)?)\s*(k)?',
    ).firstMatch(cleaned);
    if (match != null) {
      var val = double.tryParse(match.group(1)!);
      if (val == null) return null;
      if (match.group(2) == 'k') {
        val *= 1000;
      } else if (val < 100) {
        return null;
      }
      return val.round().clamp(500, 50000);
    }
    final shortK = RegExp(r'\b(\d+(?:\.\d+)?)\s*k\b').firstMatch(cleaned);
    if (shortK != null) {
      final val = double.tryParse(shortK.group(1)!);
      if (val != null) return (val * 1000).round().clamp(500, 50000);
    }
    return null;
  }

  Uri _endpoint(String path) => Uri.parse('${normalizeBaseUrl(baseUrl)}$path');

  static String _errorMessage(http.Response response) {
    try {
      final body = jsonDecode(response.body);
      if (body is Map<String, dynamic> && body['detail'] is String) {
        return body['detail'] as String;
      }
    } on FormatException {
      // Fall back to the HTTP status when the server does not return JSON.
    }
    return 'HTTP ${response.statusCode}';
  }

  Future<void> checkHealth() async {
    final response = await http
        .get(_endpoint('/health'))
        .timeout(const Duration(seconds: 8));
    if (response.statusCode != 200) {
      throw Exception(
          'Backend health check failed: ${_errorMessage(response)}');
    }
    final body = jsonDecode(response.body);
    if (body is! Map<String, dynamic> || body['status'] != 'ok') {
      throw const FormatException(
          'Backend returned an unexpected health response.');
    }
  }

  Future<TrendFeed> loadTrends() async {
    final response = await http
        .get(_endpoint('/api/trends'))
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 200) {
      throw Exception(
          'Trending styles could not load: ${_errorMessage(response)}');
    }
    return TrendFeed.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<RecommendResponse> recommend({
    required String query,
    required String gender,
    required int budgetInr,
    String? preferredColor,
    int nOutfits = 3,
    String accessoryMode = 'auto',
    String buildAround = 'auto',
    List<RequestedItemSpec>? requestedItems,
  }) async {
    final resp = await http
        .post(
          _endpoint('/api/recommend'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'query': query,
            'gender': gender,
            'budget_inr': budgetInr,
            if (preferredColor != null && preferredColor.isNotEmpty)
              'preferred_color': preferredColor,
            'n_outfits': nOutfits,
            'accessory_mode': accessoryMode,
            'build_around': buildAround,
            if (requestedItems != null)
              'requested_items':
                  requestedItems.map((item) => item.toJson()).toList(),
          }),
        )
        .timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) {
      throw Exception('Recommendation failed: ${_errorMessage(resp)}');
    }
    return RecommendResponse.fromJson(
      jsonDecode(resp.body) as Map<String, dynamic>,
    );
  }

  Future<List<SwapCandidate>> swapItem({
    required ParsedIntent intent,
    required MoodBoardOutfit outfit,
    required String slotToSwap,
    required int itemIdToSwap,
    List<int> excludeIds = const [],
    List<String> excludedColors = const [],
    int topK = 5,
  }) async {
    final resp = await http
        .post(
          _endpoint('/api/swap'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'gender': intent.gender,
            'occasion': intent.occasion,
            'venue': intent.venue,
            'formality_target': intent.formalityTarget,
            'budget_inr': intent.budgetInr,
            'style_vibe': intent.styleVibe,
            'allowed_usages': intent.allowedUsages,
            'outfit_item_ids': outfit.items.map((e) => e.id).toList(),
            'slot_to_swap': slotToSwap,
            'item_id_to_swap': itemIdToSwap,
            'exclude_ids': excludeIds,
            'excluded_colors': excludedColors,
            'excluded_article_types': intent.excludedArticleTypes,
            'requested_items':
                intent.requestedItems.map((item) => item.toJson()).toList(),
            'top_k': topK,
          }),
        )
        .timeout(const Duration(seconds: 45));
    if (resp.statusCode != 200) {
      throw Exception('Swap failed: ${_errorMessage(resp)}');
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    final clarification = data['clarification_question'] as String?;
    if ((data['candidates'] as List? ?? const []).isEmpty &&
        clarification != null) {
      throw ApiClarificationException(clarification);
    }
    return (data['candidates'] as List)
        .map((e) => SwapCandidate.fromJson(e as Map<String, dynamic>))
        .toList();
  }

  Future<BuildLookParseResult> parseBuildLook({
    required String query,
    String? gender,
    int? budgetInr,
    String? preferredColor,
    List<String> excludedColors = const [],
  }) async {
    final response = await http
        .post(
          _endpoint('/api/build-look/parse'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'query': query,
            if (gender != null) 'gender': gender,
            if (budgetInr != null) 'budget_inr': budgetInr,
            if (preferredColor != null) 'preferred_color': preferredColor,
            'excluded_colors': excludedColors,
          }),
        )
        .timeout(const Duration(seconds: 30));
    if (response.statusCode != 200) {
      throw Exception(
          'Could not understand this request: ${_errorMessage(response)}');
    }
    return BuildLookParseResult.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<BuildLookProducts> buildLookProducts({
    required BuildLookIntent intent,
    required String slot,
    List<String> articleTypes = const [],
    List<int> excludeIds = const [],
  }) async {
    final response = await http
        .post(
          _endpoint('/api/build-look/products'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'intent': intent.toJson(),
            'slot': slot,
            'article_types': articleTypes,
            'exclude_ids': excludeIds,
          }),
        )
        .timeout(const Duration(seconds: 30));
    if (response.statusCode != 200) {
      throw Exception(
          'Could not load matching products: ${_errorMessage(response)}');
    }
    return BuildLookProducts.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<BuildLookPairings> buildLookPairings({
    required BuildLookIntent intent,
    required int anchorId,
    required List<int> selectedIds,
  }) async {
    final response = await http
        .post(
          _endpoint('/api/build-look/pairings'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'intent': intent.toJson(),
            'anchor_id': anchorId,
            'selected_ids': selectedIds,
          }),
        )
        .timeout(const Duration(seconds: 30));
    if (response.statusCode != 200) {
      throw Exception('Could not refresh pairings: ${_errorMessage(response)}');
    }
    return BuildLookPairings.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<CompletedBuildLook> completeBuildLook({
    required BuildLookIntent intent,
    required int anchorId,
    required List<int> selectedIds,
    required List<String> skipCategories,
    String accessoryMode = 'auto',
  }) async {
    final response = await http
        .post(
          _endpoint('/api/build-look/complete'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'intent': intent.toJson(),
            'anchor_id': anchorId,
            'selected_ids': selectedIds,
            'skip_categories': skipCategories,
            'accessory_mode': accessoryMode,
          }),
        )
        .timeout(const Duration(seconds: 45));
    if (response.statusCode != 200) {
      throw Exception(
          'Could not complete this look: ${_errorMessage(response)}');
    }
    return CompletedBuildLook.fromJson(
      jsonDecode(response.body) as Map<String, dynamic>,
    );
  }

  Future<void> submitLookFeedback({
    required ParsedIntent intent,
    required MoodBoardOutfit outfit,
    required bool satisfied,
  }) async {
    final response = await http
        .post(
          _endpoint('/api/feedback'),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({
            'satisfied': satisfied,
            'gender': intent.gender,
            'occasion': intent.occasion,
            'venue': intent.venue,
            'style_vibe': intent.styleVibe,
            'preferred_color': intent.preferredColor,
            'excluded_colors': intent.excludedColors,
            'budget_inr': intent.budgetInr,
            'style_score': outfit.matchScore,
            'outfit_item_ids': outfit.items.map((item) => item.id).toList(),
          }),
        )
        .timeout(const Duration(seconds: 10));
    if (response.statusCode != 200) {
      throw Exception(
          'Feedback could not be saved: ${_errorMessage(response)}');
    }
  }
}
