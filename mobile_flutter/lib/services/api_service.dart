import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import '../models/vibefit_models.dart';

class ApiService {
  // Web (Chrome on Mac): localhost:8000
  // Android Emulator: 10.0.2.2:8000
  // Real Android phone (same Wi-Fi): change via gear icon in app to http://<Mac-IP>:8000
  String baseUrl;

  ApiService({String? baseUrl})
      : baseUrl = baseUrl ??
            (kIsWeb ? 'http://localhost:8000' : 'http://10.0.2.2:8000');

  Future<RecommendResponse> recommend({
    required String query,
    required String gender,
    required int budgetInr,
    String? preferredColor,
    int nOutfits = 3,
  }) async {
    final uri = Uri.parse('$baseUrl/api/recommend');
    final resp = await http.post(
      uri,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'query': query,
        'gender': gender,
        'budget_inr': budgetInr,
        if (preferredColor != null && preferredColor.isNotEmpty)
          'preferred_color': preferredColor,
        'n_outfits': nOutfits,
      }),
    );
    if (resp.statusCode != 200) {
      throw Exception('API error (${resp.statusCode}): ${resp.body}');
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
    int topK = 5,
  }) async {
    final uri = Uri.parse('$baseUrl/api/swap');
    final resp = await http.post(
      uri,
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({
        'gender': intent.gender,
        'occasion': intent.occasion,
        'venue': intent.venue,
        'formality_target': intent.formalityTarget,
        'budget_inr': intent.budgetInr,
        'allowed_usages': intent.allowedUsages,
        'outfit_item_ids': outfit.items.map((e) => e.id).toList(),
        'slot_to_swap': slotToSwap,
        'item_id_to_swap': itemIdToSwap,
        'exclude_ids': excludeIds,
        'top_k': topK,
      }),
    );
    if (resp.statusCode != 200) {
      throw Exception('Swap error (${resp.statusCode}): ${resp.body}');
    }
    final data = jsonDecode(resp.body) as Map<String, dynamic>;
    return (data['candidates'] as List)
        .map((e) => SwapCandidate.fromJson(e as Map<String, dynamic>))
        .toList();
  }
}
