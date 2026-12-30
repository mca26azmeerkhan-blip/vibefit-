class RequestedItemSpec {
  final String slot;
  final List<String> articleTypes;
  final String? color;
  final String label;
  final bool isOwned;
  final int? minPriceInr;
  final int? maxPriceInr;

  const RequestedItemSpec({
    required this.slot,
    required this.articleTypes,
    required this.color,
    required this.label,
    this.isOwned = false,
    this.minPriceInr,
    this.maxPriceInr,
  });

  factory RequestedItemSpec.fromJson(Map<String, dynamic> json) =>
      RequestedItemSpec(
        slot: json['slot'] as String,
        articleTypes:
            List<String>.from(json['article_types'] as List? ?? const []),
        color: json['color'] as String?,
        label: json['label'] as String? ??
            json['article_types']?.toString() ??
            'item',
        isOwned: json['is_owned'] as bool? ?? false,
        minPriceInr: json['min_price_inr'] as int?,
        maxPriceInr: json['max_price_inr'] as int?,
      );

  RequestedItemSpec copyWith(
          {String? color,
          bool clearColor = false,
          String? label,
          bool? isOwned,
          int? minPriceInr,
          int? maxPriceInr}) =>
      RequestedItemSpec(
        slot: slot,
        articleTypes: articleTypes,
        color: clearColor ? null : color ?? this.color,
        label: label ?? this.label,
        isOwned: isOwned ?? this.isOwned,
        minPriceInr: minPriceInr ?? this.minPriceInr,
        maxPriceInr: maxPriceInr ?? this.maxPriceInr,
      );

  Map<String, dynamic> toJson() => {
        'slot': slot,
        'article_types': articleTypes,
        'color': color,
        'label': label,
        'is_owned': isOwned,
        'min_price_inr': minPriceInr,
        'max_price_inr': maxPriceInr,
      };
}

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
  final bool isOlderCatalogue;
  final bool priceIsEstimate;
  final String linkKind;
  final List<String> styleTags;
  final String? sourceCheckedAt;
  final bool isRequested;
  final bool isOwned;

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
    this.isOlderCatalogue = false,
    this.priceIsEstimate = false,
    this.linkKind = 'product',
    this.styleTags = const [],
    this.sourceCheckedAt,
    this.isRequested = false,
    this.isOwned = false,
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
        isOlderCatalogue: (j['is_older_catalogue'] as bool?) ?? false,
        priceIsEstimate: (j['price_is_estimate'] as bool?) ?? false,
        linkKind: (j['link_kind'] as String?) ?? 'product',
        styleTags: List<String>.from((j['style_tags'] as List?) ?? const []),
        sourceCheckedAt: j['source_checked_at'] as String?,
        isRequested: (j['is_requested'] as bool?) ?? false,
        isOwned: (j['is_owned'] as bool?) ?? false,
      );

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'slot': slot,
        'article_type': articleType,
        'gender': gender,
        'base_color': baseColor,
        'color_hex': colorHex,
        'pattern': pattern,
        'usage': usage,
        'formality': formality,
        'season': season,
        'platform': platform,
        'price_inr': priceInr,
        'buy_url': buyUrl,
        'image_url': imageUrl,
        'item_only_note': itemOnlyNote,
        'is_new': isNew,
        'is_older_catalogue': isOlderCatalogue,
        'style_tags': styleTags,
        'source_checked_at': sourceCheckedAt,
        'price_is_estimate': priceIsEstimate,
        'link_kind': linkKind,
        'is_requested': isRequested,
        'is_owned': isOwned,
      };
}

class BuildLookIntent {
  final String rawQuery;
  final String? gender;
  final String genderSource;
  final String? anchorSlot;
  final List<String> anchorArticleTypes;
  final Map<String, List<String>> explicitTypesBySlot;
  final List<RequestedItemSpec> requestedItems;
  final String occasion;
  final String venue;
  final String styleVibe;
  final int formalityTarget;
  final List<String> allowedUsages;
  final String? preferredColor;
  final List<String> excludedColors;
  final List<String> excludedArticleTypes;
  final int budgetInr;
  final String? season;

  const BuildLookIntent({
    required this.rawQuery,
    required this.gender,
    required this.genderSource,
    required this.anchorSlot,
    required this.anchorArticleTypes,
    required this.explicitTypesBySlot,
    this.requestedItems = const [],
    this.excludedArticleTypes = const [],
    required this.occasion,
    required this.venue,
    required this.styleVibe,
    required this.formalityTarget,
    required this.allowedUsages,
    required this.preferredColor,
    required this.excludedColors,
    required this.budgetInr,
    required this.season,
  });

  factory BuildLookIntent.fromJson(Map<String, dynamic> json) =>
      BuildLookIntent(
        rawQuery: json['raw_query'] as String,
        gender: json['gender'] as String?,
        genderSource: json['gender_source'] as String? ?? 'missing',
        anchorSlot: json['anchor_slot'] as String?,
        anchorArticleTypes: List<String>.from(
          (json['anchor_article_types'] as List?) ?? const [],
        ),
        explicitTypesBySlot: (json['explicit_types_by_slot'] as Map? ?? {}).map(
            (key, value) =>
                MapEntry(key.toString(), List<String>.from(value as List))),
        requestedItems: (json['requested_items'] as List? ?? const [])
            .map((value) =>
                RequestedItemSpec.fromJson(value as Map<String, dynamic>))
            .toList(),
        excludedArticleTypes: List<String>.from(
            json['excluded_article_types'] as List? ?? const []),
        occasion: json['occasion'] as String? ?? 'casual',
        venue: json['venue'] as String? ?? 'general',
        styleVibe: json['style_vibe'] as String? ?? 'minimal',
        formalityTarget: json['formality_target'] as int? ?? 3,
        allowedUsages: List<String>.from(
          (json['allowed_usages'] as List?) ?? const ['casual', 'smart_casual'],
        ),
        preferredColor: json['preferred_color'] as String?,
        excludedColors: List<String>.from(
          (json['excluded_colors'] as List?) ?? const [],
        ),
        budgetInr: json['budget_inr'] as int? ?? 5000,
        season: json['season'] as String?,
      );

  BuildLookIntent copyWith({
    String? gender,
    String? genderSource,
    String? anchorSlot,
    List<String>? anchorArticleTypes,
    Map<String, List<String>>? explicitTypesBySlot,
    List<RequestedItemSpec>? requestedItems,
    List<String>? excludedArticleTypes,
    String? occasion,
    String? venue,
    String? styleVibe,
    int? formalityTarget,
    List<String>? allowedUsages,
    String? preferredColor,
    bool clearPreferredColor = false,
    List<String>? excludedColors,
    int? budgetInr,
    String? season,
  }) =>
      BuildLookIntent(
        rawQuery: rawQuery,
        gender: gender ?? this.gender,
        genderSource: genderSource ?? this.genderSource,
        anchorSlot: anchorSlot ?? this.anchorSlot,
        anchorArticleTypes: anchorArticleTypes ?? this.anchorArticleTypes,
        explicitTypesBySlot: explicitTypesBySlot ?? this.explicitTypesBySlot,
        requestedItems: requestedItems ?? this.requestedItems,
        excludedArticleTypes: excludedArticleTypes ?? this.excludedArticleTypes,
        occasion: occasion ?? this.occasion,
        venue: venue ?? this.venue,
        styleVibe: styleVibe ?? this.styleVibe,
        formalityTarget: formalityTarget ?? this.formalityTarget,
        allowedUsages: allowedUsages ?? this.allowedUsages,
        preferredColor:
            clearPreferredColor ? null : preferredColor ?? this.preferredColor,
        excludedColors: excludedColors ?? this.excludedColors,
        budgetInr: budgetInr ?? this.budgetInr,
        season: season ?? this.season,
      );

  Map<String, dynamic> toJson() => {
        'raw_query': rawQuery,
        'gender': gender,
        'gender_source': genderSource,
        'anchor_slot': anchorSlot,
        'anchor_article_types': anchorArticleTypes,
        'explicit_types_by_slot': explicitTypesBySlot,
        'requested_items': requestedItems.map((item) => item.toJson()).toList(),
        'excluded_article_types': excludedArticleTypes,
        'occasion': occasion,
        'venue': venue,
        'style_vibe': styleVibe,
        'formality_target': formalityTarget,
        'allowed_usages': allowedUsages,
        'preferred_color': preferredColor,
        'excluded_colors': excludedColors,
        'budget_inr': budgetInr,
        'season': season,
      };
}

class BuildLookOption {
  final ProductCard item;
  final double matchScore;
  final String reason;

  const BuildLookOption({
    required this.item,
    required this.matchScore,
    required this.reason,
  });

  factory BuildLookOption.fromJson(Map<String, dynamic> json) =>
      BuildLookOption(
        item: ProductCard.fromJson(json['item'] as Map<String, dynamic>),
        matchScore: (json['match_score'] as num).toDouble(),
        reason: json['reason'] as String,
      );
}

class BuildLookParseResult {
  final BuildLookIntent intent;
  final bool needsGender;
  final String? clarificationQuestion;
  final Map<String, List<String>> availableTypesBySlot;
  final List<String> catalogueGaps;

  const BuildLookParseResult({
    required this.intent,
    required this.needsGender,
    this.clarificationQuestion,
    required this.availableTypesBySlot,
    required this.catalogueGaps,
  });

  factory BuildLookParseResult.fromJson(Map<String, dynamic> json) =>
      BuildLookParseResult(
        intent:
            BuildLookIntent.fromJson(json['intent'] as Map<String, dynamic>),
        needsGender: json['needs_gender'] as bool,
        clarificationQuestion: json['clarification_question'] as String?,
        availableTypesBySlot: (json['available_types_by_slot'] as Map? ?? {})
            .map((key, value) =>
                MapEntry(key.toString(), List<String>.from(value as List))),
        catalogueGaps:
            List<String>.from(json['catalogue_gaps'] as List? ?? const []),
      );
}

class BuildLookProducts {
  final List<BuildLookOption> options;
  final String? message;
  final List<String> catalogueGaps;

  const BuildLookProducts({
    required this.options,
    required this.message,
    required this.catalogueGaps,
  });

  factory BuildLookProducts.fromJson(Map<String, dynamic> json) =>
      BuildLookProducts(
        options: (json['options'] as List? ?? const [])
            .map((item) =>
                BuildLookOption.fromJson(item as Map<String, dynamic>))
            .toList(),
        message: json['message'] as String?,
        catalogueGaps:
            List<String>.from(json['catalogue_gaps'] as List? ?? const []),
      );
}

class BuildLookCategory {
  final String key;
  final String title;
  final String slot;
  final String? articleType;
  final int? selectedId;
  final List<BuildLookOption> options;
  final String? unavailableReason;

  const BuildLookCategory({
    required this.key,
    required this.title,
    required this.slot,
    required this.articleType,
    required this.selectedId,
    required this.options,
    required this.unavailableReason,
  });

  factory BuildLookCategory.fromJson(Map<String, dynamic> json) =>
      BuildLookCategory(
        key: json['key'] as String,
        title: json['title'] as String,
        slot: json['slot'] as String,
        articleType: json['article_type'] as String?,
        selectedId: json['selected_id'] as int?,
        options: (json['options'] as List? ?? const [])
            .map((item) =>
                BuildLookOption.fromJson(item as Map<String, dynamic>))
            .toList(),
        unavailableReason: json['unavailable_reason'] as String?,
      );
}

class BuildLookPairings {
  final List<ProductCard> selectedItems;
  final List<BuildLookCategory> categories;
  final int totalInr;
  final List<String> warnings;
  final List<String> catalogueGaps;

  const BuildLookPairings({
    required this.selectedItems,
    required this.categories,
    required this.totalInr,
    required this.warnings,
    required this.catalogueGaps,
  });

  factory BuildLookPairings.fromJson(Map<String, dynamic> json) =>
      BuildLookPairings(
        selectedItems: (json['selected_items'] as List? ?? const [])
            .map((item) => ProductCard.fromJson(item as Map<String, dynamic>))
            .toList(),
        categories: (json['categories'] as List? ?? const [])
            .map((item) =>
                BuildLookCategory.fromJson(item as Map<String, dynamic>))
            .toList(),
        totalInr: json['total_inr'] as int,
        warnings: List<String>.from(json['warnings'] as List? ?? const []),
        catalogueGaps:
            List<String>.from(json['catalogue_gaps'] as List? ?? const []),
      );
}

class CompletedBuildLook {
  final List<ProductCard> selectedItems;
  final List<ProductCard> addedItems;
  final List<String> missingCategories;
  final int totalInr;
  final List<String> warnings;
  final String message;

  const CompletedBuildLook({
    required this.selectedItems,
    required this.addedItems,
    required this.missingCategories,
    required this.totalInr,
    required this.warnings,
    required this.message,
  });

  factory CompletedBuildLook.fromJson(Map<String, dynamic> json) =>
      CompletedBuildLook(
        selectedItems: (json['selected_items'] as List? ?? const [])
            .map((item) => ProductCard.fromJson(item as Map<String, dynamic>))
            .toList(),
        addedItems: (json['added_items'] as List? ?? const [])
            .map((item) => ProductCard.fromJson(item as Map<String, dynamic>))
            .toList(),
        missingCategories:
            List<String>.from(json['missing_categories'] as List? ?? const []),
        totalInr: json['total_inr'] as int,
        warnings: List<String>.from(json['warnings'] as List? ?? const []),
        message: json['message'] as String,
      );
}

class ParsedIntent {
  final String rawQuery;
  final String? gender;
  final String occasion;
  final String venue;
  final String styleVibe;
  final int formalityTarget;
  final List<String> allowedUsages;
  final String? preferredColor;
  final List<RequestedItemSpec> requestedItems;
  final List<String> excludedColors;
  final List<String> excludedArticleTypes;
  final int budgetInr;
  final String accessoryMode;
  final String buildAround;

  const ParsedIntent({
    required this.rawQuery,
    required this.gender,
    required this.occasion,
    required this.venue,
    required this.styleVibe,
    required this.formalityTarget,
    required this.allowedUsages,
    this.preferredColor,
    this.requestedItems = const [],
    this.excludedColors = const [],
    this.excludedArticleTypes = const [],
    required this.budgetInr,
    this.accessoryMode = 'auto',
    this.buildAround = 'auto',
  });

  factory ParsedIntent.fromJson(Map<String, dynamic> j) => ParsedIntent(
        rawQuery: j['raw_query'] as String,
        gender: j['gender'] as String?,
        occasion: j['occasion'] as String,
        venue: j['venue'] as String,
        styleVibe: j['style_vibe'] as String,
        formalityTarget: j['formality_target'] as int,
        allowedUsages: List<String>.from(j['allowed_usages'] as List),
        preferredColor: j['preferred_color'] as String?,
        requestedItems: (j['requested_items'] as List? ?? const [])
            .map((value) =>
                RequestedItemSpec.fromJson(value as Map<String, dynamic>))
            .toList(),
        excludedColors: List<String>.from(
          (j['excluded_colors'] as List?) ?? const [],
        ),
        excludedArticleTypes: List<String>.from(
            j['excluded_article_types'] as List? ?? const []),
        budgetInr: j['budget_inr'] as int,
        accessoryMode: (j['accessory_mode'] as String?) ?? 'auto',
        buildAround: (j['build_around'] as String?) ?? 'auto',
      );

  ParsedIntent copyWith({List<RequestedItemSpec>? requestedItems}) =>
      ParsedIntent(
        rawQuery: rawQuery,
        gender: gender,
        occasion: occasion,
        venue: venue,
        styleVibe: styleVibe,
        formalityTarget: formalityTarget,
        allowedUsages: allowedUsages,
        preferredColor: preferredColor,
        requestedItems: requestedItems ?? this.requestedItems,
        excludedColors: excludedColors,
        excludedArticleTypes: excludedArticleTypes,
        budgetInr: budgetInr,
        accessoryMode: accessoryMode,
        buildAround: buildAround,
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
  final String? clarificationQuestion;
  final String priceNote;

  const RecommendResponse({
    required this.intent,
    required this.outfits,
    required this.usingTrainedModels,
    this.clarificationQuestion,
    required this.priceNote,
  });

  factory RecommendResponse.fromJson(Map<String, dynamic> j) =>
      RecommendResponse(
        intent: ParsedIntent.fromJson(j['intent'] as Map<String, dynamic>),
        outfits: (j['outfits'] as List)
            .map((e) => MoodBoardOutfit.fromJson(e as Map<String, dynamic>))
            .toList(),
        usingTrainedModels: j['using_trained_models'] as bool,
        clarificationQuestion: j['clarification_question'] as String?,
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
