import 'package:material_ui/material_ui.dart';

/// Semantic color tokens tailored for a calm, low-stimulation ADHD cockpit.
@immutable
class FocusColors extends ThemeExtension<FocusColors> {
  const FocusColors({
    required this.cardSurface,
    required this.elevatedSurface,
    required this.subtleBorder,
    required this.controlBorder,
    required this.mutedText,
    required this.quickWinSurface,
    required this.quickWinBorder,
    required this.quickWinAccent,
    required this.quickWinOnAccent,
    required this.successSurface,
    required this.successAccent,
    required this.warningSurface,
    required this.warningAccent,
    required this.dangerSurface,
    required this.dangerAccent,
  });

  final Color cardSurface;
  final Color elevatedSurface;
  final Color subtleBorder;
  final Color controlBorder;
  final Color mutedText;
  final Color quickWinSurface;
  final Color quickWinBorder;
  final Color quickWinAccent;
  final Color quickWinOnAccent;
  final Color successSurface;
  final Color successAccent;
  final Color warningSurface;
  final Color warningAccent;
  final Color dangerSurface;
  final Color dangerAccent;

  static const FocusColors dark = FocusColors(
    cardSurface: Color(0xFF1C2322),
    elevatedSurface: Color(0xFF232C2A),
    subtleBorder: Color(0xFF2E3A37),
    controlBorder: Color(0xFF667872),
    mutedText: Color(0xFFA4B3AD),
    quickWinSurface: Color(0xFF28241C),
    quickWinBorder: Color(0xFF7D6538),
    quickWinAccent: Color(0xFFE9B96E),
    quickWinOnAccent: Color(0xFF1D160A),
    successSurface: Color(0xFF1B2B25),
    successAccent: Color(0xFF7CC8A7),
    warningSurface: Color(0xFF2D251A),
    warningAccent: Color(0xFFE9B96E),
    dangerSurface: Color(0xFF2E1E1D),
    dangerAccent: Color(0xFFE58A7E),
  );

  static const FocusColors light = FocusColors(
    cardSurface: Color(0xFFFFFDF9),
    elevatedSurface: Color(0xFFF3EFE6),
    subtleBorder: Color(0xFFE2DBD0),
    controlBorder: Color(0xFF7A756B),
    mutedText: Color(0xFF4F5C57),
    quickWinSurface: Color(0xFFFFF6E7),
    quickWinBorder: Color(0xFFB58A4A),
    quickWinAccent: Color(0xFF94520E),
    quickWinOnAccent: Color(0xFFFFFDF9),
    successSurface: Color(0xFFEBF5F0),
    successAccent: Color(0xFF1F5F4A),
    warningSurface: Color(0xFFFDF3E1),
    warningAccent: Color(0xFF8C4E0E),
    dangerSurface: Color(0xFFFCEEEB),
    dangerAccent: Color(0xFFA5392D),
  );

  @override
  FocusColors copyWith({
    Color? cardSurface,
    Color? elevatedSurface,
    Color? subtleBorder,
    Color? controlBorder,
    Color? mutedText,
    Color? quickWinSurface,
    Color? quickWinBorder,
    Color? quickWinAccent,
    Color? quickWinOnAccent,
    Color? successSurface,
    Color? successAccent,
    Color? warningSurface,
    Color? warningAccent,
    Color? dangerSurface,
    Color? dangerAccent,
  }) {
    return FocusColors(
      cardSurface: cardSurface ?? this.cardSurface,
      elevatedSurface: elevatedSurface ?? this.elevatedSurface,
      subtleBorder: subtleBorder ?? this.subtleBorder,
      controlBorder: controlBorder ?? this.controlBorder,
      mutedText: mutedText ?? this.mutedText,
      quickWinSurface: quickWinSurface ?? this.quickWinSurface,
      quickWinBorder: quickWinBorder ?? this.quickWinBorder,
      quickWinAccent: quickWinAccent ?? this.quickWinAccent,
      quickWinOnAccent: quickWinOnAccent ?? this.quickWinOnAccent,
      successSurface: successSurface ?? this.successSurface,
      successAccent: successAccent ?? this.successAccent,
      warningSurface: warningSurface ?? this.warningSurface,
      warningAccent: warningAccent ?? this.warningAccent,
      dangerSurface: dangerSurface ?? this.dangerSurface,
      dangerAccent: dangerAccent ?? this.dangerAccent,
    );
  }

  @override
  FocusColors lerp(ThemeExtension<FocusColors>? other, double t) {
    if (other is! FocusColors) return this;
    return FocusColors(
      cardSurface: Color.lerp(cardSurface, other.cardSurface, t)!,
      elevatedSurface: Color.lerp(elevatedSurface, other.elevatedSurface, t)!,
      subtleBorder: Color.lerp(subtleBorder, other.subtleBorder, t)!,
      controlBorder: Color.lerp(controlBorder, other.controlBorder, t)!,
      mutedText: Color.lerp(mutedText, other.mutedText, t)!,
      quickWinSurface: Color.lerp(quickWinSurface, other.quickWinSurface, t)!,
      quickWinBorder: Color.lerp(quickWinBorder, other.quickWinBorder, t)!,
      quickWinAccent: Color.lerp(quickWinAccent, other.quickWinAccent, t)!,
      quickWinOnAccent: Color.lerp(
        quickWinOnAccent,
        other.quickWinOnAccent,
        t,
      )!,
      successSurface: Color.lerp(successSurface, other.successSurface, t)!,
      successAccent: Color.lerp(successAccent, other.successAccent, t)!,
      warningSurface: Color.lerp(warningSurface, other.warningSurface, t)!,
      warningAccent: Color.lerp(warningAccent, other.warningAccent, t)!,
      dangerSurface: Color.lerp(dangerSurface, other.dangerSurface, t)!,
      dangerAccent: Color.lerp(dangerAccent, other.dangerAccent, t)!,
    );
  }
}

extension FocusThemeContext on BuildContext {
  FocusColors get focusColors =>
      Theme.of(this).extension<FocusColors>() ?? FocusColors.dark;
}

class FocusTheme {
  static const double cardRadius = 16.0;
  static const double maxContentWidth = 1040.0;
  static const double desktopBreakpoint = 840.0;

  static ThemeData dark() {
    const scheme = ColorScheme.dark(
      primary: Color(0xFF7CC8A7),
      onPrimary: Color(0xFF0E2119),
      primaryContainer: Color(0xFF213C32),
      onPrimaryContainer: Color(0xFFD5F2E4),
      secondary: Color(0xFFE9B96E),
      onSecondary: Color(0xFF241A08),
      secondaryContainer: Color(0xFF3A2F1C),
      onSecondaryContainer: Color(0xFFFBE5C0),
      surface: Color(0xFF141918),
      onSurface: Color(0xFFEDF2EF),
      onSurfaceVariant: Color(0xFFA4B3AD),
      outline: Color(0xFF667872),
      outlineVariant: Color(0xFF2E3A37),
      error: Color(0xFFE58A7E),
      onError: Color(0xFF2B110E),
    );
    return _buildTheme(scheme, FocusColors.dark);
  }

  static ThemeData light() {
    const scheme = ColorScheme.light(
      primary: Color(0xFF1F5F4A),
      onPrimary: Color(0xFFFFFDF9),
      primaryContainer: Color(0xFFD7ECE3),
      onPrimaryContainer: Color(0xFF0E3427),
      secondary: Color(0xFF94520E),
      onSecondary: Color(0xFFFFFDF9),
      secondaryContainer: Color(0xFFFBE6C8),
      onSecondaryContainer: Color(0xFF3E2204),
      surface: Color(0xFFF7F4EE),
      onSurface: Color(0xFF1D2422),
      onSurfaceVariant: Color(0xFF4F5C57),
      outline: Color(0xFF7A756B),
      outlineVariant: Color(0xFFE2DBD0),
      error: Color(0xFFA5392D),
      onError: Color(0xFFFFFDF9),
    );
    return _buildTheme(scheme, FocusColors.light);
  }

  static ThemeData _buildTheme(ColorScheme scheme, FocusColors tokens) {
    final base = ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: scheme.surface,
      materialTapTargetSize: MaterialTapTargetSize.padded,
      extensions: [tokens],
    );

    return base.copyWith(
      appBarTheme: AppBarTheme(
        backgroundColor: scheme.surface,
        foregroundColor: scheme.onSurface,
        elevation: 0,
        scrolledUnderElevation: 0,
        centerTitle: false,
        titleTextStyle: base.textTheme.titleLarge?.copyWith(
          color: scheme.onSurface,
          fontWeight: FontWeight.w600,
          letterSpacing: -0.2,
        ),
      ),
      cardTheme: CardThemeData(
        color: tokens.cardSurface,
        elevation: 0,
        margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(cardRadius),
          side: BorderSide(color: tokens.subtleBorder),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: tokens.elevatedSurface,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 16,
          vertical: 14,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: tokens.controlBorder),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: tokens.controlBorder),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: scheme.primary, width: 2),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: tokens.dangerAccent, width: 1.5),
        ),
        focusedErrorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: tokens.dangerAccent, width: 2),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 20, vertical: 12),
          ),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          ),
          side: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.focused)) {
              return BorderSide(color: scheme.onSurface, width: 2);
            }
            return BorderSide.none;
          }),
          textStyle: const WidgetStatePropertyAll(
            TextStyle(
              fontWeight: FontWeight.w600,
              fontSize: 14,
              letterSpacing: 0.1,
            ),
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
          padding: const WidgetStatePropertyAll(
            EdgeInsets.symmetric(horizontal: 18, vertical: 12),
          ),
          side: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.focused)) {
              return BorderSide(color: scheme.primary, width: 2);
            }
            return BorderSide(color: tokens.controlBorder);
          }),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
          ),
          textStyle: const WidgetStatePropertyAll(
            TextStyle(fontWeight: FontWeight.w600, fontSize: 14),
          ),
        ),
      ),
      textButtonTheme: TextButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
          shape: WidgetStatePropertyAll(
            RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
          side: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.focused)) {
              return BorderSide(color: scheme.primary, width: 2);
            }
            return BorderSide.none;
          }),
        ),
      ),
      iconButtonTheme: IconButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
          side: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.focused)) {
              return BorderSide(color: scheme.primary, width: 2);
            }
            return BorderSide.none;
          }),
        ),
      ),
      segmentedButtonTheme: SegmentedButtonThemeData(
        style: ButtonStyle(
          minimumSize: const WidgetStatePropertyAll(Size(48, 48)),
          side: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.focused)) {
              return BorderSide(color: scheme.primary, width: 2);
            }
            return BorderSide(color: tokens.controlBorder);
          }),
        ),
      ),
      chipTheme: base.chipTheme.copyWith(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        side: WidgetStateBorderSide.resolveWith((states) {
          if (states.contains(WidgetState.focused)) {
            return BorderSide(color: scheme.primary, width: 2);
          }
          return BorderSide(color: tokens.controlBorder);
        }),
        backgroundColor: tokens.elevatedSurface,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: tokens.cardSurface,
        indicatorColor: scheme.primaryContainer,
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
      ),
      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: tokens.cardSurface,
        indicatorColor: scheme.primaryContainer,
        selectedIconTheme: IconThemeData(color: scheme.onPrimaryContainer),
        unselectedIconTheme: IconThemeData(color: tokens.mutedText),
        selectedLabelTextStyle: TextStyle(
          color: scheme.onSurface,
          fontWeight: FontWeight.w600,
          fontSize: 12,
        ),
        unselectedLabelTextStyle: TextStyle(
          color: tokens.mutedText,
          fontWeight: FontWeight.w500,
          fontSize: 12,
        ),
      ),
      dividerTheme: DividerThemeData(
        color: tokens.subtleBorder,
        thickness: 1,
        space: 1,
      ),
      textTheme: base.textTheme.copyWith(
        headlineMedium: base.textTheme.headlineMedium?.copyWith(
          fontWeight: FontWeight.w700,
          letterSpacing: -0.5,
          color: scheme.onSurface,
        ),
        headlineSmall: base.textTheme.headlineSmall?.copyWith(
          fontWeight: FontWeight.w700,
          letterSpacing: -0.3,
          color: scheme.onSurface,
        ),
        titleLarge: base.textTheme.titleLarge?.copyWith(
          fontWeight: FontWeight.w600,
          letterSpacing: -0.2,
          color: scheme.onSurface,
        ),
        titleMedium: base.textTheme.titleMedium?.copyWith(
          fontWeight: FontWeight.w600,
          color: scheme.onSurface,
        ),
        bodyLarge: base.textTheme.bodyLarge?.copyWith(
          height: 1.5,
          color: scheme.onSurface,
        ),
        bodyMedium: base.textTheme.bodyMedium?.copyWith(
          height: 1.45,
          color: scheme.onSurface,
        ),
        bodySmall: base.textTheme.bodySmall?.copyWith(
          height: 1.4,
          color: tokens.mutedText,
        ),
      ),
    );
  }
}
