import 'package:material_ui/material_ui.dart';

import '../theme.dart';

/// Loading indicator that respects `MediaQuery.disableAnimationsOf(context)`.
class CalmLoadingIndicator extends StatelessWidget {
  const CalmLoadingIndicator({
    super.key,
    required this.label,
    this.compact = false,
  });

  final String label;
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final disableAnimations = MediaQuery.disableAnimationsOf(context);
    final tokens = context.focusColors;

    if (compact) {
      if (disableAnimations) {
        return const ExcludeSemantics(
          child: Icon(Icons.hourglass_top_rounded, size: 16),
        );
      }
      return const ExcludeSemantics(
        child: SizedBox(
          width: 16,
          height: 16,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
      );
    }

    if (disableAnimations) {
      return Semantics(
        liveRegion: true,
        label: label,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              Icons.hourglass_top_rounded,
              size: 28,
              color: Theme.of(context).colorScheme.primary,
            ),
            const SizedBox(height: 8),
            Text(
              label,
              style: Theme.of(
                context,
              ).textTheme.bodySmall?.copyWith(color: tokens.mutedText),
            ),
          ],
        ),
      );
    }

    return CircularProgressIndicator(semanticsLabel: label);
  }
}
