import 'package:material_ui/material_ui.dart';

import '../theme.dart';

/// Tactile 48x48dp animated check button designed for satisfying task completions.
class AnimatedCheckButton extends StatefulWidget {
  const AnimatedCheckButton({
    super.key,
    required this.checked,
    required this.onPressed,
    required this.semanticLabel,
    this.accentColor,
    this.checkColor,
  });

  final bool checked;
  final VoidCallback? onPressed;
  final String semanticLabel;
  final Color? accentColor;
  final Color? checkColor;

  @override
  State<AnimatedCheckButton> createState() => _AnimatedCheckButtonState();
}

class _AnimatedCheckButtonState extends State<AnimatedCheckButton> {
  bool _focused = false;

  @override
  Widget build(BuildContext context) {
    final tokens = context.focusColors;
    final scheme = Theme.of(context).colorScheme;
    final color = widget.accentColor ?? tokens.successAccent;
    final iconColor = widget.checkColor ?? scheme.onPrimary;
    final disableAnimations = MediaQuery.disableAnimationsOf(context);
    final duration = disableAnimations
        ? Duration.zero
        : const Duration(milliseconds: 220);

    return Semantics(
      container: true,
      button: true,
      enabled: widget.onPressed != null,
      checked: widget.checked,
      label: widget.semanticLabel,
      onTap: widget.onPressed,
      excludeSemantics: true,
      child: Tooltip(
        message: widget.semanticLabel,
        excludeFromSemantics: true,
        child: InkResponse(
          onTap: widget.onPressed,
          onFocusChange: (focused) {
            if (_focused != focused) {
              setState(() => _focused = focused);
            }
          },
          radius: 24,
          child: SizedBox(
            width: 48,
            height: 48,
            child: Center(
              child: Container(
                padding: const EdgeInsets.all(3),
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  border: Border.all(
                    color: _focused ? scheme.primary : Colors.transparent,
                    width: 2,
                  ),
                ),
                child: AnimatedContainer(
                  duration: duration,
                  curve: Curves.easeOutCubic,
                  width: 28,
                  height: 28,
                  decoration: BoxDecoration(
                    color: widget.checked ? color : Colors.transparent,
                    shape: BoxShape.circle,
                    border: Border.all(
                      color: widget.checked ? color : tokens.controlBorder,
                      width: 2,
                    ),
                  ),
                  child: AnimatedScale(
                    duration: duration,
                    scale: widget.checked ? 1.0 : 0.0,
                    child: Icon(
                      Icons.check_rounded,
                      size: 18,
                      color: iconColor,
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
