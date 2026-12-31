import 'package:flutter_test/flutter_test.dart';
import 'package:focus_os_app/app.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes/fake_focus_repository.dart';

void main() {
  Future<void> pumpAppWithA11yOptions(
    WidgetTester tester, {
    required FakeFocusRepository repository,
    required String route,
    required ThemeMode themeMode,
    Size surfaceSize = const Size(1280, 900),
    TextScaler textScaler = TextScaler.noScaling,
    bool disableAnimations = false,
  }) async {
    tester.view.physicalSize = surfaceSize;
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      MediaQuery(
        data: MediaQueryData(
          size: surfaceSize,
          textScaler: textScaler,
          disableAnimations: disableAnimations,
        ),
        child: FocusOsApp(
          repository: repository,
          initialLocation: route,
          initialThemeMode: themeMode,
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  for (final themeMode in const [ThemeMode.dark, ThemeMode.light]) {
    for (final route in const [
      '/today',
      '/dump',
      '/vault',
      '/documents',
      '/ebay',
      '/rituals',
      '/approvals',
    ]) {
      testWidgets(
        'WCAG contrast, tap target, and labeled target guidelines pass on $route ($themeMode)',
        (tester) async {
          final handle = tester.ensureSemantics();
          try {
            final repo = FakeFocusRepository();
            await pumpAppWithA11yOptions(
              tester,
              repository: repo,
              route: route,
              themeMode: themeMode,
            );

            await expectLater(tester, meetsGuideline(textContrastGuideline));
            await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
            await expectLater(tester, meetsGuideline(iOSTapTargetGuideline));
            await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
          } finally {
            handle.dispose();
          }
        },
      );
    }
  }

  testWidgets(
    'AnimatedCheckButton is semantically tappable via tester.semantics.tap',
    (tester) async {
      final handle = tester.ensureSemantics();
      try {
        final repo = FakeFocusRepository();
        await pumpAppWithA11yOptions(
          tester,
          repository: repo,
          route: '/today',
          themeMode: ThemeMode.dark,
        );

        tester.semantics.tap(
          find.semantics.byLabel('Complete task File quarterly tax receipt'),
        );
        await tester.pumpAndSettle();

        expect(find.text('Did-Do (1)'), findsOneWidget);
        expect(find.text('File quarterly tax receipt'), findsNothing);
      } finally {
        handle.dispose();
      }
    },
  );

  testWidgets(
    'All 7 routes render cleanly at 200% text scale and reduced motion without overflow',
    (tester) async {
      for (final size in const [
        Size(1280, 900),
        Size(390, 844),
        Size(320, 740),
      ]) {
        for (final route in const [
          '/today',
          '/dump',
          '/vault',
          '/documents',
          '/ebay',
          '/rituals',
          '/approvals',
        ]) {
          final repo = FakeFocusRepository();
          await pumpAppWithA11yOptions(
            tester,
            repository: repo,
            route: route,
            themeMode: ThemeMode.light,
            surfaceSize: size,
            textScaler: const TextScaler.linear(2.0),
            disableAnimations: true,
          );
          expect(
            tester.takeException(),
            isNull,
            reason: 'Overflow or assertion on $route at $size with 2.0x text',
          );
        }
      }
    },
  );

  testWidgets(
    'Inline validation errors appear on empty check-in and timer ticks do not disturb input',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpAppWithA11yOptions(
        tester,
        repository: repo,
        route: '/today',
        themeMode: ThemeMode.dark,
      );

      await tester.tap(find.text('Start 2-Min Win'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 200));

      // Empty submit shows inline validation error instead of silently ignoring
      await tester.tap(find.text('Done → next step'));
      await tester.pump();
      expect(find.text('Enter a quick check-in note first.'), findsOneWidget);

      // Type into check-in and let timer tick 3 seconds without losing text
      await tester.enterText(
        find.widgetWithText(TextField, 'Check-in note'),
        'Still typing calmly',
      );
      await tester.pump(const Duration(seconds: 3));
      expect(find.text('Still typing calmly'), findsOneWidget);

      // Clean unmount
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  for (final themeMode in const [ThemeMode.dark, ThemeMode.light]) {
    testWidgets(
      'Server Settings dialog meets WCAG contrast and tap-target guidelines ($themeMode)',
      (tester) async {
        final handle = tester.ensureSemantics();
        try {
          final repo = FakeFocusRepository();
          await pumpAppWithA11yOptions(
            tester,
            repository: repo,
            route: '/today',
            themeMode: themeMode,
          );

          await tester.tap(find.byTooltip('Server connection settings'));
          await tester.pumpAndSettle();
          expect(find.text('Server Connection'), findsOneWidget);

          await tester.tap(find.text('Test Connection'));
          await tester.pumpAndSettle();

          await expectLater(tester, meetsGuideline(textContrastGuideline));
          await expectLater(tester, meetsGuideline(androidTapTargetGuideline));
          await expectLater(tester, meetsGuideline(iOSTapTargetGuideline));
          await expectLater(tester, meetsGuideline(labeledTapTargetGuideline));
        } finally {
          handle.dispose();
        }
      },
    );
  }
}
