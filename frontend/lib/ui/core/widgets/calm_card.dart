import 'package:material_ui/material_ui.dart';

import '../theme.dart';

/// Spacious, calm container card with subtle 1px border and 16px corners.
class CalmCard extends StatelessWidget {
  const CalmCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(20),
    this.backgroundColor,
    this.borderColor,
    this.onTap,
    this.semanticLabel,
    this.selected,
    this.selectedAccentColor,
  });

  final Widget child;
  final EdgeInsetsGeometry padding;
  final Color? backgroundColor;
  final Color? borderColor;
  final VoidCallback? onTap;
  final String? semanticLabel;
  final bool? selected;
  final Color? selectedAccentColor;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final scheme = Theme.of(context).colorScheme;
    final radius = BorderRadius.circular(FocusTheme.cardRadius);
    final surface = backgroundColor ?? tokens.cardSurface;
    final border = borderColor ?? tokens.subtleBorder;
    final isSelected = selected ?? false;

    Widget inner = Padding(padding: padding, child: child);
    if (isSelected) {
      inner = DecoratedBox(
        decoration: BoxDecoration(
          border: Border(
            left: BorderSide(
              color: selectedAccentColor ?? scheme.primary,
              width: 4,
            ),
          ),
        ),
        child: inner,
      );
    }

    Widget content = Material(
      color: surface,
      shape: RoundedRectangleBorder(
        borderRadius: radius,
        side: BorderSide(color: border, width: isSelected ? 1.5 : 1),
      ),
      clipBehavior: Clip.antiAlias,
      child: onTap == null
          ? inner
          : InkWell(
              onTap: onTap,
              borderRadius: radius,
              child: inner,
            ),
    );

    if (onTap != null && (semanticLabel != null || selected != null)) {
      content = Semantics(
        container: true,
        button: true,
        selected: selected,
        label: semanticLabel,
        child: content,
      );
    } else if (semanticLabel != null) {
      content = Semantics(
        container: true,
        label: semanticLabel,
        child: content,
      );
    }

    return content;
  }
}
