import 'package:flutter_test/flutter_test.dart';
import 'package:focus_os_app/app.dart';
import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/services/http_client_factory.dart';
import 'package:focus_os_app/ui/features/today/view_models/today_view_model.dart';
import 'package:material_ui/material_ui.dart';

import 'fakes/fake_focus_repository.dart';

void main() {
  Future<void> pumpFocusApp(
    WidgetTester tester, {
    required FakeFocusRepository repository,
    FakePhotoPickerService? photoPickerService,
    FakeUrlOpenerService? urlOpenerService,
    FakeServerConfigService? serverConfigService,
    Size surfaceSize = const Size(1280, 800),
    String initialLocation = '/today',
  }) async {
    tester.view.physicalSize = surfaceSize;
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(
      FocusOsApp(
        repository: repository,
        photoPickerService: photoPickerService,
        urlOpenerService: urlOpenerService,
        serverConfigService: serverConfigService,
        initialLocation: initialLocation,
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets(
    'Today dashboard renders Quick Win, Top 3, Timeline, and starts a Focus session',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(tester, repository: repo);

      // Quick Win Hero Card
      expect(find.text('2-MINUTE QUICK WIN'), findsOneWidget);
      expect(find.text('Reply to dentist confirmation text'), findsOneWidget);

      // Top 3 Priorities
      expect(find.text('Top 3 Priorities'), findsOneWidget);
      expect(find.text('File quarterly tax receipt'), findsOneWidget);
      expect(find.text('Prepare sprint demo notes'), findsOneWidget);
      expect(find.text('Order standing desk cable tray'), findsOneWidget);
      expect(find.text('20m · 15+5m buf'), findsOneWidget);

      // Visual Calendar Timeline
      expect(find.text('Visual Timeline'), findsOneWidget);
      expect(find.text('Architecture Sync'), findsOneWidget);
      expect(find.text('Protected Deep Work Block'), findsOneWidget);

      // Start 2-Min Win Focus Session
      await tester.tap(find.text('Start 2-Min Win'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 200));

      expect(find.textContaining('Body Double'), findsWidgets);
      expect(find.text('Finish'), findsOneWidget);

      // Submit a step check-in
      await tester.enterText(
        find.widgetWithText(TextField, 'Check-in note'),
        'Opened Messages app',
      );
      await tester.tap(find.text('Done → next step'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 200));
      expect(find.text('Opened Messages app'), findsOneWidget);

      // Unmount widget cleanly so active timer is disposed without leaks
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  testWidgets(
    'Completing a task moves it to Did-Do Done List and never shows pending to-dos',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(tester, repository: repo);

      // Complete a Top 3 priority task
      final completeButton = find.bySemanticsLabel(
        'Complete task File quarterly tax receipt',
      );
      expect(completeButton, findsOneWidget);
      await tester.tap(completeButton);
      await tester.pumpAndSettle();

      // Switch to Did-Do List
      await tester.tap(find.text('Did-Do (1)'));
      await tester.pumpAndSettle();

      // Completed item appears in Did-Do list
      expect(find.text('Did-Do Wins'), findsOneWidget);
      expect(find.text('File quarterly tax receipt'), findsOneWidget);

      // Pending tasks MUST NOT appear in Did-Do list
      expect(find.text('Prepare sprint demo notes'), findsNothing);
      expect(find.text('Order standing desk cable tray'), findsNothing);
      expect(find.text('Reply to dentist confirmation text'), findsNothing);
    },
  );

  testWidgets(
    'Brain Dump submission renders triaged Top 3, Quick Win, and Vault badge',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(tester, repository: repo, initialLocation: '/dump');

      expect(find.text('Brain Dump → Plan'), findsOneWidget);

      await tester.enterText(
        find.byType(TextField).first,
        'Need to submit tax form before Friday and call plumber about kitchen tap',
      );
      await tester.tap(find.text('Triage & Plan'));
      await tester.pumpAndSettle();

      expect(find.text('Triage Plan'), findsOneWidget);
      expect(
        find.text('Open the tax portal tab and sign in (2m)'),
        findsOneWidget,
      );
      expect(find.text('Submit tax form'), findsOneWidget);
      expect(find.text('Call plumber about kitchen tap'), findsOneWidget);
      expect(find.text('Inbox/2026-12-30-brain-dump.md'), findsOneWidget);
    },
  );

  testWidgets(
    'Vault Search renders hits and opens full note preview cleanly',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(tester, repository: repo, initialLocation: '/vault');

      expect(find.text('~/Vault/ Brain'), findsOneWidget);
      expect(find.text('ADHD Morning Reset'), findsOneWidget);
      expect(find.text('HowTo/adhd-morning-reset.md'), findsOneWidget);

      // Search specifically for "morning"
      await tester.enterText(find.byType(TextField).first, 'morning');
      await tester.tap(find.text('Search'));
      await tester.pumpAndSettle();

      expect(find.text('ADHD Morning Reset'), findsOneWidget);
      expect(find.text('2026-12-30 Daily Log'), findsNothing);

      // Tap search hit to open note preview
      await tester.tap(find.text('ADHD Morning Reset'));
      await tester.pumpAndSettle();

      expect(find.text('Append Note'), findsOneWidget);
      expect(
        find.textContaining('Start with a single 2-minute win'),
        findsWidgets,
      );
    },
  );

  testWidgets(
    'Approvals screen approves and rejects pending A4 cards',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(
        tester,
        repository: repo,
        initialLocation: '/approvals',
      );

      expect(find.text('A4 Approval Gate'), findsOneWidget);
      expect(find.text('Publish Keychron K2 Keyboard Draft'), findsOneWidget);
      expect(find.text('Cancel unused streaming trial'), findsOneWidget);

      // Approve the first card
      await tester.tap(find.text('Approve').first);
      await tester.pumpAndSettle();

      expect(find.text('Publish Keychron K2 Keyboard Draft'), findsNothing);
      expect(find.text('Cancel unused streaming trial'), findsOneWidget);

      // Reject the second card
      await tester.tap(find.text('Reject').first);
      await tester.pumpAndSettle();

      // Pending queue is now calm and empty
      expect(
        find.text('All clear — nothing waiting for approval'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'Responsive layout renders cleanly at desktop (1280x800) and mobile (390x844) with zero overflow',
    (tester) async {
      final repo = FakeFocusRepository();

      // Desktop layout uses NavigationRail
      await pumpFocusApp(
        tester,
        repository: repo,
        surfaceSize: const Size(1280, 800),
      );
      expect(find.byType(NavigationRail), findsOneWidget);
      expect(find.byType(NavigationBar), findsNothing);
      expect(tester.takeException(), isNull);

      // Mobile layout uses bottom NavigationBar across all 4 tabs
      await pumpFocusApp(
        tester,
        repository: repo,
        surfaceSize: const Size(390, 844),
      );
      expect(find.byType(NavigationBar), findsOneWidget);
      expect(find.byType(NavigationRail), findsNothing);
      expect(tester.takeException(), isNull);

      for (final tab in const ['Dump', 'Vault', 'Rituals', 'Approvals', 'Today']) {
        await tester.tap(find.text(tab).last);
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      }
    },
  );

  testWidgets(
    'Today screen displays collapsible Morning Briefing banner with degraded note and refresh',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(tester, repository: repo);

      // Collapsed headline is visible without cluttering Quick Win
      expect(find.text('Morning Briefing'), findsOneWidget);
      expect(
        find.text('2 meetings today · Top 3 ready · 1 quick win queued'),
        findsOneWidget,
      );
      expect(find.text('Email cache stale (>24h)'), findsNothing);

      // Expand to inspect markdown bullets and degraded note
      await tester.tap(find.byTooltip('Expand morning briefing'));
      await tester.pumpAndSettle();

      expect(find.text('Email cache stale (>24h)'), findsOneWidget);
      expect(find.textContaining('Open Promise'), findsOneWidget);

      // Refresh Briefing updates headline
      await tester.tap(find.text('Refresh Briefing'));
      await tester.pumpAndSettle();
      expect(
        find.text('Refreshed: 2 meetings · Top 3 clear · ready to start'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'Rituals tab supports toggle, Run Now, Retry, ADHD Tax queue/keep, and Test Push',
    (tester) async {
      final repo = FakeFocusRepository();
      await pumpFocusApp(
        tester,
        repository: repo,
        initialLocation: '/rituals',
      );

      expect(find.text('Agentic Rituals'), findsOneWidget);
      expect(find.text('Morning Briefing'), findsOneWidget);
      expect(find.text('Evening Did-Do List'), findsOneWidget);
      expect(find.text('ADHD Tax Subscription Audit'), findsOneWidget);

      // Toggle Morning Briefing switch off
      await tester.tap(find.byType(Switch).first);
      await tester.pumpAndSettle();
      expect(find.text('Paused Morning Briefing.'), findsOneWidget);

      // Retry degraded Evening Did-Do List run
      expect(
        find.text('Sync recent emails or tap Retry to rebuild the digest.'),
        findsOneWidget,
      );
      await tester.tap(find.text('Retry'));
      await tester.pumpAndSettle();
      expect(
        find.text('Retry succeeded for evening_done_list.'),
        findsOneWidget,
      );

      // Run Morning Briefing now
      await tester.tap(find.text('Run Now').first);
      await tester.pumpAndSettle();
      expect(
        find.text('Morning Briefing completed cleanly.'),
        findsOneWidget,
      );

      // Draft Next Cancellation -> A4 queues CloudStream Plus
      await tester.scrollUntilVisible(
        find.text('Draft Next Cancellation → A4'),
        300,
      );
      await tester.tap(find.text('Draft Next Cancellation → A4'));
      await tester.pumpAndSettle();
      expect(
        find.textContaining('Queued "Cancel CloudStream Plus" in A4 Approvals'),
        findsOneWidget,
      );
      expect(find.text('Queued in A4'), findsOneWidget);

      // Keep remaining uncertain subscription
      await tester.scrollUntilVisible(find.text('Keep'), 300);
      await tester.tap(find.text('Keep'));
      await tester.pumpAndSettle();
      expect(find.text('Marked Trial Magazine Club as kept.'), findsOneWidget);

      // Send Test Push
      await tester.scrollUntilVisible(find.text('Send Test Push'), 300);
      await tester.tap(find.text('Send Test Push'));
      await tester.pumpAndSettle();
      expect(find.text('Delivered via: ntfy'), findsOneWidget);
    },
  );

  testWidgets(
    'Documents screen picks photos, ingests Scary Letter with Deadline + 2m Step 1, syncs Drop-Zone, and launches 2m Focus',
    (tester) async {
      final repo = FakeFocusRepository();
      final picker = FakePhotoPickerService();
      final opener = FakeUrlOpenerService();

      await pumpFocusApp(
        tester,
        repository: repo,
        photoPickerService: picker,
        urlOpenerService: opener,
        initialLocation: '/today',
      );

      // Navigate via calm "Scan Letter" CTA from Today header (bottom/rail stays at 5 tabs)
      await tester.tap(find.text('Scan Letter'));
      await tester.pumpAndSettle();

      expect(find.text('Documents & Scary Letters'), findsOneWidget);
      expect(find.text('Annual Health Insurance Adjustment'), findsOneWidget);
      expect(find.text('Deadline: 2027-01-15'), findsOneWidget);

      // Pick multi-page photos and process into a searchable PDF
      await tester.tap(find.text('Pick Letter Photos'));
      await tester.pumpAndSettle();
      expect(find.text('letter_page_1.jpg'), findsOneWidget);
      expect(find.text('letter_page_2.jpg'), findsOneWidget);

      await tester.enterText(
        find.widgetWithText(TextField, 'Title hint (optional)'),
        'Winter Power Bill',
      );
      await tester.tap(find.text('Process & File PDF'));
      await tester.pumpAndSettle();

      expect(find.text('Winter Power Bill'), findsOneWidget);
      expect(find.text('Deadline: 2027-01-20'), findsOneWidget);
      expect(
        find.text('Check the meter reading number on page 1.'),
        findsOneWidget,
      );

      // Trigger Sync Drop-Zone
      await tester.tap(find.text('Sync Drop-Zone'));
      await tester.pumpAndSettle();
      expect(
        find.textContaining('Drop-zone sync processed 1 document'),
        findsOneWidget,
      );
      expect(find.text('Municipal Tax Assessment Notice'), findsOneWidget);

      // Open PDF triggers cross-platform URL opener
      await tester.ensureVisible(find.text('Open PDF').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Open PDF').first);
      await tester.pumpAndSettle();
      expect(opener.openedUrls, isNotEmpty);

      // Start 2-min focus navigates back to Today with active Body Double session
      await tester.ensureVisible(find.text('Start 2m Focus').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Start 2m Focus').first);
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 250));
      expect(find.text('Today Cockpit'), findsOneWidget);
      expect(find.text('Finish'), findsOneWidget);

      // Unmount cleanly so active timer disposes
      await tester.pumpWidget(const SizedBox.shrink());
    },
  );

  testWidgets(
    'eBay screen navigates from Sell Item, polishes photos, previews Before/After, edits fields, and runs A4 Approve/Draft/Reject + Sync',
    (tester) async {
      final repo = FakeFocusRepository();
      final picker = FakePhotoPickerService();
      final opener = FakeUrlOpenerService();

      await pumpFocusApp(
        tester,
        repository: repo,
        photoPickerService: picker,
        urlOpenerService: opener,
        initialLocation: '/today',
      );

      // Navigate via calm "Sell Item" CTA from Today header
      await tester.tap(find.text('Sell Item'));
      await tester.pumpAndSettle();

      expect(find.text('eBay Photo Drop-Zone'), findsOneWidget);
      expect(
        find.text('Mechanical Keyboard 75% Aluminum Wireless'),
        findsWidgets,
      );
      expect(find.text('Comps: €45–€70'), findsOneWidget);
      expect(find.text('Original item flaws preserved'), findsOneWidget);

      // Pick item photos, fill hint, and Polish & Draft Listing
      await tester.tap(find.text('Pick Item Photos'));
      await tester.pumpAndSettle();
      expect(find.text('letter_page_1.jpg'), findsOneWidget);

      await tester.enterText(
        find.widgetWithText(TextField, 'Item hint / brand & model (optional)'),
        'Studio Monitor Headphones',
      );
      await tester.tap(find.text('Polish & Draft Listing'));
      await tester.pumpAndSettle();

      expect(find.text('Studio Monitor Headphones'), findsWidgets);
      expect(find.text('Before vs. After Polish'), findsWidgets);

      // Edit title & price on the new top card and Save Draft
      final titleField = find
          .widgetWithText(TextField, 'Listing title (max 80 chars)')
          .first;
      await tester.ensureVisible(titleField);
      await tester.enterText(titleField, 'Studio Monitor Headphones Pro');

      final saveDraftBtn = find.text('Save Draft').first;
      await tester.ensureVisible(saveDraftBtn);
      await tester.pumpAndSettle();
      await tester.tap(saveDraftBtn);
      await tester.pumpAndSettle();
      expect(
        find.text('Saved "Studio Monitor Headphones Pro" as an eBay draft.'),
        findsOneWidget,
      );

      // Approve & Publish the remaining pending keyboard listing
      final approveBtn = find.text('Approve & Publish').first;
      await tester.ensureVisible(approveBtn);
      await tester.pumpAndSettle();
      await tester.tap(approveBtn);
      await tester.pumpAndSettle();
      expect(
        find.textContaining('Published "Mechanical Keyboard 75% Aluminum Wireless"'),
        findsOneWidget,
      );

      // Switch to Published / Drafts filter and verify Open on eBay link works
      final pubFilter = find.textContaining('Published / Drafts');
      await tester.ensureVisible(pubFilter);
      await tester.pumpAndSettle();
      await tester.tap(pubFilter);
      await tester.pumpAndSettle();

      final openEbayBtn = find.text('Open on eBay').first;
      await tester.ensureVisible(openEbayBtn);
      await tester.pumpAndSettle();
      await tester.tap(openEbayBtn);
      await tester.pumpAndSettle();
      expect(opener.openedUrls, contains('https://www.ebay.de/itm/1234567890'));

      // Sync Inbox-eBay and Reject the newly synced card
      final syncBtn = find.text('Sync Inbox-eBay');
      await tester.ensureVisible(syncBtn);
      await tester.pumpAndSettle();
      await tester.tap(syncBtn);
      await tester.pumpAndSettle();
      expect(
        find.textContaining('Inbox-eBay sync drafted 1 listing'),
        findsOneWidget,
      );

      final pendingFilter = find.textContaining('Pending (');
      await tester.ensureVisible(pendingFilter);
      await tester.pumpAndSettle();
      await tester.tap(pendingFilter);
      await tester.pumpAndSettle();
      expect(find.text('USB-C Monitor Hub 4K'), findsWidgets);

      final rejectBtn = find.text('Reject').first;
      await tester.ensureVisible(rejectBtn);
      await tester.pumpAndSettle();
      await tester.tap(rejectBtn);
      await tester.pumpAndSettle();
      expect(
        find.text('Rejected "USB-C Monitor Hub 4K" — nothing published.'),
        findsOneWidget,
      );
    },
  );

  testWidgets(
    'Server Settings dialog validates URL, tests connection, saves settings, and reloads',
    (tester) async {
      final repo = FakeFocusRepository();
      final configService = FakeServerConfigService();

      await pumpFocusApp(
        tester,
        repository: repo,
        serverConfigService: configService,
      );

      // Open Server Settings from AppShell
      await tester.tap(find.byTooltip('Server connection settings'));
      await tester.pumpAndSettle();
      expect(find.text('Server Connection'), findsOneWidget);

      // Invalid URL triggers inline validation error
      await tester.enterText(
        find.widgetWithText(TextField, 'Server URL'),
        'not-a-valid-url',
      );
      await tester.tap(find.text('Test Connection'));
      await tester.pumpAndSettle();
      expect(
        find.textContaining('URL must start with http:// or https://'),
        findsOneWidget,
      );

      // Enter local HTTPS URL, opt into local self-signed TLS, and test connection
      await tester.enterText(
        find.widgetWithText(TextField, 'Server URL'),
        'https://focus.local',
      );
      await tester.tap(find.text('Allow local LAN/VPN self-signed HTTPS'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Test Connection'));
      await tester.pumpAndSettle();
      expect(
        find.text('Connected · v0.1.0 · 170 Vault notes'),
        findsOneWidget,
      );
      expect(repo.healthCheckCalls, 1);

      // Save & Reload persists config and reconfigures repository
      await tester.tap(find.text('Save & Reload'));
      await tester.pumpAndSettle();

      expect(find.text('Server Connection'), findsNothing);
      expect(configService.config.baseUrl, 'https://focus.local');
      expect(configService.config.allowSelfSignedLocalTls, isTrue);
      expect(repo.configuredBaseUrl, 'https://focus.local');
      expect(repo.configuredAllowSelfSignedLocalTls, isTrue);
    },
  );

  test('isLocalOrPrivateHost allows only local/private hosts and rejects public domains', () {
    expect(isLocalOrPrivateHost('localhost'), isTrue);
    expect(isLocalOrPrivateHost('127.0.0.1'), isTrue);
    expect(isLocalOrPrivateHost('focus.local'), isTrue);
    expect(isLocalOrPrivateHost('focus.home.lan'), isTrue);
    expect(isLocalOrPrivateHost('10.0.0.5'), isTrue);
    expect(isLocalOrPrivateHost('192.168.1.50'), isTrue);
    expect(isLocalOrPrivateHost('100.64.0.12'), isTrue);
    expect(isLocalOrPrivateHost('172.16.4.2'), isTrue);
    expect(isLocalOrPrivateHost('172.31.255.1'), isTrue);

    expect(isLocalOrPrivateHost('example.com'), isFalse);
    expect(isLocalOrPrivateHost('8.8.8.8'), isFalse);
    expect(isLocalOrPrivateHost('172.32.0.1'), isFalse);
    expect(isLocalOrPrivateHost('evil.local.example.com'), isFalse);
    expect(isLocalOrPrivateHost(''), isFalse);
  });

  test('TodayViewModel formats realistic buffered durations and disposes timer cleanly', () async {
    final repo = FakeFocusRepository();
    final vm = TodayViewModel(repository: repo);
    await vm.loadAll();

    expect(vm.dashboard, isNotNull);
    expect(vm.dashboard!.top3.length, 3);
    expect(vm.dashboard!.top3.first.realisticMinutes, 20);

    await vm.startFocus(
      task: vm.dashboard!.quickWin,
      mode: 'body_double',
      durationMinutes: 2,
    );
    expect(vm.activeSession, isNotNull);
    expect(vm.remainingSeconds, greaterThan(0));

    vm.dispose();
  });

  test('TaskItem model serializes and preserves realistic buffer total', () {
    final task = TaskItem.fromJson(const {
      'id': 't-1',
      'title': 'Send invoice',
      'est_minutes': 15,
      'buffer_minutes': 5,
      'is_top3': true,
      'first_step': 'Open invoice template',
      'created_at': '2026-12-30T08:00:00Z',
      'updated_at': '2026-12-30T08:00:00Z',
    });

    expect(task.realisticMinutes, 20);
    expect(task.toJson()['is_top3'], isTrue);
    expect(task.toJson()['first_step'], 'Open invoice template');
  });
}
