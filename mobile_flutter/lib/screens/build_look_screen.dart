import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models/vibefit_models.dart';
import '../services/api_service.dart';
import '../widgets/product_image.dart';

class BuildLookScreen extends StatefulWidget {
  final ApiService api;
  final String initialQuery;
  final String? selectedGender;
  final int budgetInr;
  final String? preferredColor;

  const BuildLookScreen({
    super.key,
    required this.api,
    required this.initialQuery,
    required this.selectedGender,
    required this.budgetInr,
    required this.preferredColor,
  });

  @override
  State<BuildLookScreen> createState() => _BuildLookScreenState();
}

class _BuildLookScreenState extends State<BuildLookScreen> {
  static const _wine = Color(0xFF6D2045);
  static const _savedKey = 'vibefit_saved_build_looks';
  static const _occasions = [
    'casual',
    'date_night',
    'ethnic',
    'formal',
    'party',
    'smart_casual',
    'sports'
  ];
  static const _venues = [
    'general',
    'beach',
    'hotel',
    'rooftop',
    'office',
    'temple',
    'gym',
    'club',
    'travel',
    'restaurant',
    'cafe',
    'campus',
    'wedding_hall',
    'funeral',
    'funeral_christian',
    'haldi',
    'mehendi',
    'gurdwara_mosque',
    'convocation',
    'court',
    'hospital',
    'barbecue',
    'holi',
    'dinner',
    'sangeet',
    'navratri',
    'home'
  ];
  static const _styles = [
    'bold',
    'classy',
    'ethnic',
    'minimal',
    'sporty',
    'streetwear'
  ];
  static const _occasionFormality = {
    'casual': 2,
    'date_night': 4,
    'ethnic': 4,
    'formal': 5,
    'party': 4,
    'smart_casual': 3,
    'sports': 1,
  };
  static const _occasionUsages = {
    'casual': ['casual', 'smart_casual'],
    'date_night': ['party', 'smart_casual', 'formal'],
    'ethnic': ['ethnic', 'party'],
    'formal': ['formal', 'smart_casual'],
    'party': ['party', 'smart_casual'],
    'smart_casual': ['smart_casual', 'casual'],
    'sports': ['sports', 'casual'],
  };
  static const _colours = [
    'Any',
    'Black',
    'White',
    'Navy Blue',
    'Beige',
    'Maroon',
    'Olive',
    'Brown',
    'Pink',
    'Cream',
    'Grey',
    'Tan',
    'Mint',
    'Teal',
    'Purple',
    'Red',
    'Yellow',
    'Orange',
    'Lavender',
    'Off White',
    'Charcoal'
  ];

  late final TextEditingController _queryController;
  late final TextEditingController _budgetController;
  late final TextEditingController _excludedController;
  BuildLookIntent? _intent;
  Map<String, List<String>> _availableTypes = {};
  List<String> _gaps = [];
  ProductCard? _anchor;
  List<BuildLookOption> _anchorOptions = [];
  final Map<String, ProductCard> _picks = {};
  final Set<String> _skipped = {};
  String _accessoryMode = 'auto';
  BuildLookPairings? _pairings;
  CompletedBuildLook? _completed;
  final List<Map<String, dynamic>> _undo = [];
  bool _loading = true;
  String? _error;
  String? _clarificationQuestion;

  @override
  void initState() {
    super.initState();
    _queryController = TextEditingController(text: widget.initialQuery);
    _budgetController = TextEditingController(text: '${widget.budgetInr}');
    _excludedController = TextEditingController();
    _parseRequest();
  }

  @override
  void dispose() {
    _queryController.dispose();
    _budgetController.dispose();
    _excludedController.dispose();
    super.dispose();
  }

  Future<void> _parseRequest() async {
    setState(() {
      _loading = true;
      _error = null;
      _anchor = null;
      _anchorOptions = [];
      _picks.clear();
      _skipped.clear();
      _pairings = null;
      _completed = null;
      _undo.clear();
      _accessoryMode = 'auto';
    });
    try {
      final result = await widget.api.parseBuildLook(
        query: _queryController.text.trim(),
        gender: _intent?.gender ?? widget.selectedGender,
        budgetInr: int.tryParse(_budgetController.text),
        preferredColor:
            _intent == null ? widget.preferredColor : _intent!.preferredColor,
        excludedColors: _intent?.excludedColors ?? const [],
      );
      if (!mounted) return;
      setState(() {
        _intent = result.intent;
        _clarificationQuestion = result.clarificationQuestion;
        _availableTypes = result.availableTypesBySlot;
        _gaps = result.catalogueGaps;
        _budgetController.text = '${result.intent.budgetInr}';
        _excludedController.text = result.intent.excludedColors.join(', ');
      });
      if (result.intent.gender != null && result.intent.anchorSlot != null) {
        await _loadAnchorProducts();
      } else {
        setState(() => _loading = false);
      }
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '$error';
      });
    }
  }

  Future<void> _chooseGender(String gender) async {
    final current = _intent;
    if (current == null) return;
    setState(() {
      _intent = current.copyWith(gender: gender, genderSource: 'selected');
      _availableTypes = {};
    });
    await _parseRequestWithGender(gender);
  }

  Future<void> _parseRequestWithGender(String gender) async {
    final previousIntent = _intent;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.api.parseBuildLook(
        query: _queryController.text.trim(),
        gender: gender,
        budgetInr: _intent?.budgetInr,
        preferredColor: _intent?.preferredColor,
        excludedColors: _intent?.excludedColors ?? const [],
      );
      if (!mounted) return;
      setState(() {
        _intent = result.intent.copyWith(
          anchorSlot: previousIntent?.anchorSlot,
          anchorArticleTypes: previousIntent?.anchorArticleTypes,
          occasion: previousIntent?.occasion,
          venue: previousIntent?.venue,
          styleVibe: previousIntent?.styleVibe,
          formalityTarget: previousIntent?.formalityTarget,
          allowedUsages: previousIntent?.allowedUsages,
          preferredColor: previousIntent?.preferredColor,
          excludedColors: previousIntent?.excludedColors,
          budgetInr: previousIntent?.budgetInr,
          season: previousIntent?.season,
        );
        _clarificationQuestion = result.clarificationQuestion;
        _availableTypes = result.availableTypesBySlot;
        _gaps = result.catalogueGaps;
      });
      if (_anchor != null) {
        await _refreshPairings();
      } else if (_intent?.anchorSlot != null) {
        await _loadAnchorProducts();
      } else {
        setState(() => _loading = false);
      }
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '$error';
      });
    }
  }

  Future<void> _setAnchorType(String slot, String articleType) async {
    final current = _intent;
    if (current == null) return;
    setState(() {
      _intent =
          current.copyWith(anchorSlot: slot, anchorArticleTypes: [articleType]);
      _anchor = null;
      _anchorOptions = [];
      _picks.clear();
      _skipped.clear();
      _pairings = null;
      _completed = null;
    });
    await _loadAnchorProducts();
  }

  Future<void> _loadAnchorProducts() async {
    final intent = _intent;
    if (intent?.gender == null || intent?.anchorSlot == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.api.buildLookProducts(
        intent: intent!,
        slot: intent.anchorSlot!,
        articleTypes: intent.anchorArticleTypes,
      );
      if (!mounted) return;
      setState(() {
        _anchorOptions = result.options;
        _gaps = result.catalogueGaps;
        _error = result.options.isEmpty ? result.message : null;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '$error';
      });
    }
  }

  void _remember() {
    _undo.add({
      'anchor': _anchor?.toJson(),
      'intent': _intent?.toJson(),
      'accessory_mode': _accessoryMode,
      'picks': _picks.map((key, item) => MapEntry(key, item.toJson())),
      'skipped': _skipped.toList(),
      'completed': _completed == null
          ? null
          : {
              'selected_items': _completed!.selectedItems
                  .map((item) => item.toJson())
                  .toList(),
              'added_items':
                  _completed!.addedItems.map((item) => item.toJson()).toList(),
              'missing_categories': _completed!.missingCategories,
              'total_inr': _completed!.totalInr,
              'warnings': _completed!.warnings,
              'message': _completed!.message,
            },
    });
    if (_undo.length > 30) _undo.removeAt(0);
  }

  Future<void> _undoLast() async {
    if (_undo.isEmpty) {
      _message('There is nothing to undo yet.');
      return;
    }
    final previous = _undo.removeLast();
    setState(() {
      if (previous['intent'] != null) {
        _intent = BuildLookIntent.fromJson(
            previous['intent'] as Map<String, dynamic>);
        _budgetController.text = '${_intent!.budgetInr}';
        _excludedController.text = _intent!.excludedColors.join(', ');
      }
      _anchor = previous['anchor'] == null
          ? null
          : ProductCard.fromJson(previous['anchor'] as Map<String, dynamic>);
      _picks
        ..clear()
        ..addAll((previous['picks'] as Map<String, dynamic>).map(
          (key, value) => MapEntry(
              key, ProductCard.fromJson(value as Map<String, dynamic>)),
        ));
      _skipped
        ..clear()
        ..addAll(List<String>.from(previous['skipped'] as List));
      _accessoryMode = previous['accessory_mode'] as String? ?? 'auto';
      _completed = null;
      _pairings = null;
    });
    if (_anchor != null) await _refreshPairings();
  }

  Future<void> _chooseAnchor(ProductCard item) async {
    _remember();
    setState(() {
      _anchor = item;
      _picks.clear();
      _skipped.clear();
      _completed = null;
    });
    await _refreshPairings();
  }

  Future<void> _choosePair(String key, ProductCard item) async {
    BuildLookCategory? category;
    for (final value in _pairings?.categories ?? const <BuildLookCategory>[]) {
      if (value.key == key) {
        category = value;
        break;
      }
    }
    final accessoryCount = _picks.keys.where((pickedKey) {
      for (final value
          in _pairings?.categories ?? const <BuildLookCategory>[]) {
        if (value.key == pickedKey && value.slot == 'accessory') return true;
      }
      return false;
    }).length;
    if (category?.slot == 'accessory' &&
        !_picks.containsKey(key) &&
        accessoryCount >= 2) {
      _message('A look can include at most two accessories.');
      return;
    }
    _remember();
    setState(() {
      _picks[key] = item;
      _skipped.remove(key);
      _completed = null;
    });
    await _refreshPairings();
  }

  Future<void> _removePick(String key) async {
    _remember();
    setState(() {
      _picks.remove(key);
      _completed = null;
    });
    await _refreshPairings();
  }

  Future<void> _skipCategory(String key) async {
    _remember();
    setState(() {
      _picks.remove(key);
      if (_skipped.contains(key)) {
        _skipped.remove(key);
      } else {
        _skipped.add(key);
      }
      _completed = null;
    });
    await _refreshPairings();
  }

  Future<void> _refreshPairings() async {
    final intent = _intent;
    final anchor = _anchor;
    if (intent == null || anchor == null) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.api.buildLookPairings(
        intent: intent,
        anchorId: anchor.id,
        selectedIds: [anchor.id, ..._picks.values.map((item) => item.id)],
      );
      if (!mounted) return;
      setState(() {
        _pairings = result;
        _gaps = result.catalogueGaps;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '$error';
      });
    }
  }

  Future<void> _completeLook() async {
    final intent = _intent;
    final anchor = _anchor;
    if (intent == null || anchor == null) return;
    _remember();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.api.completeBuildLook(
        intent: intent,
        anchorId: anchor.id,
        selectedIds: [anchor.id, ..._picks.values.map((item) => item.id)],
        skipCategories: _skipped.toList(),
        accessoryMode: _accessoryMode,
      );
      if (!mounted) return;
      setState(() {
        _completed = result;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _error = '$error';
      });
    }
  }

  Future<void> _removeCompletedItem(ProductCard item) async {
    if (item.id == _anchor?.id) {
      _remember();
      setState(() {
        _anchor = null;
        _picks.clear();
        _pairings = null;
        _completed = null;
      });
      await _loadAnchorProducts();
      return;
    }
    String? key;
    for (final entry in _picks.entries) {
      if (entry.value.id == item.id) {
        key = entry.key;
        break;
      }
    }
    if (key != null) return _removePick(key);
    BuildLookCategory? category;
    for (final candidate
        in _pairings?.categories ?? const <BuildLookCategory>[]) {
      if (candidate.slot == item.slot &&
          (candidate.articleType == null ||
              candidate.articleType == item.articleType)) {
        category = candidate;
        break;
      }
    }
    if (category != null) {
      final categoryKey = category.key;
      _remember();
      setState(() {
        _skipped.add(categoryKey);
        _completed = null;
      });
      await _refreshPairings();
    }
  }

  Future<void> _saveLook() async {
    final intent = _intent;
    final items = _completed?.selectedItems ??
        [
          if (_anchor != null) _anchor!,
          ..._picks.values,
        ];
    if (intent == null || items.isEmpty) {
      _message('Choose an item before saving this look.');
      return;
    }
    final prefs = await SharedPreferences.getInstance();
    List<Map<String, dynamic>> saved = [];
    final raw = prefs.getString(_savedKey);
    if (raw != null) {
      try {
        saved = (jsonDecode(raw) as List)
            .map((value) => Map<String, dynamic>.from(value as Map))
            .toList();
      } on FormatException {
        saved = [];
      }
    }
    final ids = items.map((item) => item.id).toList()..sort();
    final key = ids.join('-');
    final total = _completed?.totalInr ??
        items.fold<int>(0, (sum, item) => sum + item.priceInr);
    final entry = {
      'key': key,
      'title': '${intent.occasion.replaceAll('_', ' ')} look',
      'saved_at': DateTime.now().toIso8601String(),
      'intent': intent.toJson(),
      'items': items.map((item) => item.toJson()).toList(),
      'total_inr': total,
    };
    saved.removeWhere((value) => value['key'] == key);
    saved.insert(0, entry);
    await prefs.setString(_savedKey, jsonEncode(saved.take(50).toList()));
    if (!mounted) return;
    _message('Look saved on this device.');
  }

  Future<void> _showSavedLooks() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_savedKey);
    List<Map<String, dynamic>> saved = [];
    if (raw != null) {
      try {
        saved = (jsonDecode(raw) as List)
            .map((value) => Map<String, dynamic>.from(value as Map))
            .toList();
      } on FormatException {
        saved = [];
      }
    }
    if (!mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (sheetContext) => SafeArea(
        child: SizedBox(
          height: MediaQuery.of(sheetContext).size.height * 0.72,
          child: saved.isEmpty
              ? const Center(child: Text('No saved looks yet.'))
              : ListView.builder(
                  padding: const EdgeInsets.all(16),
                  itemCount: saved.length,
                  itemBuilder: (context, index) {
                    final entry = saved[index];
                    final items = (entry['items'] as List? ?? const [])
                        .map((value) =>
                            ProductCard.fromJson(value as Map<String, dynamic>))
                        .toList();
                    return Card(
                      child: ListTile(
                        minVerticalPadding: 12,
                        title: Text(entry['title'] as String? ?? 'Saved look'),
                        subtitle: Text(
                          '${items.map((item) => item.articleType).join(' · ')}\nEstimated ₹${entry['total_inr']}',
                        ),
                        isThreeLine: true,
                        trailing: IconButton(
                          tooltip: 'Delete saved look',
                          onPressed: () async {
                            saved.removeAt(index);
                            await prefs.setString(_savedKey, jsonEncode(saved));
                            if (sheetContext.mounted) {
                              Navigator.pop(sheetContext);
                              _showSavedLooks();
                            }
                          },
                          icon: const Icon(Icons.delete_outline),
                        ),
                        onTap: () {
                          Navigator.pop(sheetContext);
                          _showSavedLookDetails(entry, items);
                        },
                      ),
                    );
                  },
                ),
        ),
      ),
    );
  }

  Future<void> _showSavedLookDetails(
    Map<String, dynamic> saved,
    List<ProductCard> items,
  ) async {
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text(saved['title'] as String? ?? 'Saved look'),
        content: SizedBox(
          width: 420,
          child: ListView(
            shrinkWrap: true,
            children: items
                .map((item) => ListTile(
                      leading: SizedBox(
                        width: 48,
                        height: 58,
                        child: ProductImage(
                            imageUrl: item.imageUrl, semanticLabel: item.name),
                      ),
                      title: Text(item.name,
                          maxLines: 2, overflow: TextOverflow.ellipsis),
                      subtitle:
                          Text('${item.articleType} · Est. ₹${item.priceInr}'),
                      trailing: IconButton(
                        tooltip: 'Search ${item.platform}',
                        onPressed: () => _openStore(item),
                        icon: const Icon(Icons.open_in_new),
                      ),
                    ))
                .toList(),
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Close'))
        ],
      ),
    );
  }

  Future<void> _openStore(ProductCard item) async {
    final uri = Uri.tryParse(item.buyUrl);
    if (uri == null ||
        !await launchUrl(uri, mode: LaunchMode.externalApplication)) {
      if (mounted) _message('Could not open the ${item.platform} search.');
    }
  }

  void _updateIntent(BuildLookIntent next) {
    _remember();
    setState(() {
      _intent = next;
      _completed = null;
    });
    if (_anchor != null) {
      _refreshPairings();
    } else if (next.gender != null && next.anchorSlot != null) {
      _loadAnchorProducts();
    }
  }

  Future<void> _editRequestedItemColor(int index) async {
    final current = _intent;
    if (current == null || index < 0 || index >= current.requestedItems.length) {
      return;
    }
    final item = current.requestedItems[index];
    final controller = TextEditingController(text: item.color ?? '');
    final value = await showDialog<String?>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text('Colour for ${item.label}'),
        content: TextField(
          controller: controller,
          autofocus: true,
          decoration: const InputDecoration(
              hintText: 'Any colour',
              helperText: 'Examples: Black, Blue, White, Navy Blue'),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Cancel')),
          TextButton(
              onPressed: () => Navigator.pop(dialogContext, ''),
              child: const Text('Any colour')),
          FilledButton(
              onPressed: () =>
                  Navigator.pop(dialogContext, controller.text.trim()),
              child: const Text('Apply')),
        ],
      ),
    );
    controller.dispose();
    if (value == null || !mounted) return;
    final color = value.trim().isEmpty ? null : _normalizeRequestedColor(value);
    if (value.trim().isNotEmpty && color == null) {
      _message('Enter a colour such as Black, Blue or Navy Blue.');
      return;
    }
    final bareLabel = item.label.replaceFirst(
      RegExp(
          r'^(?:black|white|off white|cream|beige|navy blue|blue|red|green|olive|brown|tan|pink|purple|yellow|orange|maroon|teal|mint|lavender|gold|silver|charcoal|grey)\s+',
          caseSensitive: false),
      '',
    );
    final requested = List<RequestedItemSpec>.from(current.requestedItems);
    requested[index] = item.copyWith(
      color: color,
      clearColor: color == null,
      label: color == null ? bareLabel : '$color $bareLabel',
    );
    _updateIntent(current.copyWith(requestedItems: requested));
  }

  String? _normalizeRequestedColor(String value) {
    final key = value.trim().toLowerCase().replaceAll(RegExp(r'\s+'), ' ');
    const colors = {
      'black': 'Black',
      'white': 'White',
      'off white': 'Off White',
      'cream': 'Cream',
      'beige': 'Beige',
      'navy blue': 'Navy Blue',
      'navy': 'Navy Blue',
      'blue': 'Blue',
      'red': 'Red',
      'green': 'Green',
      'olive': 'Olive',
      'brown': 'Brown',
      'tan': 'Tan',
      'pink': 'Pink',
      'purple': 'Purple',
      'yellow': 'Yellow',
      'orange': 'Orange',
      'maroon': 'Maroon',
      'teal': 'Teal',
      'mint': 'Mint',
      'lavender': 'Lavender',
      'gold': 'Gold',
      'silver': 'Silver',
      'charcoal': 'Charcoal',
      'grey': 'Grey',
      'gray': 'Grey',
    };
    return colors[key];
  }

  void _message(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  String _slotLabel(String slot) => switch (slot) {
        'top' => 'Top',
        'bottom' => 'Bottom',
        'footwear' => 'Footwear',
        'onepiece' => 'One-piece',
        'outerwear' => 'Outerwear',
        'accessory' => 'Accessory',
        _ => slot,
      };

  Widget _productCard(BuildLookOption option, VoidCallback onChoose,
      {bool chosen = false}) {
    final item = option.item;
    return SizedBox(
      width: 176,
      child: Card(
        clipBehavior: Clip.antiAlias,
        color: Colors.white,
        child: Padding(
          padding: const EdgeInsets.all(10),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SizedBox(
                height: 104,
                width: double.infinity,
                child: item.isOwned
                    ? const Center(
                        child: Text('Yours',
                            style: TextStyle(
                                color: _wine, fontWeight: FontWeight.w900)))
                    : ProductImage(
                        imageUrl: item.imageUrl, semanticLabel: item.name),
              ),
              if (item.isRequested)
                const Text('You asked for',
                    style: TextStyle(
                        color: _wine,
                        fontSize: 10,
                        fontWeight: FontWeight.w900)),
              if (item.isOwned)
                const Text('Yours',
                    style: TextStyle(
                        color: _wine, fontSize: 10, fontWeight: FontWeight.w900)),
              if (item.isNew)
                const Text('New',
                    style: TextStyle(
                        color: Colors.green, fontWeight: FontWeight.w800)),
              if (item.isOlderCatalogue)
                const Text(
                  'Older catalogue',
                  style: TextStyle(
                    color: Colors.brown,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              Text(item.name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                      fontSize: 12, fontWeight: FontWeight.w700)),
              Text(item.isOwned
                  ? 'Owned · ${item.baseColor}'
                  : '${item.baseColor} · Est. ₹${item.priceInr}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 11, color: Colors.black54)),
              const SizedBox(height: 4),
              Text(option.reason,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 10, color: _wine)),
              if (!item.isOwned)
                TextButton.icon(
                  onPressed: () => _openStore(item),
                  icon: const Icon(Icons.open_in_new, size: 14),
                  label: Text('Search ${item.platform}',
                      overflow: TextOverflow.ellipsis),
                  style: TextButton.styleFrom(
                    minimumSize: const Size(0, 36),
                    padding: const EdgeInsets.symmetric(horizontal: 2),
                  ),
                ),
              const Spacer(),
              SizedBox(
                width: double.infinity,
                height: 44,
                child: OutlinedButton(
                  onPressed: onChoose,
                  child: Text(chosen ? 'Selected' : 'Choose'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _productRow(
      List<BuildLookOption> options, Widget Function(BuildLookOption) card) {
    if (options.isEmpty) return const SizedBox.shrink();
    return SizedBox(
      height: 284,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: options.length,
        separatorBuilder: (_, __) => const SizedBox(width: 8),
        itemBuilder: (context, index) => card(options[index]),
      ),
    );
  }

  Widget _genderChoice() => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Who are you shopping for?',
                  style: TextStyle(fontWeight: FontWeight.w800, fontSize: 16)),
              const SizedBox(height: 8),
              const Text('The item alone does not determine gender.'),
              const SizedBox(height: 8),
              Row(children: [
                Expanded(
                    child: FilledButton(
                        onPressed: () => _chooseGender('Men'),
                        child: const Text('Men'))),
                const SizedBox(width: 10),
                Expanded(
                    child: FilledButton(
                        onPressed: () => _chooseGender('Women'),
                        child: const Text('Women'))),
              ]),
            ],
          ),
        ),
      );

  Widget _startTypePicker() {
    final pairs = _availableTypes.entries
        .where((entry) => entry.value.isNotEmpty)
        .expand((entry) => entry.value.map((type) => MapEntry(entry.key, type)))
        .toList();
    final intent = _intent!;
    if (intent.anchorSlot != null &&
        intent.anchorArticleTypes.length == 1 &&
        !pairs.any((pair) =>
            pair.key == intent.anchorSlot &&
            pair.value == intent.anchorArticleTypes.first)) {
      pairs.add(MapEntry(intent.anchorSlot!, intent.anchorArticleTypes.first));
    }
    if (pairs.isEmpty) {
      return const Card(
          child: Padding(
        padding: EdgeInsets.all(16),
        child: Text(
            'No current product categories are available for this gender.'),
      ));
    }
    final value =
        intent.anchorSlot != null && intent.anchorArticleTypes.length == 1
            ? '${intent.anchorSlot}::${intent.anchorArticleTypes.first}'
            : null;
    return DropdownButtonFormField<String>(
      key: ValueKey(value),
      initialValue: value,
      decoration: const InputDecoration(
          labelText: 'Start with', border: OutlineInputBorder()),
      items: pairs
          .map((pair) => DropdownMenuItem(
                value: '${pair.key}::${pair.value}',
                child: Text('${pair.value} · ${_slotLabel(pair.key)}',
                    overflow: TextOverflow.ellipsis),
              ))
          .toList(),
      onChanged: (selected) {
        if (selected == null) return;
        final split = selected.split('::');
        _setAnchorType(split[0], split[1]);
      },
    );
  }

  Widget _intentEditor() {
    final intent = _intent!;
    final colorValue = intent.preferredColor ?? 'Any';
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            TextField(
              controller: _queryController,
              maxLength: 500,
              minLines: 1,
              maxLines: 3,
              decoration: InputDecoration(
                labelText: 'Your request',
                suffixIcon: IconButton(
                    tooltip: 'Re-read request',
                    onPressed: _parseRequest,
                    icon: const Icon(Icons.refresh)),
              ),
            ),
            if (intent.gender != null) ...[
              const Text('Shopping for',
                  style: TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 6),
              SegmentedButton<String>(
                segments: const [
                  ButtonSegment(value: 'Women', label: Text('Women')),
                  ButtonSegment(value: 'Men', label: Text('Men')),
                ],
                selected: {intent.gender!},
                onSelectionChanged: (selection) {
                  if (selection.isNotEmpty &&
                      selection.first != intent.gender) {
                    _remember();
                    _parseRequestWithGender(selection.first);
                  }
                },
              ),
              const SizedBox(height: 10),
            ],
            if (intent.gender != null) _startTypePicker(),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              key: ValueKey('occ-${intent.occasion}'),
              initialValue: intent.occasion,
              decoration: const InputDecoration(
                  labelText: 'Occasion', border: OutlineInputBorder()),
              items: _occasions
                  .map((value) => DropdownMenuItem(
                      value: value, child: Text(value.replaceAll('_', ' '))))
                  .toList(),
              onChanged: (value) {
                if (value == null) return;
                _updateIntent(intent.copyWith(
                  occasion: value,
                  formalityTarget: _occasionFormality[value],
                  allowedUsages: _occasionUsages[value],
                ));
              },
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              key: ValueKey('venue-${intent.venue}'),
              initialValue: intent.venue,
              decoration: const InputDecoration(
                  labelText: 'Place / venue', border: OutlineInputBorder()),
              items: _venues
                  .map((value) => DropdownMenuItem(
                      value: value, child: Text(value.replaceAll('_', ' '))))
                  .toList(),
              onChanged: (value) {
                if (value != null) _updateIntent(intent.copyWith(venue: value));
              },
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              key: ValueKey('style-${intent.styleVibe}'),
              initialValue: intent.styleVibe,
              decoration: const InputDecoration(
                  labelText: 'Style', border: OutlineInputBorder()),
              items: _styles
                  .map((value) =>
                      DropdownMenuItem(value: value, child: Text(value)))
                  .toList(),
              onChanged: (value) {
                if (value != null) {
                  _updateIntent(intent.copyWith(styleVibe: value));
                }
              },
            ),
            const SizedBox(height: 10),
            DropdownButtonFormField<String>(
              key: ValueKey('color-$colorValue'),
              initialValue: colorValue,
              decoration: const InputDecoration(
                  labelText: 'Preferred colour', border: OutlineInputBorder()),
              items: _colours
                  .map((value) =>
                      DropdownMenuItem(value: value, child: Text(value)))
                  .toList(),
              onChanged: (value) {
                if (value == null) return;
                _updateIntent(intent.copyWith(
                    preferredColor: value == 'Any' ? null : value,
                    clearPreferredColor: value == 'Any'));
              },
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _budgetController,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                  labelText: 'Budget (₹)', border: OutlineInputBorder()),
              onSubmitted: (value) {
                final parsed = int.tryParse(value);
                if (parsed == null || parsed < 500 || parsed > 50000) {
                  _message('Enter a budget between ₹500 and ₹50,000.');
                  return;
                }
                _updateIntent(intent.copyWith(budgetInr: parsed));
              },
            ),
            const SizedBox(height: 10),
            TextField(
              controller: _excludedController,
              decoration: const InputDecoration(
                  labelText: 'Colours to avoid (comma separated)',
                  hintText: 'Black, Pink',
                  border: OutlineInputBorder()),
              onSubmitted: (value) {
                _updateIntent(intent.copyWith(
                    excludedColors: value
                        .split(',')
                        .map((item) => item.trim())
                        .where((item) => item.isNotEmpty)
                        .toList()));
              },
            ),
            const SizedBox(height: 6),
            Text(
                'Parsed: ${intent.gender ?? 'gender needed'} · ${intent.anchorArticleTypes.isEmpty ? intent.anchorSlot ?? 'choose item' : intent.anchorArticleTypes.join(' / ')} · ${intent.occasion.replaceAll('_', ' ')} · up to ₹${intent.budgetInr}',
                style: const TextStyle(fontSize: 12, color: Colors.black54)),
            if (_clarificationQuestion != null) ...[
              const SizedBox(height: 6),
              Text(_clarificationQuestion!,
                  style: const TextStyle(
                      color: _wine, fontWeight: FontWeight.w800)),
            ],
            if (intent.requestedItems.isNotEmpty) ...[
              const SizedBox(height: 6),
              Wrap(
                  spacing: 6,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    const Text('Looking for:',
                        style: TextStyle(
                            fontWeight: FontWeight.w800, fontSize: 12)),
                    ...intent.requestedItems
                        .asMap()
                        .entries
                        .map((entry) => ActionChip(
                              label: Text('${entry.value.label} ✎'),
                              onPressed: () =>
                                  _editRequestedItemColor(entry.key),
                              visualDensity: VisualDensity.compact,
                            )),
                  ]),
            ],
          ],
        ),
      ),
    );
  }

  Widget _anchorSection() {
    final anchor = _anchor;
    if (anchor != null) {
      return Card(
        child: Padding(
          padding: const EdgeInsets.all(14),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(anchor.isOwned
                ? 'Yours'
                : anchor.isRequested ? 'You asked for' : 'Your starting item',
                style: const TextStyle(
                    fontSize: 17, fontWeight: FontWeight.w800, color: _wine)),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: SizedBox(
                  width: 60,
                  height: 68,
                  child: anchor.isOwned
                      ? const Center(
                          child: Text('Yours',
                              style: TextStyle(
                                  color: _wine,
                                  fontSize: 10,
                                  fontWeight: FontWeight.w900)))
                      : ProductImage(
                          imageUrl: anchor.imageUrl,
                          semanticLabel: anchor.name)),
              title: Text(anchor.name),
              subtitle: Text(anchor.isOwned
                  ? 'Owned · ${anchor.baseColor}'
                  : '${anchor.baseColor} · Est. ₹${anchor.priceInr}'),
              trailing: anchor.isOwned ? null : IconButton(
                  tooltip: 'Search ${anchor.platform}',
                  onPressed: () => _openStore(anchor),
                  icon: const Icon(Icons.open_in_new)),
            ),
            Wrap(spacing: 8, children: [
              OutlinedButton(
                  onPressed: () async {
                    _remember();
                    setState(() {
                      _anchor = null;
                      _picks.clear();
                      _skipped.clear();
                      _pairings = null;
                      _completed = null;
                    });
                    await _loadAnchorProducts();
                  },
                  child: const Text('Change')),
              OutlinedButton(onPressed: _undoLast, child: const Text('Undo')),
              TextButton(
                  onPressed: _parseRequest, child: const Text('Start again')),
            ]),
          ]),
        ),
      );
    }
    final slot = _intent?.anchorSlot;
    if (slot == null) return const SizedBox.shrink();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Choose your ${_intent!.anchorArticleTypes.join(' / ')}',
              style:
                  const TextStyle(fontSize: 17, fontWeight: FontWeight.w800)),
          if (_loading && _anchorOptions.isEmpty)
            const LinearProgressIndicator(),
          if (_anchorOptions.isEmpty && !_loading)
            Text(_error ?? 'No products match these filters.'),
          _productRow(
              _anchorOptions,
              (option) =>
                  _productCard(option, () => _chooseAnchor(option.item))),
        ]),
      ),
    );
  }

  Widget _pairingsSection() {
    final pairs = _pairings;
    if (_anchor == null || pairs == null) return const SizedBox.shrink();
    final selected = [_anchor!, ..._picks.values];
    final total = selected.fold<int>(0, (sum, item) => sum + item.priceInr);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Pair it with',
              style: TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
          const Text(
              'Choose one item per category or skip it. Options refresh against the entire selection.',
              style: TextStyle(color: Colors.black54)),
          const SizedBox(height: 8),
          Text(
              'Selected: ${selected.map((item) => item.articleType).join(' · ')} · Estimated total ₹$total',
              style: const TextStyle(fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          const Text('Accessories',
              style: TextStyle(fontWeight: FontWeight.w800)),
          SegmentedButton<String>(
            segments: const [
              ButtonSegment(value: 'auto', label: Text('Auto · 0–2')),
              ButtonSegment(value: 'include', label: Text('Include · up to 2')),
            ],
            selected: {_accessoryMode},
            onSelectionChanged: (selection) {
              if (selection.isNotEmpty) {
                setState(() => _accessoryMode = selection.first);
              }
            },
          ),
          const Text(
              'Compatible newer accessories are preferred; older catalogue items can fill a category when no newer match passes the filters. Estimated prices count toward the budget.',
              style: TextStyle(fontSize: 12, color: Colors.black54)),
          ...pairs.warnings.map((warning) => _warning(warning)),
          ...pairs.categories.map((category) {
            final picked = _picks[category.key];
            final skipped = _skipped.contains(category.key);
            return Padding(
              padding: const EdgeInsets.only(top: 14),
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(children: [
                      Expanded(
                          child: Text(category.title,
                              style: const TextStyle(
                                  fontWeight: FontWeight.w800))),
                      TextButton(
                          onPressed: () => _skipCategory(category.key),
                          child: Text(skipped ? 'Add options' : 'Skip')),
                    ]),
                    if (picked != null)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text(picked.name,
                            maxLines: 2, overflow: TextOverflow.ellipsis),
                        subtitle: Text(
                            'Est. ₹${picked.priceInr} · ${picked.baseColor}'),
                        trailing: IconButton(
                            tooltip: 'Remove selection',
                            onPressed: () => _removePick(category.key),
                            icon: const Icon(Icons.close)),
                      ),
                    if (skipped)
                      const Text(
                          'Skipped. Complete my look will leave this category empty.',
                          style: TextStyle(color: Colors.black54))
                    else if (category.options.isEmpty)
                      Text(
                          category.unavailableReason ??
                              'No matching products fit this category and budget.',
                          style: const TextStyle(color: Colors.black54))
                    else
                      _productRow(
                          category.options,
                          (option) => _productCard(option,
                              () => _choosePair(category.key, option.item),
                              chosen: picked?.id == option.item.id)),
                  ]),
            );
          }),
          if (pairs.catalogueGaps.isNotEmpty)
            _warning(
                'Not in this catalogue: ${pairs.catalogueGaps.join(', ')}'),
          const SizedBox(height: 12),
          SizedBox(
              width: double.infinity,
              height: 52,
              child: FilledButton.icon(
                onPressed: _loading ? null : _completeLook,
                icon: const Icon(Icons.auto_awesome),
                label: const Text('Complete my look'),
              )),
          Wrap(spacing: 8, children: [
            OutlinedButton(onPressed: _undoLast, child: const Text('Undo')),
            OutlinedButton(
                onPressed: _saveLook, child: const Text('Save look')),
            TextButton(
                onPressed: _showSavedLooks, child: const Text('Saved looks')),
          ]),
        ]),
      ),
    );
  }

  Widget _warning(String text) => Container(
        width: double.infinity,
        margin: const EdgeInsets.only(top: 8),
        padding: const EdgeInsets.all(10),
        decoration: BoxDecoration(
            color: const Color(0xFFFFF5E4),
            borderRadius: BorderRadius.circular(12)),
        child: Text(text, style: const TextStyle(color: Color(0xFF684500))),
      );

  Widget _completeSection() {
    final result = _completed;
    if (result == null) return const SizedBox.shrink();
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Your complete look',
              style: TextStyle(fontSize: 19, fontWeight: FontWeight.w800)),
          Text(
              '${result.message} Prices are estimates; store buttons open searches.'),
          const SizedBox(height: 8),
          ...result.selectedItems.map((item) => ListTile(
                contentPadding: EdgeInsets.zero,
                leading: SizedBox(
                    width: 54,
                    height: 62,
                    child: ProductImage(
                        imageUrl: item.imageUrl, semanticLabel: item.name)),
                title: Text(item.name,
                    maxLines: 2, overflow: TextOverflow.ellipsis),
                subtitle: Text(item.isOwned
                    ? '${item.articleType} · Owned'
                    : '${item.isOlderCatalogue ? 'Older catalogue · ' : ''}'
                        '${item.articleType} · Est. ₹${item.priceInr}'),
                trailing: Row(mainAxisSize: MainAxisSize.min, children: [
                  if (!item.isOwned)
                    IconButton(
                      tooltip: 'Search ${item.platform}',
                      onPressed: () => _openStore(item),
                      icon: const Icon(Icons.open_in_new)),
                  IconButton(
                      tooltip: 'Remove item',
                      onPressed: () => _removeCompletedItem(item),
                      icon: const Icon(Icons.delete_outline)),
                ]),
              )),
          Text('Total: Estimated ₹${result.totalInr}',
              style: const TextStyle(
                  fontSize: 18, fontWeight: FontWeight.w800, color: _wine)),
          if (result.missingCategories.isNotEmpty)
            _warning(
                'Could not fill: ${result.missingCategories.join(', ')}. Add matching products or raise the budget.'),
          ...result.warnings.map((warning) => _warning(warning)),
          Wrap(spacing: 8, children: [
            FilledButton(onPressed: _saveLook, child: const Text('Save look')),
            OutlinedButton(
                onPressed: _parseRequest, child: const Text('Start again')),
            TextButton(
                onPressed: _showSavedLooks, child: const Text('Saved looks')),
          ]),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final intent = _intent;
    return Scaffold(
      backgroundColor: const Color(0xFFFAF7F2),
      appBar: AppBar(
        title: const Text('Build My Look'),
        actions: [
          IconButton(
              tooltip: 'Saved looks',
              onPressed: _showSavedLooks,
              icon: const Icon(Icons.favorite_border))
        ],
      ),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 760),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
            children: [
              const Text('Choose one real item, then style around it.',
                  style: TextStyle(color: Colors.black54)),
              if (intent != null) _intentEditor(),
              if (intent?.gender == null && !_loading) _genderChoice(),
              if (intent?.gender != null) _anchorSection(),
              if (_loading) const LinearProgressIndicator(minHeight: 3),
              if (_error != null && !_loading) _warning('$_error'),
              if (_anchor != null && _pairings == null && !_loading)
                FilledButton(
                    onPressed: _refreshPairings,
                    child: const Text('Load pairings')),
              if (_pairings != null) _pairingsSection(),
              _completeSection(),
              if (_gaps.isNotEmpty && intent?.gender != null && _anchor == null)
                _warning('Current collection is missing: ${_gaps.join(', ')}.'),
            ],
          ),
        ),
      ),
    );
  }
}
