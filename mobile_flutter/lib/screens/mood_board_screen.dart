import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/vibefit_models.dart';
import '../services/api_service.dart';
import '../widgets/product_image.dart';
import '../widgets/swap_sheet.dart';

class MoodBoardScreen extends StatefulWidget {
  final RecommendResponse response;
  final ApiService api;

  const MoodBoardScreen({
    super.key,
    required this.response,
    required this.api,
  });

  @override
  State<MoodBoardScreen> createState() => _MoodBoardScreenState();
}

class _MoodBoardScreenState extends State<MoodBoardScreen> {
  static const _wine = Color(0xFF6D2045);
  static const _cream = Color(0xFFFAF7F2);

  late PageController _pageController;
  int _currentPage = 0;
  final Set<int> _savedBoards = {};
  final Set<String> _submittedFeedback = {};
  final Set<String> _sendingFeedback = {};
  bool _swapping = false;
  late ParsedIntent _intent;
  late List<MoodBoardOutfit> _outfits;

  @override
  void initState() {
    super.initState();
    _pageController = PageController();
    _intent = widget.response.intent;
    _outfits = widget.response.outfits;
  }

  @override
  void dispose() {
    _pageController.dispose();
    super.dispose();
  }

  Color _platformColor(String platform) {
    switch (platform) {
      case 'Myntra':
        return const Color(0xFFFF3F6C);
      case 'Flipkart':
        return const Color(0xFF2874F0);
      default:
        return const Color(0xFF232F3E);
    }
  }

  Color _parseHex(String hex) {
    final cleaned = hex.replaceAll('#', '');
    if (cleaned.length == 6) {
      return Color(int.parse('FF$cleaned', radix: 16));
    }
    return const Color(0xFF6B6B76);
  }

  String _slotLabel(String slot) {
    switch (slot) {
      case 'top':
        return 'top';
      case 'bottom':
        return 'jeans / skirt';
      case 'footwear':
        return 'shoes';
      case 'onepiece':
        return 'one-piece';
      case 'outerwear':
        return 'jacket';
      case 'accessory':
        return 'accessory';
      default:
        return slot;
    }
  }

  Future<void> _openBuyUrl(String url) async {
    final uri = Uri.parse(url);
    final ok = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!ok && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not open link: $url')),
      );
    }
  }

  Future<void> _handleSwap(MoodBoardOutfit outfit, ProductCard item) async {
    setState(() => _swapping = true);
    try {
      final candidates = await widget.api.swapItem(
        intent: _intent,
        outfit: outfit,
        slotToSwap: item.slot,
        itemIdToSwap: item.id,
        excludeIds: [item.id],
        excludedColors: _intent.excludedColors,
      );
      if (!mounted) return;
      setState(() => _swapping = false);

      showModalBottomSheet(
        context: context,
        isScrollControlled: true,
        useSafeArea: true,
        backgroundColor: Colors.transparent,
        constraints: const BoxConstraints(maxWidth: 720),
        builder: (sheetCtx) => SwapSheet(
          slot: item.slot,
          currentItem: item,
          candidates: candidates,
          onSelect: (chosen) {
            Navigator.pop(sheetCtx);
            setState(() {
              final idx = outfit.items.indexWhere((e) => e.id == item.id);
              if (idx != -1) {
                outfit.items[idx] = chosen.item;
                outfit.matchScore = chosen.newMatchScore;
                outfit.totalInr = chosen.newTotalInr;
                outfit.withinBudget = chosen.withinBudget;
                outfit.platformsUsed = outfit.items
                    .map((e) => e.platform)
                    .toSet()
                    .toList()
                  ..sort();
              }
            });
            ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(
                content: Text(
                  'Swapped ${item.slot} to ${chosen.item.platform} • Style fit ${chosen.newMatchScore.toStringAsFixed(0)}/100',
                ),
                behavior: SnackBarBehavior.floating,
              ),
            );
          },
        ),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _swapping = false);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
            content: Text(
          e is ApiClarificationException ? e.message : 'Swap failed: $e',
        )),
      );
    }
  }

  Future<void> _editRequestedItem(int index) async {
    if (index < 0 || index >= _intent.requestedItems.length) return;
    final original = _intent.requestedItems[index];
    final controller = TextEditingController(text: original.color ?? '');
    final value = await showDialog<String?>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: Text('Colour for ${original.label}'),
        content: TextField(
          controller: controller,
          autofocus: true,
          decoration: const InputDecoration(
            hintText: 'Any colour',
            helperText: 'Examples: Black, Blue, White, Navy Blue',
          ),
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
    final normalized =
        value.trim().isEmpty ? null : _normalizeRequestedColor(value);
    if (value.trim().isNotEmpty && normalized == null) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Enter a colour such as Black, Blue or Navy Blue.')));
      return;
    }
    String bareLabel = original.label.replaceFirst(
      RegExp(
          r'^(?:black|white|off white|cream|beige|navy blue|blue|red|green|olive|brown|tan|pink|purple|yellow|orange|maroon|teal|mint|lavender|gold|silver|charcoal|grey)\s+',
          caseSensitive: false),
      '',
    );
    final updated = List<RequestedItemSpec>.from(_intent.requestedItems);
    updated[index] = original.copyWith(
      color: normalized,
      clearColor: normalized == null,
      label: normalized == null ? bareLabel : '$normalized $bareLabel',
    );
    final nextIntent = _intent.copyWith(requestedItems: updated);
    if (nextIntent.gender == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
            content: Text('Choose Men or Women before updating this look.')),
      );
      return;
    }
    setState(() => _intent = nextIntent);
    try {
      final next = await widget.api.recommend(
        query: nextIntent.rawQuery,
        gender: nextIntent.gender!,
        budgetInr: nextIntent.budgetInr,
        preferredColor: nextIntent.preferredColor,
        nOutfits: _outfits.isEmpty ? 3 : _outfits.length,
        accessoryMode: nextIntent.accessoryMode,
        buildAround: nextIntent.buildAround,
        requestedItems: updated,
      );
      if (!mounted) return;
      setState(() {
        _intent = next.intent;
        _outfits = next.outfits;
        _currentPage = 0;
      });
      if (_outfits.isEmpty) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text(next.clarificationQuestion ??
              'No exact colour match. Choose another colour or edit the filters.'),
        ));
      } else if (_pageController.hasClients) {
        _pageController.jumpToPage(0);
      }
    } catch (error) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Could not update the request: $error')));
    }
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

  String _feedbackKey(MoodBoardOutfit outfit) {
    final ids = outfit.items.map((item) => item.id).toList()..sort();
    return ids.join('-');
  }

  Future<void> _sendLookFeedback(MoodBoardOutfit outfit, bool satisfied) async {
    final key = _feedbackKey(outfit);
    if (_submittedFeedback.contains(key) || _sendingFeedback.contains(key)) {
      return;
    }
    setState(() => _sendingFeedback.add(key));
    try {
      await widget.api.submitLookFeedback(
        intent: _intent,
        outfit: outfit,
        satisfied: satisfied,
      );
      if (!mounted) return;
      setState(() {
        _sendingFeedback.remove(key);
        _submittedFeedback.add(key);
      });
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Thanks. Your anonymous vote was saved.')),
      );
    } catch (e) {
      if (!mounted) return;
      setState(() => _sendingFeedback.remove(key));
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Could not save feedback: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final intent = _intent;
    final outfits = _outfits;

    return Scaffold(
      backgroundColor: _cream,
      appBar: AppBar(
        title: const Text(
          'Your outfit edit',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
        actions: [
          if (_swapping)
            const Padding(
              padding: EdgeInsets.only(right: 16),
              child: Center(
                child: SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(strokeWidth: 2),
                ),
              ),
            ),
        ],
      ),
      // Keep product photos at a useful size on wide browser screens.
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 720),
          child: Column(
            children: [
              // Compact intent summary pills
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    _tag(
                        intent.gender ?? 'Gender needed', Icons.person_outline),
                    _tag(intent.occasion.replaceAll('_', ' '),
                        Icons.auto_awesome),
                    if (intent.venue != 'general')
                      _tag(intent.venue, Icons.place_outlined),
                    _tag('≤ ₹${intent.budgetInr}',
                        Icons.account_balance_wallet_outlined),
                    _tag(
                      intent.accessoryMode == 'include'
                          ? 'Accessories: include'
                          : 'Accessories: auto',
                      Icons.auto_awesome,
                    ),
                  ],
                ),
              ),

              if (intent.requestedItems.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                  child: Wrap(
                    spacing: 6,
                    runSpacing: 6,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      const Text('Looking for:',
                          style: TextStyle(
                              fontSize: 11, fontWeight: FontWeight.w800)),
                      ...intent.requestedItems
                          .asMap()
                          .entries
                          .map((entry) => ActionChip(
                                label: Text('${entry.value.label} ✎'),
                                onPressed: () => _editRequestedItem(entry.key),
                                visualDensity: VisualDensity.compact,
                              )),
                    ],
                  ),
                ),

              // Board switcher tabs
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Row(
                  children: List.generate(outfits.length, (i) {
                    final selected = i == _currentPage;
                    return Expanded(
                      child: Padding(
                        padding: EdgeInsets.only(
                            right: i == outfits.length - 1 ? 0 : 8),
                        child: ChoiceChip(
                          selected: selected,
                          label: Text(
                            'Look #${i + 1}',
                            style: TextStyle(
                              fontWeight: FontWeight.w700,
                              color: selected ? Colors.white : Colors.black87,
                            ),
                          ),
                          selectedColor: _wine,
                          backgroundColor: Colors.white,
                          onSelected: (_) {
                            _pageController.animateToPage(
                              i,
                              duration: const Duration(milliseconds: 260),
                              curve: Curves.easeOut,
                            );
                          },
                        ),
                      ),
                    );
                  }),
                ),
              ),
              const SizedBox(height: 8),

              // Swipeable Pinterest-style Merged Mood Boards
              if (outfits.isEmpty)
                Expanded(
                  child: Center(
                    child: Padding(
                      padding: const EdgeInsets.all(24),
                      child: Text(
                        widget.response.clarificationQuestion ??
                            'No exact match. Edit a requested item or adjust the occasion and budget.',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  ),
                )
              else
                Expanded(
                  child: PageView.builder(
                    controller: _pageController,
                    onPageChanged: (i) => setState(() => _currentPage = i),
                    itemCount: outfits.length,
                    itemBuilder: (context, pageIdx) {
                      final outfit = outfits[pageIdx];
                      final isSaved = _savedBoards.contains(outfit.outfitNo);
                      final feedbackKey = _feedbackKey(outfit);

                      return SingleChildScrollView(
                        padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            // 1. UNIFIED PINTEREST COLLAGE CANVAS
                            _buildPinterestCollage(outfit, isSaved),
                            const SizedBox(height: 12),

                            if (intent.accessoryMode == 'include' &&
                                !const {
                                  'funeral',
                                  'funeral_christian',
                                  'temple',
                                  'gurdwara_mosque',
                                }.contains(intent.venue) &&
                                !outfit.items
                                    .any((item) => item.slot == 'accessory'))
                              Container(
                                margin: const EdgeInsets.only(bottom: 12),
                                padding: const EdgeInsets.all(12),
                                decoration: BoxDecoration(
                                  color: const Color(0xFFFFF8E8),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(
                                      color: const Color(0xFFECD8A8)),
                                ),
                                child: const Text(
                                  'No suitable current accessory fits this look and budget. Try Auto, raise the budget, or add matching real products to the collection.',
                                  style: TextStyle(fontSize: 12, height: 1.3),
                                ),
                              ),

                            _lookFeedbackPanel(outfit, feedbackKey),
                            const SizedBox(height: 12),

                            // Honest prop disclaimer (only when on-model apparel is present)
                            if (outfit.items.any((e) => e.itemOnlyNote != null))
                              Container(
                                padding: const EdgeInsets.symmetric(
                                    horizontal: 12, vertical: 8),
                                decoration: BoxDecoration(
                                  color: const Color(0xFFFFF8E8),
                                  borderRadius: BorderRadius.circular(12),
                                  border: Border.all(
                                      color: const Color(0xFFECD8A8)),
                                ),
                                child: const Row(
                                  children: [
                                    Icon(Icons.info_outline,
                                        size: 15, color: Color(0xFF8C6200)),
                                    SizedBox(width: 8),
                                    Expanded(
                                      child: Text(
                                        'Styled photos may show extra props (purse/jewellery). Only the numbered product listed below is included.',
                                        style: TextStyle(
                                            fontSize: 11,
                                            color: Color(0xFF6B4B00),
                                            height: 1.25),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            const SizedBox(height: 16),

                            // 2. SHOP & SWAP THIS LOOK LIST
                            const Text(
                              'Starting item + matching pieces',
                              style: TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w800,
                                color: _wine,
                              ),
                            ),
                            const SizedBox(height: 10),
                            ...List.generate(
                              outfit.items.length,
                              (idx) => _buildShopRow(
                                  outfit, outfit.items[idx], idx + 1),
                            ),

                            const SizedBox(height: 8),
                            Text(
                              widget.response.priceNote,
                              style: TextStyle(
                                fontSize: 11,
                                color: Colors.grey.shade600,
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _lookFeedbackPanel(MoodBoardOutfit outfit, String key) {
    final submitted = _submittedFeedback.contains(key);
    final sending = _sendingFeedback.contains(key);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFEAE2D6)),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  submitted
                      ? 'Thanks for rating this look'
                      : 'Does this look fit your style?',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                const Text(
                  'Optional anonymous vote. No name or original prompt is sent.',
                  style: TextStyle(fontSize: 9.5, color: Colors.black54),
                ),
              ],
            ),
          ),
          if (sending)
            const SizedBox(
              width: 18,
              height: 18,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          else if (!submitted) ...[
            IconButton(
              tooltip: 'Yes, this look fits my style',
              visualDensity: VisualDensity.compact,
              onPressed: () => _sendLookFeedback(outfit, true),
              icon: const Icon(Icons.thumb_up_alt_outlined, size: 19),
            ),
            IconButton(
              tooltip: 'No, this look does not fit my style',
              visualDensity: VisualDensity.compact,
              onPressed: () => _sendLookFeedback(outfit, false),
              icon: const Icon(Icons.thumb_down_alt_outlined, size: 19),
            ),
          ],
        ],
      ),
    );
  }

  /// Renders all outfit items together inside ONE editorial Pinterest-style collage card!
  Widget _buildPinterestCollage(MoodBoardOutfit outfit, bool isSaved) {
    final items = outfit.items;
    final paletteColors = items.map((e) => _parseHex(e.colorHex)).toList();

    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFFFAF7F2),
        borderRadius: BorderRadius.circular(26),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: 0.08),
            blurRadius: 24,
            offset: const Offset(0, 10),
          ),
        ],
        border: Border.all(color: const Color(0xFFEAE2D6)),
      ),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Editorial header inside the collage
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      outfit.title.toUpperCase(),
                      style: const TextStyle(
                        fontSize: 11,
                        letterSpacing: 1.4,
                        fontWeight: FontWeight.w800,
                        color: Color(0xFF8A4B6D),
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${_intent.venue == "beach" ? "BEACH DAY" : _intent.occasion.replaceAll("_", " ").toUpperCase()} EDIT',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w900,
                        color: _wine,
                        letterSpacing: -0.3,
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      'STARTING WITH ${_slotLabel(outfit.items.first.slot).toUpperCase()}',
                      style: const TextStyle(
                        fontSize: 8.5,
                        letterSpacing: 0.8,
                        fontWeight: FontWeight.w800,
                        color: Color(0xFF6D2045),
                      ),
                    ),
                  ],
                ),
              ),
              IconButton.filledTonal(
                tooltip: isSaved ? 'Remove saved look' : 'Save this look',
                onPressed: () {
                  setState(() {
                    if (isSaved) {
                      _savedBoards.remove(outfit.outfitNo);
                    } else {
                      _savedBoards.add(outfit.outfitNo);
                    }
                  });
                },
                style: IconButton.styleFrom(
                  backgroundColor: Colors.white,
                ),
                icon: Icon(
                  isSaved ? Icons.favorite : Icons.favorite_border,
                  color: isSaved ? const Color(0xFFFF3F6C) : Colors.black87,
                  size: 20,
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          if (outfit.stylingTip.isNotEmpty) ...[
            Container(
              width: double.infinity,
              margin: const EdgeInsets.only(bottom: 10),
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(11),
                border: Border.all(color: const Color(0xFFEEE6DC)),
              ),
              child: Text(
                'Styling tip: ${outfit.stylingTip}',
                style: const TextStyle(
                  fontSize: 11,
                  height: 1.35,
                  color: Color(0xFF55465A),
                ),
              ),
            ),
          ],

          LayoutBuilder(
            builder: (context, constraints) {
              final width = (constraints.maxWidth - 8) / 2;
              return Wrap(
                spacing: 8,
                runSpacing: 8,
                children: items
                    .asMap()
                    .entries
                    .map((entry) => SizedBox(
                          width: entry.value.isRequested
                              ? constraints.maxWidth
                              : width,
                          height: entry.value.isRequested ? 220 : 164,
                          child: _collageTile(
                              outfit, entry.value, entry.key + 1,
                              isHero: entry.value.isRequested),
                        ))
                    .toList(),
              );
            },
          ),

          const SizedBox(height: 12),

          // Palette swatches + Total ₹ + model style score footer inside the mood board!
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(14),
            ),
            child: Row(
              children: [
                // Color palette dots
                Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      'PALETTE',
                      style: TextStyle(
                        fontSize: 8.5,
                        letterSpacing: 1.0,
                        fontWeight: FontWeight.w800,
                        color: Colors.grey,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Row(
                      children: paletteColors
                          .map((c) => Container(
                                width: 16,
                                height: 16,
                                margin: const EdgeInsets.only(right: 4),
                                decoration: BoxDecoration(
                                  color: c,
                                  shape: BoxShape.circle,
                                  border: Border.all(
                                      color: Colors.black12, width: 1),
                                ),
                              ))
                          .toList(),
                    ),
                  ],
                ),
                const Spacer(),
                Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Text(
                      '${outfit.items.any((item) => item.priceIsEstimate) ? 'Est. ' : ''}₹${outfit.totalInr}',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w900,
                        color: _wine,
                      ),
                    ),
                    Tooltip(
                      message:
                          'Catalogue and styling compatibility score; not a probability of satisfaction.',
                      child: Text(
                        'Style fit ${outfit.matchScore.toStringAsFixed(0)}/100 • ${outfit.withinBudget ? "In Budget" : "Slightly Over"}',
                        style: TextStyle(
                          fontSize: 10.5,
                          fontWeight: FontWeight.w700,
                          color: outfit.withinBudget
                              ? const Color(0xFF138A4B)
                              : const Color(0xFFC76B00),
                        ),
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _collageTile(MoodBoardOutfit outfit, ProductCard item, int pinNo,
      {bool isHero = false}) {
    return GestureDetector(
      onTap: (_swapping || item.isOwned) ? null : () => _handleSwap(outfit, item),
      child: Container(
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(18),
          border: Border.all(color: const Color(0xFFECE6DC)),
        ),
        clipBehavior: Clip.antiAlias,
        child: Stack(
          fit: StackFit.expand,
          children: [
            Padding(
              padding: EdgeInsets.all(isHero ? 10 : 8),
              child: item.isOwned
                  ? const Center(
                      child: Text('Yours',
                          style: TextStyle(
                              color: _wine, fontWeight: FontWeight.w900)))
                  : ProductImage(
                      imageUrl: item.imageUrl,
                      semanticLabel: item.name,
                      fit: BoxFit.contain,
                      fallbackIconSize: 32,
                    ),
            ),
            // Numbered Shop-the-Look Pin dot
            Positioned(
              top: 7,
              left: 7,
              child: Container(
                width: 22,
                height: 22,
                alignment: Alignment.center,
                decoration: const BoxDecoration(
                  color: _wine,
                  shape: BoxShape.circle,
                ),
                child: Text(
                  '$pinNo',
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 11,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ),
            if (item.isRequested)
              Positioned(
                top: 36,
                left: 7,
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 7, vertical: 4),
                  decoration: BoxDecoration(
                      color: _wine, borderRadius: BorderRadius.circular(999)),
                  child: const Text('You asked for',
                      style: TextStyle(
                          color: Colors.white,
                          fontSize: 9,
                          fontWeight: FontWeight.w900)),
                ),
              ),
            if (item.isOwned)
              const Positioned(
                top: 7,
                right: 7,
                child: Chip(
                  label: Text('Yours', style: TextStyle(fontSize: 10)),
                  visualDensity: VisualDensity.compact,
                ),
              ),
            if (item.isNew)
              Positioned(
                top: 7,
                right: 7,
                child: Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 6, vertical: 3),
                  decoration: BoxDecoration(
                    color: const Color(0xFF16804A),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: const Text(
                    'New',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 8.5,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                ),
              ),
            if (item.isOlderCatalogue)
              Positioned(
                top: 7,
                right: 7,
                child: Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 6,
                    vertical: 3,
                  ),
                  decoration: BoxDecoration(
                    color: const Color(0xFF75645A),
                    borderRadius: BorderRadius.circular(999),
                  ),
                  child: const Text(
                    'Older catalogue',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 8.5,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                ),
              ),
            // Tiny store color pill
            Positioned(
              bottom: 6,
              right: 6,
              child: Container(
                padding:
                    const EdgeInsets.symmetric(horizontal: 6, vertical: 2.5),
                decoration: BoxDecoration(
                  color: _platformColor(item.platform),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Text(
                  item.platform,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 8.5,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildShopRow(MoodBoardOutfit outfit, ProductCard item, int pinNo) {
    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE7E1D8)),
      ),
      child: Row(
        children: [
          // Small thumbnail keeps low-res Myntra-small photos super crisp!
          Stack(
            children: [
              Container(
                width: 58,
                height: 74,
                padding: const EdgeInsets.all(3),
                decoration: BoxDecoration(
                  color: const Color(0xFFFAF8F5),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: Colors.grey.shade200),
                ),
                child: item.isOwned
                    ? const Center(
                        child: Text('Yours',
                            style: TextStyle(
                                color: _wine,
                                fontSize: 10,
                                fontWeight: FontWeight.w900)))
                    : ProductImage(
                        imageUrl: item.imageUrl,
                        semanticLabel: item.name,
                        fit: BoxFit.contain,
                        fallbackIconSize: 24,
                      ),
              ),
              Positioned(
                top: 2,
                left: 2,
                child: Container(
                  width: 17,
                  height: 17,
                  alignment: Alignment.center,
                  decoration: const BoxDecoration(
                    color: _wine,
                    shape: BoxShape.circle,
                  ),
                  child: Text(
                    '$pinNo',
                    style: const TextStyle(
                        color: Colors.white,
                        fontSize: 9.5,
                        fontWeight: FontWeight.w800),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (item.isRequested || pinNo == 1) ...[
                  const Text(
                    'YOU ASKED FOR',
                    style: TextStyle(
                      fontSize: 8,
                      letterSpacing: 0.7,
                      fontWeight: FontWeight.w900,
                      color: _wine,
                    ),
                  ),
                  const SizedBox(height: 2),
                ],
                Row(
                  children: [
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 6, vertical: 2),
                      decoration: BoxDecoration(
                        color: _platformColor(item.platform),
                        borderRadius: BorderRadius.circular(5),
                      ),
                      child: Text(
                        item.platform,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 9.5,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                    if (item.isNew) ...[
                      const SizedBox(width: 5),
                      Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 6, vertical: 2),
                        decoration: BoxDecoration(
                          color: const Color(0xFF16804A),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: const Text(
                          'New',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 8.5,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                    ],
                    if (item.isOlderCatalogue) ...[
                      const SizedBox(width: 5),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 6,
                          vertical: 2,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFF75645A),
                          borderRadius: BorderRadius.circular(999),
                        ),
                        child: const Text(
                          'Older catalogue',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 8.5,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                    ],
                    const SizedBox(width: 6),
                    Text(
                      item.articleType,
                      style: TextStyle(
                        fontSize: 10.5,
                        color: Colors.grey.shade600,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  item.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(
                    item.isOwned
                        ? 'Owned · ${item.baseColor}'
                        : '${item.priceIsEstimate ? 'Est. ' : ''}₹${item.priceInr} • ${item.baseColor}',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: _wine,
                  ),
                ),
                if (item.itemOnlyNote != null)
                  Text(
                    item.itemOnlyNote!,
                    style: TextStyle(
                      fontSize: 9.5,
                      color: Colors.orange.shade900,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
              ],
            ),
          ),
          if (!item.isOwned) const SizedBox(width: 6),
          if (!item.isOwned)
            Column(
            children: [
              OutlinedButton(
                onPressed: _swapping ? null : () => _handleSwap(outfit, item),
                style: OutlinedButton.styleFrom(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  visualDensity: VisualDensity.compact,
                  minimumSize: const Size(64, 30),
                ),
                child: const Text('⇄ Swap', style: TextStyle(fontSize: 11)),
              ),
              const SizedBox(height: 4),
              FilledButton(
                onPressed: () => _openBuyUrl(item.buyUrl),
                style: FilledButton.styleFrom(
                  backgroundColor: _platformColor(item.platform),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  visualDensity: VisualDensity.compact,
                  minimumSize: const Size(64, 30),
                ),
                child: Text(
                  item.linkKind == 'store_search' ? 'Search ↗' : 'Buy ↗',
                  style: const TextStyle(fontSize: 11),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _tag(String label, IconData icon) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: const Color(0xFFE5DDD1)),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 13, color: _wine),
            const SizedBox(width: 4),
            Text(
              label,
              style:
                  const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600),
            ),
          ],
        ),
      );
}
