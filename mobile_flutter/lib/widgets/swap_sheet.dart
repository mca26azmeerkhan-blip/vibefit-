import 'package:flutter/material.dart';

import '../models/vibefit_models.dart';
import 'product_image.dart';

class SwapSheet extends StatelessWidget {
  final String slot;
  final ProductCard currentItem;
  final List<SwapCandidate> candidates;
  final ValueChanged<SwapCandidate> onSelect;

  const SwapSheet({
    super.key,
    required this.slot,
    required this.currentItem,
    required this.candidates,
    required this.onSelect,
  });

  @override
  Widget build(BuildContext context) {
    const wine = Color(0xFF6D2045);
    return DraggableScrollableSheet(
      initialChildSize: 0.72,
      minChildSize: 0.44,
      maxChildSize: 0.94,
      expand: false,
      builder: (context, scrollController) => Container(
        decoration: const BoxDecoration(
          color: Color(0xFFFAF7F2),
          borderRadius: BorderRadius.vertical(top: Radius.circular(28)),
        ),
        clipBehavior: Clip.antiAlias,
        child: CustomScrollView(
          controller: scrollController,
          slivers: [
            SliverToBoxAdapter(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(20, 12, 16, 8),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Center(
                      child: Container(
                        width: 42,
                        height: 4,
                        decoration: BoxDecoration(
                          color: Colors.brown.shade200,
                          borderRadius: BorderRadius.circular(4),
                        ),
                      ),
                    ),
                    const SizedBox(height: 18),
                    Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                'REFINE YOUR LOOK',
                                style: TextStyle(
                                  color: wine.withValues(alpha: 0.72),
                                  fontSize: 10,
                                  letterSpacing: 1.2,
                                  fontWeight: FontWeight.w800,
                                ),
                              ),
                              const SizedBox(height: 3),
                              Text(
                                'Swap ${slot.replaceAll('_', ' ')}',
                                style: const TextStyle(
                                  color: wine,
                                  fontSize: 22,
                                  fontWeight: FontWeight.w900,
                                ),
                              ),
                            ],
                          ),
                        ),
                        IconButton(
                          tooltip: 'Close swap options',
                          onPressed: () => Navigator.of(context).maybePop(),
                          icon: const Icon(Icons.close_rounded),
                        ),
                      ],
                    ),
                    const SizedBox(height: 12),
                    Container(
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: const Color(0xFFE9DFD6)),
                      ),
                      child: Row(
                        children: [
                          SizedBox(
                            width: 48,
                            height: 64,
                            child: ProductImage(
                              imageUrl: currentItem.imageUrl,
                              semanticLabel: currentItem.name,
                              fallbackIconSize: 22,
                            ),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Replacing',
                                  style: TextStyle(
                                    color: Colors.brown.shade600,
                                    fontSize: 11,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  currentItem.name,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                    fontSize: 13,
                                  ),
                                ),
                                const SizedBox(height: 3),
                                Text(
                                  'Est. ₹${currentItem.priceInr} • ${currentItem.platform}',
                                  style: TextStyle(
                                    color: Colors.brown.shade700,
                                    fontSize: 11,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 8),
                    Text(
                      'The rest of your outfit stays the same.',
                      style: TextStyle(
                        color: Colors.brown.shade700,
                        fontSize: 12,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            if (candidates.isEmpty)
              const SliverFillRemaining(
                hasScrollBody: false,
                child: Center(
                  child: Padding(
                    padding: EdgeInsets.all(28),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(
                          Icons.search_off_rounded,
                          size: 38,
                          color: Color(0xFF8A365E),
                        ),
                        SizedBox(height: 10),
                        Text(
                          'No matching alternatives fit the remaining budget',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontWeight: FontWeight.w800),
                        ),
                        SizedBox(height: 6),
                        Text(
                          'Try increasing your budget slightly for more swap options.',
                          textAlign: TextAlign.center,
                          style: TextStyle(fontSize: 12, color: Colors.black54),
                        ),
                      ],
                    ),
                  ),
                ),
              )
            else
              SliverPadding(
                padding: EdgeInsets.fromLTRB(
                  16,
                  4,
                  16,
                  MediaQuery.viewPaddingOf(context).bottom + 20,
                ),
                sliver: SliverList(
                  delegate: SliverChildBuilderDelegate(
                    (context, index) => _candidateCard(
                      context,
                      candidates[index],
                    ),
                    childCount: candidates.length,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }

  Widget _candidateCard(BuildContext context, SwapCandidate candidate) {
    final item = candidate.item;
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      color: Colors.white,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: Color(0xFFE9DFD6)),
      ),
      clipBehavior: Clip.antiAlias,
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              width: 88,
              height: 126,
              decoration: BoxDecoration(
                color: const Color(0xFFFAF7F2),
                borderRadius: BorderRadius.circular(12),
              ),
              clipBehavior: Clip.antiAlias,
              child: ProductImage(
                imageUrl: item.imageUrl,
                semanticLabel: item.name,
                fallbackIconSize: 28,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          item.articleType.toUpperCase(),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            color: Colors.brown.shade600,
                            fontSize: 9,
                            letterSpacing: 0.8,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 7,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: const Color(0xFFF8E3EA),
                          borderRadius: BorderRadius.circular(8),
                        ),
                        child: Text(
                          '${candidate.newMatchScore.toStringAsFixed(0)} match',
                          style: const TextStyle(
                            color: Color(0xFF6D2045),
                            fontSize: 10,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 5),
                  Text(
                    item.name,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(
                      fontSize: 13,
                      height: 1.2,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  if (item.isNew) ...[
                    const SizedBox(height: 5),
                    Container(
                      padding: const EdgeInsets.symmetric(
                          horizontal: 7, vertical: 3),
                      decoration: BoxDecoration(
                        color: const Color(0xFF16804A),
                        borderRadius: BorderRadius.circular(999),
                      ),
                      child: const Text(
                        'New',
                        style: TextStyle(
                          color: Colors.white,
                          fontSize: 9,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                    ),
                  ],
                  if (item.isOlderCatalogue) ...[
                    const SizedBox(height: 5),
                    const Text(
                      'Older catalogue',
                      style: TextStyle(
                        color: Color(0xFF75645A),
                        fontSize: 10,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ],
                  const SizedBox(height: 4),
                  Text(
                    '${item.platform} • ${item.baseColor}',
                    style: TextStyle(
                      color: Colors.brown.shade700,
                      fontSize: 11,
                    ),
                  ),
                  const SizedBox(height: 5),
                  Text(
                    candidate.reason,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(
                      color: Colors.brown.shade600,
                      fontSize: 11,
                      height: 1.25,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          'Est. ₹${item.priceInr} · look est. ₹${candidate.newTotalInr}',
                          style: const TextStyle(
                            color: Color(0xFF6D2045),
                            fontSize: 12,
                            fontWeight: FontWeight.w900,
                          ),
                        ),
                      ),
                      Icon(
                        candidate.withinBudget
                            ? Icons.check_circle
                            : Icons.warning_amber_rounded,
                        color: candidate.withinBudget
                            ? Colors.green.shade700
                            : Colors.orange.shade800,
                        size: 16,
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    child: FilledButton(
                      onPressed: () => onSelect(candidate),
                      style: FilledButton.styleFrom(
                        backgroundColor: const Color(0xFF6D2045),
                        visualDensity: VisualDensity.compact,
                      ),
                      child: const Text('Use this item'),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
