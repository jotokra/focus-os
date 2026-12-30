import 'package:material_ui/material_ui.dart';

import '../theme.dart';

/// Honest time-blindness pill displaying realistic total plus explicit buffer.
///
/// Example: `20m · 15+5m buf`
class TimeChip extends StatelessWidget {
  const TimeChip({
    super.key,
    required this.estMinutes,
    required this.bufferMinutes,
    this.highlight = false,
  });

  final int estMinutes;
  final int bufferMinutes;
  final bool highlight;

  String get _label {
    final total = estMinutes + bufferMinutes;
    if (bufferMinutes <= 0) {
      return '${total}m';
    }
    return '${total}m · $estMinutes+${bufferMinutes}m buf';
  }

  String get _semanticLabel {
    if (bufferMinutes <= 0) {
      return 'Estimated $estMinutes minutes';
    }
    return 'Estimated ${estMinutes + bufferMinutes} minutes total, '
        '$estMinutes minutes work plus $bufferMinutes minutes buffer';
  }

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final bg = highlight ? tokens.quickWinSurface : tokens.elevatedSurface;
    final fg = highlight ? tokens.quickWinAccent : tokens.mutedText;
    final border = highlight ? tokens.quickWinBorder : tokens.controlBorder;

    return Semantics(
      label: _semanticLabel,
      excludeSemantics: true,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(10),
          border: Border.all(color: border),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.schedule_rounded, size: 14, color: fg),
            const SizedBox(width: 5),
            Flexible(
              child: Text(
                _label,
                style: Theme.of(context).textTheme.labelMedium?.copyWith(
                  color: fg,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
