import 'dart:typed_data';

import 'package:focus_os_app/data/models/models.dart';
import 'package:focus_os_app/data/repositories/focus_repository.dart';
import 'package:focus_os_app/data/services/photo_picker_service.dart';
import 'package:focus_os_app/data/services/server_config_service.dart';
import 'package:focus_os_app/data/services/url_opener_service.dart';

class FakeServerConfigService implements ServerConfigService {
  FakeServerConfigService({ServerConfig? initialConfig})
    : config =
          initialConfig ??
          const ServerConfig(baseUrl: 'http://127.0.0.1:7892');

  ServerConfig config;
  int saveCount = 0;

  @override
  Future<ServerConfig> load() async => config;

  @override
  Future<void> save(ServerConfig next) async {
    config = next;
    saveCount++;
  }
}

class FakePhotoPickerService implements PhotoPickerService {
  FakePhotoPickerService({List<PickedPhotoFile>? photos})
    : _photos =
          photos ??
          [
            PickedPhotoFile(
              name: 'letter_page_1.jpg',
              bytes: Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xD9]),
            ),
            PickedPhotoFile(
              name: 'letter_page_2.jpg',
              bytes: Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xD9]),
            ),
          ];

  final List<PickedPhotoFile> _photos;

  @override
  Future<List<PickedPhotoFile>> pickPhotos() async => _photos;
}

class FakeUrlOpenerService implements UrlOpenerService {
  final List<String> openedUrls = [];

  @override
  Future<bool> openUrl(String url) async {
    openedUrls.add(url);
    return true;
  }
}

class FakeFocusRepository implements FocusRepository {
  FakeFocusRepository({
    List<TaskItem>? initialTasks,
    List<CalendarEvent>? initialCalendar,
    List<DoneItem>? initialDoneItems,
    List<BrainDump>? initialDumps,
    List<VaultSearchHit>? initialVaultHits,
    Map<String, VaultNote>? initialVaultNotes,
    List<ApprovalItem>? initialApprovals,
    List<RitualScheduleItem>? initialSchedules,
    List<WorkflowRunItem>? initialRuns,
    List<BriefingItem>? initialBriefings,
    List<SubscriptionFindingItem>? initialSubscriptions,
    List<DocumentItem>? initialDocuments,
    List<ResaleListingItem>? initialEbayListings,
  }) : tasks = List<TaskItem>.from(initialTasks ?? _defaultTasks),
       calendar = List<CalendarEvent>.from(initialCalendar ?? _defaultCalendar),
       doneItems = List<DoneItem>.from(initialDoneItems ?? const []),
       dumps = List<BrainDump>.from(initialDumps ?? const []),
       vaultHits = List<VaultSearchHit>.from(
         initialVaultHits ?? _defaultVaultHits,
       ),
       vaultNotes = Map<String, VaultNote>.from(
         initialVaultNotes ?? _defaultVaultNotes,
       ),
       approvals = List<ApprovalItem>.from(
         initialApprovals ?? _defaultApprovals,
       ),
       schedules = List<RitualScheduleItem>.from(
         initialSchedules ?? _defaultSchedules,
       ),
       runs = List<WorkflowRunItem>.from(initialRuns ?? _defaultRuns),
       briefings = List<BriefingItem>.from(
         initialBriefings ?? _defaultBriefings,
       ),
       subscriptions = List<SubscriptionFindingItem>.from(
         initialSubscriptions ?? _defaultSubscriptions,
       ),
       documents = List<DocumentItem>.from(
         initialDocuments ?? _defaultDocuments,
       ),
       ebayListings = List<ResaleListingItem>.from(
         initialEbayListings ?? _defaultEbayListings,
       );

  final List<TaskItem> tasks;
  final List<CalendarEvent> calendar;
  final List<DoneItem> doneItems;
  final List<BrainDump> dumps;
  final List<VaultSearchHit> vaultHits;
  final Map<String, VaultNote> vaultNotes;
  final List<ApprovalItem> approvals;
  final List<RitualScheduleItem> schedules;
  final List<WorkflowRunItem> runs;
  final List<BriefingItem> briefings;
  final List<SubscriptionFindingItem> subscriptions;
  final List<DocumentItem> documents;
  final List<ResaleListingItem> ebayListings;
  FocusSession? activeSession;

  String configuredBaseUrl = 'http://127.0.0.1:7892';
  bool configuredAllowSelfSignedLocalTls = false;
  int healthCheckCalls = 0;

  @override
  Future<HealthStatus> checkHealth({
    String? overrideBaseUrl,
    bool? overrideAllowSelfSignedLocalTls,
  }) async {
    healthCheckCalls++;
    return const HealthStatus(
      status: 'ok',
      version: '0.1.0',
      dbOk: true,
      vaultExists: true,
      vaultIndexedCount: 170,
    );
  }

  @override
  void configureConnection({
    required String baseUrl,
    bool allowSelfSignedLocalTls = false,
  }) {
    configuredBaseUrl = baseUrl;
    configuredAllowSelfSignedLocalTls = allowSelfSignedLocalTls;
  }

  int _idCounter = 100;

  static final List<TaskItem> _defaultTasks = [
    const TaskItem(
      id: 'task-qw',
      title: 'Reply to dentist confirmation text',
      isTop3: false,
      isQuickWin: true,
      estMinutes: 2,
      bufferMinutes: 0,
      firstStep: 'Open Messages and send "Yes, confirmed!"',
      createdAt: '2026-12-30T08:00:00Z',
      updatedAt: '2026-12-30T08:00:00Z',
    ),
    const TaskItem(
      id: 'task-1',
      title: 'File quarterly tax receipt',
      isTop3: true,
      estMinutes: 15,
      bufferMinutes: 5,
      firstStep: 'Open Downloads and locate December PDF',
      createdAt: '2026-12-30T08:01:00Z',
      updatedAt: '2026-12-30T08:01:00Z',
    ),
    const TaskItem(
      id: 'task-2',
      title: 'Prepare sprint demo notes',
      isTop3: true,
      estMinutes: 25,
      bufferMinutes: 10,
      firstStep: 'Write 3 bullet points in Daily note',
      createdAt: '2026-12-30T08:02:00Z',
      updatedAt: '2026-12-30T08:02:00Z',
    ),
    const TaskItem(
      id: 'task-3',
      title: 'Order standing desk cable tray',
      isTop3: true,
      estMinutes: 10,
      bufferMinutes: 5,
      firstStep: 'Check desk width with tape measure',
      createdAt: '2026-12-30T08:03:00Z',
      updatedAt: '2026-12-30T08:03:00Z',
    ),
    const TaskItem(
      id: 'task-other',
      title: 'Sort old USB cables drawer',
      isTop3: false,
      estMinutes: 20,
      bufferMinutes: 10,
      firstStep: 'Grab a small box for spares',
      createdAt: '2026-12-30T08:04:00Z',
      updatedAt: '2026-12-30T08:04:00Z',
    ),
  ];

  static final List<CalendarEvent> _defaultCalendar = [
    const CalendarEvent(
      id: 'cal-1',
      title: 'Architecture Sync',
      startAt: '2026-12-30T10:00:00Z',
      endAt: '2026-12-30T10:30:00Z',
      location: 'Meet',
      updatedAt: '2026-12-30T07:00:00Z',
    ),
    const CalendarEvent(
      id: 'cal-2',
      title: 'Protected Deep Work Block',
      startAt: '2026-12-30T14:00:00Z',
      endAt: '2026-12-30T15:30:00Z',
      updatedAt: '2026-12-30T07:00:00Z',
    ),
  ];

  static final List<VaultSearchHit> _defaultVaultHits = [
    const VaultSearchHit(
      relPath: 'HowTo/adhd-morning-reset.md',
      title: 'ADHD Morning Reset',
      score: 0.94,
      excerpt: 'Start with a single 2-minute win before checking email.',
      frontmatter: {
        'tags': ['adhd', 'rituals'],
      },
      headings: ['Step 1', 'Buffers'],
    ),
    const VaultSearchHit(
      relPath: 'Daily/2026-12-30.md',
      title: '2026-12-30 Daily Log',
      score: 0.81,
      excerpt: 'Focus OS V1 cockpit testing and shipping notes.',
      frontmatter: {
        'tags': ['daily'],
      },
      headings: ['Wins'],
    ),
  ];

  static final Map<String, VaultNote> _defaultVaultNotes = {
    'HowTo/adhd-morning-reset.md': const VaultNote(
      relPath: 'HowTo/adhd-morning-reset.md',
      title: 'ADHD Morning Reset',
      content:
          '# ADHD Morning Reset\n\nStart with a single 2-minute win before opening chat or email.\n\n- Drink water\n- Pick Top 3 only',
      frontmatter: {
        'tags': ['adhd', 'rituals'],
      },
      wordCount: 22,
    ),
    'Daily/2026-12-30.md': const VaultNote(
      relPath: 'Daily/2026-12-30.md',
      title: '2026-12-30 Daily Log',
      content: '# 2026-12-30\n\nFocus OS V1 cockpit testing and shipping.',
      frontmatter: {
        'tags': ['daily'],
      },
      wordCount: 9,
    ),
  };

  static final List<ApprovalItem> _defaultApprovals = [
    const ApprovalItem(
      id: 'apr-1',
      kind: 'ebay_listing',
      title: 'Publish Keychron K2 Keyboard Draft',
      summary: 'Polished photos ready with €65 suggested buy-it-now price.',
      status: 'pending',
      payload: {'marketplace': 'EBAY_DE', 'price_eur': 65, 'condition': 'Used'},
      createdAt: '2026-12-30T09:00:00Z',
    ),
    const ApprovalItem(
      id: 'apr-2',
      kind: 'email_cancel',
      title: 'Cancel unused streaming trial',
      summary: 'Draft cancellation email ready to send before renewal.',
      status: 'pending',
      payload: {'to': 'support@example.com', 'monthly_saving_eur': 14.99},
      createdAt: '2026-12-30T09:15:00Z',
    ),
  ];

  static final List<RitualScheduleItem> _defaultSchedules = [
    const RitualScheduleItem(
      workflowName: 'morning_briefing',
      displayName: 'Morning Briefing',
      description: 'Calendar, Top 3 priorities, and open promises at 08:00.',
      enabled: true,
      cronExpr: '0 8 * * 1-5',
      lastRunId: 'run-1',
      lastRunAt: '2026-12-30T08:00:00Z',
      lastStatus: 'completed',
    ),
    const RitualScheduleItem(
      workflowName: 'evening_done_list',
      displayName: 'Evening Did-Do List',
      description: 'Celebrates completed wins and appends to Daily Vault note.',
      enabled: true,
      cronExpr: '0 20 * * *',
      lastRunId: 'run-2',
      lastRunAt: '2026-12-29T20:00:00Z',
      lastStatus: 'degraded',
      lastError: 'Sent-mail cache was empty during digest.',
    ),
    const RitualScheduleItem(
      workflowName: 'adhd_tax_audit',
      displayName: 'ADHD Tax Subscription Audit',
      description: 'Scans synced email invoices for forgotten subscriptions.',
      enabled: true,
      cronExpr: '0 10 * * 0',
      lastRunId: 'run-3',
      lastRunAt: '2026-12-27T10:00:00Z',
      lastStatus: 'completed',
    ),
  ];

  static final List<WorkflowRunItem> _defaultRuns = [
    const WorkflowRunItem(
      id: 'run-1',
      workflowName: 'morning_briefing',
      triggerSource: 'scheduler',
      status: 'completed',
      startedAt: '2026-12-30T08:00:00Z',
      finishedAt: '2026-12-30T08:00:04Z',
    ),
    const WorkflowRunItem(
      id: 'run-2',
      workflowName: 'evening_done_list',
      triggerSource: 'scheduler',
      status: 'degraded',
      errorDetail: 'Sent-mail cache was empty during digest.',
      recoveryHint: 'Sync recent emails or tap Retry to rebuild the digest.',
      startedAt: '2026-12-29T20:00:00Z',
      finishedAt: '2026-12-29T20:00:03Z',
    ),
  ];

  static final List<BriefingItem> _defaultBriefings = [
    const BriefingItem(
      id: 'br-1',
      kind: 'morning_briefing',
      date: '2026-12-30',
      headline: '2 meetings today · Top 3 ready · 1 quick win queued',
      markdown:
          '- **Quick Win**: Reply to dentist confirmation text (2m)\n'
          '- **Calendar**: Architecture Sync at 10:00\n'
          '- **Open Promise**: Send invoice draft before 16:00',
      vaultPath: 'Daily/2026-12-30.md',
      degradedNotes: ['Email cache stale (>24h)'],
      createdAt: '2026-12-30T08:00:04Z',
    ),
    const BriefingItem(
      id: 'br-2',
      kind: 'evening_done_list',
      date: '2026-12-29',
      headline: '4 wins logged yesterday — zero guilt',
      markdown: '- Finished Focus OS dashboard tests\n- Shipped Vault search',
      vaultPath: 'Daily/2026-12-29.md',
      createdAt: '2026-12-29T20:00:03Z',
    ),
  ];

  static final List<SubscriptionFindingItem> _defaultSubscriptions = [
    const SubscriptionFindingItem(
      id: 'sub-1',
      vendor: 'CloudStream Plus',
      amount: 14.99,
      currency: 'EUR',
      cadence: 'monthly',
      monthlyEstimate: 14.99,
      confidence: 'verified',
      evidenceSubject: 'Your monthly CloudStream Plus invoice (€14.99)',
      status: 'detected',
    ),
    const SubscriptionFindingItem(
      id: 'sub-2',
      vendor: 'Trial Magazine Club',
      amount: null,
      currency: 'EUR',
      cadence: 'trial',
      monthlyEstimate: null,
      confidence: 'uncertain',
      evidenceSubject: 'Your free trial renews next week',
      status: 'detected',
    ),
  ];

  static final List<DocumentItem> _defaultDocuments = [
    const DocumentItem(
      id: 'doc-1',
      title: 'Annual Health Insurance Adjustment',
      sender: 'CareHealth Mutual',
      category: 'Insurance',
      docDate: '2026-12-28',
      summary:
          'Standard annual rate notice. No payment is overdue; you only need to confirm if you want to switch tiers.',
      actionRequired: 'Confirm plan tier online or keep current plan.',
      deadline: '2027-01-15',
      firstStep: 'Open CareHealth portal and check your member number.',
      confidence: 0.92,
      pageCount: 2,
      ocrEngine: 'tesseract',
      pdfPath: 'Documents/2026/Insurance/2026-12-28_CareHealth_Adjustment.pdf',
      pdfUrl: '/api/v1/documents/doc-1/pdf',
      vaultPath: 'Focus/Documents/2026-12-28_CareHealth_Adjustment.md',
      source: 'upload',
      createdAt: '2026-12-28T10:30:00Z',
    ),
  ];

  static final List<ResaleListingItem> _defaultEbayListings = [
    const ResaleListingItem(
      id: 'ebay-1',
      title: 'Mechanical Keyboard 75% Aluminum Wireless',
      brand: 'Keychron',
      modelName: 'K2',
      category: 'Electronics',
      condition: 'USED_GOOD',
      listingFormat: 'FIXED_PRICE',
      description:
          'Clean wireless mechanical keyboard with minor desk wear on the underside. Includes USB-C cable.',
      suggestedPrice: 59.0,
      minCompPrice: 45.0,
      maxCompPrice: 70.0,
      currency: 'EUR',
      shippingTier: 'DHL Paket 5kg (6.99 EUR)',
      marketplace: 'EBAY_DE',
      status: 'pending_approval',
      photos: [
        ResalePhotoPair(
          index: 0,
          beforeUrl: '',
          afterUrl: '',
          width: 1600,
          height: 1200,
          adjustments: [
            'White balance normalized',
            'Exposure +8%',
            'Original item flaws preserved',
          ],
        ),
      ],
      vaultPath: 'Focus/eBay/2026-12-30_ebay-1.md',
      approvalId: 'apr-1',
      source: 'upload',
      createdAt: '2026-12-30T09:00:00Z',
      updatedAt: '2026-12-30T09:00:00Z',
    ),
  ];

  @override
  Future<TodayDashboard> fetchTodayDashboard() async {
    final openTasks = tasks.where((t) => !t.isDone).toList();
    final quickWin = openTasks.cast<TaskItem?>().firstWhere(
      (t) => t!.isQuickWin,
      orElse: () => null,
    );
    final top3 = openTasks
        .where((t) => t.isTop3 && t.id != quickWin?.id)
        .take(3)
        .toList();
    final top3Ids = top3.map((t) => t.id).toSet();
    final others = openTasks
        .where((t) => t.id != quickWin?.id && !top3Ids.contains(t.id))
        .toList();

    return TodayDashboard(
      date: '2026-12-30',
      top3: top3,
      quickWin: quickWin,
      otherTasks: others,
      calendar: List<CalendarEvent>.unmodifiable(calendar),
      activeSession: activeSession,
      doneTodayCount: doneItems.length,
      pendingApprovalsCount: approvals.where((a) => a.isPending).length,
    );
  }

  @override
  Future<DoneList> fetchDoneList() async {
    return DoneList(
      date: '2026-12-30',
      count: doneItems.length,
      items: List<DoneItem>.unmodifiable(doneItems),
    );
  }

  @override
  Future<TaskItem> createTask(TaskCreateRequest request) async {
    final id = 'task-${++_idCounter}';
    final created = TaskItem(
      id: id,
      title: request.title,
      notes: request.notes,
      isTop3: request.isTop3,
      isQuickWin: request.isQuickWin,
      estMinutes: request.estMinutes,
      bufferMinutes: request.bufferMinutes,
      firstStep: request.firstStep,
      createdAt: '2026-12-30T10:00:00Z',
      updatedAt: '2026-12-30T10:00:00Z',
    );
    tasks.insert(0, created);
    return created;
  }

  @override
  Future<TaskItem> updateTask(String taskId, TaskUpdateRequest request) async {
    final index = tasks.indexWhere((t) => t.id == taskId);
    final updated = tasks[index].copyWith(
      title: request.title,
      notes: request.notes,
      status: request.status,
      isTop3: request.isTop3,
      isQuickWin: request.isQuickWin,
      estMinutes: request.estMinutes,
      bufferMinutes: request.bufferMinutes,
      firstStep: request.firstStep,
    );
    tasks[index] = updated;
    return updated;
  }

  @override
  Future<TaskItem> completeTask(String taskId) async {
    final index = tasks.indexWhere((t) => t.id == taskId);
    final done = tasks[index].copyWith(
      status: 'done',
      completedAt: '2026-12-30T11:00:00Z',
    );
    tasks[index] = done;
    doneItems.insert(
      0,
      DoneItem(
        kind: 'task',
        title: done.title,
        completedAt: '2026-12-30T11:00:00Z',
        detail: done.firstStep,
      ),
    );
    return done;
  }

  @override
  Future<void> deleteTask(String taskId) async {
    tasks.removeWhere((t) => t.id == taskId);
  }

  @override
  Future<FocusSession> startFocusSession(
    FocusSessionStartRequest request,
  ) async {
    final now = DateTime.now().toUtc();
    final ends = now.add(Duration(minutes: request.durationMinutes));
    activeSession = FocusSession(
      id: 'sess-${++_idCounter}',
      taskId: request.taskId,
      taskTitle: request.taskTitle,
      mode: request.mode,
      durationMinutes: request.durationMinutes,
      status: 'active',
      currentStep: request.currentStep,
      startedAt: now.toIso8601String(),
      endsAt: ends.toIso8601String(),
    );
    return activeSession!;
  }

  @override
  Future<FocusSession> checkinFocusSession(
    String sessionId,
    FocusSessionCheckinRequest request,
  ) async {
    final current = activeSession!;
    activeSession = FocusSession(
      id: current.id,
      taskId: current.taskId,
      taskTitle: current.taskTitle,
      mode: current.mode,
      durationMinutes: current.durationMinutes,
      status: current.status,
      currentStep: request.nextStep.isNotEmpty
          ? request.nextStep
          : current.currentStep,
      checkins: [
        ...current.checkins,
        FocusCheckin(
          at: DateTime.now().toUtc().toIso8601String(),
          note: request.note,
          nextStep: request.nextStep,
        ),
      ],
      startedAt: current.startedAt,
      endsAt: current.endsAt,
    );
    return activeSession!;
  }

  @override
  Future<FocusSession> completeFocusSession(
    String sessionId,
    FocusSessionCompleteRequest request,
  ) async {
    final current = activeSession!;
    final finished = FocusSession(
      id: current.id,
      taskId: current.taskId,
      taskTitle: current.taskTitle,
      mode: current.mode,
      durationMinutes: current.durationMinutes,
      status: 'completed',
      currentStep: current.currentStep,
      checkins: current.checkins,
      outcome: request.outcome,
      startedAt: current.startedAt,
      endsAt: current.endsAt,
      completedAt: DateTime.now().toUtc().toIso8601String(),
    );
    doneItems.insert(
      0,
      DoneItem(
        kind: 'focus_session',
        title: 'Focus: ${current.taskTitle}',
        completedAt: finished.completedAt!,
        detail: request.outcome,
      ),
    );
    if (request.markTaskDone && current.taskId != null) {
      await completeTask(current.taskId!);
    }
    activeSession = null;
    return finished;
  }

  @override
  Future<BrainDump> createBrainDump(BrainDumpCreateRequest request) async {
    final dump = BrainDump(
      id: 'dump-${++_idCounter}',
      rawText: request.rawText,
      source: request.source,
      status: 'triaged',
      summary: 'Triaged into 2 focused actions with realistic buffers.',
      providerUsed: 'heuristic',
      quickWinStep: 'Open the tax portal tab and sign in (2m)',
      suggestions: const [
        TriagedTaskSuggestion(
          title: 'Submit tax form',
          estMinutes: 20,
          bufferMinutes: 10,
          firstStep: 'Open the tax portal tab and sign in',
          isTop3: true,
          isQuickWin: true,
        ),
        TriagedTaskSuggestion(
          title: 'Call plumber about kitchen tap',
          estMinutes: 10,
          bufferMinutes: 5,
          firstStep: 'Look up plumber phone number in Contacts',
          isTop3: true,
        ),
      ],
      vaultPath: request.saveToVault ? 'Inbox/2026-12-30-brain-dump.md' : null,
      createdAt: '2026-12-30T11:30:00Z',
    );
    dumps.insert(0, dump);
    return dump;
  }

  @override
  Future<List<BrainDump>> listBrainDumps() async {
    return List<BrainDump>.unmodifiable(dumps);
  }

  @override
  Future<VaultSearchResponse> searchVault({
    required String query,
    String mode = 'hybrid',
    int limit = 15,
  }) async {
    final q = query.trim().toLowerCase();
    final filtered = q.isEmpty
        ? vaultHits
        : vaultHits
              .where(
                (h) =>
                    h.title.toLowerCase().contains(q) ||
                    h.excerpt.toLowerCase().contains(q) ||
                    h.relPath.toLowerCase().contains(q),
              )
              .toList();
    return VaultSearchResponse(
      query: query,
      mode: mode,
      totalIndexed: vaultNotes.length,
      hits: filtered.take(limit).toList(),
    );
  }

  @override
  Future<VaultNote> fetchVaultNote(String relPath) async {
    return vaultNotes[relPath]!;
  }

  @override
  Future<VaultNote> appendVaultNote(VaultAppendRequest request) async {
    final existing = vaultNotes[request.relPath]!;
    final section = request.heading != null
        ? '\n\n## ${request.heading}\n${request.markdown}'
        : '\n\n${request.markdown}';
    final updated = VaultNote(
      relPath: existing.relPath,
      title: existing.title,
      content: '${existing.content}$section',
      frontmatter: existing.frontmatter,
      wordCount: existing.wordCount + request.markdown.split(' ').length,
    );
    vaultNotes[request.relPath] = updated;
    return updated;
  }

  @override
  Future<VaultIndexStats> reindexVault() async {
    return VaultIndexStats(
      vaultPath: '/tmp/vault',
      indexedCount: vaultNotes.length,
      updatedCount: 1,
      removedCount: 0,
      durationMs: 14.2,
    );
  }

  @override
  Future<List<ApprovalItem>> listApprovals() async {
    return List<ApprovalItem>.unmodifiable(approvals);
  }

  @override
  Future<ApprovalItem> decideApproval(
    String approvalId,
    ApprovalDecisionRequest request,
  ) async {
    final idx = approvals.indexWhere((a) => a.id == approvalId);
    final updated = approvals[idx].copyWith(
      status: request.decision,
      decisionNotes: request.notes,
      decidedAt: '2026-12-30T12:00:00Z',
    );
    approvals[idx] = updated;
    return updated;
  }

  @override
  Future<List<RitualScheduleItem>> fetchRitualSchedules() async {
    return List<RitualScheduleItem>.unmodifiable(schedules);
  }

  @override
  Future<RitualScheduleItem> updateRitualSchedule(
    String workflowName,
    RitualScheduleUpdateRequest request,
  ) async {
    final idx = schedules.indexWhere((s) => s.workflowName == workflowName);
    final updated = schedules[idx].copyWith(
      enabled: request.enabled,
      cronExpr: request.cronExpr,
      catchupWindowMinutes: request.catchupWindowMinutes,
    );
    schedules[idx] = updated;
    return updated;
  }

  @override
  Future<WorkflowRunItem> runRitual(String workflowName) async {
    final run = WorkflowRunItem(
      id: 'run-${++_idCounter}',
      workflowName: workflowName,
      triggerSource: 'manual',
      status: 'completed',
      startedAt: '2026-12-30T12:05:00Z',
      finishedAt: '2026-12-30T12:05:02Z',
    );
    runs.insert(0, run);
    final idx = schedules.indexWhere((s) => s.workflowName == workflowName);
    if (idx != -1) {
      schedules[idx] = schedules[idx].copyWith(
        lastRunId: run.id,
        lastRunAt: run.finishedAt,
        lastStatus: 'completed',
        lastError: '',
      );
    }
    if (workflowName == 'morning_briefing') {
      briefings.insert(
        0,
        BriefingItem(
          id: 'br-${++_idCounter}',
          kind: 'morning_briefing',
          date: '2026-12-30',
          headline: 'Refreshed: 2 meetings · Top 3 clear · ready to start',
          markdown: '- **Quick Win**: Reply to dentist confirmation text (2m)',
          vaultPath: 'Daily/2026-12-30.md',
          createdAt: '2026-12-30T12:05:02Z',
        ),
      );
    }
    return run;
  }

  @override
  Future<List<WorkflowRunItem>> fetchRitualRuns({int limit = 15}) async {
    return List<WorkflowRunItem>.unmodifiable(runs.take(limit));
  }

  @override
  Future<WorkflowRunItem> retryRitualRun(String runId) async {
    final existing = runs.firstWhere((r) => r.id == runId);
    final retried = WorkflowRunItem(
      id: 'run-${++_idCounter}',
      workflowName: existing.workflowName,
      triggerSource: 'retry',
      status: 'completed',
      attemptCount: existing.attemptCount + 1,
      startedAt: '2026-12-30T12:10:00Z',
      finishedAt: '2026-12-30T12:10:02Z',
    );
    runs.insert(0, retried);
    final idx = schedules.indexWhere(
      (s) => s.workflowName == existing.workflowName,
    );
    if (idx != -1) {
      schedules[idx] = schedules[idx].copyWith(
        lastRunId: retried.id,
        lastRunAt: retried.finishedAt,
        lastStatus: 'completed',
        lastError: '',
      );
    }
    return retried;
  }

  @override
  Future<BriefingItem?> fetchLatestBriefing({
    String kind = 'morning_briefing',
  }) async {
    for (final b in briefings) {
      if (b.kind == kind) return b;
    }
    return null;
  }

  @override
  Future<List<BriefingItem>> fetchBriefings({int limit = 8}) async {
    return List<BriefingItem>.unmodifiable(briefings.take(limit));
  }

  @override
  Future<AdhdTaxReport> fetchAdhdTaxReport() async {
    var verifiedTotal = 0.0;
    var uncertainCount = 0;
    var pendingCancel = 0;
    for (final f in subscriptions) {
      if (f.status == 'kept' || f.status == 'cancelled') continue;
      if (f.isVerified && f.monthlyEstimate != null) {
        verifiedTotal += f.monthlyEstimate!;
      } else if (!f.isVerified) {
        uncertainCount++;
      }
      if (f.status == 'queued_cancel') {
        pendingCancel++;
      }
    }
    return AdhdTaxReport(
      totalFindings: subscriptions.length,
      verifiedMonthlyTotal: verifiedTotal,
      currency: 'EUR',
      uncertainCount: uncertainCount,
      pendingCancelCount: pendingCancel,
      findings: List<SubscriptionFindingItem>.unmodifiable(subscriptions),
    );
  }

  @override
  Future<ApprovalItem?> queueNextAdhdTaxCancellation() async {
    final idx = subscriptions.indexWhere((f) => f.isDetected);
    if (idx == -1) return null;
    final finding = subscriptions[idx];
    final approval = ApprovalItem(
      id: 'apr-${++_idCounter}',
      kind: 'email_cancel',
      title: 'Cancel ${finding.vendor}',
      summary: 'Draft cancellation email ready for 1-tap A4 review.',
      status: 'pending',
      payload: {
        'vendor': finding.vendor,
        'monthly_estimate': finding.monthlyEstimate ?? 'uncertain',
      },
      createdAt: '2026-12-30T12:15:00Z',
    );
    approvals.insert(0, approval);
    subscriptions[idx] = finding.copyWith(
      status: 'queued_cancel',
      approvalId: approval.id,
    );
    return approval;
  }

  @override
  Future<SubscriptionFindingItem> keepSubscription(String findingId) async {
    final idx = subscriptions.indexWhere((f) => f.id == findingId);
    final updated = subscriptions[idx].copyWith(status: 'kept');
    subscriptions[idx] = updated;
    return updated;
  }

  @override
  Future<NotifyResultItem> sendTestNotification() async {
    return const NotifyResultItem(
      sent: true,
      channels: ['ntfy'],
      errors: [],
    );
  }

  @override
  Future<List<DocumentItem>> fetchDocuments() async {
    return List<DocumentItem>.unmodifiable(documents);
  }

  @override
  Future<DocumentItem> ingestDocument({
    required List<PickedPhotoFile> files,
    String titleHint = '',
    String? categoryOverride,
    bool bwMode = true,
  }) async {
    final id = 'doc-${++_idCounter}';
    final title = titleHint.trim().isNotEmpty
        ? titleHint.trim()
        : 'Scanned Utility Statement';
    final category = categoryOverride ?? 'Utilities';
    final doc = DocumentItem(
      id: id,
      title: title,
      sender: 'City Power Co.',
      category: category,
      docDate: '2026-12-30',
      summary:
          'Monthly electricity statement with automatic debit already active — no penalty.',
      actionRequired: 'Verify meter reading if needed.',
      deadline: '2027-01-20',
      firstStep: 'Check the meter reading number on page 1.',
      confidence: 0.94,
      pageCount: files.length,
      ocrEngine: 'tesseract',
      pdfPath: 'Documents/2026/$category/2026-12-30_$id.pdf',
      pdfUrl: '/api/v1/documents/$id/pdf',
      vaultPath: 'Focus/Documents/2026-12-30_$id.md',
      source: 'upload',
      createdAt: '2026-12-30T12:20:00Z',
    );
    documents.insert(0, doc);
    return doc;
  }

  @override
  Future<DocumentSyncResult> syncDocumentsInbox() async {
    final syncedDoc = DocumentItem(
      id: 'doc-${++_idCounter}',
      title: 'Municipal Tax Assessment Notice',
      sender: 'City Tax Office',
      category: 'Tax',
      docDate: '2026-12-30',
      summary: 'Annual assessment summary synced from Inbox-Documents.',
      deadline: '2027-02-01',
      firstStep: 'Confirm bank IBAN matches the bottom line.',
      confidence: 0.89,
      pageCount: 1,
      ocrEngine: 'tesseract',
      pdfPath: 'Documents/2026/Tax/2026-12-30_Tax_Notice.pdf',
      pdfUrl: '/api/v1/documents/synced/pdf',
      vaultPath: 'Focus/Documents/2026-12-30_Tax_Notice.md',
      source: 'drop_zone',
      createdAt: '2026-12-30T12:25:00Z',
    );
    documents.insert(0, syncedDoc);
    return DocumentSyncResult(
      processedCount: 1,
      skippedCount: 2,
      documents: [syncedDoc],
    );
  }

  @override
  Future<void> deleteDocument(String documentId) async {
    documents.removeWhere((d) => d.id == documentId);
  }

  @override
  Future<List<ResaleListingItem>> fetchEbayListings({String? status}) async {
    if (status == null || status.isEmpty) {
      return List<ResaleListingItem>.unmodifiable(ebayListings);
    }
    return ebayListings
        .where((item) => item.status == status)
        .toList(growable: false);
  }

  @override
  Future<ResaleListingItem> ingestEbayPhotos({
    required List<PickedPhotoFile> files,
    String itemHint = '',
    String condition = 'USED_GOOD',
    String listingFormat = 'AUCTION',
    double? suggestedPrice,
  }) async {
    final id = 'ebay-${++_idCounter}';
    final title = itemHint.trim().isNotEmpty
        ? itemHint.trim()
        : 'Vintage Studio Headphones';
    final listing = ResaleListingItem(
      id: id,
      title: title,
      category: 'Electronics',
      condition: condition,
      listingFormat: listingFormat,
      description: 'Tested and working. Honest lighting polish applied.',
      suggestedPrice: suggestedPrice ?? 49.0,
      minCompPrice: 38.0,
      maxCompPrice: 62.0,
      currency: 'EUR',
      shippingTier: 'DHL Paket 5kg (6.99 EUR)',
      marketplace: 'EBAY_DE',
      status: 'pending_approval',
      photos: [
        for (var i = 0; i < files.length; i++)
          ResalePhotoPair(
            index: i,
            beforeUrl: '',
            afterUrl: '',
            width: 1440,
            height: 1080,
            adjustments: const [
              'Straightened crop',
              'Original item flaws preserved',
            ],
          ),
      ],
      vaultPath: 'Focus/eBay/2026-12-30_$id.md',
      source: 'upload',
      createdAt: '2026-12-30T13:00:00Z',
      updatedAt: '2026-12-30T13:00:00Z',
    );
    ebayListings.insert(0, listing);
    approvals.insert(
      0,
      ApprovalItem(
        id: 'apr-$id',
        kind: 'ebay_listing',
        title: 'Publish $title',
        summary: 'Draft ready in eBay queue.',
        status: 'pending',
        createdAt: '2026-12-30T13:00:00Z',
      ),
    );
    return listing;
  }

  @override
  Future<ResaleListingItem> updateEbayListing(
    String listingId,
    ResaleListingUpdateRequest request,
  ) async {
    final idx = ebayListings.indexWhere((l) => l.id == listingId);
    final updated = ebayListings[idx].copyWith(
      title: request.title,
      brand: request.brand,
      modelName: request.modelName,
      category: request.category,
      condition: request.condition,
      listingFormat: request.listingFormat,
      description: request.description,
      suggestedPrice: request.suggestedPrice,
      shippingTier: request.shippingTier,
      updatedAt: '2026-12-30T13:05:00Z',
    );
    ebayListings[idx] = updated;
    return updated;
  }

  @override
  Future<ResaleListingItem> approvePublishEbayListing(
    String listingId,
    ResalePublishRequest request,
  ) async {
    final idx = ebayListings.indexWhere((l) => l.id == listingId);
    final current = ebayListings[idx];
    final nextStatus = request.mode == 'draft_only'
        ? 'draft_saved'
        : 'published';
    final updated = current.copyWith(
      title: request.edits?.title ?? current.title,
      suggestedPrice: request.edits?.suggestedPrice ?? current.suggestedPrice,
      description: request.edits?.description ?? current.description,
      shippingTier: request.edits?.shippingTier ?? current.shippingTier,
      status: nextStatus,
      ebayListingUrl: nextStatus == 'published'
          ? 'https://www.ebay.de/itm/1234567890'
          : current.ebayListingUrl,
      publishError: '',
      updatedAt: '2026-12-30T13:10:00Z',
    );
    ebayListings[idx] = updated;
    final aprIdx = approvals.indexWhere((a) => a.id == current.approvalId);
    if (aprIdx != -1) {
      approvals[aprIdx] = approvals[aprIdx].copyWith(status: 'approved');
    }
    return updated;
  }

  @override
  Future<ResaleListingItem> rejectEbayListing(
    String listingId, {
    String notes = '',
  }) async {
    final idx = ebayListings.indexWhere((l) => l.id == listingId);
    final current = ebayListings[idx];
    final updated = current.copyWith(
      status: 'rejected',
      updatedAt: '2026-12-30T13:12:00Z',
    );
    ebayListings[idx] = updated;
    final aprIdx = approvals.indexWhere((a) => a.id == current.approvalId);
    if (aprIdx != -1) {
      approvals[aprIdx] = approvals[aprIdx].copyWith(
        status: 'rejected',
        decisionNotes: notes,
      );
    }
    return updated;
  }

  @override
  Future<ResaleSyncResult> syncEbayInbox() async {
    final synced = ResaleListingItem(
      id: 'ebay-${++_idCounter}',
      title: 'USB-C Monitor Hub 4K',
      category: 'Electronics',
      condition: 'USED_EXCELLENT',
      listingFormat: 'FIXED_PRICE',
      description: 'Synced from Inbox-eBay album.',
      suggestedPrice: 35.0,
      minCompPrice: 28.0,
      maxCompPrice: 44.0,
      currency: 'EUR',
      shippingTier: 'DHL Paket 2kg (5.49 EUR)',
      marketplace: 'EBAY_DE',
      status: 'pending_approval',
      photos: const [
        ResalePhotoPair(
          index: 0,
          beforeUrl: '',
          afterUrl: '',
          width: 1200,
          height: 900,
          adjustments: ['Original item flaws preserved'],
        ),
      ],
      source: 'drop_zone',
      createdAt: '2026-12-30T13:15:00Z',
      updatedAt: '2026-12-30T13:15:00Z',
    );
    ebayListings.insert(0, synced);
    return ResaleSyncResult(
      processedCount: 1,
      skippedCount: 1,
      listings: [synced],
    );
  }

  @override
  Future<void> deleteEbayListing(String listingId) async {
    ebayListings.removeWhere((l) => l.id == listingId);
  }
}
