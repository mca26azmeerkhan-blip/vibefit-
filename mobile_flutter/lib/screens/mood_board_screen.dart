import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import '../models/vibefit_models.dart';
import '../services/api_service.dart';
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
  late PageController _pageController;
  int _currentPage = 0;
  final Set<int> _savedBoards = {};
  bool _swapping = false;

  @override
  void initState() {
    super.initState();
    _pageController = PageController();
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
        intent: widget.response.intent,
        outfit: outfit,
        slotToSwap: item.slot,
        itemIdToSwap: item.id,
        excludeIds: [item.id],
      );
      if (!mounted) return;
      setState(() => _swapping = false);

      showModalBottomSheet(
        context: context,
        isScrollControlled: true,
        backgroundColor: Colors.transparent,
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
                  'Swapped ${item.slot} to ${chosen.item.platform} • Style score ${chosen.newMatchScore.toStringAsFixed(0)}/100',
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
        SnackBar(content: Text('Swap failed: $e')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final intent = widget.response.intent;
    final outfits = widget.response.outfits;

    return Scaffold(
      backgroundColor: const Color(0xFFF3EFEA),
      appBar: AppBar(
        backgroundColor: const Color(0xFFF3EFEA),
        elevation: 0,
        title: const Text(
          'Outfit Mood Board',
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
          constraints: const BoxConstraints(maxWidth: 480),
          child: Column(
            children: [
              // Compact intent summary pills
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: Wrap(
                  spacing: 6,
                  runSpacing: 6,
                  children: [
                    _tag(intent.gender, Icons.person_outline),
                    _tag(intent.occasion.replaceAll('_', ' '),
                        Icons.auto_awesome),
                    if (intent.venue != 'general')
                      _tag(intent.venue, Icons.place_outlined),
                    _tag('≤ ₹${intent.budgetInr}',
                        Icons.account_balance_wallet_outlined),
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
                          selectedColor: const Color(0xFF1F1635),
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
              Expanded(
                child: PageView.builder(
                  controller: _pageController,
                  onPageChanged: (i) => setState(() => _currentPage = i),
                  itemCount: outfits.length,
                  itemBuilder: (context, pageIdx) {
                    final outfit = outfits[pageIdx];
                    final isSaved = _savedBoards.contains(outfit.outfitNo);

                    return SingleChildScrollView(
                      padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          // 1. UNIFIED PINTEREST COLLAGE CANVAS
                          _buildPinterestCollage(outfit, isSaved),
                          const SizedBox(height: 12),

                          // Honest prop disclaimer (only when on-model apparel is present)
                          if (outfit.items.any((e) => e.itemOnlyNote != null))
                            Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 12, vertical: 8),
                              decoration: BoxDecoration(
                                color: const Color(0xFFFFF8E8),
                                borderRadius: BorderRadius.circular(12),
                                border:
                                    Border.all(color: const Color(0xFFECD8A8)),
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
                            'Shop & Swap This Look',
                            style: TextStyle(
                              fontSize: 15,
                              fontWeight: FontWeight.w800,
                              color: Color(0xFF1F1635),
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
                        color: Color(0xFF6B5B7B),
                      ),
                    ),
                    const SizedBox(height: 2),
                    Text(
                      '${widget.response.intent.venue == "beach" ? "BEACH DAY" : widget.response.intent.occasion.replaceAll("_", " ").toUpperCase()} EDIT',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w900,
                        color: Color(0xFF1F1635),
                        letterSpacing: -0.3,
                      ),
                    ),
                  ],
                ),
              ),
              IconButton.filledTonal(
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

          // Asymmetric Merged Pinterest Collage Layout
          if (items.length <= 3)
            SizedBox(
              height: 270,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Hero piece (Dress / Main item)
                  Expanded(
                    flex: 6,
                    child: _collageTile(outfit, items[0], 1, isHero: true),
                  ),
                  const SizedBox(width: 8),
                  // Stacked Footwear + Accessory
                  Expanded(
                    flex: 4,
                    child: Column(
                      children: [
                        if (items.length > 1)
                          Expanded(child: _collageTile(outfit, items[1], 2)),
                        if (items.length > 2) ...[
                          const SizedBox(height: 8),
                          Expanded(child: _collageTile(outfit, items[2], 3)),
                        ],
                      ],
                    ),
                  ),
                ],
              ),
            )
          else if (items.length == 5)
            SizedBox(
              height: 340,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(
                    flex: 5,
                    child: Column(
                      children: [
                        Expanded(child: _collageTile(outfit, items[0], 1)),
                        const SizedBox(height: 8),
                        Expanded(child: _collageTile(outfit, items[1], 2)),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    flex: 4,
                    child: Column(
                      children: [
                        Expanded(
                            flex: 5, child: _collageTile(outfit, items[2], 3)),
                        const SizedBox(height: 8),
                        Expanded(
                          flex: 4,
                          child: Row(
                            children: [
                              Expanded(
                                  child: _collageTile(outfit, items[3], 4)),
                              const SizedBox(width: 6),
                              Expanded(
                                  child: _collageTile(outfit, items[4], 5)),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            )
          else
            SizedBox(
              height: 310,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // Left column: Top + Bottom stacked seamlessly
                  Expanded(
                    flex: 5,
                    child: Column(
                      children: [
                        Expanded(
                            flex: 5, child: _collageTile(outfit, items[0], 1)),
                        const SizedBox(height: 8),
                        Expanded(
                            flex: 5, child: _collageTile(outfit, items[1], 2)),
                      ],
                    ),
                  ),
                  const SizedBox(width: 8),
                  // Right column: Footwear + Accessory stacked cleanly
                  Expanded(
                    flex: 4,
                    child: Column(
                      children: [
                        Expanded(
                            flex: 5, child: _collageTile(outfit, items[2], 3)),
                        const SizedBox(height: 8),
                        Expanded(
                            flex: 4, child: _collageTile(outfit, items[3], 4)),
                      ],
                    ),
                  ),
                ],
              ),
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
                      '₹${outfit.totalInr}',
                      style: const TextStyle(
                        fontSize: 18,
                        fontWeight: FontWeight.w900,
                        color: Color(0xFF1F1635),
                      ),
                    ),
                    Text(
                      'Style score ${outfit.matchScore.toStringAsFixed(0)}/100 • ${outfit.withinBudget ? "In Budget" : "Slightly Over"}',
                      style: TextStyle(
                        fontSize: 10.5,
                        fontWeight: FontWeight.w700,
                        color: outfit.withinBudget
                            ? const Color(0xFF138A4B)
                            : const Color(0xFFC76B00),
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
      onTap: _swapping ? null : () => _handleSwap(outfit, item),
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
              child: Image.network(
                item.imageUrl,
                fit: BoxFit.contain,
                filterQuality: FilterQuality.high,
                errorBuilder: (_, __, ___) => const Center(
                  child: Icon(Icons.checkroom, size: 32, color: Colors.grey),
                ),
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
                  color: Color(0xFF1F1635),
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
                child: Image.network(
                  item.imageUrl,
                  fit: BoxFit.contain,
                  filterQuality: FilterQuality.high,
                  errorBuilder: (_, __, ___) => const Icon(Icons.checkroom),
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
                    color: Color(0xFF1F1635),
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
                  '₹${item.priceInr} • ${item.baseColor}',
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: Color(0xFF1F1635),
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
          const SizedBox(width: 6),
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
                child: const Text('Buy ↗', style: TextStyle(fontSize: 11)),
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
            Icon(icon, size: 13, color: const Color(0xFF42275A)),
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
