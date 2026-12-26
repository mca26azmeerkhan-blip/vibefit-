class ProductCard {
  final int id;
  final String name;
  final String slot;
  final String articleType;
  final String gender;
  final String baseColor;
  final String colorHex;
  final String pattern;
  final String usage;
  final int formality;
  final String season;
  final String platform;
  final int priceInr;
  final String buyUrl;
  final String imageUrl;
  final String? itemOnlyNote;
  final bool isNew;
  final List<String> styleTags;
  final String? sourceCheckedAt;

  const ProductCard({
    required this.id,
    required this.name,
    required this.slot,
    required this.articleType,
    required this.gender,
    required this.baseColor,
    this.colorHex = '#6B6B76',
    required this.pattern,
    required this.usage,
    required this.formality,
    required this.season,
    required this.platform,
    required this.priceInr,
    required this.buyUrl,
    required this.imageUrl,
    this.itemOnlyNote,
    this.isNew = false,
    this.styleTags = const [],
    this.sourceCheckedAt,
  });

  factory ProductCard.fromJson(Map<String, dynamic> j) => ProductCard(
        id: j['id'] as int,
        name: j['name'] as String,
        slot: j['slot'] as String,
        articleType: j['article_type'] as String,
        gender: j['gender'] as String,
        baseColor: j['base_color'] as String,
        colorHex: (j['color_hex'] as String?) ?? '#6B6B76',
        pattern: j['pattern'] as String,
        usage: j['usage'] as String,
        formality: j['formality'] as int,
        season: j['season'] as String,
        platform: j['platform'] as String,
        priceInr: j['price_inr'] as int,
        buyUrl: j['buy_url'] as String,
        imageUrl: j['image_url'] as String,
        itemOnlyNote: j['item_only_note'] as String?,
        isNew: (j['is_new'] as bool?) ?? false,
        styleTags: List<String>.from((j['style_tags'] as List?) ?? const []),
        sourceCheckedAt: j['source_checked_at'] as String?,
      );
}

class ParsedIntent {
  final String rawQuery;
  final String gender;
  final String occasion;
  final String venue;
  final String styleVibe;
  final int formalityTarget;
  final List<String> allowedUsages;
  final String? preferredColor;
  final List<String> excludedColors;
  final int budgetInr;

  const ParsedIntent({
    required this.rawQuery,
    required this.gender,
    required this.occasion,
    required this.venue,
    required this.styleVibe,
    required this.formalityTarget,
    required this.allowedUsages,
    this.preferredColor,
    this.excludedColors = const [],
    required this.budgetInr,
  });

  factory ParsedIntent.fromJson(Map<String, dynamic> j) => ParsedIntent(
        rawQuery: j['raw_query'] as String,
        gender: j['gender'] as String,
        occasion: j['occasion'] as String,
        venue: j['venue'] as String,
        styleVibe: j['style_vibe'] as String,
        formalityTarget: j['formality_target'] as int,
        allowedUsages: List<String>.from(j['allowed_usages'] as List),
        preferredColor: j['preferred_color'] as String?,
        excludedColors: List<String>.from(
          (j['excluded_colors'] as List?) ?? const [],
        ),
        budgetInr: j['budget_inr'] as int,
      );
}

class MoodBoardOutfit {
  final int outfitNo;
  final String title;
  double matchScore;
  int totalInr;
  bool withinBudget;
  List<String> platformsUsed;
  List<ProductCard> items;
  String stylingTip;

  MoodBoardOutfit({
    required this.outfitNo,
    required this.title,
    required this.matchScore,
    required this.totalInr,
    required this.withinBudget,
    required this.platformsUsed,
    required this.items,
    this.stylingTip = '',
  });

  factory MoodBoardOutfit.fromJson(Map<String, dynamic> j) => MoodBoardOutfit(
        outfitNo: j['outfit_no'] as int,
        title: j['title'] as String,
        matchScore: (j['match_score'] as num).toDouble(),
        totalInr: j['total_inr'] as int,
        withinBudget: j['within_budget'] as bool,
        platformsUsed: List<String>.from(j['platforms_used'] as List),
        items: (j['items'] as List)
            .map((e) => ProductCard.fromJson(e as Map<String, dynamic>))
            .toList(),
        stylingTip: (j['styling_tip'] as String?) ?? '',
      );
}

class RecommendResponse {
  final ParsedIntent intent;
  final List<MoodBoardOutfit> outfits;
  final bool usingTrainedModels;
  final String priceNote;

  const RecommendResponse({
    required this.intent,
    required this.outfits,
    required this.usingTrainedModels,
    required this.priceNote,
  });

  factory RecommendResponse.fromJson(Map<String, dynamic> j) =>
      RecommendResponse(
        intent: ParsedIntent.fromJson(j['intent'] as Map<String, dynamic>),
        outfits: (j['outfits'] as List)
            .map((e) => MoodBoardOutfit.fromJson(e as Map<String, dynamic>))
            .toList(),
        usingTrainedModels: j['using_trained_models'] as bool,
        priceNote: j['price_note'] as String,
      );
}

class SwapCandidate {
  final ProductCard item;
  final double newMatchScore;
  final double pairScore;
  final int newTotalInr;
  final bool withinBudget;
  final String reason;

  const SwapCandidate({
    required this.item,
    required this.newMatchScore,
    required this.pairScore,
    required this.newTotalInr,
    required this.withinBudget,
    required this.reason,
  });

  factory SwapCandidate.fromJson(Map<String, dynamic> j) => SwapCandidate(
        item: ProductCard.fromJson(j['item'] as Map<String, dynamic>),
        newMatchScore: (j['new_match_score'] as num).toDouble(),
        pairScore: (j['pair_score'] as num).toDouble(),
        newTotalInr: j['new_total_inr'] as int,
        withinBudget: j['within_budget'] as bool,
        reason: j['reason'] as String,
      );
}

class TrendCard {
  final String id;
  final String name;
  final String gender;
  final List<String> searchWords;
  final String occasion;
  final String dateAdded;
  final String sourceName;
  final String sourceUrl;
  final Map<String, String> storeLinks;

  const TrendCard({
    required this.id,
    required this.name,
    required this.gender,
    required this.searchWords,
    required this.occasion,
    required this.dateAdded,
    required this.sourceName,
    required this.sourceUrl,
    required this.storeLinks,
  });

  factory TrendCard.fromJson(Map<String, dynamic> json) => TrendCard(
        id: json['id'] as String,
        name: json['name'] as String,
        gender: json['gender'] as String,
        searchWords: List<String>.from(json['search_words'] as List),
        occasion: json['occasion'] as String,
        dateAdded: json['date_added'] as String,
        sourceName: json['source_name'] as String,
        sourceUrl: json['source_url'] as String,
        storeLinks: Map<String, String>.from(json['store_links'] as Map),
      );
}

class TrendFeed {
  final String lastUpdated;
  final List<TrendCard> trends;

  const TrendFeed({required this.lastUpdated, required this.trends});

  factory TrendFeed.fromJson(Map<String, dynamic> json) => TrendFeed(
        lastUpdated: json['last_updated'] as String,
        trends: (json['trends'] as List)
            .map((item) => TrendCard.fromJson(item as Map<String, dynamic>))
            .toList(),
      );

  List<TrendCard> forGender(String gender) => trends
      .where((trend) => trend.gender == 'All' || trend.gender == gender)
      .toList();
}
