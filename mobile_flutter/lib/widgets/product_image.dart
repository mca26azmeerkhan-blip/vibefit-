import 'package:flutter/material.dart';

class ProductImage extends StatelessWidget {
  final String imageUrl;
  final String semanticLabel;
  final BoxFit fit;
  final double fallbackIconSize;

  const ProductImage({
    super.key,
    required this.imageUrl,
    required this.semanticLabel,
    this.fit = BoxFit.contain,
    this.fallbackIconSize = 32,
  });

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Image.network(
      imageUrl,
      fit: fit,
      semanticLabel: semanticLabel,
      loadingBuilder: (context, child, progress) {
        if (progress == null) return child;
        final totalBytes = progress.expectedTotalBytes;
        return Center(
          child: SizedBox.square(
            dimension: 22,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              value: totalBytes == null
                  ? null
                  : progress.cumulativeBytesLoaded / totalBytes,
            ),
          ),
        );
      },
      errorBuilder: (context, error, stackTrace) => Center(
        child: Icon(
          Icons.checkroom_outlined,
          size: fallbackIconSize,
          color: theme.colorScheme.onSurfaceVariant,
          semanticLabel: 'Image unavailable for $semanticLabel',
        ),
      ),
    );
  }
}
